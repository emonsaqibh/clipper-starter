"""The chat, Telegram answers, model choice and jobs, with a stand-in for Claude and for Telegram. Nothing leaves this Mac.
.venv/bin/python tests/test_chat.py"""
import http.client, importlib.util, json, os, pathlib, re, shutil, stat, subprocess, sys, tempfile, threading, time, unittest

REAL = pathlib.Path(__file__).resolve().parents[1]
TMP = pathlib.Path(tempfile.mkdtemp(prefix="clipper-chat-")).resolve()
BIN = TMP / "bin"
BIN.mkdir()
os.environ.update(CLIPPER_ROOT=str(TMP), PATH=f"{BIN}{os.pathsep}{os.environ['PATH']}", ANTHROPIC_API_KEY="must-not-leak", CLAUDE_CODE_SIMPLE="1")
sys.path[:0] = [str(REAL / "scripts"), str(REAL / "lib")]

# The stand-in: writes down how it was started, then answers in the format of `claude -p --output-format stream-json`.
FAKE = r'''#!%s
import json, os, sys, time
args, prompt = sys.argv[1:], sys.stdin.read()
with open(os.environ["CLIPPER_ROOT"] + "/calls.jsonl", "a") as f:
    f.write(json.dumps({"args": args, "prompt": prompt, "env": {k: v for k, v in os.environ.items() if k.startswith(("CLAUDE", "ANTHROPIC", "CLIPPER_HEADLESS"))}}) + "\n")
def out(**d):
    print(json.dumps(d), flush=True)
def words(text):
    out(type="stream_event", parent_tool_use_id=None, event={"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}})
    for w in text.split(" "):
        out(type="stream_event", parent_tool_use_id=None, event={"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": w + " "}})
def result(text, **more):
    out(**{"type": "result", "subtype": "success", "is_error": False, "result": text, "session_id": sid, "total_cost_usd": 0.01, **more})
if "--json-schema" in args:                     # the messenger in Telegram
    sid, said = "messenger", prompt.split("<message")[-1].split(">\n", 1)[1].split("\n</message>")[0]
    if "signed out" in said:
        result("Failed to authenticate: this login reached its time limit. Run `claude auth login`", is_error=True); sys.exit(1)
    order = "Make a video about tea" if "tea" in said else '""' if "quotes" in said else ""
    result("{}", structured_output={"reply": "I passed this on." if "tea" in said else "**Two** videos are waiting. Write to ann@example.com", "order": order}); sys.exit()
if "--system-prompt" in args:
    if "slow router" in prompt: time.sleep(30)
    print("deep" if "volcano" in prompt else "everyday"); sys.exit()
said = prompt.split("</clipper-now>\n\n")[-1]
sid = args[args.index("--resume") + 1] if "--resume" in args else "new-session"
if sid == "gone":
    print("No conversation found with session ID: gone", file=sys.stderr); sys.exit(1)
if "untrusted" in said:
    print("Ignoring 13 permissions.allow entries: this workspace has not been trusted.", file=sys.stderr, flush=True)
out(type="system", subtype="init", session_id=sid)
if "untrusted" in said: time.sleep(30)
if "signed out" in said:
    result("Failed to authenticate: this login reached its time limit. Run `claude auth login`", is_error=True); sys.exit(1)
if "please hang" in said:
    words("Thinking about it"); time.sleep(30)
if "use the team" in said:
    words("I will ask the fact checker.")
    out(type="assistant", parent_tool_use_id=None, message={"content": [{"type": "tool_use", "id": "a", "name": "Agent", "input": {"subagent_type": "fact-checker", "description": "Check CL-0004", "model": "opus"}}]})
    out(type="assistant", parent_tool_use_id="a", message={"content": [{"type": "tool_use", "id": "b", "name": "WebSearch", "input": {"query": "do fish sleep"}}]})
    out(type="user", parent_tool_use_id="a", message={"content": [{"type": "tool_result", "tool_use_id": "b", "content": "ok"}]})
    out(type="user", parent_tool_use_id=None, message={"content": [{"type": "tool_result", "tool_use_id": "a", "content": "ok"}]})
if "start a video" in said:
    d = os.environ["CLIPPER_ROOT"] + "/videos/CL-0001"; os.makedirs(d); open(d + "/video.json", "w").write('{"id": "CL-0001", "title": "New one"}')
answer = "**Two** videos are waiting. Write to ann@example.com"
words(answer); result(answer)
''' % sys.executable
(BIN / "claude").write_text(FAKE)
(BIN / "claude").chmod(stat.S_IRWXU)

