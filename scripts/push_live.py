#!/usr/bin/env python3
"""Connects the live site to this Mac: sends what changed, and does what a signed-in person asks for there (live_control.py).

    .venv/bin/python scripts/push_live.py          # runs until Control-C; bash scripts/live.sh on keeps it running
    .venv/bin/python scripts/push_live.py once     # send everything once
    .venv/bin/python scripts/push_live.py control on | off

It reads the same data as the dashboard, which does not have to be open. Email addresses are taken out first. Keys and video files are
never sent, conversations only while control is on. While somebody has the site open, a change is sent within about two seconds;
otherwise every twenty. The free store takes 500,000 commands a month, so there is a limit a day as well.
"""
import base64
import gzip
import http.client
import importlib.util
import json
import os
import pathlib
import signal
import sys
import threading
import time
import urllib.parse

ROOT = pathlib.Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("dashboard", ROOT / "dashboard" / "server.py")
dash = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dash)
core, desk = dash.core, dash.studio_desk
import live_control  # noqa: E402  (dashboard/server.py made scripts/ importable)

SITE = core.setting("CLIPPER_LIVE_SITE").rstrip("/")   # your own address, from clipper.env
WATCHED, ALONE, SAVING = 2, 20, 120              # seconds between two sendings: somebody looks, nobody does, the day's share is used
BEAT, BEAT_ALONE, DESK_EVERY, ALL_AGAIN = 60, 300, 10, 3600
PEEK = 25                                       # how often to ask whether somebody opened the page, when nobody had
DAILY = 6000                                    # commands a day at full speed
TEXT, TEXT_SAVING, STILL = 0.5, 4, 10           # a chat answer being written: seconds between two pieces, and a sign that it goes on
MINE = [*dash.CODE, pathlib.Path(__file__).resolve(), pathlib.Path(live_control.__file__).resolve()]
CONTROL = None


class Refused(Exception):
    """The site does not know this Mac's key."""


def pack(text: bytes) -> str:
    return base64.b64encode(gzip.compress(text, 6, mtime=0)).decode()


def dump(o) -> bytes:
    return json.dumps(o, separators=(",", ":"), ensure_ascii=False, default=str).encode()


def quick() -> dict:
    """{part: (version, bytes)} of what the stream and the tables show."""
    body = dash.current()
    with dash.LOCK:
        lists = dict(dash.LISTS)
    return {"snapshot": (dash._version(dash.SIG_RE.sub(b"", body).decode()), body), **{k: (v["v"], dump(v)) for k, v in lists.items()}}


def slow() -> dict:
    """The Studio, Analytics and every video. The film itself stays on this Mac."""
    out = {"studio": desk.home(), "analytics": desk.analytics(), "videos": {}}
    for v in core.all_videos():
        try:
            out["videos"][v["id"]] = {**desk.one(v["id"]), "file": False}
        except Exception:
            continue                            # one damaged video never stops the rest; the snapshot reports it
    out = {k: dash.scrub(v) for k, v in out.items()}
    return {k: (dash._version({x: y for x, y in v.items() if x != "now"}), dump(v)) for k, v in out.items()}


def chats() -> dict:
    """The conversations, as the chat page wants them."""
    home, all_ = dash.chat_home(), {}
    for t in home["threads"]:
        try:
            all_[t["id"]] = {**dash.chat_thread(t["id"]), "live": None}
        except (core.Problem, ValueError, KeyError):
            continue                            # deleted just now
    return {k: (dash._version(v), dump(v)) for k, v in (("chat", home), ("threads", all_))}


