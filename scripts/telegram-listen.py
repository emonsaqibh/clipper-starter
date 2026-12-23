"""Clipper's Telegram listener: always on, uses no Claude itself. It takes taps and messages from the listed people,
writes approvals down, starts a round when there is something to do, and has messages answered (telegram_chat.py).

    .venv/bin/python scripts/telegram-listen.py           keep listening (launchd runs this)
    .venv/bin/python scripts/telegram-listen.py --who     set-up: show who wrote to the bot in the last day
"""
import pathlib, subprocess, sys, time

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "lib"))
import core, tg

ANSWERING = None      # the program answering messages now, if any
PAUSED = "Clipper is paused, so I can't answer now. I kept your message and will answer it when Clipper is on again."


def log(text):
    (core.OUT / "logs").mkdir(parents=True, exist_ok=True)
    with (core.OUT / "logs" / f"{core.now():%Y-%m-%d}-telegram.log").open("a", encoding="utf-8") as f:
        f.write(f"{core.stamp()} {text}\n")


def quietly(method, data):
    try:
        return tg.api(method, data)
    except core.Problem as e:
        log(f"{method}: {e}")


def respond(update, did):
    q, chat = update.get("callback_query"), core.setting("TELEGRAM_CHAT_ID")
    if q:
        quietly("answerCallbackQuery", {"callback_query_id": q["id"], "text": did.get("answer", "")[:190], "show_alert": bool(did.get("alert"))})
        if did.get("clear"):
            quietly("editMessageReplyMarkup", {"chat_id": chat, "message_id": q["message"]["message_id"]})
    if did.get("say"):
        for part in tg.pieces(did["say"]):
            quietly("sendMessage", {"chat_id": chat, "text": part})
    if did.get("ask"):
        m = quietly("sendMessage", {"chat_id": chat, "text": did["ask"]["text"], "reply_markup": {"force_reply": True}})
        if m:
            with core.change("questions.json") as d:
                d[str(m["message_id"])] = {"video": did["ask"]["video"], "stage": did["ask"]["stage"], "at": core.stamp()}
    if did.get("work") and not core.paused():
        subprocess.Popen(["/bin/bash", str(ROOT / "scripts" / "run-job.sh"), "round", "tap"], cwd=ROOT,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)


def to_chat(update, did):
    """Was this a normal message, kept in the inbox for Clipper to answer? (Not a tap, a command, or a change asked for.)"""
    if not update.get("message") or not did.get("work") or did.get("command"):
        return False
    items = core.load("inbox.json").get("items") or {}
    return bool(items) and items[max(items)]["kind"] == "message"


def answer():
    """Have open messages answered, one program at a time. Called after every look at Telegram, so none is forgotten."""
    global ANSWERING
    if core.paused() or (ANSWERING and ANSWERING.poll() is None):
        return
    if any(not i["done"] and i["kind"] == "message" for i in (core.load("inbox.json").get("items") or {}).values()):
        ANSWERING = subprocess.Popen([sys.executable, str(ROOT / "scripts" / "telegram_chat.py")], cwd=ROOT,
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)


def once(wait=50):
    offset = core.load("telegram.json").get("offset")
    for u in tg.api("getUpdates", {"offset": offset, "timeout": wait, "allowed_updates": ["message", "callback_query"]}, timeout=wait + 15):
        # Move on before acting: after a crash a tap must be given again, never counted twice.
        with core.change("telegram.json") as d:
            d["offset"] = u["update_id"] + 1
        try:
            did = tg.handle(u)
            if to_chat(u, did):             # the answer itself comes from answer()
                did = {"say": PAUSED if core.paused() else ""}
            respond(u, did)
            log(f"update {u['update_id']}: {did.get('answer') or did.get('say') or 'ignored'}".replace("\n", " ")[:200])
        except Exception as e:
            log(f"update {u['update_id']} failed: {type(e).__name__}: {e}")
    answer()
    core.OUT.mkdir(parents=True, exist_ok=True)
    (core.OUT / "telegram.alive").touch()   # the dashboard shows that Telegram is being listened to


def main():
    if "--who" in sys.argv:
        for u in tg.api("getUpdates", {"timeout": 0, "allowed_updates": ["message", "callback_query"]}):
            m = u.get("message") or {}
            if m:
                print(f"person {m['from']['id']} ({m['from'].get('first_name', '')}) · chat {m['chat']['id']} ({m['chat'].get('title') or 'private chat'})")
        return
    log("listening")
    rest = 5
    while True:
        try:
            once()
            rest = 5
        except core.Problem as e:
            log(str(e))
            time.sleep(rest)
            rest = min(300, rest * 2)


if __name__ == "__main__":
    main()
