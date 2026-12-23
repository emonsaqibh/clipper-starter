"""Buffer for Clipper: schedule a finished video, take it out again, read its numbers.

schedule_video takes only a video ID, a channel and a time. The file, title and text come from what was
approved, so nothing else can be posted. Both approvals are checked here again, whatever the guard said.
API: https://developers.buffer.com (GraphQL; media is uploaded to Buffer first and attached by ID).
"""
import base64, datetime, json, os, pathlib, sys, urllib.error, urllib.request
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "lib"))
import core, switches
from core import Problem
from mcpkit import MCPServer, tool

mcp = MCPServer("buffer")
API = os.environ.get("CLIPPER_BUFFER_API", "https://api.buffer.com")
UPLOADS = os.environ.get("CLIPPER_BUFFER_UPLOADS", "https://uploads.buffer.com/uploads")
UTC = datetime.timezone.utc
TEST = [{"id": f"test-{p}", "service": p, "name": f"{p} (test)"} for p in core.PLATFORMS]


def _spend():
    today, cap = f"{core.now():%Y-%m-%d}", int(core.number("BUFFER_MAX_REQUESTS_PER_DAY", 90))
    with core.change("buffer_requests.json") as d:
        n = d.get(today, 0)
        if n >= cap:
            raise Problem(f"today's Buffer requests are used up ({cap}); try again tomorrow")
        d.clear()
        d[today] = n + 1


def _call(url: str, body: bytes, head: dict, timeout: int) -> dict:
    key = core.secret("buffer")
    if not key:
        raise Problem("the Buffer key is not saved; run: bash scripts/secret.sh buffer")
    _spend()
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=body, headers={"Authorization": f"Bearer {key}", **head}), timeout=timeout) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        hint = {401: ": the key was refused", 403: ": the key needs the assets:write right", 429: f": too many requests, wait {e.headers.get('Retry-After', 'a few')} seconds"}
        raise Problem(f"Buffer answered HTTP {e.code}{hint.get(e.code, '')}") from None
    except Exception as e:
        raise Problem(f"cannot reach Buffer ({type(e).__name__})") from None


def _s(v) -> str:
    return json.dumps(str(v), ensure_ascii=False)


def _gql(query: str) -> dict:
    d = _call(API, json.dumps({"query": query}).encode(), {"Content-Type": "application/json"}, 40)
    if d.get("errors"):
        raise Problem(f"Buffer error: {d['errors'][0].get('message', '')}")
    return d.get("data") or {}


def _org() -> str:
    got = core.load("buffer_org.json").get("id")
    if not got:
        orgs = (_gql("query { account { organizations { id } } }").get("account") or {}).get("organizations") or []
        if len(orgs) != 1:
            raise Problem(f"expected one Buffer organization, found {len(orgs)}")
        got = orgs[0]["id"]
        with core.change("buffer_org.json") as d:
            d["id"] = got
    return got


def _channels() -> list:
    if core.dry():
        return TEST
    got = core.load("buffer_channels.json").get("channels")
    return got or list_channels()


def _platform(channel_id: str) -> str:
    c = next((x for x in _channels() if x["id"] == channel_id), None)
    if not c:
        raise Problem(f"channel {channel_id} is not connected in Buffer; use list_channels")
    if c["service"] not in core.platforms():
        raise Problem(f"{c['service']} is not in CLIPPER_PLATFORMS, or it is off in /studio")
    if switches.get(c["service"]) != "buffer":
        raise Problem(f"{c['service']} is not set to Buffer; it goes through {switches.get(c['service'])} (chosen with /studio in Telegram)")
    return c["service"]


def _waiting(channel_id: str) -> int:
    if core.dry():
        return 0
    d = _gql(f"query {{ posts(first: 50, input: {{ organizationId: {_s(_org())}, filter: {{ status: [scheduled], channelIds: [{_s(channel_id)}] }} }}) {{ edges {{ node {{ id }} }} }} }}")
    return len((d.get("posts") or {}).get("edges") or [])


def _meta(platform: str, vid: str) -> str:
    ai = "true" if core.setting("CLIPPER_AI_LABEL", "1") != "0" else "false"
    if platform == "youtube":
        cat = str((core.read(vid, "script.json").get("post") or {}).get("youtube_category") or "27")
        return f"youtube: {{ title: {_s(core.post_title(vid))}, categoryId: {_s(cat)}, privacy: public, madeForKids: false, isAiGenerated: {ai} }}"
    if platform == "instagram":
        return f"instagram: {{ type: reel, shouldShareToFeed: true, isAiGenerated: {ai} }}"
    return "facebook: { type: reel }"


