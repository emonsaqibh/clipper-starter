"""The Settings page: how Clipper signs in to Claude, its keys, its limits, and connecting Telegram. Used by dashboard/server.py.

Only a person may change these. The page is local, but so are other programs, so nothing is saved until someone at this Mac
presses the button in a window macOS itself shows (`confirm`). Making Clipper more careful (pause, dry run) needs no window.
Keys go straight to the Keychain through scripts/secret.sh. They are never sent back to the page, logged or shown.
"""
import fcntl, json, os, pathlib, re, secrets, subprocess, tempfile, threading, time, urllib.request

import core
import engine
import limits
import send_videos
import switches
import tg

REPO = pathlib.Path(__file__).resolve().parents[1]
KEYS = {"claude": "Claude token (from claude setup-token)", "anthropic": "Claude API key", "telegram": "Telegram bot", "voice": "ElevenLabs",
        "buffer": "Buffer", "youtube": "YouTube Data API", "meta": "Meta Page token", "mailbox": "Mailbox password"}
USD, COUNT = r"|\d{1,5}(\.\d{1,2})?", r"|\d{1,4}"
# what may be changed here: name in clipper.env -> (what a person reads, what is allowed)
FIELDS = {"CLIPPER_CLAUDE": ("Claude is paid by", r"subscription|api"),
          "CLIPPER_CLAUDE_RUN_USD": ("Claude, most for one run ($)", USD), "CLIPPER_CLAUDE_DAY_USD": ("Claude, limit a day ($)", USD),
          "CLIPPER_CLAUDE_MONTH_USD": ("Claude, limit a month ($)", USD), "CLIPPER_CLAUDE_RUNS_PER_DAY": ("Claude, runs a day", COUNT),
          "CLIPPER_MONTHLY_USD": ("Voice, budget a month ($)", USD), "CLIPPER_CLIPS_PER_DAY": ("AI clips a day", COUNT),
          "CLIPPER_VOICE_USD_PER_1000": ("ElevenLabs price for 1,000 letters ($)", USD),
          "CLIPPER_VOICE_BN": ("ElevenLabs voice, Bangla", r"[A-Za-z0-9]{0,40}"), "CLIPPER_VOICE_EN": ("ElevenLabs voice, English", r"[A-Za-z0-9]{0,40}"),
          "META_PAGE_ID": ("Facebook Page number", r"\d{0,25}")}
ASKING = threading.Lock()


# ---------------------------------------------------------------- a person says yes
def confirm(what: str, lines: list) -> None:
    """Ask in a macOS window. Anything but a press on Save, also no answer in two minutes, means no."""
    script = ('on run argv\nactivate\ndisplay dialog (item 1 of argv) with title "Clipper settings" buttons {"Cancel", "Save"} '
              'default button "Cancel" with icon caution giving up after 120\nend run')
    if not ASKING.acquire(blocking=False):
        raise core.Problem("another change is waiting for an answer in a window on this Mac")
    try:
        r = subprocess.run(["/usr/bin/osascript", "-e", script, "\n".join([what, "", *lines])[:1500]], capture_output=True, text=True, timeout=150)
        if r.returncode or "button returned:Save" not in r.stdout or "gave up:true" in r.stdout:
            raise core.Problem("not changed: nobody pressed Save in the window")
    except (OSError, subprocess.TimeoutExpired):
        raise core.Problem("not changed: the window could not be shown on this Mac") from None
    finally:
        ASKING.release()


