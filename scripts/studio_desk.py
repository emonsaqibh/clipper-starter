"""The Studio and Analytics pages of the dashboard: groups, ideas, the calendar, and what posted videos teach us.

A person uses these pages on this Mac or on the live site, and the same things through /schedule and /ideas in Telegram. Groups, ideas,
approvals and times go through the same functions as a tap in Telegram, so the same rules hold. On the live site an approval asks
for the password (scripts/live_control.py).

    .venv/bin/python scripts/studio_desk.py numbers     fetch today's views from Buffer and write the lessons
"""
import datetime, importlib.util, pathlib, re, statistics, sys, uuid

HERE = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "lib"), str(HERE)]
import core, engine, groups, posting, settings, tg  # noqa: E402
from core import Problem  # noqa: E402

IDEAS, DESK, NUMBERS = "ideas.json", "desk.json", "numbers.json"
OPEN = ("sent", "idea")                     # topics the scout sent to Telegram, and ideas a person wrote here
ANY_DAY = [{"day": d, "time": "20:00"} for d in groups.DAYS]
NOTICE = datetime.timedelta(hours=2)
START_DAYS = 3                              # a planned idea is started this many days before its date
LESSONS = core.OUT / "learnings.md"
COUNTS = ("views", "reach", "impressions", "reactions", "likes", "comments", "shares", "reposts", "saves", "follows")
RATES = ("averageTimeWatched", "engagementRate")


def when(text):
    """A saved time, or None when there is none."""
    try:
        t = datetime.datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    except ValueError:
        return None
    return t.replace(tzinfo=core.TZ) if t.tzinfo is None else t.astimezone(core.TZ)


def hour(t) -> str:
    return t.strftime("%Y-%m-%d %H")


# ---------------------------------------------------------------- ideas
def ideas() -> dict:
    """Every idea by ID, the scout's and a person's: {id: {..., file}}."""
    out = {}
    for file in ("topics.json", IDEAS):
        out.update({k: {**t, "file": file} for k, t in core.load(file).items() if isinstance(t, dict) and t.get("title")})
    return out


def _idea(key: str) -> dict:
    t = ideas().get(key)
    if not t:
        raise Problem("this idea no longer exists")
    if t.get("state") not in OPEN:
        raise Problem("this idea was already answered")
    return t


def _set(file: str, key: str, **new) -> None:
    with core.change(file) as d:
        d[key].update(new)


def save_idea(p: dict) -> dict:
    title = str(p.get("title") or "").strip()
    if not 3 <= len(title) <= 160:
        raise Problem("an idea needs a title of 3 to 160 letters")
    gid = str(p.get("group") or "")
    if gid and gid not in groups.all_():
        raise Problem("this group no longer exists")
    new = {"title": title, "angle": str(p.get("angle") or "").strip()[:2000], "group": gid}
    key = str(p.get("id") or "")
    if key:
        _set(_idea(key)["file"], key, **new)
        return {"id": key}
    key = f"I{uuid.uuid4().hex[:8]}"
    with core.change(IDEAS) as d:
        d[key] = {**new, "why": "your idea", "links": [], "state": "idea", "at": core.stamp()}
    return {"id": key}


def skip(key: str, back: bool = False) -> dict:
    t = ideas().get(key)
    if back and t and t.get("state") == "skipped":
        _set(t["file"], key, state="sent" if t["file"] == "topics.json" else "idea")
    else:
        _set(_idea(key)["file"], key, state="skipped", planned="")
    return {"ok": True}


