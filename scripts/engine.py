"""Starts Claude for Clipper: the dashboard chat, the work asked for in Telegram, the jobs and a session opened by hand.
(Who answers in Telegram is a small helper of its own: scripts/telegram_chat.py.)

One place decides three things, so they are the same everywhere:
- which model answers (Smart picks one for each message, or a person has fixed one), and which one each specialist uses;
- what Claude may touch: only Clipper's connectors, its own sign-in (.claude-home), the guard on, no terminal. While
  Clipper is paused a chat can only read;
- what is kept: conversations in state/chats, model choices in state/models.json.

Nothing here can approve a script or a video. That stays a person's tap in Telegram or click in the Studio (lib/tg.py).

    .venv/bin/python scripts/engine.py open [claude arguments]     used by scripts/clipper.sh
    .venv/bin/python scripts/engine.py login notion
"""
import fcntl, json, os, pathlib, re, shutil, signal, subprocess, sys, tempfile, threading, time, uuid

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "lib"))
import core  # noqa: E402
import limits  # noqa: E402
import prices  # noqa: E402

CHATS = core.STATE / "chats"
OUTSIDE = {"telegram": "Telegram", "orders": "Work from Telegram"}       # conversations other programs write in; the dashboard shows them
THREAD = re.compile(r"^(telegram|orders|c-[0-9a-f]{12})$")
CHAT_SECS, JOB_SECS = 15 * 60, 60 * 60
MAX_TEXT = 20_000

# ---------------------------------------------------------------- models
MODELS = {
    "haiku": {"id": "claude-haiku-5-5", "name": "Haiku 5.5", "note": "Fastest. Quick questions", "effort": "medium"},
    "sonnet": {"id": "claude-sonnet-5-6", "name": "Sonnet 5.6", "note": "Fast and capable. Everyday work", "effort": "medium"},
    "opus": {"id": "claude-opus-5-6", "name": "Opus 5.6", "note": "Best for scripts, facts, plans and videos", "effort": "high"},
    "fable": {"id": "claude-fable-5-2", "name": "Fable 5.2", "note": "Most capable. Slower, uses the most", "effort": "high"},
}
EFFORTS = {"low": "Low", "medium": "Medium", "high": "High", "xhigh": "Extra high", "max": "Max"}
# what Smart starts from for each specialist; Clipper may go one step up or down for a single brief
TEAM = {
    "trend-scout": ("sonnet", "medium", "wide searching, clear marks"),
    "creative-planner": ("opus", "high", "the idea decides who keeps watching"),
    "script-writer": ("opus", "high", "people hear every word"),
    "fact-checker": ("opus", "high", "a wrong fact is the worst mistake"),
    "video-maker": ("opus", "high", "the scenes decide how a video looks"),
    "publisher": ("sonnet", "low", "a short, fixed routine"),
}
WHO = (*TEAM, "telegram", "jobs")
MESSENGER = ("haiku", "high")           # who answers in Telegram until a person chooses with /model or /effort
TIERS = {"quick": ("haiku", "medium", "a quick question"), "everyday": ("sonnet", "medium", "an everyday question"),
         "deep": ("opus", "high", "needs careful thinking")}

HELLO = re.compile(r"^\s*(hi|hello|hey|thanks|thank you|thx|good (morning|evening|night)|ok(ay)?|salam|assalamu alaikum|হাই|হ্যালো|ধন্যবাদ|সালাম)[\s!.,]*$", re.I)
LOOKUP = re.compile(r"\b(status|how many|how much|what'?s (next|new|waiting)|waiting|pending|spent|budget left|when (is|does|will)|scheduled|paused|which videos?|list)\b|অবস্থা|কয়টা|কত খরচ", re.I)
WORK = re.compile(r"\b(write|rewrite|draft|hook|fact.?check|check the facts|research|ideas?|plan|strategy|compare|analy[sz]e|improve|better|brainstorm|campaign)\b"
                  r"|লিখ|লেখ|আইডিয়া|পরিকল্পনা|গবেষণা|তথ্য যাচাই", re.I)
ROUTER = ("You sort messages for Clipper, a system that makes short videos. Do not answer the message. Reply with one word only:\n"
          "quick = a greeting, or looking up one thing (a status, a number, a date)\n"
          "everyday = explaining something, a small change, normal conversation\n"
          "deep = writing or judging a script, checking facts, ideas, plans, comparing, or several steps of work")