# ---------------------------------------------------------------- clipper.env
def put_env(new: dict) -> None:
    """Change values in clipper.env and leave its comments and order as they are."""
    f = core.ROOT / "clipper.env"
    core.STATE.mkdir(parents=True, exist_ok=True)
    with (core.STATE / ".settings.lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        lines, left = f.read_text(encoding="utf-8").splitlines() if f.exists() else [], dict(new)
        for i, line in enumerate(lines):
            k = line.split("=", 1)[0].strip()
            if "=" in line and k in new and not line.lstrip().startswith("#"):
                note = re.search(r"\s+#.*$|(?<==)#.*$", line)
                lines[i] = f"{k}={new[k]}" + (f"   {note.group(0).strip()}" if note else "")
                left.pop(k, None)
        lines += [f"{k}={v}" for k, v in left.items()]
        part = f.with_name(".clipper.env.new")
        part.touch(mode=0o600)
        part.write_text("\n".join(lines) + "\n", encoding="utf-8")
        os.chmod(part, f.stat().st_mode & 0o777 if f.exists() else 0o600)
        os.replace(part, f)


def save(new: dict) -> None:
    say = lambda k, v: {"api": "an API key", "subscription": "the Claude subscription"}.get(v, v) or ("no limit" if k in limits.CAPS.values() else "empty")
    new = {k: str(v).strip() for k, v in new.items()}
    for k, v in new.items():
        if k not in FIELDS or not re.fullmatch(FIELDS[k][1], v):
            raise core.Problem(f"{FIELDS[k][0]}: {v[:40]!r} is not possible" if k in FIELDS else "this cannot be changed here")
    new = {k: v for k, v in new.items() if v != core.setting(k)}
    if not new:
        return
    month = new.get(limits.CAPS["month"], core.setting(limits.CAPS["month"]))
    if new.get("CLIPPER_CLAUDE", core.setting("CLIPPER_CLAUDE")) == "api":
        if not month:
            raise core.Problem("with an API key every run costs real money, so set a monthly limit for Claude too")
        if not core.secret("anthropic"):
            raise core.Problem("save a Claude API key first")
    confirm("Change these settings?", [f"{FIELDS[k][0]}: {say(k, core.setting(k))} → {say(k, v)}" for k, v in new.items()])
    put_env(new)


# ---------------------------------------------------------------- keys
def keep(name: str, value: str) -> None:
    r = subprocess.run(["/bin/bash", str(REPO / "scripts" / "secret.sh"), name], input=value + "\n", capture_output=True, text=True, timeout=30)
    if r.returncode:
        raise core.Problem("the Keychain did not save it; unlock this Mac's login Keychain and try again")


def save_key(name: str, value: str) -> dict:
    value, out = value.strip(), {}
    if name not in KEYS or not re.fullmatch(r"[\x21-\x7e]{8,1000}", value):
        raise core.Problem("that does not look like a key")
    if name == "telegram":
        out["bot"] = _bot(value)
    elif name == "anthropic" and not value.startswith("sk-ant-api"):
        raise core.Problem("a Claude API key starts with sk-ant-api; make one at platform.claude.com")
    elif name == "claude" and not value.startswith("sk-ant-oat"):
        raise core.Problem("this is not a token from claude setup-token")
    confirm(f"Save this key for {KEYS[name]}?", [f"Bot: @{out['bot']}" if out else "", "It replaces an older one, if there is any."])
    keep(name, value)
    return out


def drop_key(name: str) -> None:
    if name not in KEYS:
        raise core.Problem("there is no such key")
    confirm(f"Remove the key for {KEYS[name]}?", ["What needs it stops working."])
    subprocess.run(["/usr/bin/security", "delete-generic-password", "-s", f"clipper-{name}", "-a", "clipper"], capture_output=True, timeout=20)


def _bot(token: str) -> str:
    """The bot this token belongs to. The address holds the token, so errors never show it."""
    if not re.fullmatch(r"\d{5,15}:[A-Za-z0-9_-]{30,60}", token):
        raise core.Problem("a bot token looks like 123456789:AAE...; copy all of it from BotFather")
    try:
        with urllib.request.urlopen(f"{tg.BASE}/bot{token}/getMe", timeout=20) as r:
            return json.load(r)["result"]["username"]
    except Exception:
        raise core.Problem("Telegram does not know this token; copy it again from BotFather") from None


# ---------------------------------------------------------------- signing in to Claude with the subscription
LOGIN, SIGNED = {}, {"t": 0, "in": False}


def signed_in(fresh: bool = False) -> bool:
    """Is Clipper's own Claude home signed in? (A saved token counts by itself.)"""
    if fresh or time.time() - SIGNED["t"] > 30:
        try:
            r = subprocess.run([engine.claude(), "auth", "status"], capture_output=True, text=True, timeout=20, env=_home(), cwd=core.ROOT)
            SIGNED["in"] = r.returncode == 0 and bool(json.loads(r.stdout).get("loggedIn"))
        except (OSError, ValueError, AttributeError, subprocess.TimeoutExpired, core.Problem):
            SIGNED["in"] = False
        SIGNED["t"] = time.time()
    return SIGNED["in"]


def _home() -> dict:
    e = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "ANTHROPIC"))}
    return {**e, "PATH": engine.search_path(), "CLAUDE_CONFIG_DIR": str(core.ROOT / ".claude-home")}


