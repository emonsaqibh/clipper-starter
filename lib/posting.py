"""When each video goes out on each platform: move a post, take it off, or give one platform its own time.

The Studio, the /schedule menu in Telegram and Clipper's planner tools all use this file, so they do the same thing. A post that is
already waiting is moved where it is (Buffer, or YouTube itself): text and file stay as they are there. Nothing here can post.
In video.json: planned.each = {platform: a time a person chose}, hold = platforms a person took it off.
"""
import datetime, importlib.util, pathlib, time
import core, groups, youtube
from core import Problem

NAMES = {"youtube": "YouTube", "facebook": "Facebook", "instagram": "Instagram"}
SOON, NOTICE, FAR = datetime.timedelta(minutes=20), datetime.timedelta(hours=2), datetime.timedelta(days=90)
BY = {"meta": "Meta", "youtube": "YouTube direct"}
_LOADED, _MAY = {}, {"t": -1e9, "ok": False}


def buffer():
    if "buffer" not in _LOADED:
        spec = importlib.util.spec_from_file_location("clipper_posting_buffer", pathlib.Path(__file__).resolve().parents[1] / "mcp" / "buffer" / "server.py")
        _LOADED["buffer"] = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(_LOADED["buffer"])
    return _LOADED["buffer"]


def when(text):
    """A saved or typed time (Dhaka when it has no offset), or None."""
    try:
        t = datetime.datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    except ValueError:
        return None
    return t.replace(tzinfo=core.TZ) if t.tzinfo is None else t.astimezone(core.TZ)


def names(platforms) -> str:
    return ", ".join(NAMES[p] for p in platforms)


# ---------------------------------------------------------------- reading
def posts(vid: str) -> dict:
    return core.load("posts.json").get(vid) or {}


def own(vid: str) -> dict:
    """The times a person gave single platforms, as long as they are still ahead."""
    each = (core.read(vid, "video.json").get("planned") or {}).get("each") or {}
    return {p: t for p, x in each.items() if p in core.PLATFORMS and (t := when(x)) and t > core.now() + SOON}


def due_for(vid: str, platform: str = ""):
    """The time the publisher uses: the platform's own, else the video's, else the group's next free one."""
    core.folder(vid)
    t = own(vid).get(platform) or when((core.read(vid, "video.json").get("planned") or {}).get("at"))
    return t if t and t > core.now() + SOON else groups.next_slot(vid)


def _may() -> bool:
    if time.monotonic() - _MAY["t"] > 60:       # the Keychain is not asked at every look at the page
        _MAY.update(t=time.monotonic(), ok=youtube.may_change())
    return _MAY["ok"]


def cannot(rec: dict) -> str:
    """Why Clipper cannot change this waiting post, or ''."""
    if rec.get("by") == "meta":
        return "Change it in Meta Business Suite, Planner: Clipper cannot move a post there"
    if rec.get("by") == "youtube" and not _may():
        return youtube.ASK
    return ""


def rows(vid: str, base=None) -> list:
    """One line per platform. base = the video's own time, for what is not scheduled yet."""
    have, on, off, mine, now, out = posts(vid), core.platforms(), core.held(vid), own(vid), core.now(), []
    for p in core.PLATFORMS:
        rec = have.get(p)
        if rec:
            t = when(rec.get("due_at"))
            state = "stuck" if rec.get("state") != "scheduled" or not t else "posted" if t <= now else "scheduled"
            out.append({"platform": p, "at": t.isoformat() if t else "", "state": state, "by": BY.get(rec.get("by"), "Buffer"), "own": False,
                        "why": cannot(rec) if state == "scheduled" else ""})
        elif p in off:
            out.append({"platform": p, "at": "", "state": "off", "by": "", "own": False, "why": ""})
        elif p in on:
            t = mine.get(p) or base
            out.append({"platform": p, "at": t.isoformat() if t else "", "state": "planned", "by": "", "own": p in mine, "why": ""})
    return out


# ---------------------------------------------------------------- changing
def _ready(vid: str) -> None:
    core.folder(vid)
    if core.is_dropped(vid):
        raise Problem(f"{vid} was dropped")


def _each(vid: str) -> dict:
    return {**((core.read(vid, "video.json").get("planned") or {}).get("each") or {})}


def _keep(vid: str, each: dict, hold: list) -> None:
    info = core.read(vid, "video.json")
    planned = {k: v for k, v in (info.get("planned") or {}).items() if k != "each"}
    if each:
        planned["each"] = each
    info = {k: v for k, v in info.items() if k not in ("planned", "hold")}
    core.write_json(core.folder(vid) / "video.json", {**info, **({"planned": planned} if planned else {}), **({"hold": hold} if hold else {})})


