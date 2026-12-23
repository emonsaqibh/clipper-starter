"""The live dashboard's tests, on a made-up Clipper in a temporary folder.   .venv/bin/python tests/test_dashboard.py"""
import hashlib, http.client, importlib.util, json, os, pathlib, re, shutil, sys, tempfile, threading, time, unittest
from datetime import datetime, timezone

REAL = pathlib.Path(__file__).resolve().parents[1]
TMP = pathlib.Path(tempfile.mkdtemp(prefix="clipper-dash-")).resolve()
os.environ["CLIPPER_ROOT"] = str(TMP)
spec = importlib.util.spec_from_file_location("dashboard", REAL / "dashboard/server.py")
dash = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dash)
core, NOW = dash.core, time.time()


def iso(t):
    return datetime.fromtimestamp(t, timezone.utc).isoformat().replace("+00:00", "Z")


def script(title):
    return {"title": title, "voice_language": "bn", "caption_language": "en",
            "scenes": [{"voice": "one", "caption": "one", "shot": "a"}, {"voice": "two", "caption": "two", "shot": "b"}],
            "post": {"title": title, "description": "About it", "hashtags": {x: ["science", "b", "c", "d", "e"] for x in ("youtube", "facebook", "instagram")},
                     "hashtag_research": [{"tag": t, "what": "used a lot", "url": "https://x.test"} for t in ("science", "b", "c", "d", "e")]}}


def video(vid, title, facts=True, asked="", approved=(), final=False, due=""):
    d = core.VIDEOS / vid
    core.write_json(d / "video.json", {"title": title, "voice_language": "bn", "caption_language": "en"})
    core.write_json(d / "script.json", script(title))
    prints = {"script": core.script_print(vid)}
    if facts:
        core.write_json(d / "facts.json", {"script": prints["script"], "scenes_checked": [1, 2], "claims": []})
    if final:
        (d / "final.mp4").write_bytes(vid.encode() * 50)
        core.write_json(d / "render.json", {"script": prints["script"]})
        prints["video"] = core.video_print(vid)
    for name, data in (("asked.json", {asked: {"print": prints[asked]}} if asked else {}),
                       ("approvals.json", {s: {"by_id": 7, "print": prints[s]} for s in approved}),
                       ("posts.json", {p: {"state": "scheduled", "due_at": due} for p in core.platforms()} if due else {})):
        if data:
            with core.change(name) as all_:
                all_[vid] = data


class Log:
    """Writes a transcript the way Claude Code does."""
    def __init__(self, path, t, entry="sdk-cli"):
        self.path, self.t, self.entry, self.n = path, t, entry, 0
        path.parent.mkdir(parents=True, exist_ok=True)

    def add(self, kind, content, usage=None, after=10):
        self.t += after
        self.n += 1
        msg = {"content": content, "id": f"{self.path.stem}-{self.n}", "model": "claude-opus-5-5"}
        if usage:
            msg["usage"] = {"input_tokens": 1000, "output_tokens": usage, "cache_read_input_tokens": 50_000}
        with self.path.open("a") as f:
            f.write(json.dumps({"type": kind, "timestamp": iso(self.t), "entrypoint": self.entry, "message": msg}) + "\n")

    def call(self, tool, inp=None, result="ok", error=False, after=10):
        tid = f"t-{self.path.stem}-{self.n}"
        self.add("assistant", [{"type": "tool_use", "id": tid, "name": tool, "input": inp or {}}], usage=400, after=after)
        self.add("user", [{"type": "tool_result", "tool_use_id": tid, "content": result, "is_error": error}])
        return tid