def login_start() -> None:
    """Claude Code's own sign-in: it opens the browser, where the person is usually signed in already and only agrees."""
    login_stop()
    out = tempfile.TemporaryFile("w+")
    LOGIN.update(out=out, until=time.time() + 600, proc=subprocess.Popen([engine.claude(), "auth", "login", "--claudeai"], stdin=subprocess.PIPE, stdout=out,
                                                                        stderr=subprocess.STDOUT, text=True, env=_home(), cwd=core.ROOT))


def login_stop() -> None:
    p = LOGIN.get("proc")
    if p and p.poll() is None:
        p.terminate()
    LOGIN.clear()


def login_code(code: str) -> None:
    p = LOGIN.get("proc")
    if not p or p.poll() is not None or not re.fullmatch(r"[\x21-\x7e]{6,2000}", code.strip()):
        raise core.Problem("start the sign-in again, then paste the code")
    p.stdin.write(code.strip() + "\n")
    p.stdin.flush()


def login_view() -> dict:
    p = LOGIN.get("proc")
    if not p:
        return {"state": ""}
    if p.poll() is not None:
        ok = signed_in(True)
        login_stop()
        return {"state": "done" if ok else "failed"}
    if time.time() > LOGIN["until"]:
        login_stop()
        return {"state": "failed"}
    LOGIN["out"].seek(0)
    url = re.search(r"https://[^\s\x1b]+", LOGIN["out"].read())
    return {"state": "waiting", "url": url.group(0) if url else ""}


# ---------------------------------------------------------------- connecting a person's Telegram
PAIR = {}


def listening() -> bool:
    alive = core.OUT / "telegram.alive"
    return alive.exists() and time.time() - alive.stat().st_mtime < 150


def pair_start() -> dict:
    """A link with a one-time code. Whoever opens it from this page is the person to connect; nobody else knows the code."""
    if listening():
        raise core.Problem("turn the background programs off first: they are reading this bot's messages now")
    bot = tg.api("getMe", timeout=20)["username"]
    PAIR.clear()
    PAIR.update(code=secrets.token_urlsafe(12), until=time.time() + 900, bot=bot)
    return {"link": f"https://t.me/{bot}?start={PAIR['code']}", "bot": bot}


def pair_check() -> dict:
    if not PAIR or time.time() > PAIR["until"]:
        PAIR.clear()
        return {"state": "over"}
    for u in tg.api("getUpdates", {"timeout": 0, "allowed_updates": ["message", "callback_query"]}, timeout=20):
        m = u.get("message") or {}
        who, where = m.get("from") or {}, m.get("chat") or {}
        if PAIR and secrets.compare_digest(str(m.get("text") or "").encode(), f"/start {PAIR['code']}".encode()) and where.get("type") == "private":
            bot = PAIR["bot"]
            PAIR.clear()
            name = str(who.get("first_name") or "")[:60] + (f" (@{who['username']})" if who.get("username") else "")
            confirm("Connect this Telegram account to Clipper?", [name, "", "This person can approve scripts and videos, change the studio and pause Clipper. They replace whoever was connected before."])
            put_env({"TELEGRAM_CHAT_ID": str(where["id"]), "TELEGRAM_APPROVER_IDS": str(who["id"])})
            with core.change("telegram.json") as d:
                d["offset"] = u["update_id"] + 1
            tg.api("sendMessage", {"chat_id": where["id"], "text": "Connected. Write to me as you would to a colleague.\n\n/status · every video and who acts next\n"
                                   "/studio · video engine, voice, who posts where\n/groups · your series\n/pause and /resume"})
            return {"state": "done", "name": name}
    return {"state": "waiting"}


# ---------------------------------------------------------------- on, off and the background programs
def background() -> bool:
    r = subprocess.run(["/bin/bash", str(REPO / "scripts" / "schedules.sh"), "status"], capture_output=True, text=True, timeout=20)
    return "on:  listen" in r.stdout


