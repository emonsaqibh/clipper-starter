"""Clipper's tests. They run in a temporary folder with made-up keys and local stand-ins for Telegram, Buffer and
ElevenLabs: nothing leaves this Mac.   .venv/bin/python tests/test_clipper.py"""
import http.server, importlib.util, json, os, pathlib, shutil, subprocess, sys, tempfile, threading, unittest

REAL = pathlib.Path(__file__).resolve().parents[1]
TMP = pathlib.Path(tempfile.mkdtemp(prefix="clipper-test-"))
os.environ["CLIPPER_ROOT"] = str(TMP)
SEEN, REPLY = [], {}


class Fake(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        SEEN.append((self.path, body, dict(self.headers)))
        if "/v1/text-to-speech/" in self.path:
            return self.out(REPLY["mp3"], "audio/mpeg")
        if self.path == "/uploads":
            return self.out(json.dumps({"id": "asset1", "type": "video", "status": "ready"}).encode())
        if self.path == "/buffer":
            q = json.loads(body)["query"]
            if REPLY.get("lost") and "createPost" in q:
                self.send_response(502); self.end_headers(); return
            data = ({"account": {"organizations": [{"id": "org"}]}} if "account" in q else
                    {"channels": [{"id": "y", "name": "Y", "service": "youtube"}, {"id": "f", "name": "F", "service": "facebook"}, {"id": "i", "name": "I", "service": "instagram"}]} if "channels(" in q else
                    {"createPost": {"__typename": "PostActionSuccess", "post": {"id": "p1"}}} if "createPost" in q else
                    {"deletePost": {"__typename": "DeletePostSuccess", "id": "p1"}} if "deletePost" in q else
                    {"post": {"status": "scheduled", "dueAt": "2099-01-01T00:00:00Z"}} if "post(" in q else {"posts": {"edges": []}})
            return self.out(json.dumps({"data": data}).encode())
        return self.out(json.dumps({"ok": True, "result": {"message_id": len(SEEN)}}).encode())

    def out(self, data, kind="application/json"):
        self.send_response(200); self.send_header("Content-Type", kind); self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)

    def log_message(self, *a):
        pass


srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Fake)
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = f"http://127.0.0.1:{srv.server_port}"
os.environ.update(CLIPPER_TELEGRAM_API=BASE, CLIPPER_VOICE_API=BASE, CLIPPER_BUFFER_API=BASE + "/buffer", CLIPPER_BUFFER_UPLOADS=BASE + "/uploads")
sys.path.insert(0, str(REAL / "lib"))
import core, film, mailbox, tg
core.secret = lambda name: "made-up-key"

spec = importlib.util.spec_from_file_location("buffer_server", REAL / "mcp/buffer/server.py")
buffer = importlib.util.module_from_spec(spec); spec.loader.exec_module(buffer)
from mcpkit import ToolError

SETTINGS = {"CLIPPER_DRY_RUN": "0", "TELEGRAM_CHAT_ID": "77", "TELEGRAM_APPROVER_IDS": "7", "CLIPPER_PLATFORMS": "youtube,facebook,instagram",
            "CLIPPER_MONTHLY_USD": "5", "CLIPPER_VOICE_USD_PER_1000": "0.10", "CLIPPER_VOICE_BN": "v1", "CLIPPER_VOICE_EN": "v2",
            "CLIPPER_MIN_SOURCES": "2", "CLIPPER_TEAM_EMAILS": "a@team.test", "CLIPPER_MEDIA_HOSTS": "upload.wikimedia.org",
            "CLIPPER_AI_LINE_BN": "এআই", "CLIPPER_AI_LINE_EN": "Made with AI", "CLIPPER_CLIPS_PER_DAY": "1"}


def put(**more):
    (TMP / "clipper.env").write_text("\n".join(f"{k}={v}   # note" for k, v in {**SETTINGS, **more}.items()), encoding="utf-8")