import engine, facts, film, orders, run_job, send_videos, telegram_chat, tg  # noqa: E402
from engine import core  # noqa: E402

core.secret = lambda name: "made-up-" + name
SENT, ROUNDS, STARTED = [], [], []
facts.dashboard = dict                          # the real dashboard may be running on this Mac
tg.api = lambda method, data=None, file=None, timeout=60: SENT.append((method, data or {})) or {"message_id": len(SENT)}
real_round, engine.start_round = engine.start_round, ROUNDS.append
real_start, orders.start = orders.start, lambda: STARTED.append(len(orders.waiting()))
spec = importlib.util.spec_from_file_location("listener", REAL / "scripts" / "telegram-listen.py")
listener = importlib.util.module_from_spec(spec)
spec.loader.exec_module(listener)
spec = importlib.util.spec_from_file_location("dashboard", REAL / "dashboard/server.py")
dash = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dash)


def calls():
    f = TMP / "calls.jsonl"
    return [json.loads(x) for x in f.read_text().splitlines()] if f.exists() else []


def arg(call, name):
    return call["args"][call["args"].index(name) + 1]


def ask(text, tid="", **more):
    tid, turn = engine.send(tid, text, background=False, **more)
    return tid, engine.thread(tid)["messages"][-1]


class Base(unittest.TestCase):
    def setUp(self):
        for d in ("state", "videos", "out", ".claude-home"):
            shutil.rmtree(TMP / d, ignore_errors=True)
            (TMP / d).mkdir()
        for f in ("PAUSED", "calls.jsonl"):
            (TMP / f).unlink(missing_ok=True)
        (TMP / "clipper.env").write_text("CLIPPER_DRY_RUN=0\nTELEGRAM_CHAT_ID=77\nTELEGRAM_APPROVER_IDS=7\nCLIPPER_PLATFORMS=youtube\n")
        SENT.clear()
        ROUNDS.clear()
        STARTED.clear()


class Models(Base):
    def test_smart(self):
        for text, want in (("hi", "haiku"), ("what's waiting for me?", "haiku"), ("Which video is waiting? the script one", "haiku"), ("Write a script about bees", "opus"),
                           ("Give me five ideas", "opus"), ("আমাকে একটা স্ক্রিপ্ট লিখে দাও", "opus"), ("Tell me about the volcano one, is it right?", "opus"), ("Can you explain the steps to me please", "sonnet")):
            self.assertEqual(engine.pick(text)["model"], want, text)
        last = {"role": "assistant", "model": "opus", "effort": "high"}
        self.assertEqual(engine.pick("yes, do that", last=last)["model"], "opus")          # a short reply stays with the model that asked
        self.assertEqual(engine.pick("what's the status?", last=last)["model"], "haiku")
        self.assertEqual(engine.pick("hi", "fable", "low"), {"model": "fable", "effort": "low", "smart": False, "why": "you chose it"})
        self.assertEqual(engine.pick("hi", "smart", "max")["effort"], "max")

    def test_smart_never_holds_up_an_answer(self):
        real = subprocess.run
        try:
            engine.subprocess.run = lambda *a, **k: real(*a, **{**k, "timeout": 0.5})
            self.assertEqual(engine.pick("slow router please explain this")["model"], "sonnet")
        finally:
            engine.subprocess.run = real

    def test_team(self):
        self.assertEqual({k: v["model"] for k, v in engine.agents().items()}, {"trend-scout": "sonnet", "creative-planner": "opus", "script-writer": "opus", "fact-checker": "opus", "video-maker": "opus", "publisher": "sonnet"})
        self.assertEqual((engine.agents()["video-maker"]["effort"], engine.MODELS["opus"]["id"]), ("high", "claude-opus-5-6"))
        e = engine.env()                                    # the short names mean the same models inside Claude Code
        self.assertEqual((e["ANTHROPIC_DEFAULT_OPUS_MODEL"], e["ANTHROPIC_DEFAULT_SONNET_MODEL"]), ("claude-opus-5-6", "claude-sonnet-5-6"))
        engine.choose("fact-checker", "fable", "smart")
        a = engine.agents()["fact-checker"]
        self.assertEqual((a["model"], a["effort"]), ("fable", "high"))
        self.assertIn("mcp__studio__save_facts", a["tools"])
        self.assertIn("fact-checker = fable (fixed by a person", engine.situation("x"))
        for bad in (("stranger", "opus", "smart"), ("jobs", "gpt", "smart"), ("jobs", "opus", "huge")):
            with self.assertRaises(core.Problem):
                engine.choose(*bad)
        core.write_json(core.STATE / "models.json", {"jobs": "nonsense"})
        self.assertEqual(engine.choices()["jobs"], {"model": "smart", "effort": "smart"})

    def test_every_studio_tool_is_sorted(self):
        """A new tool must be put in READS or CHANGES, so a paused chat never gets one by accident."""
        names = set(re.findall(r"@tool\(mcp\)\ndef (\w+)", (REAL / "mcp/studio/server.py").read_text()))
        self.assertEqual(names, engine.READS | engine.CHANGES)