class Site:
    """One connection that stays open, so a change does not wait for a new one. Each thread uses its own."""

    def __init__(self, address, key):
        u = urllib.parse.urlsplit(address)
        if u.scheme != "https" and u.hostname != "127.0.0.1":
            raise core.Problem("the live site must have an https address")
        self.kind = http.client.HTTPSConnection if u.scheme == "https" else http.client.HTTPConnection
        self.host, self.key, self.line = u.netloc, key, None

    def post(self, data: dict, path="/api/push") -> dict:
        return self.ask("POST", path, dump(data))

    def ask(self, method, path, body=None) -> dict:
        for last in (False, True):
            fresh = self.line is None
            try:
                self.line = self.line or self.kind(self.host, timeout=20)
                self.line.request(method, path, body, {"Content-Type": "application/json", "Authorization": "Bearer " + self.key})
                r = self.line.getresponse()
                text = r.read()
                break
            except (OSError, http.client.HTTPException):
                self.close()
                if last or fresh:
                    raise
        if r.status == 401:
            raise Refused
        if 300 <= r.status < 400:               # never followed: the key goes only to the address written here
            self.close()
            raise OSError(f"the live site moved to {r.getheader('Location', 'another address')[:80]}; change CLIPPER_LIVE_SITE in clipper.env")
        if r.status != 200:
            self.close()
            raise OSError(f"the live site answered {r.status}")
        return json.loads(text)

    def orders(self):
        """The open line: every order from the page, until the line ends."""
        line = self.kind(self.host, timeout=40)     # the site says something every 15 seconds
        try:
            line.request("GET", "/api/orders", headers={"Authorization": "Bearer " + self.key})
            r = line.getresponse()
            if r.status != 200:
                raise OSError(f"the live site answered {r.status}")
            while text := r.readline():
                if text.startswith(b"data: "):
                    yield json.loads(text[6:])
        finally:
            line.close()

    def close(self):
        if self.line:
            self.line.close()
        self.line = None