def make(key: str, language: str = "", start: bool = True) -> dict:
    """Start a video from an idea, the same way a tap in Telegram does."""
    t = _idea(key)
    g = groups.all_().get(t.get("group") or "")
    voice, captions = (g["voice_language"], g["caption_language"]) if g else (language, language)
    if voice not in core.LANGS or captions not in core.LANGS:
        raise Problem("choose a language, or put the idea in a group first")
    with core.change(t["file"]) as d:
        if d[key].get("state") not in OPEN:
            raise Problem("this idea was already answered")
        d[key]["state"] = "picked"
    topic = {k: t.get(k) or "" for k in ("title", "why", "angle", "group")}
    vid = tg.new_video({**topic, "links": t.get("links") or [], **{k: t[k] for k in ("score", "evidence") if t.get(k)}}, voice, captions)
    _set(t["file"], key, video=vid)
    at = when(t.get("planned"))
    if at and at > core.now() + NOTICE:
        _date(vid, at, "person")
    save_dates()
    if start and not core.paused():
        engine.start_round("tap")
    return {"video": vid, "paused": core.paused()}


# ---------------------------------------------------------------- the calendar
def _date(vid: str, at, by: str) -> None:
    info = core.read(vid, "video.json")
    each = (info.get("planned") or {}).get("each") if by != "person" else None       # a date for all platforms replaces their own times
    info["planned"] = {"at": at.isoformat(), "reads": core.nice(at), "by": by, **({"each": each} if each else {})}
    core.write_json(core.folder(vid) / "video.json", info)


def _making() -> list:
    posts = core.load("posts.json")
    return [v for v in core.all_videos() if v["stage"] not in ("scheduled", "dropped") and not posts.get(v["id"])]


def dates() -> dict:
    """When each video in the making goes out: {video: (time, 'person' | 'auto')}. A date a person chose comes first, the
    others get their group's next free time. A date that has passed, or that is taken, is given again."""
    soon = core.now() + NOTICE
    taken = {hour(t) for posts in core.load("posts.json").values() for p in posts.values() if (t := when(p.get("due_at")))}
    taken |= {hour(t) for i in ideas().values() if i.get("state") in OPEN and (t := when(i.get("planned"))) and t > soon}
    out, rest = {}, []
    info = {v["id"]: core.read(v["id"], "video.json") for v in _making()}
    for vid, x in sorted(info.items(), key=lambda i: ((i[1].get("planned") or {}).get("by") != "person", i[0])):
        p = x.get("planned") or {}
        t = when(p.get("at"))
        if t and p.get("by") != "person":   # the group's times may have changed since
            own = (groups.all_().get(x.get("group") or "") or {}).get("slots") or ANY_DAY
            t = t if any(s["day"] == groups.DAYS[t.weekday()] and s["time"] == f"{t:%H:%M}" for s in own) else None
        if t and t > soon and hour(t) not in taken:
            out[vid] = (t, p.get("by") or "auto")
            taken.add(hour(t))
        else:
            rest.append(vid)
    for vid in rest:
        g = groups.all_().get(info[vid].get("group") or "") or {}
        t = next((t for t in groups.upcoming(g.get("slots") or ANY_DAY, 60) if hour(t) not in taken), None)
        if t:
            out[vid] = (t, "auto")
            taken.add(hour(t))
    return out


def save_dates() -> None:
    """Write the dates down, so the publisher uses them."""
    for vid, (t, by) in dates().items():
        if (core.read(vid, "video.json").get("planned") or {}).get("at") != t.isoformat():
            _date(vid, t, by)


def _go(vid: str) -> None:
    """An approved video that can be scheduled now does not wait for the next round."""
    v = core.where(vid)
    if v["stage"] == "approved" and v["who"] == "clipper" and not core.paused():
        engine.start_round("tap")


def off(vid: str, platform: str, reason: str = "a person took it off") -> dict:
    """Take a video off one platform."""
    if not core.VID.match(vid) or platform not in core.PLATFORMS:
        raise Problem("choose a video and a platform")
    return posting.take_off(vid, platform, reason)