def sample():
    for d in (".claude/commands", "videos", "state", "out/logs", "out/dry_run"):
        (TMP / d).mkdir(parents=True, exist_ok=True)
    for j in ("topics", "make"):
        (TMP / f".claude/commands/{j}.md").write_text(j)
    (TMP / "clipper.env").write_text("CLIPPER_SUBJECT=Science for children\nCLIPPER_AUDIENCE=Families\nCLIPPER_MONTHLY_USD=40\nCLIPPER_CLIPS_PER_DAY=4\n"
                                     "CLIPPER_PLATFORMS=youtube,facebook\nTELEGRAM_CHAT_ID=998877\nTELEGRAM_APPROVER_IDS=7\nCLIPPER_DRY_RUN=0\n")
    video("CL-0001", "Why the sky is blue", approved=("script", "video"), final=True, due="2099-01-01T12:00:00+06:00")
    video("CL-0002", "How bees find home", approved=("script",), final=True, asked="video")
    video("CL-0003", "What makes thunder", asked="script")
    video("CL-0004", "Can fish sleep?", facts=False)
    with core.change("spend.json") as d:
        d[f"{core.now():%Y-%m}"] = {"usd": 12.5, "items": [{"at": core.stamp(), "usd": 12.5, "what": "voice for CL-0002, 2 scene(s)"}]}
    s = Log(dash.TRANSCRIPTS / "aaaa1111-0000.jsonl", NOW - 1500)
    s.add("user", "Run the Clipper job 'make' now")
    s.call("mcp__studio__list_videos")
    s.call("mcp__telegram__send_message", result="sent to someone@example.com")
    s.call("mcp__buffer__list_channels", result="Buffer said 401: sign in again", error=True)
    s.call("mcp__notion__notion-search", result="Clipper guard: not now", error=True)
    subs = dash.TRANSCRIPTS / "aaaa1111-0000" / "subagents"
    for i, (agent, desc, reply) in enumerate((("script-writer", "Write CL-0004", '{"status": "done"}'),
                                              ("fact-checker", "Check CL-0004", '{"status": "blocked"}'), ("video-maker", "Make CL-0002", None))):
        tid = s.call("Agent", {"subagent_type": agent, "description": desc}, after=200)
        a = Log(subs / f"agent-{i}.jsonl", s.t - 180 if reply else NOW - 60)
        a.call("mcp__studio__get_video")
        if reply:
            a.add("assistant", [{"type": "text", "text": reply}], usage=900)
        (subs / f"agent-{i}.meta.json").write_text(json.dumps({"agentType": agent, "description": desc, "toolUseId": tid, "finished": bool(reply)}))
    s.call("mcp__studio__get_video", after=NOW - 30 - s.t)
    stamp = lambda t: datetime.fromtimestamp(t, core.TZ).strftime("%Y-%m-%d %H:%M:%S")
    (TMP / "out/logs/2026-01-01-make.log").write_text(f"{stamp(NOW - 1502)} === start make\n")
    (TMP / "out/logs/2026-01-01-topics.log").write_text(f"{stamp(NOW - 9000)} === start topics (manual)\n{stamp(NOW - 8900)} === FAILED topics (exit 1)\n")
    with (TMP / "out/logs/guard.log").open("w") as f:
        for i in range(3):
            f.write(f"{core.stamp()} BLOCK notion is only used under Clipper's own sign-in\n")
        f.write(f"{core.stamp()} ALLOW clipper studio.list_videos\n")
    core.note_dry("telegram", {"text": "hello"})


def files():
    return {str(p.relative_to(TMP)): p.stat().st_mtime_ns for p in TMP.rglob("*") if p.is_file()}


sample()