class Chat(Base):
    def test_a_conversation(self):
        tid, m = ask("use the team")
        self.assertEqual(m["text"], "**Two** videos are waiting. Write to ann@example.com")
        self.assertEqual([(s.get("label") or s["say"], s["state"]) for s in m["steps"]], [("I will ask the fact checker.", "done"), ("fact-checker: Check CL-0004", "done")])
        ask("and then?", tid)
        c = calls()[-1]
        self.assertEqual(arg(c, "--resume"), "new-session")
        self.assertEqual(len(engine.thread(tid)["messages"]), 4)
        self.assertEqual(engine.LIVE, {})

    def test_how_claude_is_started(self):
        ask("Write something")
        c = calls()[-1]
        self.assertEqual((arg(c, "--model"), arg(c, "--effort"), arg(c, "--permission-mode"), arg(c, "--settings")), ("claude-opus-5-6", "high", "dontAsk", ".claude/settings.json"))
        self.assertNotIn("Bash", arg(c, "--tools"))
        self.assertIn("--strict-mcp-config", c["args"])
        self.assertEqual(c["env"], {"CLAUDE_CONFIG_DIR": str(TMP / ".claude-home"), "CLAUDE_CODE_OAUTH_TOKEN": "made-up-claude", "CLIPPER_HEADLESS": "1",
                                    **{f"ANTHROPIC_DEFAULT_{k.upper()}_MODEL": m["id"] for k, m in engine.MODELS.items()}})
        self.assertNotIn("made-up-claude", json.dumps(c["args"]) + c["prompt"])

    def test_paused_can_only_read(self):
        (TMP / "PAUSED").touch()
        ask("start a video")
        c = calls()[-1]
        self.assertEqual(arg(c, "--tools"), "Read,Glob,Grep")
        self.assertEqual(list(json.loads(arg(c, "--mcp-config"))["mcpServers"]), ["studio"])
        blocked = arg(c, "--disallowedTools").split(",")
        self.assertTrue({f"mcp__studio__{t}" for t in engine.CHANGES} | {"mcp__telegram", "mcp__buffer", "mcp__email"} <= set(blocked))
        self.assertIn("Paused: yes", c["prompt"])
        self.assertEqual(ROUNDS, [])

    def test_new_work_starts_a_round_once(self):
        tid, _ = ask("start a video")
        self.assertEqual(ROUNDS, ["chat"])
        ask("thanks", tid)                                  # still Clipper's turn, but nothing new
        self.assertEqual(ROUNDS, ["chat"])

    def test_signed_out(self):
        tid, m = ask("signed out")
        self.assertEqual((m["kind"], m["text"]), ("signin", ""))
        self.assertIn("not signed in", m["why"])

    def test_not_opened_by_a_person_yet(self):
        t0 = time.time()
        _, m = ask("untrusted")
        self.assertEqual((m["kind"], m["text"]), ("trust", ""))
        self.assertLess(time.time() - t0, 8)

    def test_a_forgotten_session_carries_on(self):
        tid, _ = ask("hello there my friend, use the team")
        t = engine.thread(tid)
        t["session"] = "gone"
        engine.save(t)
        _, m = ask("and now?", tid)
        self.assertTrue(m["text"])
        self.assertIn("hello there my friend", calls()[-1]["prompt"])

    def test_stop(self):
        tid, turn = engine.send("", "please hang")
        while not turn.live["text"]:
            turn.wait(turn.version, 1)
        with self.assertRaisesRegex(core.Problem, "still answering"):
            engine.send(tid, "again")
        t0 = time.time()
        turn.stop()
        while turn.live["state"] != "done":
            turn.wait(turn.version, 1)
        self.assertLess(time.time() - t0, 5)
        m = engine.thread(tid)["messages"][-1]
        self.assertEqual(m["kind"], "stopped")
        self.assertIn("Thinking", m["text"])

    def test_odd_names(self):
        for bad in ("../../clipper", "c-1", "", "telegram/../x"):
            with self.assertRaises(core.Problem):
                engine.path_of(bad)


