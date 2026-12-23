"""Doing on this Mac what a signed-in person does on the live site: the chat, the settings, the keys and the Studio. Used by push_live.py.

Off until a person at this Mac turns it on (bash scripts/live.sh control on, with a yes in a window macOS shows).
- An order counts only with the site's signature, once, and for 90 seconds.
- What asks for a yes in a window on this Mac asks for the password on the live site instead. The page shows the same words, and the
  yes counts only for exactly those words. Approving a plan, a script or a video always asks for it here.
- A key typed on the page is locked in the browser with this program's lock, which changes at every start, so neither Vercel nor the
  store can read it.
"""
import base64
import hashlib
import hmac
import json
import pathlib
import shutil
import subprocess
import tempfile
import threading
import time

OPENSSL, FRESH, TURNED = "/usr/bin/openssl", 90, "live.json"
LOCAL = threading.local()
QUIET = {("settings", "view"), ("settings", "login-check"), ("settings", "pair-check"), ("chat", "stop")}       # nothing the page shows changes


class NeedsYes(Exception):
    def __init__(self, what, lines):
        super().__init__(what)
        self.ask = {"what": what, "lines": [x for x in lines if x],
                    "mark": hashlib.sha256(json.dumps([what, lines], ensure_ascii=False).encode()).hexdigest()}


def confirm(what, lines):
    """Takes the place of the macOS window in this program: the yes must be for exactly these words."""
    n = NeedsYes(what, lines)
    if not hmac.compare_digest(getattr(LOCAL, "yes", "").encode(), n.ask["mark"].encode()):
        raise n


class Lock:
    """The lock for keys: the page gets the open half, the other half never leaves this Mac."""

    def __init__(self):
        self.dir = self.door = None
        self.making = threading.Lock()

    def open_half(self) -> str:
        with self.making:
            if not self.door:
                self.dir = pathlib.Path(tempfile.mkdtemp(prefix="clipper-lock-"))      # only this user can open it
                subprocess.run([OPENSSL, "genrsa", "-out", str(self.dir / "key"), "3072"], check=True, capture_output=True, timeout=60)
                der = subprocess.run([OPENSSL, "rsa", "-in", str(self.dir / "key"), "-pubout", "-outform", "DER"], check=True, capture_output=True, timeout=20)
                self.door = base64.b64encode(der.stdout).decode()
            return self.door

    def read(self, parts, problem) -> str:
        sorry = problem("load the page again, then save the key once more")
        if not self.dir or not isinstance(parts, list) or not 0 < len(parts) <= 20:
            raise sorry
        out = b""
        for p in parts:
            try:
                sealed = base64.b64decode(p, validate=True)
            except (ValueError, TypeError):
                raise sorry from None
            r = subprocess.run([OPENSSL, "pkeyutl", "-decrypt", "-inkey", str(self.dir / "key"), "-pkeyopt", "rsa_padding_mode:oaep",
                                "-pkeyopt", "rsa_oaep_md:sha256"], input=sealed, capture_output=True, timeout=20)
            if r.returncode:
                raise sorry
            out += r.stdout
        return out.decode("utf-8", "replace")

    def forget(self):
        if self.dir:
            shutil.rmtree(self.dir, ignore_errors=True)
        self.dir = self.door = None


class Control:
    def __init__(self, dash, key: str):
        self.dash, self.core, self.key = dash, dash.core, key.encode()
        self.window, self.lock, self.seen = dash.settings.confirm, Lock(), {}
        self.one = threading.Lock()                 # one change to the settings or the Studio at a time
        dash.settings.confirm = confirm

    # ---- on and off
    def on(self) -> bool:
        try:
            return self.core.load(TURNED).get("control") is True
        except Exception:
            return False

    def was_on(self) -> bool:
        """It was turned on once and is off now: what was sent meanwhile has to go."""
        try:
            return self.core.load(TURNED).get("control") is False
        except Exception:
            return False

    def turn(self, on: bool) -> None:
        if on and not self.on():
            self.window("Allow control from the live site?", [
                "Whoever has the live site's password can then chat with Clipper, turn things on and off, change limits and keys, and start or drop videos.",
                "Your conversations, also those from Telegram, are then shown there too.",
                "Risky changes, and approving a script or a video, ask for the password again."])
        with self.core.change(TURNED) as d:
            d["control"] = on

    # ---- one order
    def check(self, order: dict):
        """The order itself, or None when it is not from the site, too old or already done."""
        o, sig = order.get("o"), order.get("sig")
        if not isinstance(o, str) or not isinstance(sig, str) or not hmac.compare_digest(hmac.new(self.key, o.encode(), "sha256").hexdigest().encode(), sig.encode()):
            return None
        d, now = json.loads(o), time.time()
        self.seen = {k: t for k, t in self.seen.items() if now - t < 2 * FRESH}
        if abs(now - d["at"]) > FRESH or d["id"] in self.seen:
            return None
        self.seen[d["id"]] = now
        return d

    def obey(self, d: dict) -> tuple:
        """Do it. Returns (code, answer), like the dashboard's own program."""
        if not self.on():
            return 403, {"error": "Control from the live site is off. On the Mac run: bash scripts/live.sh control on"}
        LOCAL.yes = d.get("yes") or ""
        try:
            res = self.do(d["area"], d["what"], d["body"])
            return (200, res) if res is not None else (404, {"error": "That is not possible."})
        except NeedsYes as n:
            return 428, {"confirm": n.ask, "error": "This needs your password."}
        except self.core.Problem as e:
            return 409, {"error": str(e)}
        except Exception as e:
            return 500, {"error": f"Something went wrong ({type(e).__name__})"}
        finally:
            LOCAL.yes = ""

    def do(self, area, what, body):
        dash, settings = self.dash, self.dash.settings
        if area == "chat":
            if what == "send" and self.elsewhere(body.get("id")):
                raise self.core.Problem("Clipper is still answering in this conversation")
            return dash.scrub(dash.chat_do(what, body))
        with self.one:
            if area == "studio" and what == "approve":
                ask, lines = dash.studio_desk.approve_words(body)
                confirm(ask, [*lines, *dash.studio_desk.style_words(body)])
            if area == "studio":
                return dash.scrub(dash.studio_desk.do(what, body))
            for k in ("value", "code"):
                if k in body and what in ("key", "login-code"):
                    body = {**body, k: self.lock.read(body[k], self.core.Problem)}
            pair = dict(settings.PAIR)
            try:
                res = settings.view() if what == "view" else settings.do(what, body)
            except NeedsYes:
                settings.PAIR.update(pair)          # connecting Telegram goes on after the yes
                raise
            return {**res, "lock": self.lock.open_half()} if res and "fields" in res else res

    def elsewhere(self, tid) -> bool:
        """Is the dashboard on this Mac answering in this conversation right now?"""
        engine = self.dash.engine
        if not isinstance(tid, str) or not tid or tid in engine.LIVE or not engine.path_of(tid).exists():
            return False
        return time.time() - (engine.thread(tid).get("busy") or 0) < engine.CHAT_SECS
