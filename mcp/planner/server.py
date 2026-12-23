"""Planning for Clipper: the groups (series on one subject), the plan of each video, and when it goes out.

A group counts only after a person taps Save in Telegram, and the studio switches are changed only there (/studio).
"""
import pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "lib"))
import core, groups, switches, tg
from core import Problem
from mcpkit import MCPServer, tool

mcp = MCPServer("planner")


@tool(mcp)
def list_groups() -> dict:
    """Every group: subject, audience, languages, length, posting times, and `ideas_needed` = how many new topics would
    fill its free posting times in the next 7 days. Titles already suggested are listed, so they are not repeated."""
    topics = core.load("topics.json").values()
    return {"groups": [{"id": k, **g, "posts": groups.times_text(g["slots"]), "ideas_needed": groups.need(k),
                        "already_suggested": [t["title"] for t in topics if t.get("group") == k][-60:]} for k, g in groups.all_().items()],
            "now": core.nice(core.now())}


@tool(mcp)
def propose_group(name: str, subject: str, audience: str, voice_language: str, caption_language: str, seconds: int,
                  slots: list[dict], style: str = "", group_id: str = "") -> dict:
    """Send a new group, or a changed one (group_id), to Telegram for a tap. Languages: bn or en. seconds: 15 to 90.
    slots = weekly posting times in Dhaka time: [{"day": "sun", "time": "20:00"}]. style = tone and look, in one line."""
    return tg.ask_group({"name": name.strip(), "subject": subject.strip(), "audience": audience.strip(), "voice_language": voice_language,
                         "caption_language": caption_language, "seconds": seconds, "slots": slots, "style": style.strip()}, group_id)


@tool(mcp)
def save_plan(video_id: str, plan: dict) -> dict:
    """The plan of one video, before its script: {format, hook, seconds (15 to 90), beats: [{what, seconds}], look, why}.
    format = the kind of video; hook = the idea of the first two seconds; look = how it is shown; why = why people watch it to the end."""
    d = core.folder(video_id)
    if core.is_dropped(video_id):
        raise Problem(f"{video_id} was dropped")
    if not core.approval_problem(video_id, "script"):
        raise Problem(f"the script of {video_id} is already approved, so its plan stays as it is")
    bad = core.plan_problems(plan)
    if bad:
        raise Problem("not saved: " + "; ".join(bad))
    core.write_json(d / "plan.json", {k: plan[k] for k in ("format", "hook", "seconds", "beats", "look", "why")})
    return {"saved": True, "next": core.where(video_id)["next"]}


@tool(mcp)
def get_plan(video_id: str) -> dict:
    """The plan of one video, its group, the length it should have, and what may be used to make it."""
    return {"plan": core.read(video_id, "plan.json"), "group": groups.of(video_id), "topic": core.read(video_id, "video.json").get("topic"),
            "wanted_seconds": core.wanted_seconds(video_id), "video_engine": switches.VIDEO[switches.get("video")],
            "scenes_may_be": sorted(switches.SCENES[switches.get("video")])}


@tool(mcp)
def next_slot(video_id: str, platform: str = "") -> dict:
    """When this video goes out on this platform (youtube, facebook or instagram): the time a person chose, else the date on Clipper's
    calendar, else the group's next free posting time. Ask once for each platform: they can differ."""
    t = _desk().posting.due_for(video_id, platform)
    return {"due_at": t.isoformat(), "reads": core.nice(t)}


def _desk():
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "scripts"))
    import studio_desk
    return studio_desk


def _known(platform: str) -> list:
    if platform and platform not in core.PLATFORMS:
        raise Problem("platform must be youtube, facebook or instagram")
    return [platform] if platform else []


@tool(mcp)
def set_time(video_id: str, due_at: str, platform: str = "") -> dict:
    """Change when a video goes out, only when a person asked for it. due_at = ISO time, Dhaka when it has no offset. platform =
    youtube, facebook or instagram; leave it empty for all. Works before and after scheduling: a post that already waits in Buffer
    or on YouTube is moved there and keeps its text. Never cancel and schedule again to change a time."""
    return _desk().plan(video_id, due_at, _known(platform))


@tool(mcp)
def take_off(video_id: str, platform: str, reason: str) -> dict:
    """Take a video off one platform, only when a person asked for it. It stays off until someone gives it a time there (set_time)."""
    if not _known(platform):
        raise Problem("say which platform")
    return _desk().off(video_id, platform, reason)


@tool(mcp)
def studio_switches() -> dict:
    """What is chosen now: video engine, voice, who posts on each platform (buffer, meta or off), trend sources. Read only:
    a person changes these with /studio in Telegram."""
    return switches.now()


if __name__ == "__main__":
    mcp.run()