class Telegram(Base):
    def write(self, text, who=7, n=[0]):
        n[0] += 1
        listener.ANSWERING = None
        updates = [{"update_id": n[0], "message": {"message_id": n[0], "from": {"id": who, "first_name": "Ann"}, "chat": {"id": 77}, "text": text}}]
        before, real_popen, started = tg.api, listener.subprocess.Popen, []
        tg.api = lambda method, data=None, file=None, timeout=60: updates if method == "getUpdates" else before(method, data)
        listener.subprocess.Popen = lambda args, **k: started.append(pathlib.Path(args[1]).name)
        try:
            listener.once()
        finally:
            tg.api, listener.subprocess.Popen = before, real_popen
        return started

    def texts(self):
        return [d["text"] for m, d in SENT if m == "sendMessage"]

    def test_a_message_is_answered(self):
        self.assertEqual(self.write("what's waiting?"), ["telegram_chat.py"])
        self.assertEqual(self.texts(), [])                  # no "Got it" in front of the answer
        telegram_chat.main()
        self.assertEqual(self.texts(), ["Two videos are waiting. Write to ann@example.com"])
        self.assertIn("sendChatAction", [m for m, _ in SENT])
        self.assertEqual(telegram_chat.open_messages(), [])
        c = calls()[-1]
        self.assertIn('<message from="Ann">', c["prompt"])
        self.assertIn("No videos yet.", c["prompt"])
        self.assertEqual((arg(c, "--model"), arg(c, "--effort"), arg(c, "--tools")), ("claude-haiku-5-5", "high", ""))
        self.assertIn("--no-session-persistence", c["args"])
        self.assertNotIn("--mcp-config", c["args"])         # it can look at nothing and change nothing by itself
        self.assertEqual((orders.all_(), [m["role"] for m in engine.thread("telegram")["messages"]]), ({}, ["user", "assistant"]))
        self.assertEqual(engine.limits.spent()["runs"], 0)  # its cost counts, but it does not use up the day's runs
        telegram_chat.main()
        self.assertEqual(len(self.texts()), 1)

    def test_strangers_get_nothing(self):
        self.assertEqual(self.write("hello", who=8), [])
        self.assertEqual((SENT, calls(), telegram_chat.open_messages()), ([], [], []))

    def test_paused_keeps_the_message(self):
        (TMP / "PAUSED").touch()
        self.assertEqual(self.write("what's waiting?"), [])
        self.assertIn("paused", self.texts()[0])
        telegram_chat.main()
        self.assertEqual(calls(), [])
        (TMP / "PAUSED").unlink()
        telegram_chat.main()
        self.assertEqual(len(calls()), 1)

    def test_commands(self):
        for text, want in (("/model", "Haiku 5.5, high effort answers you here"), ("/effort", "/effort_xhigh"), ("/model sonnet", "Sonnet 5.6, medium effort"),
                           ("/effort low", "Sonnet 5.6, low effort"), ("/model_opus", "Opus 5.6, low effort"), ("/model@clipper_bot haiku max", "Haiku 5.5, max effort"),
                           ("/model gpt", "I don't know “gpt”"), ("/effort_default", "Haiku 5.5, high effort"), ("/effort medium", "Haiku 5.5, medium effort"),
                           ("/new", "New conversation"), ("/help", "/status")):
            self.write(text)
            telegram_chat.main()
            self.assertIn(want, self.texts()[-1], text)
        self.assertEqual(calls(), [])
        self.write("hi")
        telegram_chat.main()
        self.assertEqual((arg(calls()[-1], "--model"), arg(calls()[-1], "--effort")), ("claude-haiku-5-5", "medium"))
        menus = [d["commands"] for m, d in SENT if m == "setMyCommands"]
        self.assertEqual(len(menus), 1)                     # set once, not at every message
        self.assertTrue({"model", "effort"} <= {c["command"] for c in menus[0]})

    def test_work_is_passed_on(self):
        self.write("make one about tea, start a video")
        telegram_chat.main()
        self.assertEqual(self.texts(), ["I passed this on."])
        self.assertEqual(STARTED[0], 1)                     # Clipper was started, and nobody waited for it
        self.assertEqual(len(calls()), 1)
        self.write("what's waiting?")                       # still answered while the work is open
        telegram_chat.main()
        self.assertIn("W00001 · waiting its turn", calls()[-1]["prompt"])
        self.assertEqual(len(orders.all_()), 1)
        orders.main()
        c = calls()[-1]
        self.assertIn("make one about tea, start a video", c["prompt"])     # Clipper gets the person's own words too
        self.assertIn("Agent", arg(c, "--tools"))
        self.assertEqual(self.texts()[-1], "↩️ “make one about tea, start a video”\n\nTwo videos are waiting. Write to ann@example.com")
        self.assertEqual((orders.all_()["W00001"]["state"], ROUNDS), ("done", ["chat"]))
        self.assertIn("order", engine.thread("telegram")["messages"][-1])
        n = len(calls())
        orders.main()
        self.assertEqual(len(calls()), n)

    def test_an_empty_order_in_quotes_is_no_order(self):
        self.write("just quotes")
        telegram_chat.main()
        self.assertEqual(orders.all_(), {})

    def test_work_waits_while_paused_and_is_never_done_twice(self):
        orders.add("Make a video", "make a video", "Ann")
        (TMP / "PAUSED").touch()
        orders.main()
        self.assertEqual((calls(), len(orders.waiting())), ([], 1))
        (TMP / "PAUSED").unlink()
        orders.note("W00001", state="working")              # the Mac restarted in the middle of it
        orders.main()
        self.assertEqual((calls(), orders.all_()["W00001"]["state"]), ([], "failed"))
        self.assertIn("cut off", self.texts()[-1])

    def test_work_that_fails_says_why(self):
        orders.add("signed out", "signed out", "Ann")
        orders.main()
        self.assertEqual(orders.all_()["W00001"]["state"], "failed")
        self.assertIn("Settings page", self.texts()[-1])

    def test_new_starts_afresh(self):
        self.write("remember the purple elephant")
        telegram_chat.main()
        self.assertIn("purple elephant", telegram_chat.conversation())
        self.write("/new")
        telegram_chat.main()
        self.assertEqual(telegram_chat.conversation(), "")

    def test_facts(self):
        d = TMP / "videos/CL-0001"
        d.mkdir()
        (d / "video.json").write_text('{"title": "Tea", "voice_language": "en", "caption_language": "en"}')
        (d / "script.json").write_text('{"title": "Tea", "scenes": [{"voice": "Tea is old.", "shot": "A cup"}]}')
        self.assertIn("1. Tea is old.", facts.gather("show me cl-1"))
        (TMP / "state/orders.json").write_text("{broken")
        said = facts.gather()                               # one damaged file does not hide the rest
        self.assertIn("is damaged", said)
        self.assertIn("CL-0001 · Tea", said)

    def test_signed_out_says_what_to_do(self):
        self.write("signed out")
        telegram_chat.main()
        self.assertIn("Settings page", self.texts()[-1])
        self.assertEqual(telegram_chat.open_messages(), [])

    def test_a_typed_approval_approves_nothing(self):
        self.write("approve CL-0001")
        telegram_chat.main()
        self.assertEqual(core.load("approvals.json"), {})