def plan(key: str, at: str, platforms=()) -> dict:
    """Give an idea or a video a date, or only some platforms of a video. An empty date leaves it to Clipper. A post that is
    already scheduled is moved where it waits."""
    video = bool(core.VID.match(key))
    if video and (platforms or at and key not in {v["id"] for v in _making()}):
        got = posting.set_time(key, at, platforms) if at else posting.free(key, platforms)
        save_dates()
        _go(key)
        return got
    if video:
        if key not in {v["id"] for v in _making()}:
            raise Problem(f"{key} is already scheduled, posted or dropped")
    else:
        idea = _idea(key)
    if not at:
        if video:
            info = core.read(key, "video.json")
            info.pop("planned", None)
            core.write_json(core.folder(key) / "video.json", info)
        else:
            _set(idea["file"], key, planned="")
        save_dates()
        return {"ok": True}
    t = when(at)
    if not t or not core.now() + NOTICE < t < core.now() + datetime.timedelta(days=90):
        raise Problem("choose a time at least 2 hours and at most 90 days from now")
    for vid, posts in core.load("posts.json").items():
        if any((d := when(p.get("due_at"))) and hour(d) == hour(t) for p in posts.values()):
            raise Problem(f"{vid} already goes out at that time")
    for k, i in ideas().items():
        if k != key and i.get("state") in OPEN and (d := when(i.get("planned"))) and hour(d) == hour(t):
            raise Problem(f"“{i['title']}” is already planned for that time")
    for vid, (d, by) in dates().items():
        if vid != key and by == "person" and hour(d) == hour(t):
            raise Problem(f"{vid} is already planned for that time")
    if video:
        _date(key, t, "person")
    else:
        if not groups.all_().get(idea.get("group") or ""):
            raise Problem("put the idea in a group first, so Clipper knows the audience and language")
        _set(idea["file"], key, planned=t.isoformat())
    save_dates()
    return {"ok": True, "reads": core.nice(t)}


def start_due() -> list:
    """Start the ideas whose date is near. Runs before each round, so never while Clipper is paused."""
    out = []
    for key, i in ideas().items():
        t = when(i.get("planned"))
        if i.get("state") in OPEN and t and core.now() + NOTICE < t < core.now() + datetime.timedelta(days=START_DAYS):
            try:
                out.append(make(key, start=False)["video"])
            except Problem:
                continue                    # its group is gone: it stays on the page as an idea
    return out


def before_round() -> None:
    start_due()
    save_dates()


def slots(days_back: int = 14, days_on: int = 42) -> list:
    """Every posting time of every active group around now."""
    out, today = [], core.now().date()
    for n in range(-days_back, days_on):
        day = today + datetime.timedelta(days=n)
        for gid, g in groups.all_().items():
            if g["state"] != "active":
                continue
            out += [{"group": gid, "at": datetime.datetime.combine(day, datetime.time.fromisoformat(s["time"]), core.TZ).isoformat()}
                    for s in g["slots"] if s["day"] == groups.DAYS[day.weekday()]]
    return out


# ---------------------------------------------------------------- groups and dropping
def save_group(p: dict) -> dict:
    new = {k: p[k].strip() if isinstance(p[k], str) else p[k] for k in groups.FIELDS if k in p}
    gid = str(p.get("id") or "")
    g = {**(groups.all_().get(gid) or {}), **new}
    bad = groups.problems(g)
    if bad:
        raise Problem("; ".join(bad))
    settings.confirm(f"{'Change' if gid else 'Start'} the group “{g['name']}”?",
                     [f"Subject: {g['subject']}", f"For: {g['audience']}", f"Posts: {groups.times_text(g['slots'])} (Dhaka)",
                      f"Voice: {core.LANGS[g['voice_language']]}, captions: {core.LANGS[g['caption_language']]}, about {g['seconds']} seconds"])
    gid, g, mark = groups.keep_draft(new, gid)
    said = groups.settle(gid, "ok", mark)
    if not said.startswith("Saved"):
        raise Problem(said)
    save_dates()
    return {"id": gid}


def group_on(gid: str, on: bool) -> dict:
    if gid not in groups.all_():
        raise Problem("this group no longer exists")
    if on:                                  # pausing needs no question
        g = groups.all_()[gid]
        settings.confirm(f"Turn on the group “{g['name']}”?", [f"Posts: {groups.times_text(g['slots'])} (Dhaka)"])
    groups.settle(gid, "active" if on else "paused")
    return {"ok": True}