class Dashboard(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = dash.ThreadingHTTPServer(("127.0.0.1", 0), dash.Handler)
        cls.srv.daemon_threads = True
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    def get(self, path, method="GET", host=None):
        c = http.client.HTTPConnection("127.0.0.1", self.srv.server_port, timeout=20)
        c.request(method, path, headers={"Host": host} if host else {})
        r = c.getresponse()
        return r.status, r.read()

    def snap(self):
        dash.CACHE["t"] = 0
        code, body = self.get("/api/snapshot")
        self.assertEqual(code, 200)
        return json.loads(body)

    def test_videos_and_money(self):
        d = self.snap()
        self.assertEqual({v["id"]: (v["stage"], v["who"]) for v in d["videos"]},
                         {"CL-0001": ("scheduled", ""), "CL-0002": ("video sent", "person"), "CL-0003": ("script sent", "person"), "CL-0004": ("script", "clipper")})
        self.assertEqual((d["money"]["spent"], d["money"]["cap"], d["money"]["clips_cap"]), (12.5, 40, 4))

    def test_who_is_working(self):
        d = self.snap()
        self.assertEqual(d["clipper"]["state"], "working")
        self.assertEqual({n: a["state"] for n, a in d["agents"].items()},
                         {"trend-scout": "never", "creative-planner": "never", "script-writer": "idle", "fact-checker": "blocked", "video-maker": "running", "publisher": "never"})
        s = d["services"]
        self.assertEqual((s["telegram"]["state"], s["buffer"]["state"], s["buffer"]["note"]), ("ok", "error", "Needs sign-in"))
        self.assertEqual((s["notion"]["state"], s["notion"]["calls_today"]), ("never", 0))      # the guard stopped it: no call was made
        self.assertIn("video-maker", s["studio"]["used_by"])

    def test_problems(self):
        text = "\n".join(p["text"] for p in self.snap()["problems"])
        for part in ("approve the script", "approve the video", "Job /topics failed", "The last call (list_channels) failed", "Blocked on: Check CL-0004", "(3 times in 24 hours)"):
            self.assertIn(part, text)
        self.assertNotIn("Setup is not finished", text)

    def test_nothing_private(self):
        _, body = self.get("/api/snapshot")
        for lst in ("events", "runs", "usage"):
            body += self.get(f"/api/list?name={lst}")[1]
        self.assertNotIn(b"someone@example.com", body)
        self.assertNotIn(b"998877", body)

    def test_studio_pages(self):
        home = json.loads(self.get("/api/studio")[1])
        self.assertEqual({v["id"] for v in home["videos"]}, {"CL-0001", "CL-0002", "CL-0003", "CL-0004"})
        self.assertEqual(json.loads(self.get("/api/studio/analytics")[1])["rows"], [])
        self.assertEqual(json.loads(self.get("/api/studio/video?id=CL-0003")[1])["title"], "What makes thunder")
        for bad in ("/api/studio/video?id=../../state", "/api/studio/film?id=../x", "/api/studio/film?id=CL-0003", "/api/studio/nothing"):
            self.assertEqual(self.get(bad)[0], 404, bad)
        self.assertEqual(self.get("/api/studio", host="evil.test")[0], 403)

    def test_film_in_parts(self):
        whole = (core.VIDEOS / "CL-0001/final.mp4").read_bytes()
        for ask, code, want in ((None, 200, whole), ("bytes=10-19", 206, whole[10:20]), ("bytes=340-", 206, whole[340:]), ("bytes=9999-", 416, b"")):
            c = http.client.HTTPConnection("127.0.0.1", self.srv.server_port, timeout=20)
            c.request("GET", "/api/studio/film?id=CL-0001", headers={"Range": ask} if ask else {})
            r = c.getresponse()
            self.assertEqual((r.status, r.read()), (code, want), ask)

    def test_lists(self):
        runs = json.loads(self.get("/api/list?name=runs")[1])
        self.assertEqual([(r["title"], r["type"], r["state"]) for r in runs["items"]], [("/make", "scheduled", "running"), ("/topics", "by_hand", "failed")])
        self.assertEqual(len(runs["items"][0]["briefs"]), 3)
        self.assertGreater(runs["items"][0]["cost"], 0)
        bad = json.loads(self.get("/api/list?name=events&seg=problems")[1])
        self.assertTrue(bad["items"] and all(e["level"] in ("error", "warn") for e in bad["items"]))
        self.assertEqual(json.loads(self.get("/api/list?name=events&q=thunderbird")[1])["count"], 0)
        self.assertTrue(json.loads(self.get("/api/list?name=usage")[1])["data"]["days"])
        self.assertEqual(self.get("/api/list?name=people")[0], 404)

    def test_read_only_and_local(self):
        before = files()
        self.snap()
        self.assertEqual(files(), before)
        for m, code in (("POST", 403), ("PUT", 501), ("DELETE", 501)):      # POST is for the chat, from the page only (test_chat.py)
            self.assertEqual(self.get("/api/snapshot", m)[0], code)
        self.assertEqual(self.get("/api/snapshot", host="evil.example")[0], 403)
        self.assertEqual(self.get("/../clipper.env")[0], 404)
        code = (REAL / "dashboard/server.py").read_text()
        for word in ("urllib.request", "subprocess", "core.secret", ".env.local", "Popen", "write_text", "core.change", "core.reserve"):
            self.assertNotIn(word, code)

    def test_every_switch_is_live(self):
        with core.change("groups.json") as d:
            d["G01"] = {"name": "AI tips", "state": "active"}; d["G02"] = {"name": "Space", "state": "paused"}; d["G03"] = {"name": "Draft", "state": "new"}
        try:
            m = self.snap()["mode"]
        finally:
            (core.STATE / "groups.json").unlink()
        self.assertEqual(m["groups"], [{"id": "G01", "name": "AI tips", "on": True}, {"id": "G02", "name": "Space", "on": False}])
        self.assertEqual(set(m["switches"]), set(dash.switches.all_()))
        self.assertEqual((m["paused"], m["dry_run"], m["switches"]["youtube"]), (False, False, "buffer"))

    def test_damaged_files_do_not_take_it_down(self):
        f = core.VIDEOS / "CL-0004" / "script.json"
        good = f.read_text()
        try:
            f.write_text("{")
            d = self.snap()
        finally:
            f.write_text(good)
        self.assertEqual(len(d["videos"]), 3)
        self.assertTrue(any(p["where"] == "CL-0004" and p["level"] == "error" for p in d["problems"]))

    def test_stream_only_sends_changes(self):
        dash.CACHE["t"] = 0
        a = dash.SIG_RE.sub(b"", dash.current())
        dash.CACHE["t"] = 0
        self.assertEqual(a, dash.SIG_RE.sub(b"", dash.current()))

    def test_page_files(self):
        for path in ("/", "/app.js", "/app.css", "/clipper-icon.svg"):
            self.assertEqual(self.get(path)[0], 200)
        js = (REAL / "dashboard/public/app.js").read_text()
        html = (REAL / "dashboard/public/index.html").read_text()
        self.assertFalse([i for i in re.findall(r"\$\('#([A-Za-z]+)'\)", js) if f'id="{i}"' not in html + js])
        # a program that is still running from before an update serves only these, so the page may need nothing else
        self.assertEqual(set(re.findall(r'(?:src|href)="(?!https?:|#)([^"$?]+)(?:\?[^"]*)?"', html)), {"app.js", "app.css", "clipper-icon.svg"})
        # a new icon needs a new address, or browsers go on showing the old one in the tab
        v = hashlib.sha256((REAL / "dashboard/public/clipper-icon.svg").read_bytes()).hexdigest()[:8]
        self.assertIn(f'href="clipper-icon.svg?v={v}"', html)


if __name__ == "__main__":
    if "--serve" in sys.argv:          # look at the made-up Clipper in a browser
        dash.PORT = 8799
        dash.main()
    else:
        try:
            unittest.main()
        finally:
            shutil.rmtree(TMP, ignore_errors=True)
