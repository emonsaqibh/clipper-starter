"""The work people ask for in Telegram. The messenger (telegram_chat.py) puts an order here and is free again at once; this
program gives the orders to Clipper one by one, in their own conversation, and sends each result to Telegram.

Clipper briefs its team as always. Orders wait while Clipper is paused. One that was cut off, for example because the Mac
restarted, is not done twice: the person is told, and can ask again.

    .venv/bin/python scripts/orders.py        work through what is waiting (telegram_chat.py and run_job.py start this)
"""
import contextlib, fcntl, pathlib, re, subprocess, sys, threading, time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import engine
from engine import core
import send_videos
import tg

FILE, KEEP = "orders.json", 50
STATES = {"waiting": "waiting its turn", "working": "being worked on now", "done": "finished", "failed": "did not work"}
HELP = {"signin": "I can't answer yet: Clipper is not signed in to Claude, or its sign-in has run out. On the Mac, open the dashboard's Settings page and sign in under Claude.",
        "trust": "I can't answer yet: Clipper has to be opened once on the Mac. Run: bash scripts/clipper.sh, accept the question about trusting the folder, then type /exit"}


# ---------------------------------------------------------------- saying something in Telegram
def plain(text: str) -> str:
    """Telegram shows our text as it is, so leftover Markdown marks would show too."""
    text = re.sub(r"^#{1,6}\s+", "", text, flags=re.M)
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
    return re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", r"\1: \2", text)


def say(text: str) -> None:
    for part in tg.pieces(plain(text)):
        tg.api("sendMessage", {"chat_id": tg.chat(), "text": part, "link_preview_options": {"is_disabled": True}})


def words(m: dict) -> str:
    """What a finished answer says to a person, also when it went wrong."""
    return HELP.get(m.get("kind")) or "\n\n".join(x for x in (m.get("text"), m.get("why")) if x)


# ---------------------------------------------------------------- the list of orders
def all_() -> dict:
    return core.load(FILE).get("items") or {}


def waiting() -> list:
    return [k for k, o in sorted(all_().items()) if o["state"] == "waiting"]


def recent(n: int = 8) -> list:
    """What is open, and the last few that are finished."""
    every = [{"id": k, **o} for k, o in sorted(all_().items())]
    return [o for o in every if o["state"] in ("waiting", "working")] + [o for o in every if o["state"] in ("done", "failed")][-n:]


def add(order: str, said: str, who: str) -> str:
    """Keep an order: what to do, and the person's own words."""
    with core.change(FILE) as d:
        n = int(d.get("next", 1))
        key, items = f"W{n:05d}", d.setdefault("items", {})
        items[key] = {"order": order, "said": said, "from": who, "at": core.stamp(), "state": "waiting"}
        d["next"] = n + 1
        for old in [k for k, o in sorted(items.items()) if o["state"] in ("done", "failed")][:-KEEP]:
            del items[old]
    return key


def note(key: str, **new) -> None:
    with core.change(FILE) as d:
        d["items"][key].update(new)


def start() -> None:
    """Have the open orders worked on, without waiting for it. Does nothing when there are none."""
    if any(o["state"] in ("waiting", "working") for o in all_().values()) and not core.paused():
        subprocess.Popen([sys.executable, str(pathlib.Path(__file__).resolve())], cwd=core.ROOT,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)


# ---------------------------------------------------------------- doing them
@contextlib.contextmanager
def watching(key: str):
    """Write down which step Clipper is at, so the messenger can say it."""
    over = threading.Event()

    def look():
        last = ""
        while not over.wait(3):
            turn = engine.LIVE.get("orders")
            step = next((s for s in reversed(turn.live["steps"]) if s.get("label")), None) if turn else None
            label = f"{step['label']}{' · ' + step['now'] if step.get('now') else ''}" if step else ""
            if label and label != last:
                note(key, now=label)
                last = label
    t = threading.Thread(target=look, daemon=True)
    t.start()
    try:
        yield
    finally:
        over.set()
        t.join()


def tell(key: str, o: dict, text: str, **about) -> None:
    """The result, with what it is about: other things may have been said since it was asked."""
    said = re.sub(r"\s+", " ", o["said"])
    text = f"↩️ “{said[:80]}{'…' if len(said) > 80 else ''}”\n\n{text}"
    engine.keep("telegram", role="assistant", text=text, order=key, **about)
    for rest in (5, 30, 0):
        try:
            return say(text)
        except core.Problem:                    # it stays in the conversation, so the messenger still knows it
            time.sleep(rest)


def do(key: str) -> None:
    o = all_()[key]
    note(key, state="working", began=core.stamp())
    c = engine.choices()["jobs"]
    prompt = f"{o['from']} asked for this in Telegram. Their exact words:\n“{o['said']}”\n\nWhat the messenger understood, with what was said before:\n{o['order']}"
    m, about = {}, {}
    try:
        with watching(key):
            engine.send("orders", prompt, c["model"], c["effort"], "Telegram, passed on by the messenger. Do the work, then answer in plain text, short. "
                        "Your answer is sent to the person. A round may be running too: look at a video again before you change it", background=False)
        m = engine.thread("orders")["messages"][-1]
        about = {k: m[k] for k in ("model", "effort", "secs") if m.get(k)}
        text, good = words(m) or "This is finished, but Clipper said nothing about it.", not m.get("why")
    except core.Problem as e:
        text, good = f"This did not work: {e}", False
    note(key, state="done" if good else "failed", answer=text[:3000], done_at=core.stamp(), now="")
    tell(key, o, text, **about)


def cut_off() -> None:
    """Orders that were being worked on when the program stopped. Called only while holding the lock, so nobody is on them."""
    for key, o in sorted(all_().items()):
        if o["state"] == "working":
            text = "I was cut off while I was working on this, so it may be half done. Ask me how it stands, or ask for it again."
            note(key, state="failed", answer=text, done_at=core.stamp(), now="")
            tell(key, o, text)


def main():
    core.STATE.mkdir(parents=True, exist_ok=True)
    while not core.paused():
        with (core.STATE / ".orders.lock").open("w") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return                          # another one is at work; it takes these too
            cut_off()
            began = time.time()
            while not core.paused() and (todo := waiting()):
                do(todo[0])
            send_videos.send_new(began)         # a draft made along the way
        if not waiting():                       # looked at after the lock is free: an order may have come in just then
            return


if __name__ == "__main__":
    main()