@tool(mcp)
def list_channels() -> list[dict]:
    """Connected Buffer channels: id, service, name. Buffer's free plan allows 3."""
    if core.dry():
        return TEST
    got = _gql(f"query {{ channels(input: {{ organizationId: {_s(_org())} }}) {{ id name service }} }}").get("channels") or []
    with core.change("buffer_channels.json") as d:
        d["channels"] = got
    return got


@tool(mcp)
def schedule_video(video_id: str, channel_id: str, due_at: str) -> dict:
    """Schedule an approved video on one channel. due_at = ISO time, Dhaka when it has no offset. Title, text and
    file are taken from the approved version. One post per platform."""
    why = core.ready_to_post(video_id)
    if why:
        raise Problem(why)
    if core.paused():
        raise Problem("Clipper is paused (PAUSED file exists)")
    platform = _platform(channel_id)
    if platform in core.held(video_id):
        raise Problem(f"a person took {video_id} off {platform}; it goes out there only after they give it a time")
    if platform in (core.load("posts.json").get(video_id) or {}):
        raise Problem(f"{video_id} was already scheduled on {platform}")
    try:
        due = datetime.datetime.fromisoformat(due_at.replace("Z", "+00:00"))
    except ValueError:
        raise Problem("due_at must be a time like 2026-12-20T20:00")
    due = due.replace(tzinfo=core.TZ) if due.tzinfo is None else due
    if due < core.now() + datetime.timedelta(minutes=10):
        raise Problem("choose a time at least 10 minutes from now")
    text = core.post_text(video_id, platform)
    if core.dry():
        core.note_dry("buffer", {"video": video_id, "platform": platform, "due_at": due.isoformat(), "title": core.post_title(video_id), "text": text})
        return {"dry_run": True, "video": video_id, "platform": platform, "goes_out": core.nice(due)}
    cap = int(core.number("BUFFER_MAX_QUEUE_PER_CHANNEL", 10))
    if _waiting(channel_id) >= cap:
        raise Problem(f"{platform} already has {cap} posts waiting (Buffer's free plan); try again after one goes out")
    f = core.video_file(video_id)
    if f.stat().st_size > 100 * 1024 * 1024:
        raise Problem("the video is larger than the 100 MB Buffer takes in one upload")
    meta = ",".join(f"{k} {base64.b64encode(v.encode()).decode()}" for k, v in (("filename", f"{video_id}.mp4"), ("organizationId", _org())))
    data = f.read_bytes()
    asset = _call(UPLOADS, data, {"Tus-Resumable": "1.0.0", "Content-Type": "application/offset+octet-stream",
                                  "Upload-Length": str(len(data)), "Upload-Metadata": meta}, 300)
    if not asset.get("id"):
        raise Problem("Buffer did not keep the video; try again")
    # Written down before the post is made: if the answer gets lost, we look in Buffer instead of posting twice.
    with core.change("posts.json") as d:
        if platform in d.get(video_id, {}):
            raise Problem(f"{video_id} was already scheduled on {platform}")
        d.setdefault(video_id, {})[platform] = {"state": "sending", "channel": channel_id, "due_at": due.isoformat(), "at": core.stamp()}
    when = due.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    try:
        res = _gql(f"mutation {{ createPost(input: {{ text: {_s(text)}, channelId: {_s(channel_id)}, schedulingType: automatic, mode: customScheduled, "
                   f"dueAt: {_s(when)}, assets: [{{ video: {{ id: {_s(asset['id'])} }} }}], metadata: {{ {_meta(platform, video_id)} }} }}) "
                   "{ __typename ... on PostActionSuccess { post { id } } ... on MutationError { message } } }").get("createPost") or {}
    except Problem as e:
        if "cannot reach" in str(e) or "HTTP 5" in str(e):
            raise Problem(f"{e}. The post may or may not be in Buffer: a person must look, then clear it from state/posts.json")
        _forget(video_id, platform)
        raise
    pid = (res.get("post") or {}).get("id")
    if not pid:
        _forget(video_id, platform)
        raise Problem(f"Buffer refused the post: {res.get('message') or res.get('__typename') or 'no reason given'}")
    with core.change("posts.json") as d:
        d[video_id][platform].update(state="scheduled", id=pid)
    return {"video": video_id, "platform": platform, "buffer_post_id": pid, "goes_out": core.nice(due)}


def _forget(video_id, platform):
    with core.change("posts.json") as d:
        d.get(video_id, {}).pop(platform, None)
        if not d.get(video_id):
            d.pop(video_id, None)


