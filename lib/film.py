"""Making the video: voice, pictures, captions, and joining them with ffmpeg. Standard library only.

Words on screen are drawn by Google Chrome, so Bangla letters join correctly, and laid over the picture.
Drafts use this Mac's own voice (free). The real voice is the one chosen in /studio (lib/voices). It needs an approved
script, and room in the budget when it is paid. Scenes Claude animates itself are filmed by lib/animate.py.
"""
import html, ipaddress, json, math, os, pathlib, re, shutil, socket, subprocess, tempfile
import urllib.error, urllib.parse, urllib.request
import core, switches
from core import Problem

W, H, FPS = 1080, 1920, 30
CAP_H, CAP_Y = 420, 1120          # caption area: above the buttons and text the apps draw at the bottom
PICTURES, CLIPS = {".jpg", ".jpeg", ".png", ".webp"}, {".mp4", ".mov", ".m4v", ".webm"}
CHROME = ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "/Applications/Chromium.app/Contents/MacOS/Chromium"]
PATH = "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"
AGENT = "Mozilla/5.0 (compatible; video-tool/1.0)"


def run(cmd: list, timeout: int = 600) -> str:
    try:
        r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, timeout=timeout, env={**os.environ, "PATH": PATH})
    except FileNotFoundError:
        raise Problem(f"{cmd[0]} is not installed on this Mac")
    except subprocess.TimeoutExpired:
        raise Problem(f"{pathlib.Path(str(cmd[0])).name} took longer than {timeout} seconds")
    if r.returncode:
        raise Problem(f"{pathlib.Path(str(cmd[0])).name} failed: {(r.stderr or r.stdout).strip()[-400:]}")
    return r.stdout


def ffmpeg(*args, timeout: int = 900) -> None:
    run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-y", *args], timeout)


def probe(path: pathlib.Path) -> dict:
    d = json.loads(run(["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", path]))
    v = next((s for s in d["streams"] if s["codec_type"] == "video"), {})
    a = next((s for s in d["streams"] if s["codec_type"] == "audio"), {})
    return {"seconds": round(float(d["format"].get("duration") or 0), 2), "width": v.get("width"), "height": v.get("height"),
            "video": v.get("codec_name"), "audio": a.get("codec_name"), "mb": round(int(d["format"].get("size", 0)) / 1048576, 1)}


# ---------------------------------------------------------------- voice
def voice_folder(vid: str, draft: bool) -> pathlib.Path:
    return core.folder(vid) / ("voice-draft" if draft else "voice")


def speaker(draft: bool):
    return switches.plugins("voices")["mac"] if draft else switches.voice()


def voice_file(vid: str, i: int, draft: bool) -> pathlib.Path:
    """The recording of scene i. Its name holds a fingerprint of the words, so old audio is never used for new words."""
    s, who = core.read(vid, "script.json"), speaker(draft)
    lang = s["voice_language"]
    tag = core.sha([lang, s["scenes"][i - 1]["voice"], "" if draft else switches.get("voice"), *who.mark(lang)])[:12]
    return voice_folder(vid, draft) / f"{i:02d}-{tag}.{who.EXT}"


def make_voice(vid: str, draft: bool) -> dict:
    s, who = core.read(vid, "script.json"), speaker(draft)
    bad = core.script_problems(s)
    if bad:
        raise Problem("the script is not complete: " + "; ".join(bad))
    lang, cost = s["voice_language"], 0.0
    todo = [i for i in range(1, len(s["scenes"]) + 1) if not voice_file(vid, i, draft).exists()]
    voice_folder(vid, draft).mkdir(exist_ok=True)
    if todo and not draft:
        why = core.approval_problem(vid, "script") or "; ".join(core.fact_problems(vid))
        if why:
            raise Problem(why)
        if core.paused():
            raise Problem("Clipper is paused (PAUSED file exists)")
        if core.dry():
            raise Problem("dry run: make a draft voice instead (draft=true)")
        why = who.problem(lang)
        if why:
            raise Problem(why)
        if who.PAID:
            cost = who.usd(sum(len(s["scenes"][i - 1]["voice"]) for i in todo))
            core.reserve(cost, f"voice for {vid}, {len(todo)} scene(s)")
    for i in todo:
        out = voice_file(vid, i, draft)
        part = out.with_name(f".part-{out.name}")
        try:
            who.speak(s["scenes"][i - 1]["voice"], lang, part)
            if probe(part)["seconds"] < 0.2:
                raise Problem(f"{who.NAME} sent an empty recording")
            os.replace(part, out)
        finally:
            part.unlink(missing_ok=True)
    return {"video": vid, "draft": draft, "voice": who.NAME, "recorded": len(todo), "reused": len(s["scenes"]) - len(todo), "usd": round(cost, 3)}


