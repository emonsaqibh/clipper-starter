"""Sends finished drafts to Telegram by itself, so a person can watch a video as soon as it is made.

A final video goes out with its Approve buttons (lib/tg.py, ask). A draft had nothing that sent it: when the final could not
be made, for example without a voice budget, nobody in Telegram ever saw the video. Plain code does this, not Claude, so it
is never forgotten. Called after every job (run_job.py) and after answering in Telegram (telegram_chat.py).

Each version goes out once. Nothing is sent while Clipper is paused or in dry run: it goes out once that is over.
"""
import fcntl, pathlib, re, sys, tempfile, time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "lib"))
import core, film, switches, tg

SENT = "drafts_sent.json"
QUIET, TRIES = 300, 3                       # seconds a draft must be left alone, and how often one version is tried
DONE = {"dropped", "video ready", "video sent", "approved", "scheduled"}     # a final exists or nobody wants it


def on() -> bool:
    return core.setting("CLIPPER_SEND_DRAFTS", "1") != "0"


def waiting(since: float) -> list:
    """Drafts to send: [(video, fingerprint)]. One that may still be worked on waits, unless it was made since `since`."""
    out, sent = [], core.load(SENT)
    for v in core.all_videos():
        vid, f = v["id"], core.video_file(v["id"], draft=True)
        if v["stage"] in DONE or not f.exists():
            continue
        made = f.stat().st_mtime
        newer = [x for x in ("script.json", "storyboard.json") if (core.folder(vid) / x).exists() and (core.folder(vid) / x).stat().st_mtime > made]
        if newer or (made < since or not since) and time.time() - made < QUIET:
            continue                        # the words or pictures changed after it, or it is being made right now
        mark, old = core.file_sha(f), sent.get(vid) or {}
        if old.get("file") != mark or not old.get("message") and old.get("tries", 0) < TRIES:
            out.append((vid, mark))
    return out


def blockers(vid: str, check: dict) -> list:
    """Why this is still a draft, in words for the person who can do something about it."""
    out, short = [], lambda why: re.split(r"[;(]", why)[0].strip()
    import styled
    if styled.filming(vid)[1:] == ("",):
        return ["it is being filmed in full quality now, which takes about three hours in the style Cinematic and half an hour in Faceless 3D. This is only a quick, rough draft"]
    if core.approval_problem(vid, "script"):
        out.append("the script is not approved yet")
    out += [short(p) if "seconds long" not in p else p.replace("; keep it between 3 and 90", ", and 90 is the limit") for p in check["problems"]]
    who, lang = switches.voice(), core.read(vid, "script.json").get("voice_language")
    why = who.problem(lang) if lang in core.LANGS else ""
    if why:
        out.append(f"the real voice is not ready: {short(why)}")
    elif who.PAID and core.number("CLIPPER_MONTHLY_USD") <= core.spent():
        out.append("there is no voice budget left this month (dashboard, Settings, Limits)")
    return out


def caption(vid: str, check: dict) -> str:
    secs, why = round(check["seconds"]), blockers(vid, check)
    title = core.read(vid, "script.json").get("title") or core.read(vid, "video.json").get("title", "")
    return "\n".join([f"🎬 {vid} · draft to watch", title, f"{secs // 60}:{secs % 60:02d}, with the free test voice", "",
                      *(["Before it can be final:", *[f"• {w[0].upper()}{w[1:]}" for w in why], ""] if why else []),
                      f"Tell me here what to change in {vid}."])[:1020]


def send(vid: str, mark: str) -> None:
    f, check = core.video_file(vid, draft=True), film.check(vid, draft=True)
    with core.change(SENT) as d:            # counted before it goes out, so a lost answer cannot repeat it for ever
        old = d.get(vid) or {}
        d[vid] = {"file": mark, "tries": old.get("tries", 0) + 1 if old.get("file") == mark else 1, "at": core.stamp()}
    with tempfile.TemporaryDirectory(prefix="clipper-") as t:
        if f.stat().st_size > tg.MAX_VIDEO:     # only the copy for Telegram gets smaller
            small = pathlib.Path(t) / f"{vid}.mp4"
            film.ffmpeg("-i", f, "-vf", "scale=720:-2", "-c:v", "libx264", "-crf", "28", "-maxrate", "2M", "-bufsize", "4M", "-c:a", "copy", "-movflags", "+faststart", small)
            f = small
        m = tg.api("sendVideo", {"chat_id": tg.chat(), "caption": caption(vid, check), "width": check["width"], "height": check["height"],
                                 "duration": round(check["seconds"]), "supports_streaming": True}, file=("video", f), timeout=300)
    with core.change(SENT) as d:
        d[vid]["message"] = m["message_id"]


def send_new(since: float = 0, say=print) -> list:
    """Send what is waiting, and say what happened. It never raises: the work that called it goes on."""
    out = []
    try:
        if not on() or core.paused() or core.dry():
            return out
        core.STATE.mkdir(parents=True, exist_ok=True)
        with (core.STATE / ".send-videos.lock").open("w") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return out                  # someone else is sending them now
            for vid, mark in waiting(since):
                try:
                    send(vid, mark)
                    out.append(vid)
                    say(f"sent the draft of {vid} to Telegram")
                except core.Problem as e:
                    say(f"could not send the draft of {vid} to Telegram: {e}")
    except Exception as e:
        say(f"could not look for drafts to send: {e if isinstance(e, core.Problem) else type(e).__name__}")
    return out


if __name__ == "__main__":
    send_new()