def _is_at(post_id: str, due) -> bool:
    at = (_gql(f"query {{ post(input: {{ id: {_s(post_id)} }}) {{ status dueAt }} }}").get("post") or {}).get("dueAt")
    return bool(at) and abs((datetime.datetime.fromisoformat(str(at).replace("Z", "+00:00")) - due).total_seconds()) < 60


def move(video_id: str, platform: str, due) -> None:
    """Change when a waiting post goes out. Used by lib/posting.py. Text and video stay as they are in Buffer, also when a person
    corrected them there."""
    rec = (core.load("posts.json").get(video_id) or {}).get(platform) or {}
    if rec.get("state") != "scheduled" or rec.get("by") in ("meta", "youtube") or not rec.get("id"):
        raise Problem(f"Clipper has no waiting {platform} post for {video_id} in Buffer")
    post = _gql(f"query {{ post(input: {{ id: {_s(rec['id'])} }}) {{ status dueAt }} }}").get("post") or {}
    if post.get("status") not in ("scheduled", "error"):
        raise Problem(f"too late or not waiting: Buffer says this post is {post.get('status') or 'unknown'}")
    when = due.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    try:
        res = _gql(f"mutation {{ editPost(input: {{ id: {_s(rec['id'])}, mode: customScheduled, dueAt: {_s(when)}, metadata: {{ {_meta(platform, video_id)} }} }}) "
                   "{ __typename ... on PostActionSuccess { post { id dueAt } } ... on MutationError { message } } }").get("editPost") or {}
    except Problem as e:
        if not ("cannot reach" in str(e) or "HTTP 5" in str(e)):
            raise
        res = {}
    if res.get("message"):
        raise Problem(f"Buffer refused it: {res['message']}")
    if not _is_at(rec["id"], due):              # only what Buffer has now counts
        raise Problem("Buffer did not take the new time; look in Buffer")


@tool(mcp)
def cancel_video(video_id: str, platform: str, reason: str) -> dict:
    """Take a scheduled video out of Buffer before it goes out. reason = why, in one line. Only posts Clipper
    scheduled, and only while they are still waiting."""
    if len((reason or "").strip()) < 8:
        raise Problem("say why it is cancelled")
    if core.paused():
        raise Problem("Clipper is paused (PAUSED file exists)")
    rec = (core.load("posts.json").get(video_id) or {}).get(platform)
    if rec and rec.get("by") == "meta":
        raise Problem("this one was scheduled through Meta; a person must delete it in Meta Business Suite, Planner")
    if rec and rec.get("by") == "youtube":
        raise Problem("this one was scheduled straight on YouTube; a person must delete it in YouTube Studio, Content")
    if not rec or rec.get("state") != "scheduled":
        raise Problem(f"Clipper has no waiting {platform} post for {video_id}")
    if core.dry():
        core.note_dry("buffer", {"cancel": video_id, "platform": platform, "reason": reason})
        return {"dry_run": True}
    post = _gql(f"query {{ post(input: {{ id: {_s(rec['id'])} }}) {{ status dueAt }} }}").get("post") or {}
    if post.get("status") not in ("scheduled", "error"):
        raise Problem(f"too late or not waiting: Buffer says this post is {post.get('status') or 'unknown'}")
    res = _gql(f"mutation {{ deletePost(input: {{ id: {_s(rec['id'])} }}) {{ __typename ... on DeletePostSuccess {{ id }} }} }}").get("deletePost") or {}
    if res.get("__typename") != "DeletePostSuccess":
        raise Problem(f"Buffer did not cancel the post ({res.get('__typename') or 'no answer'}); a person must do it in Buffer")
    with core.change("cancelled.json") as d:
        d[rec["id"]] = {"video": video_id, "platform": platform, "reason": reason, "at": core.stamp()}
    _forget(video_id, platform)
    return {"cancelled": True, "video": video_id, "platform": platform}


@tool(mcp)
def video_numbers(video_id: str) -> dict:
    """Views and engagement of a posted video, per platform (Buffer refreshes them about once a day)."""
    out = {}
    for platform, rec in (core.load("posts.json").get(video_id) or {}).items():
        if rec.get("id") and rec.get("by") not in ("meta", "youtube") and not core.dry():
            p = _gql(f"query {{ post(input: {{ id: {_s(rec['id'])} }}) {{ status metrics {{ type name value unit }} metricsUpdatedAt }} }}").get("post") or {}
            out[platform] = {"status": p.get("status"), "numbers": p.get("metrics") or [], "as_of": p.get("metricsUpdatedAt"), "went_out": core.nice(rec["due_at"])}
    return out


if __name__ == "__main__":
    mcp.run()