def _move(vid: str, platform: str, rec: dict, due) -> None:
    why = cannot(rec)
    if why:
        raise Problem(why)
    if rec.get("by") == "youtube":
        youtube.retime(rec["id"], due)
    else:
        buffer().move(vid, platform, due)
    with core.change("posts.json") as d:
        mine = (d.get(vid) or {}).get(platform)
        if mine and mine.get("id") == rec.get("id"):
            mine.update(due_at=due.isoformat(), moved=core.stamp())


def set_time(vid: str, at, platforms=()) -> dict:
    """Give a video this time, on some platforms or on all that are not out yet. Posts that already wait are moved there."""
    _ready(vid)
    t = when(at)
    if not t:
        raise Problem("the time must look like 2026-12-24T20:00")
    t = t.replace(second=0, microsecond=0)
    have, now = posts(vid), core.now()
    state = {r["platform"]: r["state"] for r in rows(vid)}
    want = list(dict.fromkeys(platforms)) or [p for p, s in state.items() if s in ("scheduled", "planned")]
    if not want:
        raise Problem(f"{vid} has nothing left to schedule")
    for p in want:
        if p not in state:
            raise Problem(f"{NAMES.get(p, p)} is off in Clipper's settings")
        if state[p] == "posted":
            raise Problem(f"{vid} is already out on {NAMES[p]}")
        if state[p] == "stuck":
            raise Problem(f"{vid} may or may not be on {NAMES[p]}; a person must look there first")
    moving = [p for p in want if state[p] == "scheduled"]
    only_moves = len(moving) == len(want)
    if not (SOON if only_moves else NOTICE) < t - now < FAR:
        raise Problem(f"choose a time at least {'20 minutes' if only_moves else '2 hours'} and at most 90 days from now")
    for other, theirs in core.load("posts.json").items():
        for p in want:
            x = when((theirs.get(p) or {}).get("due_at"))
            if other != vid and x and x.strftime("%Y-%m-%d %H") == t.strftime("%Y-%m-%d %H"):
                raise Problem(f"{other} already goes out on {NAMES[p]} at that hour")
    if moving and core.paused():
        raise Problem("Clipper is paused; turn it on first")
    if moving and core.dry():
        core.note_dry("posting", {"video": vid, "platforms": want, "due_at": t.isoformat()})
        return {"dry_run": True, "moved": [], "planned": [], "reads": core.nice(t)}
    done, bad = [], []
    for p in moving:
        try:
            _move(vid, p, have[p], t)
            done.append(p)
        except Problem as e:
            bad.append(f"{NAMES[p]} was not changed: {e}")
    rest = [p for p in want if p not in moving]
    if rest:
        _keep(vid, {**_each(vid), **{p: t.isoformat() for p in rest}}, [p for p in core.held(vid) if p not in rest])
    if bad:
        good = names(done + rest)
        raise Problem((f"{good} changed to {core.nice(t)}. " if good else "") + "; ".join(bad))
    return {"moved": done, "planned": rest, "reads": core.nice(t)}


def free(vid: str, platforms) -> dict:
    """Let Clipper choose again for these platforms; one that was taken off comes back."""
    _ready(vid)
    _keep(vid, {p: x for p, x in _each(vid).items() if p not in platforms}, [p for p in core.held(vid) if p not in platforms])
    return {"ok": True}


def take_off(vid: str, platform: str, reason: str = "a person took it off") -> dict:
    """Not on this platform, until a person gives it a time again. A waiting post is taken back first."""
    _ready(vid)
    r = next((x for x in rows(vid) if x["platform"] == platform), None)
    if not r:
        raise Problem(f"{NAMES.get(platform, platform)} is off in Clipper's settings")
    if r["state"] == "posted":
        raise Problem(f"{vid} is already out on {NAMES[platform]}")
    if r["state"] == "stuck":
        raise Problem(f"{vid} may or may not be on {NAMES[platform]}; a person must look there first")
    note = ""
    if r["state"] == "scheduled":
        rec = posts(vid)[platform]
        why = cannot(rec) or ("Clipper is paused; turn it on first" if core.paused() else "")
        if why:
            raise Problem(why)
        if core.dry():
            core.note_dry("posting", {"video": vid, "off": platform})
            return {"dry_run": True}
        if rec.get("by") == "youtube":
            youtube.retime(rec["id"], None)
            with core.change("cancelled.json") as d:
                d[rec["id"]] = {"video": vid, "platform": platform, "reason": reason, "at": core.stamp()}
            with core.change("posts.json") as d:
                d.get(vid, {}).pop(platform, None)
                if not d.get(vid):
                    d.pop(vid, None)
            note = "The video stays in YouTube Studio as private, without a time. You can delete it there."
        else:
            try:
                buffer().cancel_video(vid, platform, reason if len(reason.strip()) >= 8 else f"taken off: {reason}")
            except Exception as e:              # the connector has its own kind of error
                raise Problem(str(e)) from None
    _keep(vid, {p: x for p, x in _each(vid).items() if p != platform}, sorted({*core.held(vid), platform}))
    return {"ok": True, "note": note}
