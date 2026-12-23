"""Tests for the Settings page and Claude's limits. They run in a temporary folder with stand-ins for Claude, Telegram, the
Keychain and the macOS window: nothing is sent, saved or signed in.   .venv/bin/python tests/test_settings.py"""
import http.client, importlib.util, json, os, pathlib, shutil, stat, sys, tempfile, threading, unittest

REAL = pathlib.Path(__file__).resolve().parents[1]
TMP = pathlib.Path(tempfile.mkdtemp(prefix="clipper-settings-"))
os.environ["CLIPPER_ROOT"] = str(TMP)
os.environ.pop("CLIPPER_HEADLESS", None)
(TMP / "bin").mkdir()
os.environ["PATH"] = f"{TMP / 'bin'}{os.pathsep}{os.environ['PATH']}"
FAKE = r'''#!%s
import json, os, sys
args, prompt = sys.argv[1:], sys.stdin.read() if "-p" in sys.argv else ""
R = os.environ["CLIPPER_ROOT"]
open(R + "/calls.jsonl", "a").write(json.dumps({"args": args, "key": os.environ.get("ANTHROPIC_API_KEY", ""), "token": os.environ.get("CLAUDE_CODE_OAUTH_TOKEN", "")}) + "\n")
if args[:2] == ["auth", "status"]: print(json.dumps({"loggedIn": os.path.exists(R + "/in")})); sys.exit()
if "--system-prompt" in args: print(json.dumps({"result": "everyday", "total_cost_usd": 0.001})); sys.exit()
use = {"id": "m1", "model": "claude-opus-5-5", "content": [], "usage": {"input_tokens": 100000, "output_tokens": 10000}}
print(json.dumps({"type": "assistant", "parent_tool_use_id": None, "message": use}), flush=True)
if "die now" in prompt: sys.exit(1)
if "too dear" in prompt: print(json.dumps({"type": "result", "subtype": "error_max_budget_usd", "is_error": True, "total_cost_usd": 2.0, "session_id": "s"})); sys.exit(1)
print(json.dumps({"type": "result", "subtype": "success", "is_error": False, "result": "ok", "session_id": "s", "total_cost_usd": 0.5}))
''' % sys.executable
(TMP / "bin/claude").write_text(FAKE)
(TMP / "bin/claude").chmod(stat.S_IRWXU)
sys.path[:0] = [str(REAL / "scripts"), str(REAL / "lib")]
import engine, limits, run_job, settings, switches, tg  # noqa: E402
from engine import core  # noqa: E402

spec = importlib.util.spec_from_file_location("dashboard", REAL / "dashboard/server.py")
dash = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dash)
KEYS, SENT, ASKED, SAYS, UPDATES, RAN = {}, [], [], [True], [], []
core.secret = lambda name: KEYS.get(name, "")
real_confirm = settings.confirm


def window(what, lines):
    ASKED.append("\n".join([what, *lines]))
    if not SAYS[0]:
        raise core.Problem("not changed: nobody pressed Save in the window")


def api(method, data=None, file=None, timeout=60):
    SENT.append((method, data or {}))
    return {"getMe": {"username": "my_clip_bot"}, "getUpdates": UPDATES}.get(method, {"message_id": 1})


settings.confirm, settings.keep, settings._bot, settings.background = window, KEYS.__setitem__, lambda t: "my_clip_bot", lambda: False
tg.api = api
ENV = "# Clipper\nCLIPPER_DRY_RUN=1   # 1 = nothing is posted\nCLIPPER_PLATFORMS=youtube\nCLIPPER_MONTHLY_USD=0 # voice\n"


def ask(text="Please explain this to me now"):
    tid, _ = engine.send("", text, model="sonnet", background=False)
    return engine.thread(tid)["messages"][-1]


def calls():
    f = TMP / "calls.jsonl"
    return [json.loads(x) for x in f.read_text().splitlines()] if f.exists() else []


class Base(unittest.TestCase):
    def setUp(self):
        for d in ("state", "videos", "out", ".claude-home"):
            shutil.rmtree(TMP / d, ignore_errors=True); (TMP / d).mkdir()
        for f in ("PAUSED", "calls.jsonl", "in"):
            (TMP / f).unlink(missing_ok=True)
        (TMP / "clipper.env").write_text(ENV)
        for x in (KEYS, settings.PAIR):
            x.clear()
        for x in (SENT, ASKED, UPDATES):
            x.clear()
        SAYS[0] = True; settings.SIGNED.update(t=0)


