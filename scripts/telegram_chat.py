"""The messenger: who answers people in Telegram. The listener starts this when there is a message; it stops when all of
them are answered.

It is not Clipper. It is one quick call to a small model (Haiku 5.5 with high effort, until a person chooses another), without
any tools: it gets what is true right now (scripts/facts.py) and answers from that. Work goes to Clipper as an order
(scripts/orders.py), in a program of its own, so an answer never waits for a video. How it behaves: docs/MESSENGER.md.

The listener has already checked who wrote (lib/tg.py), and only those messages are in the inbox. The answer goes back
to the same chat, also in dry run: it is a reply to the person who asked, not something Clipper sends by itself.

In Telegram: /model and /effort show or change who answers (/model haiku, /effort high), /new starts a fresh conversation.

    .venv/bin/python scripts/telegram_chat.py --try "what's waiting?"     show the answer here; sends and passes on nothing
"""
import contextlib, fcntl, json, pathlib, re, sys, threading, time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import engine
from engine import core
import facts
import orders
import tg
from orders import say

TRIES, SECS = 2, 120
SCHEMA = {"type": "object", "properties": {"reply": {"type": "string"}, "order": {"type": "string"}}, "required": ["reply", "order"], "additionalProperties": False}
MENU = {"status": "Every video and who acts next", "schedule": "When each video goes out, per platform", "ideas": "Open ideas: make or skip them", "model": "Which model answers you here", "effort": "How hard it thinks", "new": "Start a fresh conversation",
        "studio": "Video engine, voice, who posts where", "groups": "Your series", "pause": "Stop everything", "resume": "Turn Clipper on again", "help": "What you can do here"}


def open_messages() -> list:
    """Messages nobody has answered yet, oldest first. Changes asked for with a button belong to the round."""
    return [(k, v) for k, v in sorted((core.load("inbox.json").get("items") or {}).items()) if not v["done"] and v["kind"] == "message"]


def close(key, note):
    with core.change("inbox.json") as d:
        d["items"][key].update(done=True, note=note, done_at=core.stamp())


# ---------------------------------------------------------------- /commands
def menu() -> None:
    """Put the commands behind Telegram's menu button, once, and again when they change."""
    if core.load("telegram_menu.json").get("menu") == MENU:
        return
    try:
        tg.api("setMyCommands", {"commands": [{"command": k, "description": v} for k, v in MENU.items()]}, timeout=10)
        with core.change("telegram_menu.json") as d:
            d["menu"] = MENU
    except core.Problem:
        pass                                    # the commands work without the menu


def who() -> str:
    m = engine.messenger()
    return f"{engine.MODELS[m['model']]['name']}, {engine.EFFORTS[m['effort']].lower()} effort"


def about(models: bool = True, efforts: bool = True) -> str:
    out = [f"{who()} answers you here."]
    if models:
        out += ["", *[f"/model_{k} · {m['name']}: {m['note'].lower()}" for k, m in engine.MODELS.items()]]
    if efforts:
        out += ["", *[f"/effort_{k} · {name}" for k, name in engine.EFFORTS.items()]]
    return "\n".join(out + ["", "/model_default · back to Haiku 5.5 with high effort", "", "This is only who talks to you. Who makes the videos is on the dashboard's Team page."])


def choose(words: list, kind: str) -> str:
    """/model haiku, /effort high, or both at once: /model haiku high."""
    if not words:
        return about(models=kind == "model", efforts=kind == "effort")
    if words in (["default"], ["smart"]):
        engine.choose("telegram", "smart", "smart")
    else:
        now = engine.choices()["telegram"]
        model, effort = next((w for w in words if w in engine.MODELS), ""), next((w for w in words if w in engine.EFFORTS), "")
        if len(words) != bool(model) + bool(effort):
            return f"I don't know “{' '.join(words)}”.\n\n{about()}"
        engine.choose("telegram", model or now["model"], effort or now["effort"])
    return f"{who()} answers you from now on."


def command(text: str) -> str:
    """The answer to a /command, or '' when it is a normal message. /model_opus is the same as /model opus, and can be tapped."""
    word, *rest = text.strip().lower().split()
    word, *more = word.split("@")[0].split("_")
    rest = [w for w in more + rest if w]
    if word == "/new":
        engine.keep("telegram", role="note", text="New conversation")
        if not engine.busy(engine.thread("orders")) and engine.path_of("orders").exists():
            t = engine.thread("orders")         # Clipper starts afresh too
            t.pop("session", None)
            engine.save(t)
        return "New conversation. What would you like to do?"
    if word in ("/model", "/effort"):
        return choose(rest, word[1:])
    if word == "/help":
        return ("Ask me how things stand, or tell me what you want made or changed. I answer right away and pass work on to Clipper; its result comes here.\n\n"
                + "\n".join(f"/{k} · {v[0].lower()}{v[1:]}" for k, v in MENU.items() if k != "help"))
    return ""


