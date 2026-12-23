"""Tests for groups, plans, switches, trends, Meta and Claude's own scenes. They run in a temporary folder with made-up
keys and local stand-ins: nothing leaves this Mac.   .venv/bin/python tests/test_studio.py"""
import datetime, http.server, importlib.util, json, os, pathlib, shutil, subprocess, sys, tempfile, threading, unittest, urllib.parse

REAL = pathlib.Path(__file__).resolve().parents[1]
TMP = pathlib.Path(tempfile.mkdtemp(prefix="clipper-studio-"))
os.environ["CLIPPER_ROOT"] = str(TMP)
SEEN, REPLY = [], {}


class Fake(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        SEEN.append((self.path, body, dict(self.headers)))
        if "video_reels" in self.path:
            f = dict(urllib.parse.parse_qsl(body.decode()))
            if f["upload_phase"] == "finish" and REPLY.get("lost"):
                self.send_response(502); self.end_headers(); return
            return self.out({"video_id": "555"} if f["upload_phase"] == "start" else {"success": True})
        if "video-upload" in self.path:
            return self.out({"success": True})
        return self.out({"ok": True, "result": {"message_id": len(SEEN)}})

    def out(self, data):
        data = json.dumps(data).encode()
        self.send_response(200); self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)

    def log_message(self, *a):
        pass


srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Fake)
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = f"http://127.0.0.1:{srv.server_port}"
os.environ.update(CLIPPER_TELEGRAM_API=BASE, CLIPPER_META_API=BASE, CLIPPER_META_UPLOADS=BASE)
sys.path.insert(0, str(REAL / "lib"))
import animate, core, film, groups, switches, tg
core.secret = lambda name: "made-up-key"
import styles
styles.FIRST = "flat"                    # these tests are about the flat style; the others are in test_styles.py
from mcpkit import ToolError


def server(name):
    spec = importlib.util.spec_from_file_location(f"{name}_server", REAL / f"mcp/{name}/server.py")
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


meta, planner, trends = server("meta"), server("planner"), server("trends")
SETTINGS = {"CLIPPER_DRY_RUN": "0", "TELEGRAM_CHAT_ID": "77", "TELEGRAM_APPROVER_IDS": "7", "CLIPPER_PLATFORMS": "youtube,facebook,instagram",
            "CLIPPER_MONTHLY_USD": "0", "CLIPPER_MIN_SOURCES": "2", "META_PAGE_ID": "42", "CLIPPER_AI_LINE_EN": "Made with AI"}
GROUP = {"name": "AI tips", "subject": "Everyday AI tips", "audience": "Office workers", "voice_language": "en", "caption_language": "en", "seconds": 30,
         "slots": [{"day": "sun", "time": "20:00"}, {"day": "wed", "time": "09:30"}], "style": "calm"}
PLAN = {"format": "before and after", "hook": "Your inbox is lying", "seconds": 30, "beats": [{"what": "problem", "seconds": 10}, {"what": "fix", "seconds": 20}], "look": "clean", "why": "useful"}
TOPIC = {"title": "Inbox to table", "why": "now", "angle": "one prompt", "score": {"demand": 9, "audience": 8, "proof": 10, "visual": 5}, "evidence": [{"source": "YouTube", "what": "40,000 views a day"}]}
SCRIPT = {"title": "Inbox to table", "voice_language": "en", "caption_language": "en",
          "scenes": [{"voice": "Is your inbox full of long emails?", "shot": "an inbox", "screen": "Make a table"}, {"voice": "Ask for a table, and read it in seconds.", "shot": "a card"}],
          "post": {"title": "Inbox to table", "description": "One prompt.", "hashtags": {x: ["ai", "b", "c", "d", "e"] for x in ("youtube", "facebook", "instagram")},
                   "hashtag_research": [{"tag": t, "what": "used a lot", "url": "https://x.test"} for t in ("ai", "b", "c", "d", "e")]}}
DESIGN = {"html": "<h1>Make a table</h1><svg viewBox='0 0 9 9'><circle r=4 /></svg>", "css": "h1{font-size:120px;animation:up 1s both}@keyframes up{from{opacity:0}}"}


def put(**more):
    (TMP / "clipper.env").write_text("\n".join(f"{k}={v}" for k, v in {**SETTINGS, **more}.items()), encoding="utf-8")


def tap(data, who=7):
    return tg.handle({"callback_query": {"id": "1", "from": {"id": who, "first_name": "Ann"}, "data": data, "message": {"message_id": 5, "chat": {"id": 77}}}})


def write(text, who=7):
    return tg.handle({"message": {"from": {"id": who, "first_name": "Ann"}, "chat": {"id": 77}, "text": text}})