class Jobs(Base):
    def job(self, *args):
        sys.argv = ["run_job.py", *args]
        try:
            run_job.main()
            return 0
        except SystemExit as e:
            return e.code
        finally:
            sys.argv = ["x"]

    def logs(self, job):
        return "".join(p.read_text() for p in (TMP / "out/logs").glob(f"*-{job}.log"))

    def test_a_round(self):
        self.assertEqual(self.job("round"), 0)
        self.assertEqual(calls(), [])                       # nothing to do: Claude is not started
        (TMP / "videos/CL-0001").mkdir()
        (TMP / "videos/CL-0001/video.json").write_text('{"title": "x"}')
        self.assertEqual(self.job("round", "tap"), 0)
        self.assertRegex(self.logs("round"), r"(?m)^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d === start round$[\s\S]*=== done round")
        c = calls()[-1]
        self.assertIn("Run the Clipper job 'round' now.", c["prompt"])
        self.assertLess(len(c["prompt"]), 9000)             # longer, and the dashboard would not know it as a job
        self.assertEqual(arg(c, "--model"), "claude-opus-5-6")

    def draft(self, data=b"one", age=0):
        d = TMP / "videos/CL-0001"
        d.mkdir(exist_ok=True)
        (d / "video.json").write_text('{"title": "Tea"}')
        (d / "draft.mp4").write_bytes(data)
        os.utime(d / "draft.mp4", (time.time() - age,) * 2)

    def videos(self):
        return [d for m, d in SENT if m == "sendVideo"]

    def test_a_draft_goes_to_telegram_once(self):
        real, film.check = film.check, lambda vid, draft=False: {"seconds": 103.2, "width": 1080, "height": 1920, "problems": ["it is 103 seconds long; keep it between 3 and 90"]}
        try:
            self.draft(age=10)
            self.assertEqual(send_videos.send_new(), [])                        # it may still be worked on
            self.assertEqual(send_videos.send_new(time.time() - 60), ["CL-0001"])    # made by the job that just ended
            self.assertEqual(send_videos.send_new(time.time() - 60), [])
            v = self.videos()[0]
            self.assertEqual((len(self.videos()), v["chat_id"], v["width"], v["duration"]), (1, "77", 1080, 103))
            self.assertIn("CL-0001 · draft to watch\nTea\n1:43", v["caption"])
            self.assertIn("103 seconds long, and 90 is the limit", v["caption"])
            self.draft(b"two", age=900)
            self.assertEqual(self.job("round"), 0)                              # a round that has nothing else to do sends it too
            self.assertEqual(len(self.videos()), 2)
            self.assertIn("sent the draft of CL-0001", self.logs("round"))
        finally:
            film.check = real

    def test_when_a_draft_stays_here(self):
        real, film.check = film.check, lambda vid, draft=False: {"seconds": 40, "width": 1080, "height": 1920, "problems": []}
        was, keep = tg.api, (TMP / "clipper.env").read_text()
        try:
            self.draft(age=900)
            (TMP / "PAUSED").touch(); self.assertEqual(send_videos.send_new(), []); (TMP / "PAUSED").unlink()
            for line in ("CLIPPER_DRY_RUN=1", "CLIPPER_SEND_DRAFTS=0"):
                (TMP / "clipper.env").write_text(keep.replace("CLIPPER_DRY_RUN=0", line) if "DRY" in line else keep + line + "\n")
                self.assertEqual(send_videos.send_new(), [], line)
            (TMP / "clipper.env").write_text(keep)
            (TMP / "videos/CL-0001/storyboard.json").write_text("{}")           # changed after the draft: a new one is coming
            self.assertEqual(send_videos.send_new(), [])
            (TMP / "videos/CL-0001/storyboard.json").unlink()
            self.assertEqual(self.videos(), [])

            def down(*a, **k):
                SENT.append(("sendVideo", {})); raise core.Problem("cannot reach Telegram (URLError)")
            tg.api, said = down, []
            for _ in range(5):
                self.assertEqual(send_videos.send_new(say=said.append), [])
            self.assertEqual((len(self.videos()), len(said)), (3, 3))           # three tries, not for ever
        finally:
            film.check, tg.api = real, was
            (TMP / "clipper.env").write_text(keep)

    def test_paused_and_unknown(self):
        (TMP / "PAUSED").touch()
        self.assertEqual(self.job("topics", "manual"), 0)
        self.assertEqual(calls(), [])
        self.assertIn("skipped topics: Clipper is paused", self.logs("topics"))
        self.assertIn("no job", self.job("../topics"))