# ---------------------------------------------------------------- answering
def conversation() -> str:
    """The last messages since /new. It is sent along every time, so there is no long session that gets dearer and dearer."""
    said = engine.thread("telegram")["messages"]
    fresh = max((i + 1 for i, m in enumerate(said) if m["role"] == "note"), default=0)
    name = lambda m: "Person" if m["role"] == "user" else "Clipper, result of work" if m.get("order") else "You"
    return "\n\n".join(f"{name(m)} ({core.nice(m['at'])}): {m['text'][:2000]}" for m in said[fresh:][-16:] if m.get("text"))


def think(text: str, name: str) -> dict:
    """Ask the messenger. Returns {reply, order, good, ...what it cost}."""
    m, before = engine.messenger(), conversation()
    args = [engine.claude(), "-p", "--output-format", "stream-json", "--verbose", "--model", engine.MODELS[m["model"]]["id"], "--effort", m["effort"],
            "--tools", "", "--strict-mcp-config", "--setting-sources", "project", "--no-session-persistence", "--json-schema", json.dumps(SCHEMA),
            "--system-prompt", (engine.REPO / "docs" / "MESSENGER.md").read_text(encoding="utf-8")]
    prompt = (f"<facts>\n{facts.gather(before[-3000:] + ' ' + text)}\n</facts>\n\n" + (f"<conversation>\n{before}\n</conversation>\n\n" if before else "")
              + f"<message from=\"{name}\">\n{text}\n</message>")
    turn = engine.Turn(SECS, counts=False)
    done = turn.run(args, prompt)
    said = (turn.result or {}).get("structured_output")
    said = said if isinstance(said, dict) else {}
    out = {**m, "good": bool(done["ok"]), "order": "", **{k: done[k] for k in ("kind", "why", "cost", "secs") if done.get(k)}}
    if not done["ok"]:
        return {**out, "reply": orders.words({"kind": done.get("kind"), "why": done.get("why")}) or "I could not answer this."}
    order = str(said.get("order") or "").strip()
    if not re.search(r"\w", order) or order.strip("\"'.() ").lower() in ("none", "null", "empty", "no order"):
        order = ""                              # a small model sometimes writes "" or none instead of leaving it empty
    return {**out, "order": order, "reply": str(said.get("reply") or "").strip() or ("I passed this on to Clipper." if order else done.get("text") or "I have no answer to that.")}


@contextlib.contextmanager
def typing():
    over = threading.Event()

    def show():
        while True:
            try:
                tg.api("sendChatAction", {"chat_id": tg.chat(), "action": "typing"}, timeout=10)
            except core.Problem:
                pass
            if over.wait(4.5):                  # Telegram shows "typing" for five seconds
                return
    t = threading.Thread(target=show, daemon=True)
    t.start()
    try:
        yield
    finally:
        over.set()
        t.join(1)


def reply(key, item) -> None:
    text, name = item["text"], item.get("from") or "An approver"
    quick = command(text) if text.startswith("/") else ""
    if quick:
        say(quick)
        return close(key, "answered")
    with core.change("inbox.json") as d:
        tries = d["items"][key]["tries"] = d["items"][key].get("tries", 0) + 1
    if tries > TRIES:                           # it failed badly twice: say so once and move on
        close(key, "gave up after two tries")
        return say(f"Sorry, I could not answer this one: “{text[:200]}”")
    engine.keep("telegram", busy=time.time())
    with typing():
        a = think(text, name)
    engine.keep("telegram", role="user", text=text)
    if a["order"]:
        orders.add(a["order"], text, name)
    close(key, "answered")                      # before it is sent: a second try must never pass the same work on twice
    engine.keep("telegram", busy=0, role="assistant", text=a["reply"], **{k: a[k] for k in ("model", "effort", "cost", "secs") if a.get(k)})
    orders.start()
    say(a["reply"])


def main():
    if sys.argv[1:2] == ["--try"]:
        return print(json.dumps(think(" ".join(sys.argv[2:]), "An approver"), ensure_ascii=False, indent=1))
    core.STATE.mkdir(parents=True, exist_ok=True)
    with (core.STATE / ".telegram-chat.lock").open("w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return                              # another one is answering; it takes this message too
        menu()
        while not core.paused() and (todo := open_messages()):
            reply(*todo[0])
    orders.start()                              # also takes up what was left when Clipper was paused


if __name__ == "__main__":
    main()