def rule(text: str, last: dict = None):
    """The kind of question, when it is obvious. None = ask the router."""
    t = text.strip()
    if HELLO.match(t) and not last:
        return "quick", "a greeting"
    if last and last.get("model") in MODELS and len(t) <= 40 and not WORK.search(t) and not LOOKUP.search(t):
        return "same", "carries on from the last answer"
    if WORK.search(t) or len(t) > 600:
        return "deep", TIERS["deep"][2]
    if LOOKUP.search(t) and len(t) <= 120:
        return "quick", "a quick look-up"
    return None


def route(text: str) -> tuple:
    """Haiku reads the message and says what kind it is. Any trouble = the middle choice, never a failed answer."""
    try:
        r = subprocess.run([claude(), "-p", "--model", MODELS["haiku"]["id"], "--effort", "low", "--tools", "", "--strict-mcp-config",
                            "--setting-sources", "project", "--no-session-persistence", "--output-format", "json", "--system-prompt", ROUTER],
                           input=f"<message>\n{text[:2000]}\n</message>", capture_output=True, text=True, timeout=10, env=env(), cwd=core.ROOT)
        said = r.stdout
        try:
            d = json.loads(said)
            said = str(d.get("result") or "")
            limits.add(float(d.get("total_cost_usd") or 0), run=False)
        except (ValueError, AttributeError, TypeError):
            pass
        word = re.search(r"quick|everyday|deep", said.lower()) if r.returncode == 0 else None
        if word:
            return word.group(0), TIERS[word.group(0)][2]
    except (OSError, subprocess.TimeoutExpired, core.Problem):
        pass
    return "everyday", TIERS["everyday"][2]


def pick(text: str, model: str = "smart", effort: str = "smart", last: dict = None) -> dict:
    """Which model and effort answer this message, and why."""
    if model in MODELS:
        return {"model": model, "effort": effort if effort in EFFORTS else MODELS[model]["effort"], "smart": False, "why": "you chose it"}
    tier, why = rule(text, last) or route(text)
    m, e = (last["model"], last.get("effort") or MODELS[last["model"]]["effort"]) if tier == "same" else TIERS[tier][:2]
    return {"model": m, "effort": effort if effort in EFFORTS else e, "smart": True, "why": why}


def choices() -> dict:
    """What people chose, for each specialist, Telegram and the jobs. Anything unreadable counts as Smart."""
    saved = core.load("models.json")
    out = {}
    for who in WHO:
        c = saved.get(who) if isinstance(saved.get(who), dict) else {}
        out[who] = {"model": c.get("model") if c.get("model") in MODELS else "smart", "effort": c.get("effort") if c.get("effort") in EFFORTS else "smart"}
    return out


def choose(who: str, model: str, effort: str) -> dict:
    if who not in WHO or model not in ("smart", *MODELS) or effort not in ("smart", *EFFORTS):
        raise core.Problem("that is not a choice")
    with core.change("models.json") as d:
        d[who] = {"model": model, "effort": effort}
    return choices()


def team() -> dict:
    """The model and effort each specialist starts with now."""
    out = {}
    for who, (m, e, why) in TEAM.items():
        c = choices()[who]
        model = m if c["model"] == "smart" else c["model"]
        out[who] = {"model": model, "smart": c["model"] == "smart", "why": why,
                    "effort": c["effort"] if c["effort"] != "smart" else e if c["model"] == "smart" else MODELS[model]["effort"]}
    return out


def messenger() -> dict:
    """The model and effort that answer in Telegram now."""
    c = choices()["telegram"]
    model = MESSENGER[0] if c["model"] == "smart" else c["model"]
    return {"model": model, "effort": c["effort"] if c["effort"] != "smart" else MESSENGER[1] if model == MESSENGER[0] else MODELS[model]["effort"]}


def job_model(job: str) -> dict:
    """Jobs: a round that only has to ask or schedule is simple; one that writes, corrects or makes is not."""
    c = choices()["jobs"]
    if c["model"] != "smart":
        return {"model": c["model"], "effort": c["effort"] if c["effort"] != "smart" else MODELS[c["model"]]["effort"], "why": "you chose it"}
    simple = job == "round" and not changes_waiting() and {s for _, s in waiting()} <= {"script ready", "video ready", "approved", "dropped"}
    m, e, why = ("sonnet", "medium", "only asking or scheduling") if simple else ("opus", "high", "writing, checking or making")
    return {"model": m, "effort": c["effort"] if c["effort"] != "smart" else e, "why": why}


