"""Meta for Clipper: schedule an approved video as a Reel on the Facebook Page. It then shows in Meta Business Suite, Planner.

Used only when a person chose Meta for Facebook in /studio. The same rules as Buffer: both approvals are checked here again,
and file and text come from the approved version. Instagram stays with Buffer, because Meta's API has no way to schedule there.
API: https://developers.facebook.com/docs/video-api/guides/reels-publishing/
"""
import datetime, json, os, pathlib, sys, urllib.error, urllib.parse, urllib.request
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "lib"))
import core, switches
from core import Problem
from mcpkit import MCPServer, tool

mcp = MCPServer("meta")
VERSION = "v27.0"
API = os.environ.get("CLIPPER_META_API", "https://graph.facebook.com")
UPLOADS = os.environ.get("CLIPPER_META_UPLOADS", "https://rupload.facebook.com")


def _page() -> str:
    p = core.setting("META_PAGE_ID")
    if not p.isdigit():
        raise Problem("META_PAGE_ID in clipper.env must be the number of the Facebook Page")
    return p


def _call(url: str, body: bytes, head: dict, timeout: int = 60) -> dict:
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=body, headers=head), timeout=timeout) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        try:
            why = str(json.load(e)["error"]["message"])[:200]
        except Exception:
            why = ""
        raise Problem(f"Meta answered HTTP {e.code}{': ' + why if why else ''}") from None
    except Exception as e:
        raise Problem(f"cannot reach Meta ({type(e).__name__})") from None


def _reels(**fields) -> dict:
    # the key travels in the body, never in the address
    return _call(f"{API}/{VERSION}/{_page()}/video_reels", urllib.parse.urlencode({**fields, "access_token": _key()}).encode(),
                 {"Content-Type": "application/x-www-form-urlencoded"})


def _key() -> str:
    k = core.secret("meta")
    if not k:
        raise Problem("the Meta key is not saved; run: bash scripts/secret.sh meta")
    return k


@tool(mcp)
def schedule_video(video_id: str, due_at: str) -> dict:
    """Schedule an approved video on the Facebook Page. due_at = ISO time, Dhaka when it has no offset, between 15 minutes
    and 28 days from now. Text and file are taken from the approved version."""
    why = core.ready_to_post(video_id)
    if why:
        raise Problem(why)
    if core.paused():
        raise Problem("Clipper is paused (PAUSED file exists)")
    if "facebook" not in core.platforms() or switches.get("facebook") != "meta":
        raise Problem("Facebook is not set to Meta; a person chooses that with /studio in Telegram")
    if "facebook" in core.held(video_id):
        raise Problem(f"a person took {video_id} off facebook; it goes out there only after they give it a time")
    if "facebook" in (core.load("posts.json").get(video_id) or {}):
        raise Problem(f"{video_id} was already scheduled on facebook")
    try:
        due = datetime.datetime.fromisoformat(due_at.replace("Z", "+00:00"))
    except ValueError:
        raise Problem("due_at must be a time like 2026-12-20T20:00")
    due = due.replace(tzinfo=core.TZ) if due.tzinfo is None else due
    if not datetime.timedelta(minutes=15) <= due - core.now() <= datetime.timedelta(days=28):
        raise Problem("Meta takes times between 15 minutes and 28 days from now")
    text = core.post_text(video_id, "facebook")
    if core.dry():
        core.note_dry("meta", {"video": video_id, "due_at": due.isoformat(), "text": text})
        return {"dry_run": True, "video": video_id, "platform": "facebook", "goes_out": core.nice(due)}
    data = core.video_file(video_id).read_bytes()
    vid = str(_reels(upload_phase="start").get("video_id") or "")
    if not vid.isdigit():
        raise Problem("Meta did not start the upload; try again")
    sent = _call(f"{UPLOADS}/video-upload/{VERSION}/{vid}", data, {"Authorization": f"OAuth {_key()}", "offset": "0", "file_size": str(len(data)),
                                                                   "Content-Type": "application/octet-stream"}, 600)
    if not sent.get("success"):
        raise Problem("Meta did not keep the video; try again")
    # Written down before the post is made: if the answer gets lost, a person looks instead of it being posted twice.
    with core.change("posts.json") as d:
        if "facebook" in d.get(video_id, {}):
            raise Problem(f"{video_id} was already scheduled on facebook")
        d.setdefault(video_id, {})["facebook"] = {"state": "sending", "by": "meta", "id": vid, "due_at": due.isoformat(), "at": core.stamp()}
    try:
        done = _reels(upload_phase="finish", video_id=vid, video_state="SCHEDULED", scheduled_publish_time=int(due.timestamp()), description=text,
                      is_ai_generated="true" if core.setting("CLIPPER_AI_LABEL", "1") != "0" else "false")
    except Problem as e:
        if "cannot reach" in str(e) or "HTTP 5" in str(e):
            raise Problem(f"{e}. The post may or may not be in Meta Business Suite: a person must look, then clear it from state/posts.json")
        _forget(video_id)
        raise
    if not done.get("success"):
        _forget(video_id)
        raise Problem("Meta refused the post")
    with core.change("posts.json") as d:
        d[video_id]["facebook"]["state"] = "scheduled"
    return {"video": video_id, "platform": "facebook", "goes_out": core.nice(due), "see": "Meta Business Suite, Planner"}


def _forget(video_id):
    with core.change("posts.json") as d:
        d.get(video_id, {}).pop("facebook", None)
        if not d.get(video_id):
            d.pop(video_id, None)


if __name__ == "__main__":
    mcp.run()