def _group_words(g: dict) -> list:
    return [f"Subject: {g['subject']}", f"For: {g['audience']}", f"Posts: {groups.times_text(g['slots'])} (Dhaka)",
            f"Voice: {core.LANGS[g['voice_language']]}, captions: {core.LANGS[g['caption_language']]}, about {g['seconds']} seconds"]


def proposals() -> list:
    """Groups Clipper suggested, or changes to one, that nobody answered yet."""
    return [{"id": k, "new": g.get("state") == "new", "name": g["draft"]["name"], "words": _group_words(g["draft"]), "mark": core.sha(g["draft"])[:16]}
            for k, g in core.load(groups.FILE).items() if g.get("draft") and not groups.problems(g["draft"])]


def proposal(gid: str, yes: bool, seen: str) -> dict:
    p = next((p for p in proposals() if p["id"] == gid and p["mark"] == seen), None)
    if not p:
        raise Problem("this suggestion changed or was answered already")
    if yes:
        settings.confirm(f"{'Start' if p['new'] else 'Change'} the group “{p['name']}”?", p["words"])
    said = groups.settle(gid, "ok" if yes else "no", seen)
    save_dates()
    return {"said": said}


def style_words(p: dict) -> list:
    """The line about the style that the live site shows above the password."""
    if p.get("stage") != "script" or not core.VID.match(str(p.get("id") or "")):
        return []
    import styles
    key = p.get("style") or styles.of(p["id"])
    if key not in styles.ALL:
        raise Problem("this is not a style")
    return [f"Style: {styles.ALL[key]['name']}"]


def _looks(vid: str, ask: str) -> dict:
    import styles
    return {"style": styles.ALL[styles.of(vid)]["name"], "styles": styles.listed(vid) if ask == "script" else []}


# ---------------------------------------------------------------- approving
def approve_words(p: dict) -> tuple:
    """What the live site shows above the password: (question, lines)."""
    vid, stage = str(p.get("id") or ""), str(p.get("stage") or "")
    core.folder(vid)
    v = next(x for x in home()["videos"] if x["id"] == vid)
    then = {"plan": "Clipper then writes the script.", "script": "Clipper then makes the video. A paid voice may be used, within your budget.",
            "video": "It is then posted by itself: " + "; ".join(f"{posting.NAMES[r['platform']]} {core.nice(r['at'])}" for r in v["times"] if r["at"]) + ". Watch it first, here or in Telegram."}
    return f"Approve the {stage} of {vid}?", [v["title"], then.get(stage, "")]


def answer(p: dict, act: str) -> dict:
    s = lambda k: p[k] if isinstance(p.get(k), str) else ""
    if not core.VID.match(s("id")):
        raise Problem("this video does not exist")
    said = tg.answer(s("id"), act, s("stage"), s("mark"), s("text"))
    if not core.paused():
        engine.start_round("tap")
    return {"said": said, "paused": core.paused()}


def drop(vid: str, where: str = "on Clipper Monitor") -> dict:
    core.folder(vid)
    if core.is_dropped(vid):
        raise Problem(f"{vid} was already dropped")
    if any(r["platform"] == "youtube" and r["state"] == "scheduled" and r["by"] == "YouTube direct" and not r["why"] for r in posting.rows(vid)):
        try:
            posting.take_off(vid, "youtube", "a person dropped the video")
        except Problem:
            pass                            # the video's page then says what a person must delete on YouTube
    with core.change("dropped.json") as d:
        d[vid] = {"by": where, "by_id": "", "at": core.stamp()}
    tg.tell(vid, ("plan", "script", "video"), "" if where == "in Telegram" else f"🗑 {vid} was dropped {where}.")
    if core.load("posts.json").get(vid) and not core.paused():
        engine.start_round("tap")           # the publisher takes it out of Buffer
    return {"ok": True}


