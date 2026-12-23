"""Tests for YouTube direct. They run in a temporary folder with a made-up sign-in and a local stand-in for Google: nothing
leaves this Mac.   .venv/bin/python tests/test_youtube.py"""
import datetime, http.server, importlib.util, json, os, pathlib, shutil, subprocess, sys, tempfile, threading, types, unittest, urllib.parse

REAL = pathlib.Path(__file__).resolve().parents[1]
TMP = pathlib.Path(tempfile.mkdtemp(prefix="clipper-youtube-"))
os.environ["CLIPPER_ROOT"] = str(TMP)
SEEN, REPLY = [], {}


class Google(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        SEEN.append(("POST", self.path, body, dict(self.headers)))
        if self.path == "/token":
            return self.out({"error": "invalid_grant"}, 400) if REPLY.get("signed_out") else self.out({"access_token": "hour-key"})
        if REPLY.get("refuse"):
            return self.out({"error": {"message": "No.", "errors": [{"reason": REPLY["refuse"]}]}}, 403)
        SEEN.append(("about", self.path, json.loads(body), {}))
        return self.out({}, 200, Location=REPLY.get("place", BASE + "/session?upload_id=1"))

    def do_PUT(self):
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        SEEN.append(("PUT", self.path, body, dict(self.headers)))
        asked = "Content-Range" in self.headers
        if REPLY.get("lost") and not asked or REPLY.get("lost") == "always":
            return self.out({}, 503)
        if REPLY.get("lost") == "broke off":
            return self.out({}, 308)
        about = next(b for k, _, b, _ in reversed(SEEN) if k == "about")
        status = {k: v for k, v in about["status"].items() if not (k == "publishAt" and REPLY.get("no_time"))}
        return self.out({"id": "yt1", "status": {**status, "uploadStatus": "uploaded"}}, 201)

    def do_GET(self):
        SEEN.append(("GET", self.path, b"", dict(self.headers)))
        self.out({"items": REPLY.get("items", [])})

    def out(self, data, code=200, **head):
        data = json.dumps(data).encode()
        self.send_response(code)
        for k, v in {**head, "Content-Length": len(data)}.items():
            self.send_header(k, str(v))
        self.end_headers(); self.wfile.write(data)

    def log_message(self, *a):
        pass


srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Google)
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = f"http://127.0.0.1:{srv.server_port}"
os.environ.update(CLIPPER_YOUTUBE_API=BASE, CLIPPER_YOUTUBE_TOKEN=BASE + "/token")
sys.path[:0] = [str(REAL / "lib"), str(REAL / "scripts")]
import core, switches, youtube
from mcpkit import ToolError

KEYS = {"youtube-upload": json.dumps({"id": "client", "secret": "made-up-secret", "refresh": "made-up-refresh", "channel": "UC1", "name": "Test"}), "buffer": "made-up-buffer"}
core.secret = lambda name: KEYS.get(name, "")
READY = core.ready_to_post


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, REAL / path)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


direct, buffer = load("youtube_server", "mcp/youtube/server.py"), load("buffer_server", "mcp/buffer/server.py")
VID = "CL-0001"
DUE = (core.now() + datetime.timedelta(days=2)).replace(microsecond=0)


def put(**more):
    s = {"CLIPPER_DRY_RUN": "0", "TELEGRAM_CHAT_ID": "77", "TELEGRAM_APPROVER_IDS": "7", "CLIPPER_PLATFORMS": "youtube,facebook,instagram", **more}
    (TMP / "clipper.env").write_text("\n".join(f"{k}={v}" for k, v in s.items()), encoding="utf-8")


def posts():
    return core.load("posts.json").get(VID) or {}


