"""The Studio in Telegram: /schedule moves, stops or drops posts per platform, /ideas makes or skips ideas, /idea adds one.

Used by lib/tg.py, after it checked who wrote. Everything goes through scripts/studio_desk.py, so it is the same as in the Studio.
"""
import datetime, pathlib, re, sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import studio_desk as desk  # noqa: E402
import posting, tg  # noqa: E402
from studio_desk import Problem, core, groups  # noqa: E402

DAY = datetime.timedelta(days=1)
WORDS = {"posted": "posted", "scheduled": "scheduled", "planned": "planned", "off": "off", "stuck": "look there yourself"}
MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()
UNKNOWN = {"answer": "I don't know this button."}


def _line(r: dict) -> str:
    return f"{posting.NAMES[r['platform']]}: {core.nice(r['at']) + ', ' if r['at'] else ''}{WORDS[r['state']]}"


def _videos() -> list:
    return [v for v in desk.home()["videos"] if v["stage"] != "dropped" and any(r["state"] in ("scheduled", "planned", "off") for r in v["times"])]


def _show(menu: tuple, message) -> None:
    try:
        tg._show(menu, message)
    except Problem as e:
        if "not modified" not in str(e):        # the same words again are not a problem
            raise


# ---------------------------------------------------------------- the schedule
def schedule() -> tuple:
    vids = sorted(_videos(), key=lambda v: v["at"] or "9")[:12]
    if not vids:
        return "📅 Nothing is waiting to go out.", []
    text = "\n\n".join(f"{v['id']} · {v['title']}\n" + "\n".join("   " + _line(r) for r in v["times"]) for v in vids)
    return f"📅 Schedule (Dhaka time)\n\n{text}\n\nTap a video to change it.", [[(f"{v['id']} · {v['title']}"[:60], f"w:{v['id']}")] for v in vids]


def _one(vid: str) -> dict:
    v = next((v for v in _videos() if v["id"] == vid), None)
    if not v:
        raise Problem(f"{vid} has nothing left to change")
    return v


def video(vid: str) -> tuple:
    v = _one(vid)
    can = [r for r in v["times"] if r["state"] in ("scheduled", "planned", "off")]
    rows = [[(posting.NAMES[r["platform"]], f"w:{vid}:{r['platform']}") for r in can]]
    if sum(r["state"] != "off" for r in can) > 1:
        rows.append([("All platforms together", f"w:{vid}:all")])
    why = list(dict.fromkeys(r["why"] for r in can if r["why"]))
    return ("\n".join([f"📅 {vid} · {v['title']}", "", *map(_line, v["times"]), *([""] + [f"⚠️ {w}" for w in why] if why else []), "", "What do you want to change?"]),
            rows + [[("🗑 Drop this video", f"w:{vid}:drop")], [("‹ Back", "w")]])


def _choices(vid: str, at) -> list:
    slots = groups.of(vid).get("slots") or desk.ANY_DAY
    out = groups.upcoming(slots, 21)[:4] + ([at + DAY * n for n in (-1, 1, 2)] if at else [])
    return sorted({t.replace(second=0, microsecond=0) for t in out if t > core.now() + posting.NOTICE and t != at})[:7]


def platform(vid: str, p: str) -> tuple:
    v = _one(vid)
    mine = [r for r in v["times"] if (r["platform"] == p if p != "all" else r["state"] in ("scheduled", "planned"))]
    if not mine or mine[0]["state"] in ("posted", "stuck"):
        raise Problem("there is nothing left to change there")
    at = posting.when(mine[0]["at"]) if mine[0]["at"] else None
    b = [(core.nice(t), f"w:{vid}:{p}:{t:%Y%m%d%H%M}") for t in _choices(vid, at)]
    rows = [b[i:i + 2] for i in range(0, len(b), 2)] + [[("✍️ Another time", f"w:{vid}:{p}:type")]]
    if p != "all":
        rows.append([("▶️ Put it back, Clipper chooses", f"w:{vid}:{p}:back") if mine[0]["state"] == "off" else (f"⛔️ Not on {posting.NAMES[p]}", f"w:{vid}:{p}:off")])
    return "\n".join([f"📅 {vid} · {v['title']}", "", *map(_line, mine), "", "Choose the new time (Dhaka):"]), rows + [[("‹ Back", f"w:{vid}")]]


def _set(vid: str, p: str, t) -> str:
    got = desk.plan(vid, t.isoformat(), [] if p == "all" else [p])
    return "Dry run: nothing was changed." if got.get("dry_run") else f"{'All platforms' if p == 'all' else posting.NAMES[p]}: {got.get('reads') or core.nice(t)}"


