"""YouTube for Clipper: schedule an approved video straight on the channel, without Buffer and its daily limit.

Used only when a person chose "YouTube direct" for YouTube in /studio. The same rules as Buffer and Meta: both approvals are
checked here again, and file, title and text come from the approved version.
"""
import datetime, pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "lib"))
import core, switches, youtube
from core import Problem
from mcpkit import MCPServer, tool

mcp = MCPServer("youtube")
LOOK = "a person must look in YouTube Studio, Content, then clear it from state/posts.json"


@tool(mcp)
def schedule_video(video_id: str, due_at: str) -> dict:
    """Schedule an approved video on the YouTube channel. due_at = ISO time, Dhaka when it has no offset, at least 15 minutes
    from now. Title, text and file are taken from the approved version."""
    why = core.ready_to_post(video_id)
    if why:
        raise Problem(why)
    if core.paused():
        raise Problem("Clipper is paused (PAUSED file exists)")
    if "youtube" not in core.platforms() or switches.get("youtube") != "youtube":
        raise Problem("YouTube is not set to YouTube direct; a person chooses that with /studio in Telegram")
    if "youtube" in core.held(video_id):
        raise Problem(f"a person took {video_id} off youtube; it goes out there only after they give it a time")
    if "youtube" in (core.load("posts.json").get(video_id) or {}):
        raise Problem(f"{video_id} was already scheduled on youtube")
    try:
        due = datetime.datetime.fromisoformat(due_at.replace("Z", "+00:00"))
    except ValueError:
        raise Problem("due_at must be a time like 2026-12-20T20:00")
    due = due.replace(tzinfo=core.TZ) if due.tzinfo is None else due
    if due < core.now() + datetime.timedelta(minutes=15):           # YouTube publishes at once when the time has passed
        raise Problem("choose a time at least 15 minutes from now")
    title, text = core.post_title(video_id), core.post_text(video_id, "youtube")
    bad = youtube.problems(title, text)
    if bad:
        raise Problem("; ".join(bad))
    if core.dry():
        core.note_dry("youtube", {"video": video_id, "due_at": due.isoformat(), "title": title, "text": text})
        return {"dry_run": True, "video": video_id, "platform": "youtube", "goes_out": core.nice(due)}
    ours = []

    def sending():
        # Written down before the film goes out: if the answer gets lost, a person looks instead of it being posted twice.
        with core.change("posts.json") as d:
            if "youtube" in d.get(video_id, {}):
                raise Problem(f"{video_id} was already scheduled on youtube")
            d.setdefault(video_id, {})["youtube"] = {"state": "sending", "by": "youtube", "due_at": due.isoformat(), "at": core.stamp()}
        ours.append(True)

    category = str((core.read(video_id, "script.json").get("post") or {}).get("youtube_category") or "27")
    try:
        got = youtube.upload(core.video_file(video_id).read_bytes(), title, text, category, due, core.setting("CLIPPER_AI_LABEL", "1") != "0", sending)
    except youtube.Lost as e:
        raise Problem(f"{e}. The video may or may not be on YouTube: {LOOK}" if ours else f"{e}; nothing was uploaded, try again")
    except Problem:
        if ours:
            _forget(video_id)
        raise
    with core.change("posts.json") as d:
        d[video_id]["youtube"]["id"] = str(got.get("id") or "")
        if got.get("id") and youtube.timed(got):
            d[video_id]["youtube"]["state"] = "scheduled"
    if not got.get("id"):
        raise Problem(f"YouTube took the video but did not say which one it is: {LOOK}")
    if not youtube.timed(got):
        raise Problem(f"YouTube has the video but did not keep its publish time, so it may not go out by itself: {LOOK}")
    return {"video": video_id, "platform": "youtube", "youtube_id": got["id"], "goes_out": core.nice(due), "see": "YouTube Studio, Content"}


def _forget(video_id):
    with core.change("posts.json") as d:
        d.get(video_id, {}).pop("youtube", None)
        if not d.get(video_id):
            d.pop(video_id, None)


@tool(mcp)
def video_numbers(video_id: str) -> dict:
    """Where a video posted through YouTube direct stands (scheduled, sent, or why YouTube refused it), and its views, likes and
    comments."""
    rec = (core.load("posts.json").get(video_id) or {}).get("youtube") or {}
    if rec.get("by") != "youtube" or not rec.get("id") or core.dry():
        return {}
    return {"youtube": {**youtube.look(rec["id"]), "as_of": core.stamp(), "went_out": core.nice(rec["due_at"])}}


if __name__ == "__main__":
    mcp.run()
