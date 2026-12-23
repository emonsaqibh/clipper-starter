"""Makes a video in one of the styles (lib/styles.py). lib/film.py hands over to this for every style but the flat one.

The cinematic style takes about three hours to film and Faceless 3D about half an hour, so their final version is made by a program of
its own in the background (scripts/film_scenes.py). It keeps every finished picture, so after a pause or a restart of the Mac it goes on where it stopped.
"""
import concurrent.futures, inspect, math, os, pathlib, shutil, subprocess, sys, tempfile
import animate, cinema, core, desh, film, styles
from core import Problem

FILMED = {"cinema": (cinema, 5.5), "desh": (desh, desh.SECONDS)}      # the styles in true 3D: who films it, and about how many seconds a picture takes
FILMING = "filming.json"                 # in the video's folder while its final version is filmed in the background
BIGGEST = 44 * 8192                      # kilobits: Telegram takes 50 MB
HERE = False                             # True only in the background program
AT = {"before": 0, "folder": None}       # how far the film is: pictures of the scenes before, and where this scene's are


# ---------------------------------------------------------------- is the storyboard right
def _drawn(vid: str, design: dict) -> dict:
    """The design with the drawings of its story in it, when there are stories (lib/stories.py)."""
    try:
        import stories
    except ImportError:
        return design
    return stories.with_art(vid, design)


def problems(vid: str, scenes: list, script: dict) -> list:
    key, bad = styles.of(vid), []
    kind = styles.ALL[key]["engine"]
    for i, sc in enumerate(scenes, 1):
        d = sc.get(kind) if isinstance(sc, dict) else None
        if not isinstance(d, dict):
            bad.append(f"scene {i}: this video is made in the style {styles.ALL[key]['name']}, so every scene must be {{{kind}: {{...}}}}; read docs/styles/{key}.md")
        elif kind in FILMED:
            bad += [f"scene {i}: {x}" for x in FILMED[kind][0].problems(d, script)]
        else:
            gone = styles.missing(d, key)
            bare = {"html": styles.PART.sub("", str(d.get("html") or "")) or "<i></i>", "css": d.get("css")}
            try:
                bad += [f"scene {i}: {x}" for x in ([f"there is no part called {', '.join(gone)} in this style"] if gone else []) + animate.problems(_drawn(vid, bare), script)]
            except Problem as e:
                bad.append(f"scene {i}: {e}")
    return bad


# ---------------------------------------------------------------- one scene
def _brand(vid: str) -> dict:
    return film.brand(vid) if inspect.signature(film.brand).parameters else film.brand()


def clip(vid: str, key: str, sc: dict, words: dict, secs: float, draft: bool, stop=None):
    """The filmed scene with its captions, made once for the same scene, words, length and style. None = it was told to stop."""
    folder = core.folder(vid) / "scenes"
    folder.mkdir(exist_ok=True)
    if key in FILMED:
        by = FILMED[key][0]
        how = by.ROUGH if draft else by.FINE
        out = folder / (core.sha([by.VERSION, sc[key], words, round(secs, 3), how])[:16] + ".mp4")
        if not out.exists():
            pictures = AT["folder"] = out.with_suffix("")
            if not by.shoot(sc[key], secs, words, styles.FONT, how, pictures, stop or (lambda: False)):
                return None
            by.join(pictures, how["fps"], out)
            shutil.rmtree(pictures, ignore_errors=True)
        return out
    d, b = styles.dressed(_drawn(vid, sc["design"]), key), _brand(vid)
    d = {"html": d["html"] + words["html"], "css": d["css"] + words["css"]}
    fps = min(12, styles.ALL[key]["fps"]) if draft else styles.ALL[key]["fps"]
    out = folder / (core.sha([d, round(secs, 3), fps, b])[:16] + ".mp4")
    if not out.exists():
        animate.shoot(d, secs, fps, out, *([b] if "brand" in inspect.signature(animate.shoot).parameters else []))
    return out


def plan(vid: str, script: dict, board: list, voices: list) -> list:
    """Every scene with its length and its words: [(scene, seconds, captions, voice)]."""
    key, same, out = styles.of(vid), script["voice_language"] == script["caption_language"], []
    rate = styles.ALL[key]["rate"]
    for sc, said, voice in zip(board, script["scenes"], voices):
        talk = film.probe(voice)["seconds"]
        secs = math.ceil((talk + 0.35) * rate) / rate
        out.append((sc, secs, styles.captions(key, styles.groups_of(said["voice"] if same else said["caption"], 0, talk, secs)), voice))
    return out


def _label(vid: str, tmp: pathlib.Path):
    """The picture that says which part of a story this is, or None."""
    try:
        import stories
    except ImportError:
        return None
    return film.draw_part(vid, tmp / "part-label.png") if stories.label(vid) else None