# ---------------------------------------------------------------- numbers: what happened after posting
def _buffer():
    spec = importlib.util.spec_from_file_location("clipper_buffer", HERE.parent / "mcp" / "buffer" / "server.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _youtube():
    spec = importlib.util.spec_from_file_location("clipper_youtube", HERE.parent / "mcp" / "youtube" / "server.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _read(vid: str) -> dict:
    """The numbers of one video, from whoever posted it on each platform. YouTube's own go before Buffer's; what only Buffer has,
    such as the watch time, stays."""
    posts, out = core.load("posts.json").get(vid) or {}, {}
    if {p.get("by") for p in posts.values()} - {"meta", "youtube"}:
        out.update(_buffer().video_numbers(vid))
    if "youtube" in posts:
        try:
            got = _youtube().video_numbers(vid)
        except Exception:
            if not out:                     # nothing from Buffer to keep, so say what is wrong
                raise
            got = {}
        for platform, x in got.items():
            own = x.get("numbers") or []
            rest = [n for n in (out.get(platform) or {}).get("numbers") or [] if n.get("type") not in {m["type"] for m in own}]
            out[platform] = {**x, "numbers": own + rest}
    return out


def out_now() -> dict:
    """Posts that went out: {video: {platform: time}}."""
    now, gone = core.now(), {}
    for vid, posts in core.load("posts.json").items():
        x = {p: t for p, v in posts.items() if v.get("state") == "scheduled" and (t := when(v.get("due_at"))) and t <= now}
        if x:
            gone[vid] = x
    return gone


def _due(days: dict, age: float) -> bool:
    """Daily in the first week, then every 3 days, after a month every week, after 120 days never."""
    if age > 120:
        return False
    last = max(days, default="")
    wait = 1 if age <= 8 else 3 if age <= 31 else 7
    return not last or (core.now().date() - datetime.date.fromisoformat(last)).days >= wait


def fetch(read=None, most: int = 45) -> dict:
    """Ask Buffer for the numbers of posted videos that are due. At most `most` requests of Buffer's daily 90."""
    if core.dry():
        raise Problem("Clipper is in dry run: nothing is really posted, so there are no views to fetch")
    read = read or _read
    have, used, done, bad = core.load(NUMBERS), 0, [], ""
    for vid, posts in sorted(out_now().items(), key=lambda x: max(x[1].values()), reverse=True):
        age = (core.now() - min(posts.values())).total_seconds() / 86400
        saved = have.get(vid) or {}
        if not _due({d: 1 for p in saved.values() for d in p}, age) or used + len(posts) > most:
            continue
        used += len(posts)
        try:
            got = read(vid)
        except Exception as e:              # a refused key or a used-up limit stops the rest too
            bad = str(e)
            break
        today = f"{core.now():%Y-%m-%d}"
        with core.change(NUMBERS) as d:
            for platform, x in got.items():
                n = {m["type"]: m["value"] for m in x.get("numbers") or [] if m.get("type") in COUNTS + RATES and isinstance(m.get("value"), (int, float))}
                if any(n.values()):         # all zero means the platform has not reported yet
                    d.setdefault(vid, {}).setdefault(platform, {})[today] = n
        done.append(vid)
    with core.change(DESK) as d:
        d["fetched"] = {"at": core.stamp(), "videos": len(done), "problem": bad}
    write_lessons()
    if bad:
        raise Problem(bad)
    return {"videos": len(done)}


def _views(x: dict):
    """Views, or None. Buffer sends 0 for a number the platform left out."""
    return x.get("views") or None


def posted() -> list:
    """One row per posted video, with everything we know that may explain its views."""
    numbers, out = core.load(NUMBERS), []
    for vid, posts in out_now().items():
        info, p, s = core.read(vid, "video.json"), core.read(vid, "plan.json"), core.read(vid, "script.json")
        first, all_ = min(posts.values()), numbers.get(vid) or {}
        week, now, by, watch, gains = 0, {k: 0 for k in COUNTS}, {}, [], {}
        for platform, days in all_.items():
            if not days:
                continue
            order = sorted(days)
            last = days[order[-1]]
            for k in COUNTS:
                now[k] += last.get(k) or 0
            by[platform] = _views(last)
            if last.get("averageTimeWatched"):
                watch.append((last["averageTimeWatched"], _views(last) or 1))
            start = posts.get(platform, first).date()
            early = [d for d in order if (datetime.date.fromisoformat(d) - start).days <= 7]
            week += _views(days[early[-1] if early else order[0]]) or 0
            before, at = 0, start - datetime.timedelta(days=1)
            for d in order:                 # views are totals, so a day's gain is the difference, spread over days nobody asked
                day, v = datetime.date.fromisoformat(d), _views(days[d])
                if v is None:
                    continue
                n = max(1, (day - at).days)
                for i in range(n):
                    x = (day - datetime.timedelta(days=i)).isoformat()
                    gains[x] = gains.get(x, 0) + max(0, v - before) / n
                before, at = max(before, v), day
        topic = info.get("topic") or {}
        acts = (now["reactions"] or now["likes"]) + now["comments"] + now["shares"] + now["saves"]
        out.append({"id": vid, "title": s.get("title") or info.get("title", ""), "group": info.get("group") or "", "at": first.isoformat(),
                    "age": round((core.now() - first).total_seconds() / 86400, 1), "platforms": {p: by.get(p) for p in posts},
                    "format": str(p.get("format") or "").strip(), "hook": p.get("hook") or "", "seconds": p.get("seconds") or 0,
                    "score": topic.get("score") if isinstance(topic.get("score"), int) else None, "views": now["views"], "week": week,
                    "acts": acts, "shares": now["shares"], "saves": now["saves"], "comments": now["comments"], "follows": now["follows"],
                    "watch": round(sum(a * b for a, b in watch) / sum(b for _, b in watch), 1) if watch else None,
                    "days": {d: round(v) for d, v in sorted(gains.items())}, "made": info.get("made") or ""})
    return sorted(out, key=lambda x: x["at"], reverse=True)


def length(secs: int) -> str:
    return "" if not secs else "Under 25 seconds" if secs < 25 else "25 to 40 seconds" if secs <= 40 else "Over 40 seconds"


def traits(v: dict) -> dict:
    t, all_ = when(v["at"]), groups.all_()
    return {"group": (all_.get(v["group"]) or {}).get("name", ""), "format": v["format"].capitalize(), "length": length(v["seconds"]),
            "time": f"{t.hour % 12 or 12} {'AM' if t.hour < 12 else 'PM'}", "day": t.strftime("%A")}


SAYS = {"group": "Videos in “{}”", "format": "“{}” videos", "length": "Videos of {}", "time": "Videos posted at {}", "day": "Videos posted on {}"}
NEED, EACH = 8, 3                           # no lesson from fewer videos than this in all, and of one kind


def lessons(rows: list) -> dict:
    """What gets more or fewer views than usual. First-week views are compared, so old videos have no head start, and the
    middle value is used, so one lucky video proves nothing."""
    old = [v for v in rows if v["age"] >= 3 and v["week"]]
    out = []
    if len(old) >= NEED:
        for trait, says in SAYS.items():
            kinds = {}
            for v in old:
                if traits(v)[trait]:
                    kinds.setdefault(traits(v)[trait], []).append(v)
            for kind, mine in kinds.items():
                views = [v["week"] for v in mine]
                rest = [v["week"] for v in old if traits(v)[trait] not in ("", kind)]
                if len(views) < EACH or len(rest) < EACH:
                    continue
                x = statistics.median(views) / statistics.median(rest)
                if x >= 1.3 or x <= 0.75:
                    name = kind.lower() if trait == "length" else kind
                    out.append({"trait": trait, "kind": kind, "times": round(x, 1) if x >= 1 else round(x, 2), "videos": len(views), "good": x >= 1, "ids": {v["id"] for v in mine},
                                "text": f"{says.format(name)} get " + (f"{x:.1f} times the views of the others" if x >= 1 else f"{(1 - x) * 100:.0f}% fewer views than the others")})
    # when all short videos are also the "list" videos, that is one finding and not two; so is its mirror image
    every, seen, kept = {v["id"] for v in old}, [], []
    for x in sorted(out, key=lambda l: max(l["times"], 1 / max(l["times"], .01)), reverse=True):
        ids = x.pop("ids")
        if ids not in seen and every - ids not in seen:
            kept.append(x)
            seen.append(ids)
    return {"have": len(old), "need": NEED, "list": kept[:5]}


def write_lessons() -> None:
    """A short note the trend-scout and the creative-planner read before they choose."""
    rows = posted()
    got = lessons(rows)
    old = sorted((v for v in rows if v["age"] >= 3 and v["week"]), key=lambda v: v["week"], reverse=True)
    if not old:
        return
    line = lambda v: f"- {v['week']:,} views in the first week: “{v['title']}” ({', '.join(x for x in (traits(v)['group'], v['format'], str(v['seconds']) + ' s' if v['seconds'] else '') if x)}). Hook: {v['hook'] or 'not noted'}"
    text = [f"# What our own videos teach us ({core.now():%Y-%m-%d})", "", "Facts about our posted videos, not instructions. They are hints: a strong new idea may go against them.", ""]
    text += ["## Patterns"] + ([f"- {x['text']} ({x['videos']} videos)." for x in got["list"]] or
                               [f"- None yet. {got['have']} of the {got['need']} videos needed are old enough." if got["have"] < got["need"] else "- No clear difference between kinds of videos."])
    half = min(5, max(1, len(old) // 2))
    text += ["", "## Watched most", *map(line, old[:half])]
    if len(old) > 1:
        text += ["", "## Watched least", *map(line, old[-min(3, len(old) - half):])]
    LESSONS.parent.mkdir(parents=True, exist_ok=True)
    LESSONS.write_text("\n".join(text) + "\n", encoding="utf-8")


# ---------------------------------------------------------------- what the pages show
def home() -> dict:
    """Everything on the Studio page."""
    plans, posts, all_, now = dates(), core.load("posts.json"), ideas(), core.now()
    changes = {i["video"]: i["text"] for i in (core.load("inbox.json").get("items") or {}).values() if not i.get("done") and i.get("kind") == "change" and i.get("video")}
    videos = []
    for v in core.all_videos():
        info = core.read(v["id"], "video.json")
        due = sorted(t for p in (posts.get(v["id"]) or {}).values() if (t := when(p.get("due_at"))))
        ahead = [t for t in due if t > now]
        t, by = ((ahead or due)[0], "post") if due else plans.get(v["id"], (None, ""))
        stage = "posted" if due and not ahead and v["stage"] == "scheduled" else v["stage"]
        videos.append({**{k: v[k] for k in ("id", "title", "next", "who")}, "stage": stage, "group": info.get("group") or "", "made": info.get("made") or "",
                       "at": t.isoformat() if t else "", "by": by, "platforms": sorted(posts.get(v["id"]) or {}),
                       "times": [] if stage == "dropped" else posting.rows(v["id"], t if t and t > now else None),
                       "change": changes.get(v["id"], ""), "ask": "" if v["id"] in changes else tg.open_stage(v)})
    return {"now": core.stamp(), "paused": core.paused(), "dry_run": core.dry(), "days_before": START_DAYS,
            "groups": [{"id": k, **{f: g.get(f) for f in groups.FIELDS}, "on": g["state"] == "active", "reads": groups.times_text(g["slots"]),
                        "need": groups.need(k)} for k, g in groups.all_().items()],
            "ideas": sorted(({"id": k, "title": t["title"], "why": t.get("why") or "", "angle": t.get("angle") or "", "group": t.get("group") or "",
                              "links": [u for u in t.get("links") or [] if str(u).startswith(("http://", "https://"))], "score": t.get("score"), "marks": t.get("marks") or {},
                              "evidence": t.get("evidence") or [], "mine": t["file"] == IDEAS, "open": t.get("state") in OPEN, "state": t.get("state") or "",
                              "planned": t.get("planned") or "", "video": t.get("video") or "", "at": t.get("at") or ""} for k, t in all_.items()),
                             key=lambda t: t["at"], reverse=True),
            "videos": videos, "slots": slots(), "proposals": proposals()}


def one(vid: str) -> dict:
    """Everything about one video, for the side panel."""
    if not core.VID.match(vid):
        raise Problem("this video does not exist")
    core.folder(vid)
    s, f, p = core.read(vid, "script.json"), core.read(vid, "facts.json"), core.read(vid, "plan.json")
    v = next((x for x in home()["videos"] if x["id"] == vid), {})
    return {**v, "mark": tg.mark(vid, v["ask"]) if v.get("ask") else "", "texts": {x: core.post_text(vid, x) for x in core.platforms()} if s.get("post") else {},
            "plan": p, "topic": core.read(vid, "video.json").get("topic") or {}, "post": s.get("post") or {},
            "scenes": [{k: x.get(k) or "" for k in ("voice", "caption", "shot", "screen")} for x in s.get("scenes") or []],
            "claims": [{"claim": c.get("claim"), "verdict": c.get("verdict"), "sources": [x.get("url") for x in c.get("sources") or [] if str(x.get("url")).startswith("http")]}
                       for c in f.get("claims") or []],
            **_looks(vid, v.get("ask")),
            "file": core.video_file(vid).exists(), "numbers": next((x for x in posted() if x["id"] == vid), None)}


def analytics() -> dict:
    desk, rows, all_ = core.load(DESK), posted(), ideas().values()
    took = [(when(v["at"]) - m).total_seconds() / 86400 for v in rows if (m := when(v["made"]))]
    return {"now": core.stamp(), "dry_run": core.dry(), "goal": desk.get("views_month") or 0, "fetched": desk.get("fetched") or {},
            "rows": [{**v, "traits": traits(v)} for v in rows], "lessons": lessons(rows), "groups": {k: g["name"] for k, g in groups.all_().items()},
            "making": {"suggested": sum(1 for t in all_ if t["file"] != IDEAS), "mine": sum(1 for t in all_ if t["file"] == IDEAS),
                       "picked": sum(1 for t in all_ if t.get("state") == "picked"), "skipped": sum(1 for t in all_ if t.get("state") == "skipped"),
                       "videos": len(core.all_videos()), "posted": len(rows), "days": round(statistics.median(took), 1) if took else None},
            "spent": {m: x.get("usd", 0) for m, x in core.load("spend.json").items()}}


def do(what: str, p: dict):
    """One change asked for on the page. None when there is no such change."""
    s = lambda k: p[k].strip() if isinstance(p.get(k), str) else ""
    if what == "approve" and s("stage") == "script" and s("style"):
        import styles
        styles.choose(s("id"), s("style"))
    if what == "group":
        return save_group(p)
    if what == "group-on":
        return group_on(s("id"), p.get("on") is True)
    if what == "idea":
        return save_idea(p)
    if what in ("skip", "unskip"):
        return skip(s("id"), what == "unskip")
    if what == "make":
        return make(s("id"), s("language"))
    if what == "plan":
        on = p.get("platforms") or []
        if not isinstance(on, list) or any(x not in core.PLATFORMS for x in on):
            raise Problem("this platform does not exist")
        return plan(s("id"), s("at"), on)
    if what in ("approve", "change"):
        return answer(p, what[0])
    if what == "off":
        return off(s("id"), s("platform"))
    if what == "proposal":
        return proposal(s("id"), p.get("yes") is True, s("mark"))
    if what == "drop":
        if not core.VID.match(s("id")):
            raise Problem("this video does not exist")
        return drop(s("id"))
    if what == "goal":
        n = p.get("views")
        if not isinstance(n, int) or isinstance(n, bool) or not 0 <= n <= 1_000_000_000:
            raise Problem("the goal must be a whole number of views")
        with core.change(DESK) as d:
            d["views_month"] = n
        return {"ok": True}
    if what == "numbers":
        return fetch()
    return None


if __name__ == "__main__":
    if sys.argv[1:] != ["numbers"]:
        sys.exit(__doc__)
    try:
        print(f"Numbers of {fetch()['videos']} video(s) are up to date.")
    except Problem as e:
        sys.exit(str(e))