class Limits(Base):
    def test_costs_are_counted_and_capped(self):
        self.assertEqual(ask()["text"], "ok")
        self.assertNotIn("--max-budget-usd", calls()[-1]["args"])                  # no limit chosen
        self.assertEqual((limits.spent()["day"], limits.spent()["runs"]), (0.5, 1))
        settings.put_env({"CLIPPER_CLAUDE_DAY_USD": "1", "CLIPPER_CLAUDE_RUN_USD": "0.80", "TELEGRAM_CHAT_ID": "7"})
        ask()
        self.assertEqual(calls()[-1]["args"][-2:], ["--max-budget-usd", "0.50"])    # what is left of the day, not the cap of one run
        m, n = ask(), len(calls())
        self.assertEqual((m["kind"], len(calls())), ("limit", n))
        self.assertIn("limit for Claude is reached", m["why"])
        self.assertEqual([d["text"].count("reached") for k, d in SENT if k == "sendMessage"], [1])      # told once
        before = len(calls())
        self.assertTrue(run_job.LOGS.mkdir(parents=True, exist_ok=True) or run_job.run("topics", "schedule"))
        self.assertEqual(len(calls()), before)                                      # a job does not start, and does not count as failed

    def test_a_run_without_a_bill_is_still_counted(self):
        self.assertTrue(ask("die now").get("why"))
        self.assertAlmostEqual(limits.spent()["day"], 0.6)                          # 100,000 in and 10,000 out on Opus 5.5
        self.assertEqual(ask("too dear")["kind"], "limit")
        self.assertAlmostEqual(limits.spent()["day"], 2.6)

    def test_a_typo_or_zero_never_means_no_limit(self):
        for bad in ("five", "0", "-3"):
            settings.put_env({"CLIPPER_CLAUDE_MONTH_USD": bad})
            self.assertIn("limit", limits.stop(), bad)
        settings.put_env({"CLIPPER_CLAUDE_MONTH_USD": "", "CLIPPER_CLAUDE_RUN_USD": "0"})
        self.assertIn("one run is 0", limits.stop())

    def test_an_api_key_needs_a_monthly_limit(self):
        with self.assertRaisesRegex(core.Problem, "monthly limit"):
            settings.save({"CLIPPER_CLAUDE": "api"})
        with self.assertRaisesRegex(core.Problem, "API key first"):
            settings.save({"CLIPPER_CLAUDE": "api", "CLIPPER_CLAUDE_MONTH_USD": "20"})
        KEYS.update(anthropic="sk-ant-api-x", claude="sk-ant-oat-x")
        settings.save({"CLIPPER_CLAUDE": "api", "CLIPPER_CLAUDE_MONTH_USD": "20"})
        ask()
        c = calls()[-1]
        self.assertEqual((c["key"], c["token"], c["args"][-1]), ("sk-ant-api-x", "", "3.00"))
        settings.put_env({"CLIPPER_CLAUDE_MONTH_USD": ""})
        self.assertIn("monthly limit", limits.stop())
        settings.save({"CLIPPER_CLAUDE": "subscription"})
        ask()
        self.assertEqual((calls()[-1]["key"], calls()[-1]["token"]), ("", "sk-ant-oat-x"))