# ---------------------------------------------------------------- starting Claude
CONNECTORS = ("telegram", "studio", "planner", "trends", "buffer", "meta", "youtube", "email", "notion", "higgsfield")
READS = {"list_videos", "get_video", "find_pictures"}                    # all a chat may use while Clipper is paused
CHANGES = {"start_video", "save_script", "save_facts", "save_media", "save_storyboard", "make_voice", "render_video", "look_at_video"}


def claude() -> str:
    found = shutil.which("claude", path=search_path())
    if not found:
        raise core.Problem("Claude Code is not installed on this Mac, or not where Clipper can find it")
    return found


def search_path() -> str:
    """launchd starts programs with a very short PATH."""
    home = pathlib.Path.home()
    return os.pathsep.join([os.environ.get("PATH", ""), str(home / ".local/bin"), "/opt/homebrew/bin", "/usr/local/bin", "/usr/bin", "/bin"])


def env(headless: bool = True) -> dict:
    """Clipper's own sign-in. Claude settings of the program that started us (another account, an API key) never leak in."""
    e = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "ANTHROPIC"))}
    e.update(PATH=search_path(), CLAUDE_CONFIG_DIR=str(core.ROOT / ".claude-home"))
    e.update({f"ANTHROPIC_DEFAULT_{k.upper()}_MODEL": m["id"] for k, m in MODELS.items()})     # a specialist's "opus" is exactly the one in MODELS
    e.pop("CLIPPER_HEADLESS", None)
    if headless:
        e["CLIPPER_HEADLESS"] = "1"
    if limits.billing() == "api":
        e["ANTHROPIC_API_KEY"] = core.secret("anthropic")
        if not e["ANTHROPIC_API_KEY"]:
            raise core.Problem("no Claude API key is saved; add one on the Settings page, or choose the subscription there")
        return e
    token = core.secret("claude")
    if token:
        e["CLAUDE_CODE_OAUTH_TOKEN"] = token
    return e


def agents() -> dict:
    """.claude/agents/*.md with the models chosen on the Team page."""
    out, now = {}, team()
    for who in TEAM:
        f = REPO / ".claude" / "agents" / f"{who}.md"
        if not f.exists():
            continue
        _, head, body = f.read_text(encoding="utf-8").split("---\n", 2)
        meta = dict(re.findall(r"^(\w+):\s*(.+)$", head, re.M))
        out[who] = {"description": meta.get("description", who), "prompt": body.strip(), "model": now[who]["model"], "effort": now[who]["effort"],
                    "tools": [t.strip() for t in meta.get("tools", "").split(",") if t.strip()]}
    return out


def base_args(read_only: bool = False) -> list:
    role = (REPO / "docs" / "CLIPPER.md").read_text(encoding="utf-8")
    args = ["--setting-sources", "project", "--settings", ".claude/settings.json", "--strict-mcp-config", "--append-system-prompt", role]
    if not read_only:
        return args + ["--mcp-config", ".mcp.json", "--agents", json.dumps(agents(), ensure_ascii=False)]
    studio = json.loads((REPO / ".mcp.json").read_text())["mcpServers"]["studio"]
    blocked = [f"mcp__{c}" for c in CONNECTORS if c != "studio"] + [f"mcp__studio__{t}" for t in sorted(CHANGES)]
    return args + ["--mcp-config", json.dumps({"mcpServers": {"studio": studio}}), "--disallowedTools", ",".join(blocked)]


def command(model: str, effort: str, resume: str = "", read_only: bool = False) -> list:
    tools = "Read,Glob,Grep" if read_only else "Read,Glob,Grep,Write,Edit,WebSearch,WebFetch,Agent"
    args = [claude(), "-p", "--output-format", "stream-json", "--verbose", "--include-partial-messages", "--permission-mode", "dontAsk",
            "--model", MODELS[model]["id"], "--effort", effort, "--fallback-model", MODELS["opus" if model == "sonnet" else "sonnet"]["id"],
            "--tools", tools, *base_args(read_only)]
    return args + (["--resume", resume] if resume else [])


