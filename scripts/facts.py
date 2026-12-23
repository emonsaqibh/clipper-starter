"""What is true at this moment, as text for the messenger in Telegram (scripts/telegram_chat.py). Only reads, and uses no Claude.

Most of it comes from the saved files. What the team is doing this minute comes from the dashboard, when it is running.
A part that cannot be read says so, and the others still show.

    .venv/bin/python scripts/facts.py [CL-0001]      show what the messenger gets
"""
import json, os, pathlib, re, sys, time, urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import engine, limits, orders, studio_desk  # noqa: E402
from engine import core  # noqa: E402

DASHBOARD = f"http://127.0.0.1:{os.environ.get('CLIPPER_DASHBOARD_PORT', '8788')}/api/snapshot"
FULL = 3                    # this many videos are given with their whole script
MOST = 60_000               # characters in all


def ago(t: float) -> str:
    m = max(0, round((time.time() - t) / 60))
    return "just now" if m < 1 else f"{m} min ago" if m < 90 else f"{round(m / 60)} hours ago" if m < 2880 else f"{round(m / 1440)} days ago"


def dashboard() -> dict:
    try:
        with urllib.request.urlopen(DASHBOARD, timeout=4) as r:
            return json.load(r)
    except (OSError, ValueError):
        return {}


def clipper(d: dict) -> list:
    return [f"Time: {core.nice(core.now())} (Dhaka)",
            "Clipper is paused: nothing is made, sent or scheduled until /resume." if core.paused() else "Clipper is on.",
            "Dry run is on: nothing is posted or paid for." if core.dry() else "Dry run is off: approved videos are really posted."]


def now(d: dict) -> list:
    if not d:
        return ["The dashboard is not running, so what the team is doing this minute is not known."]
    out = [f"The job {j['job']} is running, started {ago(j['start'])}" for j in d.get("jobs") or [] if j.get("state") == "running"]
    for name, a in (d.get("agents") or {}).items():
        out += [f"{name} is working on: {r['desc']} (started {ago(r['start'])})" for r in a["history"] if r["state"] == "running"]
        if a["state"] in ("blocked", "needs_info", "stalled"):
            out.append(f"{name} last stopped without finishing ({a['state'].replace('_', ' ')}), {ago(a['last']['end'])}: {a['last']['desc']}")
    return out or ["Nobody on the team is working right now."]


def asked(d: dict) -> list:
    out = []
    for o in orders.recent():
        line = f"{o['id']} · {orders.STATES[o['state']]} · asked {core.nice(o['at'])}: {o['order'][:300]}"
        if o["state"] == "working" and o.get("now"):
            line += f"\n   Doing now: {o['now']}"
        if o.get("answer"):
            line += f"\n   Result: {o['answer'][:700]}"
        out.append(line)
    return out or ["Nothing yet."]


def videos(d: dict) -> list:
    out, names = [], {k: g["name"] for k, g in studio_desk.groups.all_().items()}
    for v in studio_desk.home()["videos"]:
        owner = {"person": "waits for a person", "clipper": "Clipper's turn"}.get(v["who"], "")
        when = f" · {'posted' if v['stage'] == 'posted' else 'goes out'} {core.nice(v['at'])}" if v["at"] and v["stage"] != "dropped" else ""
        out.append(f"{v['id']} · {v['title']} · {v['stage']} · next: {v['next'] or 'nothing'}{f' ({owner})' if owner else ''}{when}"
                   + (f" · group {names.get(v['group'], v['group'])}" if v["group"] else "")
                   + "".join(f"\n   {studio_desk.posting.NAMES[r['platform']]}: {r['state']}{' ' + core.nice(r['at']) if r['at'] else ''}" for r in v["times"]))
    return out[-40:] or ["No videos yet."]