# ---------------------------------------------------------------- the whole video
def render(vid: str, draft: bool, script: dict, board: list, voices: list) -> dict:
    """lib/film.py has checked the script, the storyboard, the yes to the script and the voices."""
    key = styles.of(vid)
    if key in FILMED and not draft and not HERE:
        return begin(vid, script, board, voices)
    rate, todo = styles.ALL[key]["rate"], plan(vid, script, board, voices)
    most = min(6000, int(BIGGEST / sum(x[1] for x in todo)) - 170)
    with tempfile.TemporaryDirectory(prefix="clipper-") as t:
        tmp = pathlib.Path(t)
        badge = _label(vid, tmp)

        def make(i):
            sc, secs, words, voice = todo[i]
            if key in FILMED:
                AT.update(before=sum(round(x[1] * rate) for x in todo[:i]), folder=None)
            got = clip(vid, key, sc, words, secs, draft, HERE or None)
            if not got:
                return None
            out, look = tmp / f"part-{i:02d}.mp4", f"fps={rate},tpad=stop_mode=clone:stop_duration=1,setsar=1,format=yuv420p"
            graph = f"[0:v]{look}[v];[v][2:v]overlay=0:{film.PART_Y}[out]" if badge else f"[0:v]{look}[out]"
            film.ffmpeg("-i", got, "-i", voice, *(["-i", badge] if badge else []), "-filter_complex", f"{graph};[1:a]aresample=48000,aformat=channel_layouts=stereo,apad[a]",
                        "-map", "[out]", "-map", "[a]", "-frames:v", round(secs * rate), "-t", f"{secs:.4f}", "-r", rate, "-c:v", "libx264", "-preset", "medium", "-crf", "20",
                        "-maxrate", f"{most}k", "-bufsize", f"{most * 2}k", "-c:a", "aac", "-b:a", "160k", "-video_track_timescale", "15360", out)
            return out
        if key in FILMED:                    # the graphics chip does one 3D scene at a time, and a stop stops everything
            parts = []
            for i in range(len(todo)):
                parts.append(make(i))
                if not parts[-1]:
                    return {"video": vid, "stopped": True}
        else:
            with concurrent.futures.ThreadPoolExecutor(3) as pool:
                parts = list(pool.map(make, range(len(todo))))
        (tmp / "list.txt").write_text("".join(f"file '{p}'\n" for p in parts))
        out, made = core.video_file(vid, draft), tmp / "made.mp4"
        film.ffmpeg("-f", "concat", "-safe", "0", "-i", tmp / "list.txt", "-c:v", "copy", "-af", "loudnorm=I=-14:TP=-1.5:LRA=11", "-ar", "48000", "-c:a", "aac", "-b:a", "160k",
                    "-movflags", "+faststart", "-map_metadata", "-1", made)
        shutil.copy(made, out.with_suffix(".part"))
        os.replace(out.with_suffix(".part"), out)
    if not draft:
        core.write_json(core.folder(vid) / "render.json", {"script": core.script_print(vid), "style": key, "at": core.stamp()})
    return {"video": vid, "style": styles.ALL[key]["name"], "file": str(out.relative_to(core.ROOT)), **film.check(vid, draft)}


# ---------------------------------------------------------------- filming in the background
def _mark(vid: str) -> str:
    """What is being filmed. Another script, storyboard or style, and the filming is for nothing."""
    return core.sha([core.script_print(vid), core.read(vid, "storyboard.json").get("scenes"), styles.of(vid)])[:16]


def begin(vid: str, script: dict, board: list, voices: list) -> dict:
    if core.paused():
        raise Problem("Clipper is paused (PAUSED file exists)")
    by, each = FILMED[styles.of(vid)]
    total, old = sum(round(x[1] * by.FINE["fps"]) for x in plan(vid, script, board, voices)), core.read(vid, FILMING)
    if old.get("mark") != _mark(vid) or old.get("failed"):
        core.write_json(core.folder(vid) / FILMING, {"mark": _mark(vid), "total": total, "done": 0, "at": core.stamp()})
    start()
    return {"video": vid, "filming": True, "pictures": total, "about_minutes": max(1, round(total * each / 60)),
            "note": "The final version is now filmed in the background. That is all for now: do not wait and do not ask again. When it is ready, a round checks it and sends it to a person."}


def pictures() -> int:
    return AT["before"] + (sum(1 for _ in AT["folder"].glob("[0-9]*.jpg")) if AT["folder"] and AT["folder"].is_dir() else 0)


def filming(vid: str) -> tuple:
    """(what happens now, who acts next) while the final version is being filmed, or ()."""
    s = core.read(vid, FILMING)
    if not s or not core.read(vid, "script.json") or s.get("mark") != _mark(vid):
        return ()
    if s.get("failed"):
        return f"filming stopped: {s['failed']}. Tell Clipper to make the video again", "person"
    return f"nothing: it is being filmed, {100 * s.get('done', 0) // max(1, s.get('total', 1))}% done" + (" (Clipper is paused)" if core.paused() else ""), ""


def waiting() -> list:
    """Videos to film now."""
    return [d.name for d in sorted(core.VIDEOS.glob("CL-*")) if (d / FILMING).exists() and core.VID.match(d.name) and not core.is_dropped(d.name) and filming(d.name)[1:] == ("",)]


def start() -> None:
    """Make sure the background program runs when there is something to film. It never runs twice."""
    if waiting() and not core.paused():
        subprocess.Popen([sys.executable, str(pathlib.Path(__file__).resolve().parents[1] / "scripts" / "film_scenes.py")], cwd=core.ROOT, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