# ---------------------------------------------------------------- pictures and clips from the web
class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def _safe_host(url: str) -> None:
    u = urllib.parse.urlparse(url)
    hosts = [h.lower() for h in core.items("CLIPPER_MEDIA_HOSTS")]
    if u.scheme != "https" or (u.hostname or "").lower() not in hosts or u.port not in (None, 443):
        raise Problem(f"files are only downloaded from {', '.join(hosts) or 'nowhere yet'} (CLIPPER_MEDIA_HOSTS in clipper.env)")
    for a in socket.getaddrinfo(u.hostname, 443):
        if not ipaddress.ip_address(a[4][0].split("%")[0]).is_global:
            raise Problem(f"{u.hostname} is not a public address")


def save_media(vid: str, url: str, name: str, credit: str, licence: str, page: str) -> dict:
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,40}", name or ""):
        raise Problem("name must be short: small letters, digits and dashes, without an ending")
    if not (licence or "").strip() or not (page or "").startswith("https://"):
        raise Problem("licence and page (where the file comes from) are needed, so we can prove we may use it")
    _safe_host(url)
    ext = pathlib.PurePosixPath(urllib.parse.urlparse(url).path).suffix.lower()
    if ext not in PICTURES | CLIPS:
        raise Problem(f"{ext or 'this file'} is not a picture or a clip ({', '.join(sorted(PICTURES | CLIPS))})")
    cap = (200 if ext in CLIPS else 30) * 1024 * 1024
    try:
        with urllib.request.build_opener(_NoRedirect).open(urllib.request.Request(url, headers={"User-Agent": AGENT}), timeout=120) as r:
            data = r.read(cap + 1)
    except urllib.error.HTTPError as e:
        raise Problem(f"the file could not be downloaded (HTTP {e.code})") from None
    except Exception as e:
        raise Problem(f"the file could not be downloaded ({type(e).__name__})") from None
    if len(data) > cap:
        raise Problem(f"the file is larger than {cap // 1048576} MB")
    f = core.folder(vid) / "media" / (name + ext)
    f.parent.mkdir(exist_ok=True)
    part = f.with_name(f".part-{f.name}")
    part.write_bytes(data)
    try:
        info = probe(part)
        if not info["width"]:
            raise Problem("no picture in it")
    except Problem:
        part.unlink()
        raise Problem("the downloaded file is not a working picture or clip") from None
    os.replace(part, f)
    media = core.read(vid, "media.json")
    media[f.name] = {"url": url, "page": page, "credit": (credit or "").strip(), "licence": licence.strip(), "at": core.stamp()}
    core.write_json(core.folder(vid) / "media.json", media)
    return {"file": f.name, "width": info["width"], "height": info["height"], "seconds": info["seconds"] if ext in CLIPS else None}


FREE = re.compile(r"^(cc0|public domain|pdm|cc[ -]by[ -]\d(\.\d)?)", re.I)   # not share-alike, not non-commercial


def find_pictures(query: str, limit: int = 8) -> list:
    """Pictures on Wikimedia Commons whose licence lets us use and crop them in a video."""
    q = urllib.parse.urlencode({"action": "query", "format": "json", "generator": "search", "gsrnamespace": 6, "gsrlimit": 40,
                                "gsrsearch": f"filetype:bitmap {query}", "prop": "imageinfo", "iiurlwidth": 1920,
                                "iiprop": "url|size|extmetadata", "iiextmetadatafilter": "LicenseShortName|Artist|ImageDescription"})
    try:
        with urllib.request.urlopen(urllib.request.Request("https://commons.wikimedia.org/w/api.php?" + q, headers={"User-Agent": AGENT}), timeout=40) as r:
            pages = (json.load(r).get("query") or {}).get("pages") or {}
    except Exception as e:
        raise Problem(f"cannot search Wikimedia Commons ({type(e).__name__})") from None

    def plain(x):
        return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", str((x or {}).get("value") or "")))).strip()

    out = []
    for p in sorted(pages.values(), key=lambda x: x.get("index", 0)):
        i = (p.get("imageinfo") or [{}])[0]
        meta = i.get("extmetadata") or {}
        lic = plain(meta.get("LicenseShortName"))
        if not FREE.match(lic) or min(i.get("width", 0), i.get("height", 0)) < 700:
            continue
        out.append({"url": i.get("thumburl") or i.get("url"), "page": i.get("descriptionurl"), "licence": lic,
                    "credit": f"{plain(meta.get('Artist'))[:80] or 'Unknown'} ({lic}, Wikimedia Commons)",
                    "shows": (plain(meta.get("ImageDescription")) or p.get("title", ""))[:200], "size": f"{i.get('width')}x{i.get('height')}"})
        if len(out) >= max(1, min(limit, 20)):
            break
    return out