def situation(where: str, read_only: bool = False) -> str:
    """What is true right now. It goes with each message, because a resumed conversation keeps its first instructions."""
    lines = [f"Where: {where}", f"Time: {core.nice(core.now())} (Dhaka)",
             "Paused: " + ("yes. You can only read and answer. Say so when asked to change or start something." if read_only else "no"),
             "Dry run: " + ("yes. Nothing is sent to others, posted or paid for." if core.dry() else "no")]
    if not read_only:
        lines.append("Models for briefs (always pass `model`): " + "; ".join(
            f"{w} = {t['model']} ({'Smart: your starting point' if t['smart'] else 'fixed by a person, keep it'})" for w, t in team().items()))
    return "<clipper-now>\n" + "\n".join(lines) + "\n</clipper-now>\n\n"


# ---------------------------------------------------------------- reading what Claude does
def step_label(tool: str, inp: dict) -> str:
    if tool in ("Agent", "Task"):
        return f"{inp.get('subagent_type') or 'helper'}: {inp.get('description') or 'working'}"
    name, vid = tool.split("__")[-1], inp.get("video_id") or ""
    say = {"list_groups": "Looked at the groups", "propose_group": "Sent a group to Telegram", "save_plan": "Planned", "get_plan": "Read the plan of", "next_slot": "Chose a time for",
           "look_up": "Looked up trends", "studio_switches": "Looked at the studio switches", "list_videos": "Looked at every video", "get_video": "Opened", "start_video": "Started a video", "save_script": "Saved the script of",
           "save_facts": "Saved the facts of", "find_pictures": "Searched for pictures", "save_media": "Saved a picture for", "save_storyboard": "Saved the storyboard of",
           "make_voice": "Recorded the voice of", "render_video": "Rendered", "look_at_video": "Looked at", "ask_approval": "Asked for approval of",
           "suggest_topics": "Sent topic ideas to Telegram", "send_message": "Sent a Telegram message", "read_inbox": "Read the Telegram inbox",
           "schedule_video": "Scheduled", "cancel_video": "Cancelled", "set_time": "Changed the time of", "take_off": "Took off a platform:", "list_channels": "Looked at the channels", "video_numbers": "Read the numbers of",
           "WebSearch": "Searched the web", "WebFetch": "Read a web page", "Read": "Read a file", "Write": "Wrote a file", "Edit": "Changed a file"}.get(name)
    extra = f": {str(inp['query'])[:80]}" if name in ("WebSearch", "find_pictures", "look_up") and inp.get("query") else f" {vid}" if vid else ""
    return (say or name.replace("_", " ").replace("-", " ").capitalize()) + extra


def explain(text: str) -> tuple:
    """A failure -> (kind, words for a person)."""
    t = str(text or "")
    if re.search(r"authenticat|not logged in|/login|invalid bearer|oauth token|\b401\b|setup-token", t, re.I):
        return "signin", "Clipper is not signed in to Claude yet, or its sign-in has run out."
    if re.search(r"usage limit|rate.?limit|\b429\b|limit reached", t, re.I):
        return "limit", "The Claude plan's usage limit is reached. Try again later, or pick a lighter model."
    if re.search(r"overloaded|\b529\b|\b50[0-4]\b", t, re.I):
        return "busy", "Claude is busy right now. Try again in a minute."
    return "error", t.strip()[:600] or "Claude stopped without saying why."