def script(voice="bn", captions="en"):
    return {"title": "Test", "voice_language": voice, "caption_language": captions,
            "scenes": [{"voice": "বিশ্বের অর্ধেক মানুষ শহরে থাকে।", "caption": "Half of the world lives in cities.", "shot": "a city"},
                       {"voice": "আপনি কোথায় থাকেন?", "caption": "Where do you live?", "shot": "a card"}],
            "post": {"title": "Half the world", "description": "A short fact.", "hashtags": {"youtube": ["cities", "#facts", "people"], "facebook": ["cities", "#facts"], "instagram": ["cities", "#facts", "un", "urban", "world"]},
                     "hashtag_research": [{"tag": t, "what": "used a lot", "url": "https://x.test"} for t in ("cities", "facts", "un", "urban", "world")]}}


def facts(vid, *claims):
    core.write_json(core.VIDEOS / vid / "facts.json", {"script": core.script_print(vid), "scenes_checked": [1, 2], "claims": list(claims)})


GOOD = {"claim": "Half live in cities", "verdict": "supported", "sources": [{"url": "https://www.un.org/a", "says": "half"}, {"url": "https://data.worldbank.org/b", "says": "56%"}]}


def tap(data, who=7, chat=77):
    return tg.handle({"callback_query": {"id": "1", "from": {"id": who, "first_name": "Ann"}, "data": data, "message": {"message_id": 5, "chat": {"id": chat}}}})