class Page(Base):
    def test_nothing_changes_without_a_yes(self):
        SAYS[0] = False
        (TMP / "PAUSED").touch()
        for what, p in (("save", {"fields": {"CLIPPER_CLAUDE_DAY_USD": "5"}}), ("key", {"name": "buffer", "value": "abcdefgh1234"}), ("turn", {"what": "dry", "on": False}),
                        ("turn", {"what": "paused", "on": False}), ("switch", {"key": "voice", "value": "mac"}), ("drop-key", {"name": "buffer"})):
            with self.assertRaisesRegex(core.Problem, "nobody pressed"):
                settings.do(what, p)
        self.assertEqual(((TMP / "clipper.env").read_text(), KEYS, core.paused(), switches.get("voice")), (ENV, {}, True, "elevenlabs"))
        (TMP / "PAUSED").unlink(); ASKED.clear()
        settings.do("turn", {"what": "paused", "on": True})                         # being careful needs no window
        self.assertTrue(core.paused()); self.assertEqual(ASKED, [])

    def test_drafts_can_be_turned_off(self):
        self.assertTrue(settings.view()["drafts"])
        self.assertFalse(settings.do("turn", {"what": "drafts", "on": False})["drafts"]); self.assertEqual(ASKED, [])
        self.assertTrue(settings.do("turn", {"what": "drafts", "on": True})["drafts"]); self.assertEqual(len(ASKED), 1)

    def test_on_means_on_for_a_platform(self):
        self.assertEqual(core.platforms(), ["youtube"])                             # facebook is "buffer" but not in CLIPPER_PLATFORMS
        SAYS[0] = False
        with self.assertRaisesRegex(core.Problem, "nobody pressed"):
            settings.do("switch", {"key": "facebook", "value": "buffer"})
        self.assertEqual((core.platforms(), (TMP / "clipper.env").read_text()), (["youtube"], ENV))
        SAYS[0] = True; ASKED.clear()
        settings.do("switch", {"key": "facebook", "value": "buffer"})
        self.assertEqual(core.platforms(), ["youtube", "facebook"]); self.assertIn("Off → Buffer", ASKED[0])
        settings.do("switch", {"key": "youtube", "value": "off"})
        self.assertEqual(core.platforms(), ["facebook"])
        settings.do("switch", {"key": "youtube", "value": "buffer"})
        self.assertEqual(core.platforms(), ["youtube", "facebook"])
        self.assertEqual(core.items("CLIPPER_PLATFORMS"), ["youtube", "facebook"])  # never listed twice

    def test_only_a_press_on_save_is_a_yes(self):
        real = settings.subprocess.run
        try:
            for said, code, ok in (("button returned:Save, gave up:false", 0, True), ("button returned:, gave up:true", 0, False), ("", 1, False), ("button returned:Cancel, gave up:false", 0, False)):
                settings.subprocess.run = lambda *a, **k: type("R", (), {"returncode": code, "stdout": said})
                if ok:
                    real_confirm("x", ["y"])
                else:
                    with self.assertRaises(core.Problem):
                        real_confirm("x", ["y"])
        finally:
            settings.subprocess.run = real

    def test_the_file_keeps_its_notes(self):
        settings.save({"CLIPPER_MONTHLY_USD": "12.50", "CLIPPER_CLAUDE_DAY_USD": "3"})
        text = (TMP / "clipper.env").read_text()
        self.assertIn("CLIPPER_DRY_RUN=1   # 1 = nothing is posted", text)
        self.assertIn("CLIPPER_MONTHLY_USD=12.50   # voice", text)
        self.assertEqual((core.number("CLIPPER_MONTHLY_USD"), core.setting("CLIPPER_CLAUDE_DAY_USD")), (12.5, "3"))
        self.assertIn("0 → 12.50", ASKED[0])
        for bad in ({"CLIPPER_MONTHLY_USD": "5\nCLIPPER_DRY_RUN=0"}, {"CLIPPER_MONTHLY_USD": "-1"}, {"TELEGRAM_APPROVER_IDS": "9"}, {"CLIPPER_VOICE_EN": "a # b"}, {"CLIPPER_CLAUDE": "free"}):
            with self.assertRaises(core.Problem):
                settings.save(bad)

    def test_keys_never_come_back(self):
        out = settings.do("key", {"name": "telegram", "value": "123456789:" + "A" * 35})
        self.assertEqual((out["bot"], KEYS["telegram"][:9]), ("my_clip_bot", "123456789"))
        self.assertNotIn("A" * 35, json.dumps(settings.view()) + "".join(ASKED))
        for name, value in (("anthropic", "sk-ant-oat-123456"), ("claude", "sk-ant-api-123456"), ("root", "abcdefgh1234"), ("buffer", "short"), ("buffer", "two words here")):
            with self.assertRaises(core.Problem):
                settings.save_key(name, value)

    def test_only_the_person_with_the_code_is_connected(self):
        KEYS["telegram"] = "x"
        link = settings.pair_start()["link"]
        msg = lambda n, uid, text, kind="private": {"update_id": n, "message": {"text": text, "from": {"id": uid, "first_name": "Ann"}, "chat": {"id": uid, "type": kind}}}
        code = link.split("start=")[1]
        UPDATES[:] = [msg(1, 8, "/start"), msg(2, 8, "/start wrong"), msg(3, 9, f"/start {code}", "group")]
        self.assertEqual(settings.pair_check()["state"], "waiting")
        UPDATES.append(msg(4, 7, f"/start {code}"))
        self.assertEqual(settings.pair_check()["state"], "done")
        self.assertEqual((core.setting("TELEGRAM_CHAT_ID"), core.items("TELEGRAM_APPROVER_IDS"), core.load("telegram.json")["offset"]), ("7", ["7"], 5))
        self.assertEqual(settings.pair_check()["state"], "over")                    # the code works once
        self.assertNotIn('"7"', json.dumps(settings.view()))                        # the numbers are not shown

    def test_the_server_asks_like_for_the_chat(self):
        srv = dash.ThreadingHTTPServer(("127.0.0.1", 0), dash.Handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        host = f"127.0.0.1:{srv.server_port}"
        good = {"Origin": f"http://{host}", "X-Clipper": "1", "Content-Type": "application/json"}

        def call(path, body=None, head=None):
            c = http.client.HTTPConnection(host, timeout=20)
            c.request("POST" if body is not None else "GET", path, json.dumps(body) if body is not None else None, head if head is not None else good)
            r = c.getresponse(); return r.status, r.read()
        try:
            self.assertEqual(call("/api/settings")[0], 200)
            self.assertEqual(call("/api/settings/turn", {"what": "paused", "on": True}, {"Origin": "http://evil.test", "X-Clipper": "1", "Content-Type": "application/json"})[0], 403)
            self.assertFalse(core.paused())
            self.assertEqual(call("/api/settings/turn", {"what": "paused", "on": True})[0], 200)
            self.assertTrue(core.paused())
            self.assertEqual(call("/api/settings/save", {"fields": {"CLIPPER_MONTHLY_USD": "x"}})[0], 409)
            self.assertEqual(call("/api/settings/nothing", {"a": 1})[0], 404)
        finally:
            srv.shutdown()


if __name__ == "__main__":
    try:
        unittest.main()
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