class YouTube(unittest.TestCase):
    def setUp(self):
        for d in ("state", "videos", "out"):
            shutil.rmtree(TMP / d, ignore_errors=True); (TMP / d).mkdir()
        (TMP / "PAUSED").unlink(missing_ok=True)
        put(); SEEN.clear(); REPLY.clear(); switches.__dict__.get("_KEYS", {}).clear()
        core.write_json(core.VIDEOS / VID / "script.json", {"title": "চাল", "voice_language": "bn", "caption_language": "bn", "scenes": [{"voice": "a", "shot": "b"}] * 2,
                        "post": {"title": "চালের টাকা", "description": "গল্প।", "hashtags": ["সতর্কতা"], "youtube_category": "22"}})
        core.write_json(core.VIDEOS / VID / "video.json", {"title": "চাল"})
        core.video_file(VID).write_bytes(b"the film")
        switches.choose("youtube", "youtube")
        core.ready_to_post = lambda vid: ""             # the approvals have their own test below

    def tearDown(self):
        core.ready_to_post = READY

    def go(self, due=DUE):
        return direct.schedule_video(VID, due.isoformat())

    def no(self, why, due=DUE):
        with self.assertRaisesRegex(ToolError, why):
            self.go(due)

    def test_it_uploads_private_with_the_time_and_only_once(self):
        self.assertEqual(self.go()["youtube_id"], "yt1")
        about = next(b for k, _, b, _ in SEEN if k == "about")
        self.assertEqual(about["status"], {"privacyStatus": "private", "publishAt": DUE.astimezone(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                                           "selfDeclaredMadeForKids": False, "containsSyntheticMedia": True})
        self.assertEqual((about["snippet"]["title"], about["snippet"]["categoryId"]), ("চালের টাকা", "22"))
        self.assertEqual(about["snippet"]["description"], core.post_text(VID, "youtube"))
        sent = next(x for x in SEEN if x[0] == "PUT")
        self.assertEqual((sent[2], sent[3]["Authorization"]), (b"the film", "Bearer hour-key"))
        self.assertFalse([p for _, p, _, _ in SEEN if "made-up" in p or "hour-key" in p])           # no key is ever in an address
        self.assertEqual({k: posts()["youtube"][k] for k in ("state", "by", "id")}, {"state": "scheduled", "by": "youtube", "id": "yt1"})
        self.no("already scheduled")

    def test_only_what_was_approved(self):
        core.ready_to_post = READY
        self.no("not been approved")
        self.assertEqual((SEEN, posts()), ([], {}))

    def test_what_stops_it_before_anything_is_sent(self):
        self.no("15 minutes", core.now() + datetime.timedelta(minutes=5))
        switches.choose("youtube", "buffer"); self.no("not set to YouTube direct")
        switches.choose("youtube", "off"); self.no("not set to YouTube direct")
        switches.choose("youtube", "youtube")
        (TMP / "PAUSED").touch(); self.no("paused"); (TMP / "PAUSED").unlink()
        s = core.read(VID, "script.json")
        for post, why in (({"description": "ক" * 1700}, "5,000 is the most"), ({"title": "ক" * 101}, "1 to 100"), ({"title": "a < b c"}, "does not take <")):
            core.write_json(core.VIDEOS / VID / "script.json", {**s, "post": {**s["post"], **post}})
            self.no(why)
        self.assertEqual((SEEN, posts()), ([], {}))

    def test_dry_run_sends_nothing(self):
        put(CLIPPER_DRY_RUN="1")
        self.assertTrue(self.go()["dry_run"])
        self.assertEqual((SEEN, posts()), ([], {}))

    def test_a_clear_no_says_why_and_can_be_tried_again(self):
        REPLY["refuse"] = "uploadLimitExceeded"; self.no("own upload limit")
        REPLY["refuse"] = "somethingNew"; self.no(r"HTTP 403: No. \(somethingNew\)")
        REPLY.clear(); REPLY["signed_out"] = True; self.no("sign in again")
        REPLY.clear(); REPLY["place"] = "http://evil.test/x"; self.no("did not start")
        self.assertEqual(posts(), {})
        self.assertFalse([x for x in SEEN if x[0] == "PUT"])                                        # nothing went to the other address
        REPLY.clear(); self.go()

    def test_a_lost_answer_is_asked_for_again(self):
        REPLY["lost"] = "once"
        self.assertEqual(self.go()["youtube_id"], "yt1")
        self.assertEqual([x[3].get("Content-Range") for x in SEEN if x[0] == "PUT"], [None, "bytes */8"])

    def test_an_upload_that_broke_off_can_be_tried_again(self):
        REPLY["lost"] = "broke off"; self.no("broke off")
        self.assertEqual(posts(), {})

    def test_an_answer_that_stays_lost_needs_a_person(self):
        REPLY["lost"] = "always"; self.no("may or may not")
        self.assertEqual(posts()["youtube"]["state"], "sending")
        REPLY.clear(); self.no("already scheduled")                                                 # never twice

    def test_a_time_youtube_did_not_keep_is_said(self):
        REPLY["no_time"] = True; self.no("did not keep its publish time")
        self.assertEqual((posts()["youtube"]["id"], posts()["youtube"]["state"]), ("yt1", "sending"))

    def test_how_it_does_afterwards(self):
        self.go()
        one = lambda **s: [{"status": s, "statistics": {"viewCount": "120", "likeCount": "3"}}]
        for items, want in ((one(privacyStatus="public", uploadStatus="processed"), "sent"), (one(privacyStatus="private", publishAt="x"), "scheduled"), ([], "not on the channel"),
                            (one(uploadStatus="rejected", rejectionReason="duplicate", privacyStatus="private"), "rejected: duplicate")):
            REPLY["items"] = items
            self.assertEqual(direct.video_numbers(VID)["youtube"]["status"], want)
        REPLY["items"] = one(privacyStatus="public")
        self.assertEqual([(n["type"], n["value"]) for n in direct.video_numbers(VID)["youtube"]["numbers"]], [("views", 120), ("reactions", 3)])

    def test_buffer_and_the_desk_know_who_posted_it(self):
        self.go()
        with self.assertRaisesRegex(ToolError, "YouTube Studio"):
            buffer.cancel_video(VID, "youtube", "a person dropped it")
        self.assertEqual(buffer.video_numbers(VID), {})
        REPLY["items"] = [{"status": {"privacyStatus": "public"}, "statistics": {"viewCount": "9"}}]
        import studio_desk as desk
        self.assertEqual(list(desk._read(VID)), ["youtube"])
        self.assertEqual(desk._read(VID)["youtube"]["numbers"][0]["value"], 9)

    def test_the_desk_puts_youtubes_numbers_before_buffers(self):
        import studio_desk as desk
        was, calls = (desk._buffer, desk._youtube), []
        shown = lambda **n: {"status": "sent", "numbers": [{"type": k, "value": v} for k, v in n.items()]}
        old = {"youtube": {"views": 10, "averageTimeWatched": 21}, "instagram": {"views": 4}}

        def reader(answer):
            def numbers(vid):
                calls.append(vid)
                if isinstance(answer, Exception):
                    raise answer
                return answer
            return lambda: types.SimpleNamespace(video_numbers=numbers)

        def have(answer):
            desk._youtube = reader(answer)
            return {p: {n["type"]: n["value"] for n in x["numbers"]} for p, x in desk._read(VID).items()}
        try:
            desk._buffer = reader({p: shown(**n) for p, n in old.items()})
            with core.change("posts.json") as d:
                d[VID] = {p: {"state": "scheduled", "id": f"b-{p}", "due_at": DUE.isoformat()} for p in old}
            self.assertEqual(have({"youtube": shown(views=50)}), {**old, "youtube": {"views": 50, "averageTimeWatched": 21}})
            for nothing in ({}, {"youtube": {"status": "not on the channel", "numbers": []}}, youtube.Lost("cannot reach YouTube"), core.Problem("not connected")):
                self.assertEqual(have(nothing), old, nothing)
            with core.change("posts.json") as d:                                                    # YouTube direct: Buffer has nothing to keep
                d[VID] = {"youtube": {"state": "scheduled", "by": "youtube", "id": "yt1", "due_at": DUE.isoformat()}}
            with self.assertRaisesRegex(core.Problem, "not connected"):
                have(core.Problem("not connected"))
            with core.change("posts.json") as d:                                                    # no YouTube post: YouTube is not asked
                d[VID] = {"instagram": {"state": "scheduled", "id": "b1", "due_at": DUE.isoformat()}}
            calls.clear(); have(core.Problem("not connected"))
            self.assertEqual(calls, [VID])                                                          # only Buffer was
        finally:
            desk._buffer, desk._youtube = was

    def test_a_dropped_video(self):
        self.go()
        with core.change("dropped.json") as d:
            d[VID] = {"by": "Ann"}
        self.assertEqual((core.where(VID)["next"], core.where(VID)["who"]), ("delete it in YouTube Studio, Content", "person"))
        with core.change("posts.json") as d:
            d[VID]["instagram"] = {"state": "scheduled", "due_at": DUE.isoformat(), "id": "b1"}
        self.assertEqual((core.where(VID)["next"], core.where(VID)["who"]), ("cancel it in Buffer: instagram", "clipper"))      # its own part first

    def test_the_choice_says_what_is_missing(self):
        self.assertEqual(switches.warning("youtube"), "")
        switches.__dict__.get("_KEYS", {}).clear()
        was = KEYS.pop("youtube-upload")
        try:
            self.assertIn("youtube_signin.py", switches.warning("youtube"))
            self.no("not connected")
        finally:
            KEYS["youtube-upload"] = was

    def test_the_sign_in_comes_back_to_this_mac_only_with_its_own_code(self):
        import urllib.error, urllib.request
        signin, opened = load("signin", "scripts/youtube_signin.py"), []

        def browser(url):
            q = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(url).query)); opened.append(q)

            def visit():
                with self.assertRaises(urllib.error.HTTPError):
                    urllib.request.urlopen(q["redirect_uri"] + "/?state=wrong&code=evil", timeout=5)
                urllib.request.urlopen(q["redirect_uri"] + "/?" + urllib.parse.urlencode({"state": q["state"], "code": "good"}), timeout=5).read()
            threading.Thread(target=visit, daemon=True).start()
        signin.webbrowser = type("W", (), {"open": staticmethod(browser)})
        signin.print = lambda *a, **k: None
        code, verifier, back = signin.agree("client", 10)
        self.assertEqual((code, back, opened[0]["access_type"], opened[0]["code_challenge_method"]), ("good", opened[0]["redirect_uri"], "offline", "S256"))
        self.assertTrue(back.startswith("http://127.0.0.1:"))
        self.assertNotIn(verifier, json.dumps(opened))

    @unittest.skipUnless((REAL / "hooks/guard.py").exists(), "no guard in this copy")
    def test_the_guard_lets_only_the_publisher_schedule(self):
        for want, tool, who in ((0, "schedule_video", "publisher"), (0, "schedule_video", ""), (2, "schedule_video", "video-maker"), (0, "video_numbers", "publisher")):
            r = subprocess.run(["python3", str(REAL / "hooks/guard.py")], text=True, capture_output=True, env={**os.environ, "CLAUDE_CONFIG_DIR": str(TMP / ".claude-home")},
                               input=json.dumps({"tool_name": f"mcp__youtube__{tool}", "tool_input": {}, "agent_type": who}))
            self.assertEqual(r.returncode, want, (tool, who, r.stderr))


if __name__ == "__main__":
    try:
        unittest.main(verbosity=1)
    finally:
        srv.shutdown(); shutil.rmtree(TMP, ignore_errors=True)