class Clipper(unittest.TestCase):
    def setUp(self):
        for d in ("state", "videos", "out"):
            shutil.rmtree(TMP / d, ignore_errors=True)
            (TMP / d).mkdir()
        (TMP / "PAUSED").unlink(missing_ok=True)
        shutil.copy(REAL / "brand.json", TMP)
        put(); SEEN.clear(); REPLY.pop("lost", None)
        self.vid = tg.new_video({"title": "Test"}, "bn", "en")
        core.write_json(core.VIDEOS / self.vid / "script.json", script())
        facts(self.vid, GOOD)

    def approve(self, stage):
        tg.ask(self.vid, stage)
        mark = core.load("asked.json")[self.vid][stage]["print"][:16]
        return tap(f"a:{self.vid}:{stage[0]}:{mark}")

    def film_stub(self):
        core.video_file(self.vid).write_bytes(b"film")
        core.write_json(core.VIDEOS / self.vid / "render.json", {"script": core.script_print(self.vid)})

    # ---- approvals
    def test_approval_by_a_listed_person(self):
        self.assertTrue(core.approval_problem(self.vid, "script"))
        self.assertEqual(self.approve("script")["answer"], "Approved.")
        self.assertEqual(core.approval_problem(self.vid, "script"), "")
        self.assertEqual(core.where(self.vid)["stage"], "script approved")

    def test_strangers_and_other_chats_cannot_approve(self):
        tg.ask(self.vid, "script")
        mark = core.script_print(self.vid)[:16]
        for who, chat in ((8, 77), (7, 78), (8, 8)):
            self.assertIn("not on", tap(f"a:{self.vid}:s:{mark}", who, chat)["answer"])
        self.assertEqual(tg.handle({"message": {"from": {"id": 8}, "chat": {"id": 77}, "text": "approve"}}), {})
        self.assertTrue(core.approval_problem(self.vid, "script"))

    def test_a_change_cancels_the_approval(self):
        self.approve("script")
        s = script(); s["scenes"][0]["voice"] += "!"
        core.write_json(core.VIDEOS / self.vid / "script.json", s)
        self.assertIn("changed after", core.approval_problem(self.vid, "script"))

    def test_old_button_and_made_up_button(self):
        tg.ask(self.vid, "script")
        old = core.script_print(self.vid)[:16]
        s = script(); s["title"] = "New"
        core.write_json(core.VIDEOS / self.vid / "script.json", s)
        self.assertIn("older version", tap(f"a:{self.vid}:s:{old}")["answer"])
        self.assertIn("older version", tap(f"a:{self.vid}:s:{core.script_print(self.vid)[:16]}")["answer"])  # never sent
        self.assertIn("older version", tap(f"a:{self.vid}:s:")["answer"])
        self.assertIn("don't know", tap("a:../../x:s:1234567890123456")["answer"])

    def test_removed_approver_no_longer_counts(self):
        self.approve("script"); put(TELEGRAM_APPROVER_IDS="9")
        self.assertIn("no longer an approver", core.approval_problem(self.vid, "script"))

    def test_post_text_is_part_of_the_video_approval(self):
        self.approve("script"); self.film_stub(); self.approve("video")
        self.assertEqual(core.ready_to_post(self.vid), "")
        core.write_json(core.VIDEOS / self.vid / "media.json", {"a.png": {"credit": "Ann (CC0)"}})      # a credit changes the text
        core.write_json(core.VIDEOS / self.vid / "storyboard.json", {"scenes": [{"file": "a.png"}]})
        self.assertIn("changed after", core.ready_to_post(self.vid))

    def test_captions_have_no_links_sources_or_ai_line(self):
        def bad(**post):
            s = script()
            s["post"].update(post)
            return "; ".join(core.script_problems(s))
        for text in ("গল্প।\n\nসূত্র: https://pmc.ncbi.nlm.nih.gov/articles/PMC1", "See www.example.com", "Read who.int/news/item"):
            self.assertIn("has a link", bad(description=text))
        for text in ("গল্প।\n\nতথ্যসূত্র: CDC, NHS", "গল্প।\nসূত্র: প্রথম আলো", "A story.\nSources: CDC", "A story.\n• Source - NHS"):
            self.assertIn("lists its sources", bad(description=text))
        for text in ("Hi.\nMade with AI", "Hi.\nMade with the help of AI.", "This video was created using AI", "এই ভিডিওটি এআই দিয়ে তৈরি।", "গল্প।\nএআইয়ের সাহায্যে তৈরি", "ভিডিওটি AI দিয়ে বানানো"):
            self.assertIn("made with AI", bad(description=text))
        for text in ("বিএসটিআই বলছে, এসব ধারণা ঠিক নয়।", "AI can sort your inbox.", "এআই দিয়ে কাজ সহজ করুন।", "Open source tools help, and so do 24/7 lines."):
            self.assertEqual(bad(description=text), "")
        core.write_json(core.VIDEOS / self.vid / "script.json", script())
        core.write_json(core.VIDEOS / self.vid / "media.json", {"a.png": {"credit": "Ann (CC BY 4.0, https://x.test/ann)"}})
        core.write_json(core.VIDEOS / self.vid / "storyboard.json", {"scenes": [{"file": "a.png"}]})
        for x in core.PLATFORMS:
            self.assertIn("Pictures: Ann (CC BY 4.0)", core.post_text(self.vid, x))
            self.assertNotIn("http", core.post_text(self.vid, x))

    def test_hashtags_follow_each_platform(self):
        def bad(**post):
            s = script()
            s["post"].update(post)
            return "; ".join(core.script_problems(s))
        good = script()["post"]["hashtags"]
        self.assertEqual(bad(), "")
        for n in (4, 6):
            self.assertIn("exactly 5", bad(hashtags={**good, "instagram": [f"t{i}" for i in range(n)]}))
        self.assertIn("the same one twice", bad(hashtags={**good, "instagram": ["a", "#A", "b", "c", "d"]}))
        self.assertIn("needs {tag, what, url}", bad(hashtag_research=[]))
        self.assertIn("for each platform", bad(hashtags=["cities"]))
        self.assertEqual(bad(hashtags={**good, "youtube": [f"t{i}" for i in range(60)], "facebook": [f"t{i}" for i in range(30)]}), "")
        self.assertIn("1 to 60", bad(hashtags={**good, "youtube": [f"t{i}" for i in range(61)]}))
        self.assertIn("1 to 30", bad(hashtags={**good, "facebook": [f"t{i}" for i in range(31)]}))
        self.assertIn("bytes together", bad(description="ক" * 1600))

    def test_an_old_list_of_hashtags_goes_back_to_the_writer(self):
        s = script()
        s["post"]["hashtags"] = ["a", "b", "c", "d", "e", "f", "g", "h"]
        core.write_json(core.VIDEOS / self.vid / "script.json", s)
        facts(self.vid, GOOD)
        self.assertEqual(core.where(self.vid)["next"], "correct the script")
        with self.assertRaisesRegex(core.Problem, "for each platform"):
            tg.ask(self.vid, "script")

    def test_change_request_comes_back_with_its_video(self):
        tg.ask(self.vid, "script")
        did = tap(f"c:{self.vid}:s:{core.script_print(self.vid)[:16]}")
        self.assertIn("what should change", did["ask"]["text"])
        with core.change("questions.json") as d:
            d["50"] = {"video": self.vid, "stage": "script"}
        tg.handle({"message": {"from": {"id": 7}, "chat": {"id": 77}, "text": "Shorter", "reply_to_message": {"message_id": 50}}})
        item = list(core.load("inbox.json")["items"].values())[0]
        self.assertEqual((item["kind"], item["video"], item["stage"], item["text"]), ("change", self.vid, "script", "Shorter"))

    def test_topic_button_sets_the_language_once(self):
        tid = tg.ask_topics([{"title": "A", "why": "b", "angle": "c"}])["sent"][0]
        self.assertTrue(tap(f"t:{tid}:be")["work"])
        info = core.read("CL-0002", "video.json")
        self.assertEqual((info["voice_language"], info["caption_language"]), ("bn", "en"))
        self.assertIn("already", tap(f"t:{tid}:ee")["answer"])
        self.assertEqual(tg.ask_topics([{"title": "a ", "why": "b", "angle": "c"}])["sent"], [])

    # ---- facts
    def test_facts(self):
        same = {**GOOD, "sources": [{"url": "https://a.un.org/1", "says": "x"}, {"url": "https://b.un.org/2", "says": "x"}]}
        cases = [({**GOOD, "verdict": "unproven"}, False), (same, False), ({**GOOD, "sources": []}, False), (GOOD, True),
                 ({**GOOD, "sources": [{"url": "https://un.org/1", "says": "x", "primary": True}]}, True),
                 ({**GOOD, "sources": [{"url": "http://un.org/1", "says": "x", "primary": True}]}, False)]
        for claim, ok in cases:
            facts(self.vid, claim)
            self.assertEqual(core.fact_problems(self.vid) == [], ok, claim)
        (core.VIDEOS / self.vid / "facts.json").unlink()
        with self.assertRaises(core.Problem):
            tg.ask(self.vid, "script")

    # ---- money
    def test_paid_voice_needs_approval_and_budget(self):
        with self.assertRaisesRegex(core.Problem, "not been approved"):
            film.make_voice(self.vid, False)
        self.approve("script"); put(CLIPPER_MONTHLY_USD="0")
        with self.assertRaisesRegex(core.Problem, "budget"):
            film.make_voice(self.vid, False)
        put(CLIPPER_MONTHLY_USD="five")
        with self.assertRaisesRegex(core.Problem, "budget"):
            film.make_voice(self.vid, False)
        put(CLIPPER_DRY_RUN="1")
        with self.assertRaisesRegex(core.Problem, "dry run"):
            film.make_voice(self.vid, False)
        put(); (TMP / "PAUSED").touch()
        with self.assertRaisesRegex(core.Problem, "paused"):
            film.make_voice(self.vid, False)
        self.assertFalse([p for p, _, _ in SEEN if "text-to-speech" in p])
        self.assertEqual(core.spent(), 0)

    # ---- downloads
    def test_downloads_only_from_listed_places(self):
        for url in ("http://upload.wikimedia.org/a.jpg", "https://evil.test/a.jpg", "https://upload.wikimedia.org.evil.test/a.jpg", "https://upload.wikimedia.org:8443/a.jpg", "file:///etc/passwd"):
            with self.assertRaisesRegex(core.Problem, "only downloaded from"):
                film.save_media(self.vid, url, "a", "c", "CC0", "https://x.test")

    # ---- posting
    def ready(self):
        self.approve("script"); self.film_stub(); self.approve("video")

    def test_schedule_once_with_the_approved_text(self):
        with self.assertRaisesRegex(ToolError, "not been approved"):
            buffer.schedule_video(self.vid, "y", "2099-01-01T20:00")
        self.ready(); SEEN.clear()
        self.assertEqual(buffer.schedule_video(self.vid, "y", "2099-01-01T20:00")["buffer_post_id"], "p1")
        q = next(json.loads(b)["query"] for p, b, _ in SEEN if b"createPost" in b)
        for part in ('dueAt: "2099-01-01T14:00:00.000Z"', "isAiGenerated: true", 'title: "Half the world"', "#cities #facts #people", 'id: "asset1"'):
            self.assertIn(part, q)
        self.assertNotIn("Made with AI", q)
        with self.assertRaisesRegex(ToolError, "already scheduled"):
            buffer.schedule_video(self.vid, "y", "2099-01-01T20:00")
        for c in "fi":
            buffer.schedule_video(self.vid, c, "2099-01-01T20:00")
        q = [json.loads(b)["query"] for p, b, _ in SEEN if b"createPost" in b][-1]
        self.assertIn("#cities #facts #un #urban #world", q)
        self.assertEqual(q.count("#"), 5)                                          # Instagram: five, and no AI line
        self.assertNotIn("Made with AI", q)
        self.assertEqual(core.where(self.vid)["stage"], "scheduled")
        buffer.cancel_video(self.vid, "youtube", "wrong date on it")
        self.assertNotIn("youtube", core.load("posts.json")[self.vid])

    def test_a_lost_answer_never_posts_twice(self):
        self.ready(); REPLY["lost"] = True
        with self.assertRaisesRegex(ToolError, "may or may not"):
            buffer.schedule_video(self.vid, "y", "2099-01-01T20:00")
        REPLY.pop("lost")
        with self.assertRaisesRegex(ToolError, "already scheduled"):
            buffer.schedule_video(self.vid, "y", "2099-01-01T20:00")

    def test_drop_stops_posting(self):
        self.ready(); tap(f"d:{self.vid}:v:{core.video_print(self.vid)[:16]}")
        with self.assertRaisesRegex(ToolError, "dropped"):
            buffer.schedule_video(self.vid, "y", "2099-01-01T20:00")

    def test_paused_and_dry_run_send_nothing(self):
        (TMP / "PAUSED").touch()
        for call in (lambda: tg.send("x"), lambda: mailbox.send(["a@team.test"], "s", "b")):
            with self.assertRaisesRegex(core.Problem, "paused"):
                call()
        (TMP / "PAUSED").unlink(); put(CLIPPER_DRY_RUN="1")
        self.assertTrue(tg.ask(self.vid, "script")["dry_run"])
        self.assertTrue(mailbox.send(["a@team.test"], "s", "b")["dry_run"])
        self.assertEqual(SEEN, [])

    def test_email_only_to_the_team(self):
        with self.assertRaisesRegex(core.Problem, "only to its team"):
            mailbox.send(["a@team.test", "b@other.test"], "s", "b")
        with self.assertRaisesRegex(core.Problem, "out/reports"):
            mailbox.send(["a@team.test"], "s", "b", ["clipper.env"])

    def test_nothing_is_cut_from_a_long_script(self):
        text = "\n".join(f"line {i} " + "ক" * 90 for i in range(200))
        parts = tg.pieces(text)
        self.assertEqual("\n".join(parts), text)
        self.assertTrue(all(len(p) <= 4096 for p in parts))

    # ---- guard
    def guard(self, tool, inp=None, who="", **env):
        e = {**os.environ, "CLAUDE_CONFIG_DIR": str(TMP / ".claude-home"), **env}
        r = subprocess.run(["python3", str(REAL / "hooks/guard.py")], input=json.dumps({"tool_name": tool, "tool_input": inp or {}, "agent_type": who}), text=True, capture_output=True, env=e)
        return r.returncode

    def test_guard(self):
        ok, no = 0, 2
        cases = [(ok, "mcp__telegram__send_message", {}, ""), (no, "mcp__telegram__send_message", {}, "script-writer"), (no, "mcp__email__send_email", {}, "publisher"),
                 (no, "mcp__claude_ai_Notion__notion-search", {}, ""), (ok, "mcp__notion__notion-search", {}, ""), (no, "mcp__notion__notion-delete-pages", {}, ""),
                 (no, "mcp__studio__save_facts", {}, ""), (ok, "mcp__studio__save_facts", {}, "fact-checker"), (no, "mcp__studio__save_script", {}, "fact-checker"),
                 (no, "mcp__studio__make_voice", {"draft": False}, "script-writer"), (ok, "mcp__studio__make_voice", {"draft": False}, "video-maker"),
                 (no, "mcp__buffer__schedule_video", {}, "video-maker"), (ok, "mcp__buffer__schedule_video", {}, "publisher"),
                 (no, "Edit", {"file_path": str(TMP / "state/approvals.json")}, ""), (no, "Write", {"file_path": "out/../state/approvals.json"}, ""),
                 (ok, "Write", {"file_path": str(TMP / "out/reports/a.md")}, ""), (no, "Bash", {"command": "echo 1 > state/approvals.json"}, ""), (ok, "Bash", {"command": "git status"}, ""),
                 (no, "mcp__higgsfield__generate_video", {}, "video-maker")]
        for want, tool, inp, who in cases:
            self.assertEqual(self.guard(tool, inp, who), want, (tool, inp, who))
        self.assertEqual(self.guard("mcp__notion__notion-search", CLAUDE_CONFIG_DIR=""), no)
        self.assertEqual(self.guard("Bash", {"command": "ls"}, CLIPPER_HEADLESS="1"), no)
        self.approve("script")
        self.assertEqual(self.guard("mcp__higgsfield__generate_video", {}, "video-maker"), no)  # Claude animations are chosen
        core.write_json(core.STATE / "switches.json", {"video": "mixed"})
        self.assertEqual(self.guard("mcp__higgsfield__generate_video", {}, "video-maker"), ok)
        self.assertEqual(self.guard("mcp__higgsfield__generate_video", {}, "video-maker"), no)  # limit of 1 a day
        self.assertEqual(subprocess.run(["python3", str(REAL / "hooks/guard.py")], input="not json", text=True, capture_output=True).returncode, no)

    # ---- the real thing: voice, captions, card, picture, joining
    def test_make_a_real_video(self):
        d = core.VIDEOS / self.vid
        core.write_json(core.STATE / "switches.json", {"video": "mixed"})   # this one uses a photo
        film.ffmpeg("-f", "lavfi", "-i", "testsrc2=size=1600x1200", "-frames:v", "1", d / "media/city.png")
        core.write_json(d / "media.json", {"city.png": {"credit": "Ann (CC0)", "licence": "CC0", "page": "https://x.test"}})
        core.write_json(d / "storyboard.json", {"scenes": [{"file": "city.png"}, {"card": {"heading": "শহরের মানুষ", "number": "৫৬%", "text": "Where do you live?"}}]})
        film.make_voice(self.vid, True)
        got = film.render(self.vid, True)
        self.assertEqual(got["problems"], [])
        self.assertIn("Ann (CC0)", core.post_text(self.vid))
        (REAL / "out").mkdir(exist_ok=True)                                 # a fresh clone has none
        shutil.copy(core.ROOT / film.frames(self.vid, True), REAL / "out/test-frames.png")
        self.approve("script")
        REPLY["mp3"] = b""
        tone = TMP / "tone.mp3"
        film.ffmpeg("-f", "lavfi", "-i", "sine=frequency=300:duration=2", tone)
        REPLY["mp3"] = tone.read_bytes()
        self.assertEqual(film.make_voice(self.vid, False)["recorded"], 2)
        self.assertEqual(film.make_voice(self.vid, False)["recorded"], 0)   # never paid twice
        self.assertGreater(core.spent(), 0)
        self.assertEqual(film.render(self.vid, False)["problems"], [])
        self.assertEqual(self.approve("video")["answer"], "Approved.")
        self.assertEqual(core.ready_to_post(self.vid), "")


if __name__ == "__main__":
    try:
        unittest.main(verbosity=1)
    finally:
        srv.shutdown(); shutil.rmtree(TMP, ignore_errors=True)