class Turn:
    """One message to Claude, from start to answer. `live` is what a page or Telegram shows meanwhile."""

    def __init__(self, seconds=CHAT_SECS, counts=True):
        self.counts = counts                # does it count as one of the day's runs? Its cost always counts
        self.live = {"state": "choosing", "text": "", "steps": [], "started": time.time()}
        self.version, self.news = 0, threading.Condition()
        self.proc = self.session = None
        self.stopped, self.seconds = "", seconds
        self.result, self.ids = None, {}

    def changed(self, **new):
        with self.news:
            self.live.update(new)
            self.version += 1
            self.news.notify_all()

    def wait(self, version, timeout):
        with self.news:
            self.news.wait_for(lambda: self.version != version, timeout)
            return self.version, json.loads(json.dumps(self.live))

    def stop(self, why="stopped"):
        self.stopped = self.stopped or why
        p = self.proc
        if p and p.poll() is None:
            for sig, secs in ((signal.SIGINT, 3), (signal.SIGTERM, 2), (signal.SIGKILL, 2)):
                try:
                    os.killpg(p.pid, sig)
                    p.wait(secs)
                    return
                except subprocess.TimeoutExpired:
                    continue
                except ProcessLookupError:
                    return

    def run(self, args, prompt) -> dict:
        """Runs Claude once. Returns {ok, text, kind, cost, secs}."""
        self.result, t0 = None, time.time()
        if self.stopped:
            return self.end(t0, "")
        why, most = limits.stop(), limits.allowance()
        if why:
            return {"ok": False, "text": "", "kind": "limit", "why": why, "cost": None, "secs": 0}
        if most is not None:
            args = [*args, "--max-budget-usd", f"{most:.2f}"]
        self.used = {}
        with tempfile.TemporaryFile("w+") as err:
            self.proc = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=err, text=True, encoding="utf-8",
                                         cwd=core.ROOT, env=env(), start_new_session=True)
            clock = threading.Timer(self.seconds, self.stop, ["timeout"])
            clock.daemon = True
            clock.start()
            if self.stopped:                # Stop was pressed while Claude was starting
                threading.Thread(target=self.stop, daemon=True).start()
            try:
                try:
                    self.proc.stdin.write(prompt)
                    self.proc.stdin.close()
                except BrokenPipeError:
                    pass
                for line in self.proc.stdout:
                    try:
                        self.line(json.loads(line))
                    except (ValueError, AttributeError, KeyError, TypeError):
                        continue            # a line this version does not know
                    # Until a person has accepted the trust question, Claude ignores the project's permissions: every
                    # tool would be refused. Say so instead of answering without them.
                    if '"init"' in line and b"has not been trusted" in os.pread(err.fileno(), 20_000, 0):
                        self.stop("trust")
                self.proc.wait()
            finally:
                clock.cancel()
                self.proc.stdout.close()
            err.seek(0)
            done = self.end(t0, err.read()[-2000:])
        # a run that was stopped reports no cost, so it is worked out from what it used
        limits.add(done["cost"] if isinstance(done["cost"], (int, float)) else prices.rough(self.used.values()), run=self.counts)
        return done

    def end(self, t0, err):
        r = self.result or {}
        out = {"ok": False, "text": self.live["text"], "kind": "", "cost": r.get("total_cost_usd"), "secs": round(time.time() - t0, 1)}
        if self.stopped:
            return {**out, "kind": self.stopped, "why": {
                "stopped": "You stopped this answer.",
                "trust": "Clipper has to be opened once by a person before it may use its tools.",
                "timeout": f"This took longer than {self.seconds // 60} minutes, so it was stopped."}[self.stopped]}
        if r and not r.get("is_error") and r.get("subtype") == "success":
            return {**out, "ok": True, "text": str(r.get("result") or "").strip() or self.live["text"]}
        if r.get("subtype") == "error_max_budget_usd":
            return {**out, "kind": "limit", "why": "This reached the most one run may cost, or what was left of a limit. You can change the limits on the Settings page."}
        why = r.get("result") or "; ".join(map(str, r.get("errors") or [])) or err
        kind, words = explain(why)
        return {**out, "kind": kind, "why": words, "raw": str(why)[:600], "text": "" if self.live["text"].strip() == str(why).strip() else self.live["text"]}

    def note(self):
        """What it said before its next step or its answer becomes a note, in the order it happened."""
        if self.live["text"].strip():
            self.live["steps"].append({"say": self.live["text"].strip()[:400], "state": "done"})
            self.changed(text="")

    def line(self, d):
        kind, inner = d.get("type"), d.get("parent_tool_use_id")
        if kind == "system" and d.get("subtype") == "init":
            self.session = d.get("session_id") or self.session
        elif kind == "stream_event" and not inner:
            e = d["event"]
            if e.get("type") == "content_block_start" and e["content_block"].get("type") == "text":
                self.note()
            elif e.get("type") == "content_block_delta" and e["delta"].get("type") == "text_delta":
                self.changed(text=self.live["text"] + e["delta"]["text"])
        elif kind == "assistant":
            if isinstance(d["message"].get("usage"), dict):
                self.used[d["message"].get("id")] = (str(d["message"].get("model") or ""), d["message"]["usage"])
            for b in d["message"].get("content") or []:
                if b.get("type") != "tool_use":
                    continue
                if inner:                           # a specialist's own step: shown on its brief
                    if inner in self.ids:
                        self.ids[inner]["now"] = step_label(b["name"], b.get("input") or {})
                else:
                    self.note()
                    step = {"tool": b["name"], "label": step_label(b["name"], b.get("input") or {}), "state": "working"}
                    if b["name"] in ("Agent", "Task"):
                        step["model"] = (b.get("input") or {}).get("model") or ""
                    self.ids[b["id"]] = step
                    self.live["steps"].append(step)
            self.changed()
        elif kind == "user" and not inner and isinstance(d["message"].get("content"), list):
            for b in d["message"]["content"]:
                step = self.ids.get(b.get("tool_use_id")) if b.get("type") == "tool_result" else None
                if step:
                    step.update(state="failed" if b.get("is_error") else "done")
                    step.pop("now", None)
            self.changed()
        elif kind == "result":
            self.result, self.session = d, d.get("session_id") or self.session