# ---------------------------------------------------------------- words on screen
def brand() -> dict:
    return json.loads((core.ROOT / "brand.json").read_text(encoding="utf-8"))


def shot(body: str, css: str, width: int, height: int, out: pathlib.Path) -> None:
    """Draw HTML as a picture with a see-through background. No network, no scripts."""
    chrome = next((c for c in CHROME if pathlib.Path(c).exists()), None)
    if not chrome:
        raise Problem("Google Chrome is needed to draw the words on screen")
    page = ("<!doctype html><meta charset=utf-8><meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; "
            f"style-src 'unsafe-inline'\"><style>*{{box-sizing:border-box;margin:0}}html,body{{width:{width}px;background:transparent;"
            f"overflow:hidden}}{css}</style>{body}")
    with tempfile.TemporaryDirectory() as t:
        src = pathlib.Path(t) / "page.html"
        src.write_text(page, encoding="utf-8")
        try:  # Chrome sometimes stays open after the picture is written, so the file is what counts
            subprocess.run([chrome, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run", "--force-device-scale-factor=1",
                            "--host-resolver-rules=MAP * ~NOTFOUND", "--default-background-color=00000000", f"--user-data-dir={t}/profile",
                            f"--window-size={width},{height}", f"--screenshot={t}/out.png", src.as_uri()], capture_output=True, timeout=60)
        except subprocess.TimeoutExpired:
            pass
        made = pathlib.Path(t) / "out.png"
        if not made.exists():
            raise Problem("Chrome could not draw the words on screen")
        size = probe(made)
        if (size["width"], size["height"]) != (width, height):
            raise Problem(f"Chrome drew {size['width']}x{size['height']} instead of {width}x{height}")
        shutil.copy(made, out)


def chunks(text: str, size: int = 42) -> list:
    """Cut a caption into short lines to read one after another, at punctuation where possible."""
    out, cur = [], ""
    for w in text.split():
        if cur and len(cur) + 1 + len(w) > size:
            out.append(cur)
            cur = w
        else:
            cur = f"{cur} {w}".strip()
        if len(cur) >= size * 0.5 and re.search(r"[.!?।,;:]$", cur):
            out.append(cur)
            cur = ""
    if cur:
        if out and len(cur) < 8 and len(out[-1]) + len(cur) < size * 1.4:
            out[-1] += " " + cur
        else:
            out.append(cur)
    return out


def draw_captions(lines: list, where: pathlib.Path) -> list:
    """One picture per caption line. Drawn together on one sheet, then cut apart."""
    b, files = brand(), []
    css = (f".c{{width:{W}px;height:{CAP_H}px;display:flex;align-items:center;justify-content:center;padding:0 90px;text-align:center;overflow:hidden}}"
           f".c span{{font:800 64px/1.45 {b['font']};color:{b['caption_text']};background:{b['caption_box']};padding:14px 30px;border-radius:22px;"
           "overflow-wrap:anywhere}")
    for start in range(0, len(lines), 20):
        group = lines[start:start + 20]
        sheet = where / f"sheet-{start}.png"
        shot("".join(f"<div class=c><span>{html.escape(x)}</span></div>" for x in group), css, W, CAP_H * len(group), sheet)
        for i in range(len(group)):
            f = where / f"cap-{start + i:03d}.png"
            ffmpeg("-i", sheet, "-vf", f"crop={W}:{CAP_H}:0:{CAP_H * i}", "-frames:v", "1", f)
            files.append(f)
    return files


