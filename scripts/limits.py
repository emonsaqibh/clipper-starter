"""What Claude may cost: a cap per run, per day and per month, and how many runs a day. Checked before every run Clipper starts.

Every run reports its cost when it ends and is written down in state/claude_spend.json. On a Claude subscription that is what the
same work would cost on the API, so the caps protect the plan's usage; with an API key it is real money, so a monthly cap is needed.
An empty cap = no cap. 0, or something unreadable, = nothing may run. Sessions a person opens in the terminal are not counted.
"""
import core
import tg

FILE = "claude_spend.json"
CAPS = {"run": "CLIPPER_CLAUDE_RUN_USD", "day": "CLIPPER_CLAUDE_DAY_USD", "month": "CLIPPER_CLAUDE_MONTH_USD", "runs": "CLIPPER_CLAUDE_RUNS_PER_DAY"}
API_RUN_USD = 3.0      # with an API key, one run never costs more than this unless a person chose another cap


def billing() -> str:
    return "api" if core.setting("CLIPPER_CLAUDE") == "api" else "subscription"


def cap(which: str):
    if not core.setting(CAPS[which]):
        return API_RUN_USD if which == "run" and billing() == "api" else None
    return core.number(CAPS[which])


def spent() -> dict:
    m = core.load(FILE).get(f"{core.now():%Y-%m}") or {}
    day = (m.get("days") or {}).get(f"{core.now():%Y-%m-%d}") or {}
    return {"day": day.get("usd", 0.0), "runs": day.get("runs", 0), "month": m.get("usd", 0.0)}


def stop() -> str:
    """Why nothing may start now, or ''."""
    if billing() == "api" and cap("month") is None:
        return "Claude runs on an API key, so set a monthly limit on the Settings page first."
    s = spent()
    for which, words in (("day", "today's"), ("month", "this month's")):
        c = cap(which)
        if c is not None and s[which] >= c:
            return f"{words.capitalize()} limit for Claude is reached (${s[which]:.2f} of ${c:.2f}). You can change it on the Settings page."
    c = cap("runs")
    if c is not None and s["runs"] >= c:
        return f"Today's number of Claude runs is reached ({int(c)}). You can change it on the Settings page."
    if cap("run") == 0:
        return "The limit for one run is 0, so nothing may start. You can change it on the Settings page."
    return ""


def allowance():
    """The most the next run may cost, or None."""
    s = spent()
    left = [c for c in (cap("run"), *(cap(w) - s[w] for w in ("day", "month") if cap(w) is not None)) if c is not None]
    return max(0.01, min(left)) if left else None


def add(usd: float, run: bool = True) -> None:
    """Write down what a run cost, and tell the approver once when 80% and 100% of a limit are reached."""
    month, day, news = f"{core.now():%Y-%m}", f"{core.now():%Y-%m-%d}", []
    with core.change(FILE) as d:
        m = d.setdefault(month, {"usd": 0.0, "days": {}, "told": []})
        t = m["days"].setdefault(day, {"usd": 0.0, "runs": 0})
        m["usd"], t["usd"], t["runs"] = round(m["usd"] + usd, 6), round(t["usd"] + usd, 6), t["runs"] + bool(run)
        for which, now, words in (("day", t["usd"], "today's"), ("month", m["usd"], "this month's")):
            c = cap(which)
            for part in (100, 80):
                name = f"{day if which == 'day' else month} {c} {part}"
                if c and now >= c * part / 100 and name not in m["told"]:
                    m["told"] += [name] + ([f"{day if which == 'day' else month} {c} 80"] if part == 100 else [])
                    news.append(f"⚠️ {words.capitalize()} Claude limit is {'reached' if part == 100 else '80% used'}: ${now:.2f} of ${c:.2f}."
                                + (" I start nothing new until it resets or you raise it in Settings." if part == 100 else ""))
                    break
    for text in news:
        try:
            tg.api("sendMessage", {"chat_id": tg.chat(), "text": text}, timeout=15)
        except core.Problem:
            pass                        # Telegram is not set up or not reachable; the Settings page shows it too