# ---------------------------------------------------------------- conversations
LIVE, LIVE_LOCK = {}, threading.Lock()
AT_ONCE = 3


def path_of(tid: str) -> pathlib.Path:
    if not THREAD.match(tid or ""):
        raise core.Problem("there is no such conversation")
    return CHATS / f"{tid}.json"


def thread(tid: str) -> dict:
    f = path_of(tid)
    if not f.exists():
        if tid in OUTSIDE:
            return {"id": tid, "title": OUTSIDE[tid], "at": "", "messages": []}
        raise core.Problem("this conversation no longer exists")
    return json.loads(f.read_text(encoding="utf-8"))


def threads() -> list:
    out = []
    for f in CHATS.glob("*.json") if CHATS.is_dir() else []:
        try:
            t = thread(f.stem)
            out.append({"id": t["id"], "title": t["title"], "at": t["at"], "n": len(t["messages"]), "busy": busy(t)})
        except (ValueError, KeyError, core.Problem):
            continue                    # one damaged file does not hide the others
    return sorted(out, key=lambda t: t["at"], reverse=True)


def busy(t: dict) -> bool:
    """Is an answer on its way? Some are made by another program, so the file says since when."""
    return t["id"] in LIVE or (t["id"] in OUTSIDE and time.time() - t.get("busy", 0) < seconds(t["id"]))


def seconds(tid: str) -> int:
    """How long one answer may take. Work from Telegram may take as long as a job: nobody waits in front of it."""
    return JOB_SECS if tid == "orders" else CHAT_SECS


def answering(session: str) -> bool:
    """Is this Claude session a chat that is being answered right now?"""
    if any(turn.session == session for turn in list(LIVE.values())):
        return True
    t = thread("orders")
    return busy(t) and t.get("session", "") in ("", session)


def delete(tid: str) -> None:
    if tid in LIVE:
        raise core.Problem("Clipper is still answering in this conversation; stop it first")
    path_of(tid).unlink(missing_ok=True)


def save(t: dict) -> None:
    core.write_json(path_of(t["id"]), t)