def draw_card(card: dict, out: pathlib.Path) -> None:
    b = brand()
    css = (f"body{{height:{H}px;background:{b['background']};font-family:{b['font']};color:{b['text']};padding:260px 90px 0}}"
           f"i{{display:block;width:110px;height:14px;border-radius:7px;background:{b['accent']};margin-bottom:48px}}"
           ".h{font-weight:800;font-size:104px;line-height:1.3;overflow-wrap:anywhere}"
           f".n{{font-weight:800;font-size:210px;line-height:1.2;color:{b['accent']};overflow-wrap:anywhere}}.t{{font-size:54px;line-height:1.5;opacity:.82;margin-top:36px}}")
    body = "<i></i>" + (f"<div class=n>{html.escape(str(card['number']))}</div>" if card.get("number") else "") + \
        f"<div class=h>{html.escape(str(card.get('heading') or ''))}</div>" + (f"<div class=t>{html.escape(str(card['text']))}</div>" if card.get("text") else "")
    shot(body, css, W, H, out)


# ---------------------------------------------------------------- storyboard and joining
def storyboard_problems(vid: str, scenes: list) -> list:
    import animate
    script, engine = core.read(vid, "script.json"), switches.get("video")
    n, bad = len(script.get("scenes") or []), []
    if len(scenes) != n:
        return [f"the script has {n} scenes, the storyboard has {len(scenes)}"]
    import styled, styles
    if styles.settled(vid) != "flat":
        return styled.problems(vid, scenes, script)
    media = core.read(vid, "media.json")
    for i, sc in enumerate(scenes, 1):
        kind = next((k for k in ("design", "card", "file") if sc.get(k)), "")
        if kind not in switches.SCENES[engine]:
            bad.append(f"scene {i}: {kind or 'nothing'} is not possible with '{switches.VIDEO[engine]}' (chosen in /studio); use {' or '.join(sorted(switches.SCENES[engine]))}")
        elif kind == "design":
            bad += [f"scene {i}: {x}" for x in (animate.problems(sc["design"], script) if isinstance(sc["design"], dict) else ["design must be {html, css}"])]
        elif kind == "card":
            if not str(sc["card"].get("heading") or "").strip():
                bad.append(f"scene {i}: the card needs a heading")
            elif len(str(sc["card"]["heading"])) > 90 or len(str(sc["card"].get("text") or "")) > 160 or len(str(sc["card"].get("number") or "")) > 12:
                bad.append(f"scene {i}: too many words on the card")
        elif sc.get("file") not in media or not (core.folder(vid) / "media" / str(sc.get("file"))).is_file():
            bad.append(f"scene {i}: {sc.get('file') or 'no picture'} was not saved with save_media")
    return bad