class Pusher:
    def __init__(self, site, control=None):
        self.site, self.control, self.sent, self.extra, self.v = site, control, {}, {}, {}
        self.desk_at = self.beat_at = self.all_at = self.peek_at = self.day = self.used = 0
        self.watched, self.one = False, threading.RLock()

    def count(self, n, t=None):
        day = int((t or time.time()) // 86400)
        if self.day != day:
            self.day, self.used = day, 0
        self.used += n

    @property
    def saving(self):
        return self.used >= DAILY

    def step(self, t: float, at_once=False) -> bool:
        """Send what changed, or a sign of life when nothing did. True when something was sent."""
        with self.one:
            if t - self.all_at > ALL_AGAIN:
                self.sent, self.all_at = {}, t      # now and then everything, in case the store lost something
            if at_once:
                dash.CACHE["t"] = 0
            if at_once or t - self.desk_at >= DESK_EVERY:
                self.extra, self.desk_at = slow(), t
            c = self.control
            talk = chats() if c and c.on() else {k: ("off", b"null") for k in ("chat", "threads")} if c and c.was_on() else {}
            parts = {**quick(), **self.extra, **talk}
            new = {k: p for k, p in parts.items() if self.sent.get(k) != p[0]}
            self.count(0, t)
            beat = BEAT if self.watched else BEAT_ALONE
            gap = SAVING if self.saving else WATCHED if self.watched else ALONE
            if t - self.beat_at < (gap if new else max(gap, beat)) and not (at_once and new):
                return False
            v = {k: p[0] for k, p in parts.items()}
            out = self.site.post({"meta": {"at": t, "next": max(gap, beat), "v": v}, "set": {k: pack(p[1]) for k, p in new.items()}})
            self.sent.update({k: p[0] for k, p in new.items()})
            self.count(3, t)
            self.v, self.beat_at, self.peek_at = v, t, t
            self.watched = bool(out.get("watched"))
            return True

    def peek(self, t: float) -> None:
        """Nobody looked last time: did somebody open the page since?"""
        if self.watched or t - self.peek_at < PEEK:
            return
        self.peek_at = t
        self.count(1, t)
        try:
            with self.one:
                self.watched = bool(self.site.ask("GET", "/api/orders?peek=1").get("watched"))
        except OSError:
            pass                                    # step() reports it when the site stays away


class Ears(threading.Thread):
    """Listens for orders while somebody has the page open, and does each in a thread of its own."""

    def __init__(self, pusher, address, key):
        super().__init__(daemon=True)
        self.p, self.address, self.key = pusher, address, key

    def run(self):
        while True:
            if not self.p.watched:
                time.sleep(0.5)
                continue
            try:
                for order in Site(self.address, self.key).orders():
                    threading.Thread(target=self.one, args=(order,), daemon=True).start()
            except Exception:
                time.sleep(3)                       # the site is away for a moment

    def one(self, order):
        site, c = Site(self.address, self.key), self.p.control
        try:
            d = c.check(order)
            if not d:
                return
            what = (d["area"], d["what"])
            code, data = c.obey(d)
            v = None
            if code == 200 and what not in live_control.QUIET:
                try:
                    self.p.step(time.time(), at_once=True)      # the page reads the new data right after the answer
                    v = self.p.v
                except Exception:
                    pass                            # the change is made; the page gets the data with the next sending
            self.p.count(6)
            site.post({"reply": {"id": d["id"], "code": code, "data": {"answer": data, "v": v}}}, "/api/say")
            if code == 200 and what == ("chat", "send"):
                self.follow(data["id"], site)
        except Exception as e:
            print(f"{core.stamp()} An order from the live site was not answered: {type(e).__name__}", flush=True)
        finally:
            site.close()

    def follow(self, tid, site):
        """Send a chat answer while it is being written."""
        turn, version, missed = dash.engine.LIVE.get(tid), -1, 0
        while turn:
            version, now = turn.wait(version, STILL)
            if now["state"] == "done":
                break
            try:
                self.p.count(1)
                site.post({"live": {"id": tid, "turn": dash.scrub(now)}}, "/api/say")
                missed = 0
            except Exception:
                missed += 1
                if missed > 20:
                    return
            time.sleep(TEXT_SAVING if self.p.saving else TEXT)
        for _ in range(3):
            try:
                self.p.step(time.time(), at_once=True)
                site.post({"live": {"id": tid, "turn": {"state": "done"}, "v": self.p.v}}, "/api/say")
                return
            except Exception:
                time.sleep(2)


def again(first) -> None:
    """Start again with the new code once it has changed, reads correctly and nobody is being answered."""
    if dash.times(MINE) == first or dash.engine.LIVE:
        return
    time.sleep(2)
    try:
        for f in MINE:
            compile(f.read_text(encoding="utf-8"), str(f), "exec")
    except (SyntaxError, ValueError, OSError):
        return
    if not dash.engine.LIVE:
        CONTROL.lock.forget()
        os.execv(sys.executable, [sys.executable, *sys.argv])


def main():
    global CONTROL
    key, what = core.secret("live"), sys.argv[1:]
    if not key:
        sys.exit("The live site is not set up on this Mac. Run: bash scripts/live.sh setup")
    if not SITE.startswith("https://"):
        sys.exit("Fill in CLIPPER_LIVE_SITE in clipper.env: the https address of your live site")
    CONTROL = live_control.Control(dash, key)
    if what[:1] == ["control"]:
        if what[1:] in (["on"], ["off"]):
            CONTROL.turn(what[1] == "on")
        return print(f"Control from the live site is {'on' if CONTROL.on() else 'off'}.")
    p, first, wait, said = Pusher(Site(SITE, key), CONTROL), dash.times(MINE), 0, ""
    if what == ["once"]:
        p.step(time.time())
        return print("Sent.")
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    Ears(p, SITE, key).start()
    print(f"Sending changes to {SITE}", flush=True)
    while True:
        try:
            p.step(time.time())
            p.peek(time.time())
            wait, problem = 0, ""
        except Refused:
            wait, problem = 60, "The live site refused this Mac's key. Run: bash scripts/live.sh setup"
        except Exception as e:
            wait, problem = min(60, max(3, wait * 2)), f"Could not send: {type(e).__name__}: {e}"
        if problem != said:
            print(f"{core.stamp()} {problem or 'Sending again.'}", flush=True)
            said = problem
        time.sleep(wait or WATCHED)             # looking for changes on this Mac costs nothing
        again(first)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
    except (core.Problem, Refused, OSError) as e:
        sys.exit(str(e) or "The live site refused this Mac's key. Run: bash scripts/live.sh setup")
    finally:
        dash.engine.stop_all()                  # an answer never carries on with nobody there to read it
        dash.settings.login_stop()
        if CONTROL:
            CONTROL.lock.forget()