def one(vid: str) -> list:
    """One video in full: plan, script, facts, post."""
    v, info = studio_desk.one(vid), core.where(vid)
    p, post = v["plan"], v["post"]
    out = [f"{vid} · {info['title']}", f"Languages: voice {core.LANGS.get(info['voice'], '?')}, captions {core.LANGS.get(info['captions'], '?')}"]
    if p:
        out.append(f"Plan: {p.get('format')}, {p.get('seconds')} seconds. Hook: {p.get('hook')}. Look: {p.get('look')}. Why: {p.get('why')}")
    if v["scenes"]:
        out.append("Script, the spoken words:")
        out += [f"{i}. {s['voice']}" + (f"\n   Shot: {s['shot']}" if s["shot"] else "") + (f"\n   On screen: {s['screen']}" if s["screen"] else "")
                for i, s in enumerate(v["scenes"], 1)]
    if post.get("title"):
        out += [f"Post title: {post['title']}", f"Post text: {core.post_text(vid)}"]
    if v["claims"]:
        out.append("Facts checked:")
        out += [f"- {c['verdict']}: {c['claim']} {' '.join(c['sources'][:2])}".rstrip() for c in v["claims"]]
    if info.get("open"):
        out.append("Still open: " + "; ".join(info["open"]))
    files = [name for name, draft in (("a draft", True), ("the final video", False)) if core.video_file(vid, draft).exists()]
    out.append(f"Files: {' and '.join(files) or 'no video file yet'}")
    if v["numbers"]:
        n = v["numbers"]
        out.append(f"Numbers: {n['views']} views, {n['comments']} comments, {n['shares']} shares, {n['saves']} saves")
    return out


def which(text: str) -> list:
    """The videos worth giving in full: the ones that are named, then the newest that are being made."""
    all_ = {v["id"]: v for v in core.all_videos()}
    named = [x for x in dict.fromkeys(f"CL-{int(n):04d}" for n in re.findall(r"\bCL-?0*(\d{1,4})\b", text, re.I)) if x in all_]
    open_ = [k for k, v in sorted(all_.items(), reverse=True) if v["stage"] not in ("dropped", "scheduled") and k not in named]
    return (named + open_)[:FULL]


def ideas(d: dict) -> list:
    home = studio_desk.home()
    out = [f"Group {g['id']} · {g['name']} · {'on' if g['on'] else 'paused'} · posts {g['reads']}" for g in home["groups"]]
    out += [f"Idea · {i['title']}" + (f" · score {i['score']}" if i["score"] else "") + (f" · planned {core.nice(i['planned'])}" if i["planned"] else "")
            for i in home["ideas"] if i["open"]][:15]
    return out or ["No groups and no open ideas."]


def money(d: dict) -> list:
    s, caps = limits.spent(), {k: limits.cap(k) for k in ("day", "month")}
    of = lambda k: f" of ${caps[k]:.2f}" if caps[k] is not None else " (no limit)"
    return [f"Voices and clips this month: ${core.spent():.2f} of ${core.number('CLIPPER_MONTHLY_USD'):.2f}",
            f"Claude, at API prices: ${s['day']:.2f}{of('day')} today, ${s['month']:.2f}{of('month')} this month. "
            + ("This is real money." if limits.billing() == "api" else "The Claude subscription covers it."), *([limits.stop()] if limits.stop() else [])]


def views(d: dict) -> list:
    return [f"{v['id']} · {v['title']} · {v['views']} views, {v['comments']} comments · out since {core.nice(v['at'])}" for v in studio_desk.posted()[:10]] or ["Nothing is posted yet."]


def problems(d: dict) -> list:
    # what the guard refused is for whoever works on Clipper's code; a video that waits for a person is already under Videos
    return [f"{p['where']}: {p['text'][:300]}" for p in d.get("problems") or [] if p.get("where") not in ("guard", "videos")][:8] or ["None known."]


PARTS = (("Clipper", clipper), ("What the team is doing now", now), ("Work passed on from Telegram", asked), ("Videos", videos),
         ("Groups and ideas", ideas), ("Money", money), ("Views", views), ("Problems", problems))


def gather(text: str = "") -> str:
    """Everything the messenger may need for this message."""
    live, out = dashboard(), []

    def part(name, fn, *a):
        try:
            lines = fn(*a)
        except Exception as e:                  # one damaged file does not hide the others
            lines = [f"This could not be read ({e if isinstance(e, core.Problem) else type(e).__name__})."]
        out.append(f"## {name}\n" + "\n".join(lines))
    for name, fn in PARTS:
        part(name, fn, live)
    try:
        full = which(text)
    except Exception:
        full = []                               # the list above already says what is damaged
    for vid in full:
        part(f"{vid} in full", one, vid)
    return "\n\n".join(out)[:MOST]


if __name__ == "__main__":
    print(gather(" ".join(sys.argv[1:])))
