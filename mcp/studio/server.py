"""Clipper's studio: the videos, their scripts and facts, pictures, voice and the finished file.

Each tool checks its own rules (lib/core.py), so a rule holds whoever calls it. Paid voice needs an approved
script and room in the monthly budget; the final video needs both the approved script and checked facts.
"""
import pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "lib"))
import core, film, tg
from core import Problem
from mcpkit import MCPServer, tool

mcp = MCPServer("studio")


def _open(vid: str) -> pathlib.Path:
    d = core.folder(vid)
    if core.is_dropped(vid):
        raise Problem(f"{vid} was dropped")
    if core.load("posts.json").get(vid):
        raise Problem(f"{vid} is already scheduled; cancel it in Buffer first if it must change")
    return d


@tool(mcp)
def list_videos() -> dict:
    """Every video, its stage, the next step and who owns it (clipper or person), plus this month's spending."""
    return {"videos": core.all_videos(), "paused": core.paused(), "dry_run": core.dry(), "subject": core.setting("CLIPPER_SUBJECT"),
            "audience": core.setting("CLIPPER_AUDIENCE"), "seconds": core.number("CLIPPER_SECONDS", 45), "now": core.nice(core.now()),
            "spent_usd": core.spent(), "monthly_usd": core.number("CLIPPER_MONTHLY_USD")}


@tool(mcp)
def start_video(title: str, voice_language: str, caption_language: str, request: str, group_id: str = "") -> dict:
    """Start a video a person asked for in a message (topics picked by button start by themselves).
    Languages: bn or en. request = their words. group_id = the group it belongs to, if any; then the group's languages count."""
    if group_id:
        import groups
        g = groups.all_().get(group_id)
        if not g:
            raise Problem(f"there is no group {group_id}")
        voice_language, caption_language = g["voice_language"], g["caption_language"]
    if voice_language not in core.LANGS or caption_language not in core.LANGS:
        raise Problem("languages must be bn or en")
    return {"video": tg.new_video({"title": title.strip(), "why": "asked for", "angle": request.strip(), "group": group_id}, voice_language, caption_language)}


@tool(mcp)
def get_video(video_id: str) -> dict:
    """Everything about one video: topic, plan, script, facts, storyboard, saved pictures, its style and what is open."""
    core.folder(video_id)
    import styles
    return {"where": core.where(video_id), "style": styles.about(video_id), "scenes_may_be": styles.scenes(video_id), **{k: core.read(video_id, k + ".json") for k in ("video", "plan", "script", "facts", "storyboard", "media")}}


@tool(mcp)
def save_script(video_id: str, script: dict) -> dict:
    """Save the whole script: {title, voice_language, caption_language, scenes: [{voice, caption (only when the
    languages differ), shot, screen (every word shown in the picture besides the captions, one line each)}], post: {title, description, youtube_category (default "27"),
    hashtags: {instagram: [exactly 5], youtube: [up to 60], facebook: [up to 30]}, hashtag_research: [{tag, what, url}]}}.
    hashtag_research = what a source showed about a hashtag, with its https link; needed for the five of Instagram. It is not posted.
    A changed script needs a new fact check and a new approval."""
    d = _open(video_id)
    info = core.read(video_id, "video.json")
    script = {**script, "voice_language": info["voice_language"], "caption_language": info["caption_language"]}
    bad = core.script_problems(script)
    if bad:
        raise Problem("not saved: " + "; ".join(bad))
    core.write_json(d / "script.json", script)
    words = sum(len(x["voice"].split()) for x in script["scenes"])
    return {"saved": True, "hashtags": {x: f"{len(script['post']['hashtags'][x])} of {n}" for x, n in core.HASHTAGS.items()}, "scenes": len(script["scenes"]), "about_seconds": round(words / 2.3), "wanted_seconds": core.wanted_seconds(video_id)}


@tool(mcp)
def save_facts(video_id: str, scenes_checked: list[int], claims: list[dict]) -> dict:
    """Fact checker only. Every claim in the script, on-screen and post text: {claim, scene, verdict: supported |
    wrong | unproven, sources: [{url, says, primary}], note}. says = what that page states, in your own words."""
    d = _open(video_id)
    if any(c.get("verdict") not in ("supported", "wrong", "unproven") or not str(c.get("claim") or "").strip() for c in claims):
        raise Problem("every claim needs its text and a verdict: supported, wrong or unproven")
    core.write_json(d / "facts.json", {"script": core.script_print(video_id), "scenes_checked": scenes_checked, "claims": claims, "at": core.stamp()})
    bad = core.fact_problems(video_id)
    return {"ready": not bad, "problems": bad}


@tool(mcp)
def find_pictures(query: str, limit: int = 8) -> list[dict]:
    """Free pictures on Wikimedia Commons that we may use and crop (public domain, CC0 or CC BY)."""
    return film.find_pictures(query, limit)


@tool(mcp)
def save_media(video_id: str, url: str, name: str, credit: str, licence: str, page: str) -> dict:
    """Download a picture or clip for this video, with its licence and source page. Only from the hosts in
    clipper.env. The credit is added to the post text by itself."""
    _open(video_id)
    return film.save_media(video_id, url, name, credit, licence, page)


@tool(mcp)
def save_storyboard(video_id: str, scenes: list[dict]) -> dict:
    """What each scene shows, in script order. get_plan (planner) says which kinds may be used now:
    (that counts for the flat style; scenes_may_be in get_video is what this video uses, and style.read_first there says how)
    {cinema: {place, light, people, things, camera, labels}} = a scene in true 3D.
    {design: {html, css}} = a scene you animate: HTML and SVG in html, styles and @keyframes in css. The page is 1080x1920;
    var(--secs) is the scene's length; var(--bg), var(--text) and var(--accent) are the brand. No scripts, links or outside files.
    {card: {heading, number, text}} = a plain card. {file: "<name from save_media>"} = a picture or clip.
    Every word shown must be in the approved script (voice, caption or screen).
    Only when a person asked in words for another style of this video: also put style: cozy, cave, history, meme, summer, myth, desh, cinema, clay, paper, ink, tiny,
    pixel or flat in the first scene."""
    d = _open(video_id)
    import styles
    asked = scenes[0].get("style") if scenes and isinstance(scenes[0], dict) else ""
    styles.choose(video_id, asked or styles.of(video_id))
    bad = film.storyboard_problems(video_id, scenes)
    if bad:
        raise Problem("not saved: " + "; ".join(bad))
    core.write_json(d / "storyboard.json", {"scenes": scenes, "at": core.stamp()})
    return {"saved": True}


@tool(mcp)
def make_voice(video_id: str, draft: bool = True) -> dict:
    """Record the voice. draft=true: this Mac's voice, free, to check timing. draft=false: the real voice, paid,
    after the script is approved. Scenes already recorded with the same words are reused."""
    _open(video_id)
    return film.make_voice(video_id, draft)


@tool(mcp)
def render_video(video_id: str, draft: bool = True) -> dict:
    """Join voice, pictures and captions into a 1080x1920 video. draft=true makes draft.mp4; draft=false makes
    final.mp4 and needs the approved script and the real voice. In the cinematic style the final is filmed in the background
    for about three hours, in Faceless 3D for about half an hour: the answer then says filming, and your work on this video is done for now."""
    _open(video_id)
    return film.render(video_id, draft)


@tool(mcp)
def look_at_video(video_id: str, draft: bool = True) -> dict:
    """The technical check plus one picture with twelve moments of the video; open that picture with Read."""
    return {"frames": film.frames(video_id, draft), **film.check(video_id, draft)}


if __name__ == "__main__":
    mcp.run()