def turn(what: str, on: bool) -> None:
    if what == "paused":
        f = core.ROOT / "PAUSED"
        if on:
            f.write_text(f"paused on the Settings page at {core.stamp()}\n", encoding="utf-8")
        elif f.exists():
            confirm("Turn Clipper on?", ["It starts working on ideas and videos."] + (["It stays in dry run: nothing is posted or paid for."] if core.dry() else ["Dry run is off: approved videos are really posted."]))
            f.unlink(missing_ok=True)
    elif what == "dry":
        if on:
            put_env({"CLIPPER_DRY_RUN": "1"})
        elif core.dry():
            confirm("Turn dry run off?", ["From now on Clipper really sends messages, pays for voices and schedules approved videos."])
            put_env({"CLIPPER_DRY_RUN": "0"})
    elif what == "drafts":
        if on and not send_videos.on():
            confirm("Send drafts to Telegram?", ["Every finished draft goes to your Telegram chat by itself, so you can watch it there."])
        put_env({"CLIPPER_SEND_DRAFTS": "1" if on else "0"})
    elif what == "background":
        if on:
            if not core.setting("TELEGRAM_CHAT_ID"):
                raise core.Problem("connect your Telegram first")
            confirm("Keep Clipper running in the background?", ["It listens to Telegram all the time, looks for work every 30 minutes and for ideas at 10 AM, also after a restart."])
        r = subprocess.run(["/bin/bash", str(REPO / "scripts" / "schedules.sh"), "on" if on else "off"], capture_output=True, text=True, timeout=60)
        if r.returncode:
            raise core.Problem("the background programs could not be changed")
    else:
        raise core.Problem("there is no such switch")


def choose(key: str, value: str) -> None:
    s = switches.all_().get(key)
    if not s or value not in s["options"]:
        raise core.Problem("that is not a choice")
    # a platform posts only when it is also in CLIPPER_PLATFORMS, so turning it on adds it there: "on" must mean on
    add = key in core.PLATFORMS and value != "off" and key not in [p.lower() for p in core.items("CLIPPER_PLATFORMS")]
    if value != switches.get(key) or add:
        was = "Off" if add else s["options"][switches.get(key)]
        confirm("Change the studio?", [f"{s['label']}: {was} → {s['options'][value]}"])
        if add:
            put_env({"CLIPPER_PLATFORMS": ",".join([*core.items("CLIPPER_PLATFORMS"), key])})
        switches.choose(key, value)


# ---------------------------------------------------------------- what the page sees and does
def view() -> dict:
    every = switches.all_()
    return {"fields": {k: core.setting(k) for k in FIELDS}, "keys": [{"name": k, "label": v, "saved": bool(core.secret(k))} for k, v in KEYS.items()],
            "claude": {"mode": limits.billing(), "signed_in": signed_in(), "login": login_view()},
            "spent": {**limits.spent(), "stop": limits.stop(), "run_cap": limits.cap("run"), "voice": core.spent(), "month_name": f"{core.now():%B}"},
            "telegram": {"connected": bool(core.setting("TELEGRAM_CHAT_ID") and core.items("TELEGRAM_APPROVER_IDS")), "listening": listening()},
            "paused": core.paused(), "dry": core.dry(), "background": background(), "drafts": send_videos.on(),
            "switches": [{"key": k, "label": s["label"], "options": s["options"], "now": switches.get(k), "warning": switches.warning(k)} for k, s in every.items()]}


def do(what: str, p: dict):
    s = lambda k: p[k] if isinstance(p.get(k), str) else ""
    if what == "save" and isinstance(p.get("fields"), dict):
        save(p["fields"])
    elif what == "key":
        return {**save_key(s("name"), s("value")), **view()}
    elif what == "drop-key":
        drop_key(s("name"))
    elif what == "turn" and isinstance(p.get("on"), bool):
        turn(s("what"), p["on"])
    elif what == "switch":
        choose(s("key"), s("value"))
    elif what == "login":
        login_start()
    elif what == "login-code":
        login_code(s("code"))
    elif what == "login-check":
        return login_view()
    elif what == "login-stop":
        login_stop()
    elif what == "pair":
        return pair_start()
    elif what == "pair-check":
        return pair_check()
    else:
        return None
    return view()
