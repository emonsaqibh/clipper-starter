"""Groups: a series of videos about one subject, with its own audience, languages, length and posting times.

Claude proposes a group or a change to one; it counts only after a listed person taps Create in Telegram.
"""
import datetime, re
import core
from core import Problem

FILE = "groups.json"
DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
FIELDS = ("name", "subject", "audience", "voice_language", "caption_language", "seconds", "slots", "style")


def all_() -> dict:
    """Groups a person agreed to: {id: {..., state: active | paused}}."""
    return {k: {f: v for f, v in g.items() if f != "draft"} for k, g in core.load(FILE).items() if g.get("state") in ("active", "paused")}


def problems(g: dict) -> list:
    bad = [f"{k} is missing" for k in ("name", "subject", "audience") if not str(g.get(k) or "").strip()]
    bad += [f"{k} must be bn or en" for k in ("voice_language", "caption_language") if g.get(k) not in core.LANGS]
    if not isinstance(g.get("seconds"), int) or not 15 <= g["seconds"] <= 90:
        bad.append("seconds must be 15 to 90")
    slots = g.get("slots")
    if not isinstance(slots, list) or not 1 <= len(slots) <= 21:
        return bad + ["slots must be 1 to 21 posting times a week, like {day: sun, time: 20:00}"]
    for s in slots:
        if not isinstance(s, dict) or s.get("day") not in DAYS or not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", str(s.get("time"))):
            bad.append(f"{s} is not a posting time, like {{day: sun, time: 20:00}}")
    return bad


def keep_draft(new: dict, gid: str = "") -> tuple:
    """Save a proposal and return (id, the whole proposal, its fingerprint). It changes nothing until it is tapped."""
    with core.change(FILE) as d:
        if gid and gid not in d:
            raise Problem(f"there is no group {gid}")
        gid = gid or f"G{max([int(k[1:]) for k in d] or [0]) + 1:02d}"
        old = d.get(gid) or {"state": "new"}
        g = {k: new.get(k, old.get(k, "")) for k in FIELDS}
        bad = problems(g)
        if bad:
            raise Problem("not proposed: " + "; ".join(bad))
        d[gid] = {**old, "draft": g}
    return gid, g, core.sha(g)[:16]


def settle(gid: str, act: str, mark: str = "") -> str:
    """Only for the listener. Returns what to tell the person."""
    with core.change(FILE) as d:
        g = d.get(gid)
        if not g:
            return "This group no longer exists."
        if act in ("ok", "no"):
            if not g.get("draft") or core.sha(g["draft"])[:16] != mark:
                return "This is an older version. Please use the newest message."
            draft = g.pop("draft")
            if act == "ok":
                g.update(draft, state="paused" if g["state"] == "paused" else "active", at=core.stamp())
                return f"Saved: {g['name']}."
            if g["state"] == "new":
                del d[gid]
            return "Left as it was."
        if act in ("active", "paused") and g["state"] in ("active", "paused"):
            g["state"] = act
            return f"{g['name']} is {'on' if act == 'active' else 'paused'}."
    return "I don't know this button."


def of(video_id: str) -> dict:
    gid = core.read(video_id, "video.json").get("group") or ""
    g = core.load(FILE).get(gid) or {}
    return {"id": gid, **{k: g.get(k) for k in FIELDS}} if g else {}


def times_text(slots: list) -> str:
    by = {}
    for s in slots:
        h, m = map(int, s["time"].split(":"))
        by.setdefault(f"{h % 12 or 12}:{m:02d} {'AM' if h < 12 else 'PM'}", []).append(s["day"].capitalize())
    return "; ".join(f"{'every day' if len(set(d)) == 7 else ', '.join(sorted(set(d), key=lambda x: DAYS.index(x.lower())))} {t}" for t, d in by.items())


def upcoming(slots: list, days: int, notice: int = 2) -> list:
    """Free posting times in the next days, soonest first. A time in the same hour as another post is taken."""
    start = core.now() + datetime.timedelta(hours=notice)
    taken = {datetime.datetime.fromisoformat(p["due_at"]).astimezone(core.TZ).strftime("%Y-%m-%d %H")
             for posts in core.load("posts.json").values() for p in posts.values() if p.get("due_at")}
    out = []
    for n in range(days + 1):
        day = core.now().date() + datetime.timedelta(days=n)
        for s in slots:
            if s["day"] == DAYS[day.weekday()]:
                t = datetime.datetime.combine(day, datetime.time.fromisoformat(s["time"]), core.TZ)
                if t > start and t.strftime("%Y-%m-%d %H") not in taken:
                    out.append(t)
    return sorted(out)


def next_slot(video_id: str) -> datetime.datetime:
    """When this video goes out when nobody says otherwise. Platforms of one video share the time."""
    posts = core.load("posts.json").get(video_id) or {}
    if posts:
        t = datetime.datetime.fromisoformat(next(iter(posts.values()))["due_at"])
        if t > core.now() + datetime.timedelta(minutes=15):
            return t
    slots = of(video_id).get("slots") or [{"day": d, "time": "20:00"} for d in DAYS]
    free = upcoming(slots, 60)
    if not free:
        raise Problem("every posting time in the next 60 days is taken; a person must choose a time")
    return free[0]


def need(gid: str, days: int = 7) -> int:
    """How many new topic ideas this group needs to fill its posting times in the next days."""
    g = all_()[gid]
    if g["state"] != "active":
        return 0
    making = sum(core.read(v["id"], "video.json").get("group") == gid and v["stage"] not in ("scheduled", "dropped") for v in core.all_videos())
    asked = sum(t.get("group") == gid and t["state"] == "sent" for t in core.load("topics.json").values())
    return max(0, min(6, len(upcoming(g["slots"], days)) - making - asked))