def keep(tid: str, busy: float = None, **message) -> None:
    """Add a message to a conversation that more than one program writes in. busy = since when an answer is on its way, 0 = none."""
    CHATS.mkdir(parents=True, exist_ok=True)
    with (CHATS / f".{tid}.lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        t = thread(tid)
        if message:
            t["messages"].append({"at": core.stamp(), **message})
        t.update(at=core.stamp(), busy=t.get("busy", 0) if busy is None else busy)
        save(t)


def waiting() -> set:
    """Videos whose next step is Clipper's, as (video, stage)."""
    out = set()
    for d in core.VIDEOS.glob("CL-*"):
        try:
            w = core.where(d.name)
            if w["who"] == "clipper":
                out.add((w["id"], w["stage"]))
        except Exception:
            continue
    return out


def changes_waiting() -> bool:
    return any(not i["done"] and i["kind"] == "change" for i in (core.load("inbox.json").get("items") or {}).values())


def start_round(source: str) -> None:
    subprocess.Popen(["/bin/bash", str(REPO / "scripts" / "run-job.sh"), "round", source], cwd=core.ROOT,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)


def recap(messages: list) -> str:
    said = "\n\n".join(f"{'Person' if m['role'] == 'user' else 'You'}: {m['text'][:1500]}" for m in messages[-12:] if m.get("text"))
    return f"<earlier-in-this-conversation>\n{said}\n</earlier-in-this-conversation>\n\n" if said else ""


def send(tid: str, text: str, model: str = "smart", effort: str = "smart", where: str = "the dashboard chat", background: bool = True) -> tuple:
    """Put a message in a conversation and start the answer. Returns (conversation ID, Turn)."""
    text = (text or "").strip()
    if not text:
        raise core.Problem("the message is empty")
    if len(text) > MAX_TEXT:
        raise core.Problem(f"the message is too long ({MAX_TEXT:,} characters at most)")
    tid = tid or f"c-{uuid.uuid4().hex[:12]}"
    with LIVE_LOCK:
        if tid in LIVE:
            raise core.Problem("Clipper is still answering in this conversation")
        if len(LIVE) >= AT_ONCE:
            raise core.Problem(f"Clipper is already answering {AT_ONCE} messages; wait for one to finish")
        t = thread(tid) if path_of(tid).exists() or tid in OUTSIDE else {"id": tid, "title": re.sub(r"\s+", " ", text)[:60], "messages": []}
        t["messages"].append({"role": "user", "text": text, "at": core.stamp()})
        t.update(at=core.stamp(), busy=time.time())
        save(t)
        turn = LIVE[tid] = Turn(seconds(tid))
    if background:
        threading.Thread(target=answer, args=(t, turn, text, model, effort, where), daemon=True).start()
    else:
        answer(t, turn, text, model, effort, where)
    return tid, turn


def answer(t, turn, text, model, effort, where):
    last = next((m for m in reversed(t["messages"]) if m["role"] == "assistant" and m.get("model")), None)
    chosen, done, before = {}, {}, waiting()
    try:
        chosen = pick(text, model, effort, last)
        turn.changed(state="working", **chosen)
        read_only = core.paused()
        prompt = situation(where, read_only) + text
        args = lambda resume: command(chosen["model"], chosen["effort"], resume, read_only)
        done = turn.run(args(t.get("session", "")), prompt)
        if t.get("session") and "No conversation found" in done.get("raw", ""):      # Claude tidied it away: carry on from our copy
            done = turn.run(args(""), situation(where, read_only) + recap(t["messages"][:-1]) + text)
    except Exception as e:
        done = {"ok": False, "text": turn.live["text"], "kind": "error", "why": str(e) if isinstance(e, core.Problem) else f"Something went wrong ({type(e).__name__}: {e})"}
    finally:
        steps = [{k: v for k, v in s.items() if k != "now"} | ({"state": "done"} if s["state"] == "working" else {}) for s in turn.live["steps"]]
        # `pick` is why this model answered; `why` is there only when something went wrong
        t["messages"].append({"role": "assistant", "at": core.stamp(), "text": done.get("text", ""), "steps": steps,
                              **{k: v for k, v in chosen.items() if k != "why"}, "pick": chosen.get("why", ""),
                              **{k: done[k] for k in ("kind", "why", "cost", "secs") if done.get(k)}})
        t.update(at=core.stamp(), session=turn.session if done.get("kind") != "signin" else t.get("session", ""), busy=0)
        with LIVE_LOCK:
            try:
                save(t)
            finally:
                LIVE.pop(t["id"], None)
        turn.changed(state="done", ok=bool(done.get("ok")))
    try:
        if not core.paused() and waiting() - before:      # the chat left Clipper something to do: the round does it now
            start_round("chat")
    except Exception as e:
        print(f"the round did not start: {e}", file=sys.stderr)


def stop_all() -> None:
    for turn in list(LIVE.values()):
        turn.stop()


def main():
    what, rest = (sys.argv[1] if len(sys.argv) > 1 else "open"), sys.argv[2:]
    os.chdir(core.ROOT)
    if what == "login":
        args = [claude(), "mcp", "login", *rest]
    else:
        if limits.stop():
            raise core.Problem(limits.stop())
        c = job_model("open")
        args = [claude(), "--model", MODELS[c["model"]]["id"], "--effort", c["effort"], *base_args(), *rest]
    os.execve(args[0], args, env(headless=False))


if __name__ == "__main__":
    try:
        main()
    except core.Problem as e:
        sys.exit(str(e))