def render(vid: str, draft: bool) -> dict:
    s, board = core.read(vid, "script.json"), core.read(vid, "storyboard.json").get("scenes") or []
    bad = core.script_problems(s) or storyboard_problems(vid, board)
    if bad:
        raise Problem("not ready to make the video: " + "; ".join(bad))
    if not draft:
        why = core.approval_problem(vid, "script") or "; ".join(core.fact_problems(vid))
        if why:
            raise Problem(why)
    voices = [voice_file(vid, i, draft) for i in range(1, len(board) + 1)]
    gone = [str(i) for i, f in enumerate(voices, 1) if not f.exists()]
    if gone:
        raise Problem(f"no {'draft ' if draft else ''}voice yet for scene {', '.join(gone)}; use make_voice first")
    import styled, styles
    if styles.settled(vid) != "flat":
        return styled.render(vid, draft, s, board, voices)
    same = s["voice_language"] == s["caption_language"]
    with tempfile.TemporaryDirectory(prefix="clipper-") as t:
        tmp, parts, lines, first = pathlib.Path(t), [], [], []
        for sc in s["scenes"]:
            first.append(len(lines))
            lines += chunks(sc["voice"] if same else sc["caption"])
        caps = draw_captions(lines, tmp)
        for i, (sc, voice) in enumerate(zip(board, voices)):
            a, z = first[i], (first[i + 1] if i + 1 < len(first) else len(lines))
            part = tmp / f"part-{i:02d}.mp4"
            _scene(vid, sc, voice, list(zip(lines[a:z], caps[a:z])), tmp, part, i, draft)
            parts.append(part)
        (tmp / "list.txt").write_text("".join(f"file '{p}'\n" for p in parts))
        out = core.video_file(vid, draft)
        made = tmp / "made.mp4"
        ffmpeg("-f", "concat", "-safe", "0", "-i", tmp / "list.txt", "-c:v", "copy", "-af", "loudnorm=I=-14:TP=-1.5:LRA=11",
               "-ar", "48000", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", "-map_metadata", "-1", made)
        shutil.copy(made, out.with_suffix(".part"))
        os.replace(out.with_suffix(".part"), out)
    if not draft:
        core.write_json(core.folder(vid) / "render.json", {"script": core.script_print(vid), "at": core.stamp()})
    return {"video": vid, "file": str(out.relative_to(core.ROOT)), **check(vid, draft)}


def _scene(vid: str, sc: dict, voice: pathlib.Path, caps: list, tmp: pathlib.Path, out: pathlib.Path, i: int, draft: bool) -> None:
    talk = probe(voice)["seconds"]
    frames = math.ceil((talk + 0.35) * FPS)
    secs = frames / FPS
    if sc.get("design"):
        import animate
        look, inp = f"fps={FPS},tpad=stop_mode=clone:stop_duration=1", ["-i", animate.clip(vid, sc["design"], secs, draft)]
    elif sc.get("card"):
        src = tmp / f"card-{i}.png"
        draw_card(sc["card"], src)
        look, inp = f"scale={W}:{H}", ["-loop", "1", "-framerate", FPS, "-i", src]
    else:
        src = core.folder(vid) / "media" / sc["file"]
        if src.suffix.lower() in CLIPS:
            look, inp = f"fps={FPS},scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}", ["-stream_loop", "-1", "-i", src]
        else:  # a slow move across the picture; drawn double size first, so it does not shake
            zoom = f"1+0.10*on/{frames}" if i % 2 == 0 else f"1.10-0.10*on/{frames}"
            look = (f"scale={W * 2}:{H * 2}:force_original_aspect_ratio=increase,crop={W * 2}:{H * 2},"
                    f"zoompan=z='{zoom}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={W}x{H}:fps={FPS}")
            inp = ["-i", src]
    graph, last, at = [f"[0:v]{look},setsar=1,format=yuv420p[v0]"], "v0", 0.0
    weight = sum(len(x) for x, _ in caps) or 1
    for k, (line, _) in enumerate(caps, 1):
        end = secs if k == len(caps) else at + talk * len(line) / weight
        graph.append(f"[{last}][{k + 1}:v]overlay=0:{CAP_Y}:enable='gte(t,{at:.3f})*lt(t,{end:.3f})'[v{k}]")
        last, at = f"v{k}", end
    graph.append(f"[{last}]format=yuv420p[out];[1:a]aresample=48000,aformat=channel_layouts=stereo,apad[a]")
    ffmpeg(*inp, "-i", voice, *[x for _, f in caps for x in ("-i", f)], "-filter_complex", ";".join(graph), "-map", "[out]", "-map", "[a]",
           "-frames:v", frames, "-t", f"{secs:.4f}", "-r", FPS, "-c:v", "libx264", "-preset", "medium", "-crf", "21", "-maxrate", "5M", "-bufsize", "10M",
           "-c:a", "aac", "-b:a", "160k", "-video_track_timescale", "15360", out)


def check(vid: str, draft: bool = False) -> dict:
    """The technical check: size, length, sound, and whether Telegram and the apps will take it."""
    f = core.video_file(vid, draft)
    if not f.exists():
        raise Problem(f"{vid} has no {'draft' if draft else 'finished'} video yet")
    p, bad = probe(f), []
    if (p["width"], p["height"]) != (W, H):
        bad.append(f"it is {p['width']}x{p['height']}, not {W}x{H}")
    if p["video"] != "h264" or p["audio"] != "aac":
        bad.append("it must be H.264 video with AAC sound")
    if not 3 <= p["seconds"] <= 90:
        bad.append(f"it is {p['seconds']:.0f} seconds long; keep it between 3 and 90")
    if p["mb"] > 49:
        bad.append("it is larger than the 50 MB Telegram allows")
    return {**p, "problems": bad}


def frames(vid: str, draft: bool = False) -> str:
    """One picture with twelve moments of the video, to look at."""
    f = core.video_file(vid, draft)
    secs = check(vid, draft)["seconds"]
    out = core.folder(vid) / ("draft-frames.png" if draft else "final-frames.png")
    ffmpeg("-i", f, "-vf", f"fps={12 / secs:.5f},scale=360:-1,tile=6x2:padding=8", "-frames:v", "1", out)
    return str(out.relative_to(core.ROOT))