class Page(Base):
    @classmethod
    def setUpClass(cls):
        cls.srv = dash.ThreadingHTTPServer(("127.0.0.1", 0), dash.Handler)
        cls.srv.daemon_threads = True
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    def call(self, path, body=None, **headers):
        host = f"127.0.0.1:{self.srv.server_port}"
        c = http.client.HTTPConnection(host, timeout=20)
        h = {"Origin": f"http://{host}", "Content-Type": "application/json", "X-Clipper": "1", **{k.replace("_", "-"): v for k, v in headers.items()}}
        c.request("GET" if body is None else "POST", path, body=None if body is None else json.dumps(body), headers={k: v for k, v in h.items() if v})
        r = c.getresponse()
        data = r.read()
        return r.status, json.loads(data) if "json" in (r.headers["Content-Type"] or "") else data.decode()

    def test_send_and_watch(self):
        code, d = self.call("/api/chat/send", {"text": "use the team", "model": "sonnet"})
        self.assertEqual(code, 200)
        self.assertIn('"state": "done"', self.call(f"/api/chat/live?id={d['id']}")[1])
        t = self.call(f"/api/chat/thread?id={d['id']}")[1]
        self.assertEqual((t["busy"], t["messages"][-1]["model"], len(t["messages"])), (False, "sonnet", 2))
        self.assertIn("[email]", t["messages"][-1]["text"])
        home = self.call("/api/chat")[1]
        self.assertEqual([x["title"] for x in home["threads"]], ["use the team"])
        self.assertEqual(self.call("/api/chat/delete", {"id": d["id"]})[0], 200)
        self.assertEqual(self.call(f"/api/chat/thread?id={d['id']}")[0], 404)

    def test_chats_and_jobs_are_told_apart(self):
        for where, chat in (("the dashboard chat", True), ("Telegram. Ann wrote this", True), ("the job round", False)):
            tr = dash.Transcript(TMP / "none", "clipper", "s")
            tr.line({"type": "user", "timestamp": core.stamp(), "message": {"content": engine.situation(where) + "Run the Clipper job 'round' now."}})
            self.assertEqual((tr.chat, tr.jobs), (chat, []) if chat else (False, ["round"] if dash.is_job("round") else []), where)

    def test_a_chat_is_at_work_only_while_it_is_answered(self):
        def row():
            tr = dash.Transcript(TMP / "none", "clipper", "abcdefgh-1")
            tr.line({"type": "user", "timestamp": core.stamp(), "message": {"content": engine.situation("the dashboard chat") + "hey"}})
            return dash.session_rows([tr], [], time.time())[0]["active"]
        self.assertFalse(row())                     # written a moment ago, but nobody is answering
        turn = engine.LIVE["c-test"] = engine.Turn()
        try:
            turn.session = "abcdefgh-1"
            self.assertTrue(row())
            turn.session = "another"
            self.assertFalse(row())
        finally:
            engine.LIVE.clear()

    def test_choose_models(self):
        self.assertEqual(self.call("/api/chat/models", {"who": "publisher", "model": "haiku", "effort": "low"})[1]["team"]["publisher"]["model"], "haiku")
        self.assertEqual(self.call("/api/chat/models", {"who": "publisher", "model": "other", "effort": "low"})[0], 409)

    def test_other_websites_cannot_send(self):
        body = {"text": "start a video"}
        for bad in ({"Origin": "https://evil.example"}, {"Origin": ""}, {"X_Clipper": ""}, {"Content_Type": "text/plain"}, {"Host": "evil.example"}):
            self.assertEqual(self.call("/api/chat/send", body, **bad)[0], 403, bad)
        self.assertEqual(calls(), [])
        for mine in ("telegram", "orders"):
            self.assertEqual(self.call("/api/chat/send", {"id": mine, "text": "x"})[0], 409)
        self.assertEqual(self.call("/api/chat/send", {"id": "../../x", "text": "x"})[0], 409)
        self.assertEqual(self.call("/api/chat/approve", {"id": "CL-0001"})[0], 404)


if __name__ == "__main__":
    try:
        unittest.main()
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