def tap(part: list, message: int) -> dict:
    """A button of these menus. A Problem is told to the person by lib/tg.py."""
    if part[0] == "i":
        return _idea(part, message)
    if len(part) == 1:
        _show(schedule(), message)
        return {"answer": ""}
    vid, p, act = part[1], part[2] if len(part) > 2 else "", part[3] if len(part) > 3 else ""
    if not core.VID.match(vid) or p not in ("", "all", "drop", *core.PLATFORMS):
        return UNKNOWN
    if p == "drop":
        if act != "yes":
            _show((f"Drop {vid} for good? What is scheduled is taken off too.", [[("🗑 Yes, drop it", f"w:{vid}:drop:yes")], [("‹ Back", f"w:{vid}")]]), message)
            return {"answer": ""}
        desk.drop(vid, "in Telegram")
        _show(schedule(), message)
        return {"answer": f"{vid} dropped."}
    if not p or not act:
        _show(platform(vid, p) if p else video(vid), message)
        return {"answer": ""}
    if act == "type":
        return {"answer": "Which time?", "ask": {"text": f"✍️ {vid}, {'all platforms' if p == 'all' else posting.NAMES[p]}: which time? Reply to this message, for example: 24 Dec 8:30 PM, or tomorrow 6 pm.",
                                                 "video": vid, "stage": f"time {p}"}}
    if act == "off" and p != "all":
        said = desk.off(vid, p).get("note") or f"Off {posting.NAMES[p]}."
    elif act == "back" and p != "all":
        desk.plan(vid, "", [p])
        said = f"Back on {posting.NAMES[p]}."
    elif re.fullmatch(r"\d{12}", act):
        said = _set(vid, p, datetime.datetime.strptime(act, "%Y%m%d%H%M").replace(tzinfo=core.TZ))
    else:
        return UNKNOWN
    _show(video(vid), message)
    return {"answer": said[:190], "alert": len(said) > 60}


def read_time(text: str):
    """A time as people write it, or None: 24 Dec 8:30 pm, tomorrow 6 pm, fri 20:00, 2026-12-24 20:00, 9 pm."""
    s, now, day = re.sub(r",|\bat\b", " ", text.lower()), core.now(), None
    try:
        m = re.search(r"\b(\d{4})-(\d\d)-(\d\d)(?:t|\b)", s)
        if m:
            day, s = datetime.date(*map(int, m.groups())), s.replace(m[0], " ")
        c = re.search(r"\b(\d{1,2})(?:[:.](\d\d))?\s*([ap])\.?m\b", s) or re.search(r"\b(\d{1,2}):(\d\d)()\b", s)
        if not c:
            return None
        h = int(c[1])
        if c[3]:
            if not 1 <= h <= 12:
                return None
            h = h % 12 + (12 if c[3] == "p" else 0)
        clock, s = datetime.time(h, int(c[2] or 0)), s.replace(c[0], " ")
        if not day:
            d = re.search(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+([a-z]{3})", s)
            n, month = (d[1], d[2]) if d else (None, None)
            if not d and (d := re.search(r"\b([a-z]{3})[a-z]*\s+(\d{1,2})\b", s)):
                n, month = d[2], d[1]
            w = re.search(r"\b(mon|tue|wed|thu|fri|sat|sun)", s)
            if month in MONTHS:
                day = datetime.date(now.year, MONTHS.index(month) + 1, int(n))
                day = day if day >= now.date() else day.replace(year=now.year + 1)
            elif "tomorrow" in s:
                day = now.date() + DAY
            elif "today" in s or "tonight" in s:
                day = now.date()
            elif w:
                day = now.date() + DAY * ((groups.DAYS.index(w[1]) - now.weekday()) % 7)
                if datetime.datetime.combine(day, clock, core.TZ) <= now:
                    day += DAY * 7
            elif s.strip():
                return None                     # words we do not know: better ask than guess a day
            else:
                day = now.date() if datetime.datetime.combine(now.date(), clock, core.TZ) > now else now.date() + DAY
        return datetime.datetime.combine(day, clock, core.TZ)
    except ValueError:
        return None


def typed(vid: str, stage: str, text: str) -> dict:
    """The answer to "which time?"."""
    p, t = stage.split()[-1], read_time(text)
    if not t:
        return {"say": f"I could not read “{text[:60]}”, so nothing changed. Tap “Another time” again and write it like: 24 Dec 8:30 PM, or tomorrow 6 pm."}
    try:
        return {"say": f"📅 {vid}. {_set(vid, p, t)}"}
    except Problem as e:
        return {"say": f"That did not work: {e}"}


# ---------------------------------------------------------------- ideas
def ideas() -> tuple:
    open_ = sorted(((k, t) for k, t in desk.ideas().items() if t.get("state") in desk.OPEN), key=lambda x: x[1].get("score") or 0, reverse=True)
    if not open_:
        return "💡 No open ideas. Add one: /idea and its title. Or tell me to find some.", []
    return f"💡 {len(open_)} open idea{'s' if len(open_) > 1 else ''}. Tap one, or add your own: /idea and its title.", [[(t["title"][:60], f"i:{k}")] for k, t in open_[:10]]


def _idea(part: list, message: int) -> dict:
    if len(part) == 1:
        _show(ideas(), message)
        return {"answer": ""}
    key = part[1]
    t = desk._idea(key)
    g = groups.all_().get(t.get("group") or "")
    if len(part) == 2:
        rows = [[("✅ Make it", f"i:{key}:go")]] if g else [[(name, f"i:{key}:{k}") for k, name in core.LANGS.items()]]
        text = "\n".join(x for x in (f"💡 {t['title']}", f"Group: {g['name']}" if g else "", t.get("angle") or "", "" if g else "Make it in:") if x)
        _show((text, rows + [[("Skip", f"i:{key}:no")], [("‹ Back", "i")]]), message)
        return {"answer": ""}
    if part[2] == "no":
        desk.skip(key)
        said = "Skipped."
    elif part[2] in ("go", *core.LANGS):
        said = f"{desk.make(key, part[2] if part[2] in core.LANGS else '')['video']} started."
    else:
        return UNKNOWN
    _show(ideas(), message)
    return {"answer": said}


def command(text: str) -> dict:
    word, _, rest = text.partition(" ")
    if word == "/idea" and rest.strip():
        desk.save_idea({"title": rest.strip()})
        return {"say": "💡 Added to your ideas. /ideas shows them."}
    _show(schedule() if word == "/schedule" else ideas(), None)
    return {"answer": text}
