#!/usr/bin/env python3
"""Clipper's guard: runs before every tool call. Exit 2 = blocked, and the reason goes back to Claude.

The connectors already check approvals, facts and money themselves. The guard adds who may do what:
1. Only Clipper's own connectors work here. Connectors of the Claude account or another project are blocked.
2. Notion, Drive and Higgsfield work only under Clipper's own sign-ins (started with scripts/clipper.sh or a
   job), so a session opened another way can never write into another workspace.
3. Only Clipper itself talks to people (Telegram, email). Only the fact checker saves facts. Only the publisher
   (or Clipper) schedules. Only the video maker (or Clipper) spends money.
4. AI clips: never in dry run or when paused, only with an approved script waiting, and capped per day.
5. Nothing may change approvals, settings, the rules themselves or the pause file.
Fails closed: if it cannot check, it blocks.
"""
import json, os, pathlib, re, sys

try:
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "lib"))
    import core
except Exception as e:
    print(f"Clipper guard cannot start ({type(e).__name__}), so everything is blocked", file=sys.stderr)
    sys.exit(2)

OURS = {"telegram", "studio", "buffer", "email", "notion", "gdrive", "higgsfield", "planner", "trends", "meta", "youtube"}
SIGNED_IN = {"notion", "gdrive", "higgsfield"}
LOCKED = ("state", "config", "hooks", "lib", "mcp", ".claude-home", "PAUSED", "clipper.env", ".mcp.json", ".claude/settings.json")
MAKES = re.compile(r"generat|create|animate|upscale|render|edit|text_to|image_to|run", re.I)


def log(text):
    (core.OUT / "logs").mkdir(parents=True, exist_ok=True)
    with (core.OUT / "logs" / "guard.log").open("a", encoding="utf-8") as f:
        f.write(f"{core.stamp()} {text}\n")


def block(why):
    log("BLOCK " + why)
    print(f"Clipper guard: {why}", file=sys.stderr)
    sys.exit(2)


def own_home() -> bool:
    home = os.environ.get("CLAUDE_CONFIG_DIR", "")
    return bool(home) and pathlib.Path(home).resolve() == (core.ROOT / ".claude-home").resolve()


def is_locked(path: str) -> bool:
    p = pathlib.Path(path).expanduser()
    p = (p if p.is_absolute() else core.ROOT / p).resolve()
    return any(p == (core.ROOT / x).resolve() or (core.ROOT / x).resolve() in p.parents for x in LOCKED)


def check_mcp(server, name, inp, who):
    if server not in OURS:
        block(f"'{server}' is not one of Clipper's connectors")
    if server in SIGNED_IN and not own_home():
        block(f"{server} is only used under Clipper's own sign-in; open Clipper with: bash scripts/clipper.sh")
    if server in ("telegram", "email") and who:
        block(f"only Clipper itself talks to people; '{who}' must hand its text or question back")
    if server == "studio":
        if name == "save_facts" and who != "fact-checker":
            block("only the fact-checker saves facts, so nobody checks their own script")
        if name == "save_script" and who == "fact-checker":
            block("the fact-checker does not rewrite the script; hand the corrections back")
        if name in ("make_voice", "render_video") and inp.get("draft", True) is not True and who not in ("", "video-maker"):
            block(f"only the video-maker makes the final voice and video, not '{who}'")
    if server == "buffer" and name in ("schedule_video", "cancel_video") and who not in ("", "publisher"):
        block(f"only the publisher schedules or cancels, not '{who}'")
    if server in ("meta", "youtube") and name == "schedule_video" and who not in ("", "publisher"):
        block(f"only the publisher schedules, not '{who}'")
    if server == "planner" and name == "propose_group" and who:
        block(f"only Clipper itself talks to people; '{who}' must hand its idea for a group back")
    if server == "planner" and name == "save_plan" and who not in ("", "creative-planner"):
        block(f"only the creative-planner plans a video, not '{who}'")
    if server == "notion" and re.search(r"delete|trash", name, re.I):
        block("Clipper never deletes pages in Notion")
    if server == "gdrive" and re.search(r"trash|delete|share|permission", name, re.I) and not name.startswith("get_"):
        block("Clipper never deletes or shares files in Drive")
    if server == "higgsfield" and MAKES.search(name):
        if who not in ("", "video-maker"):
            block(f"only the video-maker makes clips, not '{who}'")
        import switches
        if switches.get("video") != "mixed":
            block("AI clips are off; a person can turn them on with /studio in Telegram (video: animations, pictures and AI clips)")
        if core.paused() or core.dry():
            block("no paid clips while Clipper is paused or in dry run; use pictures and cards")
        if not any(v["stage"] == "script approved" for v in core.all_videos()):
            block("no video has an approved script waiting to be made")
        cap, today = int(core.number("CLIPPER_CLIPS_PER_DAY")), f"{core.now():%Y-%m-%d}"
        with core.change("clips.json") as d:
            n = d.get(today, 0)
            if n < cap:
                d.clear()
                d[today] = n + 1
        if n >= cap:
            block(f"today's limit for AI clips is reached ({cap}, CLIPPER_CLIPS_PER_DAY); use pictures and cards")


def main():
    ev = json.load(sys.stdin)
    tool, inp = ev.get("tool_name", ""), ev.get("tool_input") or {}
    who = (ev.get("agent_type") or ("subagent" if ev.get("agent_id") else "")).strip()
    if tool.startswith("mcp__"):
        _, server, name = (tool.split("__", 2) + ["", ""])[:3]
        check_mcp(server, name, inp, who)
        log(f"ALLOW {who or 'clipper'} {server}.{name}")
    elif tool in ("Write", "Edit", "NotebookEdit"):
        path = str(inp.get("file_path") or inp.get("notebook_path") or "")
        if is_locked(path):
            block(f"{path} is locked; explain the change and a person will make it")
    elif tool == "Bash" and os.environ.get("CLIPPER_HEADLESS") == "1":
        block("jobs do not use the terminal; everything Clipper needs is in its connectors")
    elif tool == "Bash" and re.search(r"(^|[\s\"'/=<>|;&(])(state|config|\.claude-home|PAUSED|clipper\.env|guard\.py)(?=$|[\s\"'/;|&)<>])|security\s|CLIPPER_[A-Z_]+=|telegram-listen", str(inp.get("command") or "")):
        block("this command touches approvals, secrets or settings; a person must run it")
    sys.exit(0)


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as e:
        print(f"Clipper guard could not check this ({type(e).__name__}: {e}), so it is blocked", file=sys.stderr)
        sys.exit(2)