def buttons():
    """The button data of the last message sent."""
    rows = next(json.loads(b)["reply_markup"]["inline_keyboard"] for p, b, _ in reversed(SEEN) if b"inline_keyboard" in b)
    return [x["callback_data"] for r in rows for x in r]


class Studio(unittest.TestCase):
    def setUp(self):
        for d in ("state", "videos", "out"):
            shutil.rmtree(TMP / d, ignore_errors=True); (TMP / d).mkdir()
        (TMP / "PAUSED").unlink(missing_ok=True)
        shutil.copy(REAL / "brand.json", TMP)
        put(); SEEN.clear(); REPLY.clear()

    def group(self):
        planner.propose_group(**GROUP)
        tap(next(b for b in buttons() if ":ok:" in b))
        return "G01"

    def video(self):
        gid = self.group()
        tid = tg.ask_topics([{**TOPIC, "group": gid}])["sent"][0]
        tap(f"t:{tid}:go")
        return "CL-0001"

    def scripted(self):
        vid = self.video()
        planner.save_plan(vid, PLAN)
        core.write_json(core.VIDEOS / vid / "script.json", SCRIPT)
        core.write_json(core.VIDEOS / vid / "facts.json", {"script": core.script_print(vid), "scenes_checked": [1, 2], "claims": []})
        return vid

    def approve(self, vid, stage):
        tg.ask(vid, stage)
        return tap(f"a:{vid}:{stage[0]}:{core.load('asked.json')[vid][stage]['print'][:16]}")

    # ---- groups
    def test_a_group_counts_only_after_a_tap(self):
        planner.propose_group(**GROUP)
        ok = next(b for b in buttons() if ":ok:" in b)
        self.assertEqual(groups.all_(), {})
        self.assertIn("not on", tap(ok, who=8)["answer"])
        self.assertIn("older version", tap("g:G01:ok:0000000000000000")["answer"])
        self.assertEqual(groups.all_(), {})
        self.assertIn("Saved", tap(ok)["answer"])
        self.assertEqual(groups.all_()["G01"]["state"], "active")
        planner.propose_group(**{**GROUP, "name": "Other"}, group_id="G01")
        self.assertEqual(groups.all_()["G01"]["name"], "AI tips")                   # a change waits for its own tap
        tap(next(b for b in buttons() if ":no:" in b))
        self.assertEqual(groups.all_()["G01"]["name"], "AI tips")
        for bad in ({"seconds": 5}, {"slots": [{"day": "sun", "time": "25:00"}]}, {"voice_language": "fr"}, {"subject": ""}):
            with self.assertRaisesRegex(ToolError, "not proposed"):
                planner.propose_group(**{**GROUP, **bad})

    def test_posting_times(self):
        gid = self.group()
        self.assertEqual(groups.times_text(GROUP["slots"]), "Sun 8:00 PM; Wed 9:30 AM")
        free = len(groups.upcoming(GROUP["slots"], 7))
        self.assertEqual(groups.need(gid), free)
        tid = tg.ask_topics([{**TOPIC, "group": gid}])["sent"][0]
        self.assertEqual(groups.need(gid), free - 1)
        tap(f"t:{tid}:go")
        self.assertEqual(groups.need(gid), free - 1)
        first = groups.next_slot("CL-0001")
        self.assertIn((first.weekday(), first.hour), {(6, 20), (2, 9)})
        core.write_json(core.STATE / "posts.json", {"CL-0009": {"youtube": {"state": "scheduled", "due_at": first.isoformat()}}})
        self.assertGreater(groups.next_slot("CL-0001"), first)                      # two videos never share an hour
        core.write_json(core.STATE / "posts.json", {"CL-0001": {"youtube": {"state": "scheduled", "due_at": first.isoformat()}}})
        self.assertEqual(groups.next_slot("CL-0001"), first)                        # one video, one time everywhere
        tap(f"g:{gid}:paused:-")
        self.assertEqual(groups.need(gid), 0)

    def test_topics_of_a_group(self):
        gid = self.group()
        for bad in ({"score": None}, {"evidence": []}, {"group": "G77"}):
            with self.assertRaises(core.Problem):
                tg.ask_topics([{**TOPIC, "group": gid, **bad}])
        self.assertEqual(tg.score(TOPIC), 85)
        tid = tg.ask_topics([{**TOPIC, "group": gid}])["sent"][0]
        self.assertEqual(buttons(), [f"t:{tid}:go", f"t:{tid}:no"])
        tap(f"t:{tid}:go")
        v = core.read("CL-0001", "video.json")
        self.assertEqual((v["group"], v["voice_language"], core.wanted_seconds("CL-0001")), (gid, "en", 30))

    # ---- plan
    def test_plan_comes_before_the_script(self):
        vid = self.video()
        self.assertEqual(core.where(vid)["next"], "plan the video")
        with self.assertRaisesRegex(ToolError, "add up"):
            planner.save_plan(vid, {**PLAN, "seconds": 80})
        planner.save_plan(vid, PLAN)
        self.assertEqual(core.where(vid)["next"], "write the script")
        tap("e:plan_ok:on")
        self.assertEqual(core.where(vid)["next"], "ask for approval of the plan")
        tg.ask(vid, "plan")
        self.assertEqual(core.where(vid)["who"], "person")
        tap(f"a:{vid}:p:{core.plan_print(vid)[:16]}")
        self.assertEqual(core.where(vid)["next"], "write the script")
        planner.save_plan(vid, {**PLAN, "hook": "other"})
        self.assertEqual(core.where(vid)["next"], "ask for approval of the plan")   # a changed plan needs a new tap

    def test_planner_can_be_off(self):
        vid = self.video(); tap("e:planner:off")
        self.assertEqual(core.where(vid)["next"], "write the script")

    # ---- switches
    def test_switches_only_by_a_listed_person(self):
        self.assertEqual((switches.get("video"), switches.get("voice")), ("claude", "elevenlabs"))
        self.assertIn("not on", tap("e:voice:mac", who=8)["answer"])
        self.assertEqual(switches.get("voice"), "elevenlabs")
        tap("e:voice:mac")
        self.assertEqual(switches.get("voice"), "mac")
        with self.assertRaises(core.Problem):
            tap("e:voice:robot")
        self.assertIn("don't know", tap("e:nothing:on")["answer"])
        write("/studio")
        self.assertIn("e:voice", buttons())
        self.assertTrue(all(len(b) <= 64 for b in buttons()))
        tap("e:youtube:off")
        self.assertEqual(core.platforms(), ["facebook", "instagram"])

    def test_pause_and_resume(self):
        self.assertEqual(write("/pause", who=8), {})
        self.assertFalse(core.paused())
        write("/pause"); self.assertTrue(core.paused())
        write("/resume"); self.assertFalse(core.paused())

    # ---- Claude's scenes
    def colour(self, film_file, second):
        out = TMP / "dot.raw"
        film.ffmpeg("-ss", str(second), "-i", film_file, "-vf", "crop=8:8:1000:1800,scale=1:1", "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", out)
        return list(out.read_bytes())

    def test_what_a_scene_may_not_do(self):
        self.assertEqual(animate.problems(DESIGN, SCRIPT), [])
        for html, css in (("<script>1</script>", ""), ("<b onload=x>table</b>", ""), ("<img src=https://x.test/a.png>", ""), ("<img src='//x.test/a'>", ""),
                          ("<b>table</b>", "b{background:url(https://x.test/a)}"), ("<b>table</b>", "b{background:url('//x.test')}"), ("<b>table</b>", "@import 'x'"),
                          ("<b>table</b>", "b:after{content:'99% off'}"), ("<b>table</b>", "</style><script>"), ("<b>table</b>", "b{b:\\75rl(x)}"),
                          ("<b>Save 90%</b>", ""), ("<iframe></iframe>", ""), ("", "")):
            self.assertTrue(animate.problems({"html": html, "css": css}, SCRIPT), (html, css))

    def test_a_whole_video_by_claude(self):
        vid = self.scripted()
        board = [{"design": DESIGN}, {"card": {"heading": "Ask for a table"}}]
        self.assertIn("not possible", film.storyboard_problems(vid, [{"file": "a.png"}, board[1]])[0])
        self.assertEqual(film.storyboard_problems(vid, board), [])
        core.write_json(core.VIDEOS / vid / "storyboard.json", {"scenes": board})
        film.make_voice(vid, True)
        self.assertEqual(film.render(vid, True)["problems"], [])
        length = film.probe(core.video_file(vid, True))["seconds"]
        corner = [self.colour(core.video_file(vid, True), t) for t in (0.2, length - 0.3)]
        self.assertTrue(all(abs(a - b) <= 3 for a, b in zip(*corner)), corner)      # both scenes have the brand's background
        with self.assertRaisesRegex(core.Problem, "not been approved"):
            film.make_voice(vid, False)
        self.approve(vid, "script")
        with self.assertRaisesRegex(core.Problem, "voice is chosen"):
            film.make_voice(vid, False)
        tap("e:voice:mac")                                                          # free, so no budget is needed
        self.assertEqual(film.make_voice(vid, False)["usd"], 0)
        self.assertEqual(film.render(vid, False)["problems"], [])
        shutil.copy(core.ROOT / film.frames(vid, False), pathlib.Path(tempfile.gettempdir()) / "clipper-studio-frames.png")
        self.assertEqual(self.approve(vid, "video")["answer"], "Approved.")
        self.assertEqual(core.ready_to_post(vid), "")
        self.assertIn("due_at", planner.next_slot(vid))

    # ---- Meta
    def finished(self):
        vid = self.scripted(); tap("e:facebook:meta"); self.approve(vid, "script")
        core.video_file(vid).write_bytes(b"film")
        core.write_json(core.VIDEOS / vid / "render.json", {"script": core.script_print(vid)})
        return vid

    def test_meta_schedules_once_and_only_what_was_approved(self):
        vid, due = self.finished(), core.now() + datetime.timedelta(days=2)
        with self.assertRaisesRegex(ToolError, "not been approved"):
            meta.schedule_video(vid, due.isoformat())
        self.approve(vid, "video")
        with self.assertRaisesRegex(ToolError, "28 days"):
            meta.schedule_video(vid, (due + datetime.timedelta(days=40)).isoformat())
        tap("e:facebook:buffer")
        with self.assertRaisesRegex(ToolError, "not set to Meta"):
            meta.schedule_video(vid, due.isoformat())
        tap("e:facebook:meta"); SEEN.clear()
        meta.schedule_video(vid, due.isoformat())
        f = dict(urllib.parse.parse_qsl(next(b for p, b, _ in SEEN if b"finish" in b).decode()))
        self.assertEqual((f["video_state"], f["scheduled_publish_time"], f["is_ai_generated"]), ("SCHEDULED", str(int(due.timestamp())), "true"))
        self.assertIn("One prompt.", f["description"])
        self.assertNotIn("Made with AI", f["description"])
        self.assertFalse([p for p, _, _ in SEEN if "made-up-key" in p])             # the key is never in an address
        with self.assertRaisesRegex(ToolError, "already scheduled"):
            meta.schedule_video(vid, due.isoformat())
        with core.change("dropped.json") as d:
            d[vid] = {"by": "Ann"}
        self.assertEqual(core.where(vid)["who"], "person")

    def test_meta_lost_answer_and_dry_run(self):
        vid, due = self.finished(), (core.now() + datetime.timedelta(days=2)).isoformat()
        self.approve(vid, "video"); REPLY["lost"] = True
        with self.assertRaisesRegex(ToolError, "may or may not"):
            meta.schedule_video(vid, due)
        REPLY.clear()
        with self.assertRaisesRegex(ToolError, "already scheduled"):
            meta.schedule_video(vid, due)
        core.write_json(core.STATE / "posts.json", {}); put(CLIPPER_DRY_RUN="1"); SEEN.clear()
        self.assertTrue(meta.schedule_video(vid, due)["dry_run"])
        self.assertEqual(SEEN, [])

    # ---- trends
    def test_a_broken_source_does_not_stop_the_others(self):
        class Good: NAME = "Good"; problem = staticmethod(lambda: ""); look = staticmethod(lambda q, c, n: [{"title": q}])
        class Bad: NAME = "Bad"; problem = staticmethod(lambda: ""); look = staticmethod(lambda q, c, n: 1 / 0)
        real, switches.sources = switches.sources, lambda: {"good": Good, "bad": Bad}
        try:
            got = trends.look_up("ai tips", "BD")
        finally:
            switches.sources = real
        self.assertEqual((list(got["found"]), list(got["not_available"])), (["Good"], ["Bad"]))
        with self.assertRaises(ToolError):
            trends.look_up("ai", "Bangladesh")

    # ---- guard
    def guard(self, tool, who="", inp=None):
        e = {**os.environ, "CLAUDE_CONFIG_DIR": str(TMP / ".claude-home")}
        return subprocess.run(["python3", str(REAL / "hooks/guard.py")], input=json.dumps({"tool_name": tool, "tool_input": inp or {}, "agent_type": who}), text=True, capture_output=True, env=e).returncode

    @unittest.skipUnless((REAL / "hooks/guard.py").exists(), "no guard in this copy")
    def test_guard_knows_the_new_connectors(self):
        for want, tool, who in ((0, "mcp__trends__look_up", "trend-scout"), (0, "mcp__planner__save_plan", "creative-planner"), (2, "mcp__planner__save_plan", "script-writer"),
                                (0, "mcp__planner__propose_group", ""), (2, "mcp__planner__propose_group", "trend-scout"), (0, "mcp__meta__schedule_video", "publisher"),
                                (2, "mcp__meta__schedule_video", "video-maker"), (2, "mcp__higgsfield__generate_video", "video-maker")):
            self.assertEqual(self.guard(tool, who), want, (tool, who))
        for f in ("lib/switches.py", "state/switches.json", "mcp/meta/server.py"):
            self.assertEqual(self.guard("Edit", "", {"file_path": str(TMP / f)}), 2, f)


if __name__ == "__main__":
    try:
        unittest.main(verbosity=1)
    finally:
        srv.shutdown(); shutil.rmtree(TMP, ignore_errors=True)
