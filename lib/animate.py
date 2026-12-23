"""Claude's own video engine: a scene is HTML, SVG and CSS animations, filmed picture by picture in Google Chrome.

The page has no scripts and no network. Chrome is told the exact time of each picture, so the film is the same on every
run however slow this Mac is. Every word on screen must be in the script, because the script is what was checked.
"""
import base64, fcntl, html.parser, json, os, pathlib, re, select, subprocess, tempfile, time
import core, film
from core import Problem

MOST = 60_000
BANNED = [(r"<\s*/?\s*(script|iframe|object|embed|link|meta|base|form|video|audio|style|foreignobject|animate\w*|set)\b", "only plain HTML and SVG; movement and styles belong in css"),
          (r"\son\w+\s*=", "no on... attributes"), (r"javascript:", "no scripts"), (r"@import", "no @import"),
          (r"url\(\s*['\"]?\s*(?!#|data:image/|['\"])", "no outside files"), (r"\b(src|href)\s*=\s*['\"]?\s*(?!#|data:image/|['\"#\s])", "no outside files"),
          (r"</", None)]
WORD = re.compile(r"[^\s.,!?;:()\[\]{}\"'“”‘’…।/|·•–—<>=+*→←↑↓✓✗-]+")


class _Text(html.parser.HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.said = []

    def handle_data(self, data):
        self.said.append(data)


def words(text: str) -> set:
    return {w.casefold() for w in WORD.findall(text or "")}


def script_words(s: dict) -> set:
    said = [s.get("title")]
    for sc in s.get("scenes") or []:
        said += [sc.get("voice"), sc.get("caption"), sc.get("screen")]
    return words(" ".join(str(x) for x in said if x))


def problems(design: dict, script: dict) -> list:
    """Why this scene cannot be filmed. Empty = fine."""
    page, css = str(design.get("html") or ""), str(design.get("css") or "")
    if not page.strip():
        return ["the design has no html"]
    if len(page) + len(css) > MOST:
        return [f"the design is longer than {MOST:,} characters"]
    bad = [why for rule, why in BANNED if why and (re.search(rule, page, re.I) or re.search(rule, css, re.I))]
    if "<" in css:
        bad.append("css must not contain <")
    if re.search(r"content\s*:(?!\s*(''|\"\"|none|normal)\s*(;|}|$))", css, re.I):
        bad.append("no words in css (content must be empty); put them in html")
    if "\\" in css:
        bad.append("no backslashes in css")
    t = _Text()
    t.feed(page)
    t.close()
    new = sorted(words(" ".join(t.said)) - script_words(script))
    if new:
        bad.append(f"words that are not in the script: {', '.join(new[:12])}. Put them in the scene's screen text, then have the script checked again")
    return bad


def page(design: dict, secs: float) -> str:
    b = film.brand()
    base = (f":root{{--secs:{secs:.3f}s;--bg:{b['background']};--text:{b['text']};--accent:{b['accent']}}}*{{box-sizing:border-box;margin:0}}"
            f"html,body{{width:{film.W}px;height:{film.H}px;overflow:hidden;background:var(--bg);color:var(--text);font-family:{b['font']}}}")
    return ("<!doctype html><meta charset=utf-8><meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; img-src data:; "
            f"style-src 'unsafe-inline'\"><style>{base}</style><style>{design.get('css') or ''}</style><body>{design['html']}</body>")


class _Chrome:
    """One hidden Chrome window, spoken to over a private pipe (no open port)."""
    FLAGS = ("--disable-gpu",)

    def __init__(self, folder: pathlib.Path):
        exe = next((c for c in film.CHROME if pathlib.Path(c).exists()), None)
        if not exe:
            raise Problem("Google Chrome is needed to film Claude's scenes")
        low_in, self.out = os.pipe()
        self.inn, low_out = os.pipe()
        # Chrome listens on 3 and answers on 4; the shell puts our pipes there. High numbers first, so they never overlap.
        their_in, their_out = (fcntl.fcntl(fd, fcntl.F_DUPFD, 50) for fd in (low_in, low_out))
        os.close(low_in)
        os.close(low_out)
        self.proc = subprocess.Popen(
            ["/bin/bash", "-c", f'exec "$0" "$@" 3<&{their_in} 4>&{their_out} {their_in}<&- {their_out}>&-', exe, "--headless=new", "--remote-debugging-pipe",
             *self.FLAGS, "--hide-scrollbars", "--no-first-run", "--mute-audio", "--force-color-profile=srgb", "--host-resolver-rules=MAP * ~NOTFOUND",
             f"--user-data-dir={folder}/profile", f"--window-size={film.W},{film.H}", "about:blank"],
            pass_fds=(their_in, their_out), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        os.close(their_in)
        os.close(their_out)
        self.n, self.left, self.tab = 0, b"", None
        try:
            tab = self("Target.createTarget", url="about:blank")["targetId"]
            self.tab = self("Target.attachToTarget", targetId=tab, flatten=True)["sessionId"]
        except BaseException:
            self.close()
            raise

    def __call__(self, method: str, wait: float = 60, **params) -> dict:
        self.n += 1
        msg = {"id": self.n, "method": method, "params": params, **({"sessionId": self.tab} if self.tab else {})}
        data = json.dumps(msg).encode() + b"\0"
        while data:
            data = data[os.write(self.out, data):]
        until = time.time() + wait
        while True:
            while b"\0" in self.left:
                one, self.left = self.left.split(b"\0", 1)
                got = json.loads(one)
                if got.get("id") == self.n:
                    if got.get("error"):
                        raise Problem(f"Chrome refused {method}: {got['error'].get('message', '')}")
                    return got["result"]
            if not select.select([self.inn], [], [], max(0, until - time.time()))[0]:
                raise Problem(f"Chrome did not answer ({method})")
            part = os.read(self.inn, 1 << 20)
            if not part:
                raise Problem("Chrome stopped while filming")
            self.left += part

    def js(self, code: str):
        got = self("Runtime.evaluate", expression=code, returnByValue=True, awaitPromise=True)
        if got.get("exceptionDetails"):
            raise Problem("Chrome could not prepare the scene")
        return got["result"].get("value")

    def close(self):
        for fd in (self.out, self.inn):
            os.close(fd)
        self.proc.terminate()
        try:
            self.proc.wait(5)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait()


def shoot(design: dict, secs: float, fps: int, out: pathlib.Path) -> None:
    """Film one scene as a silent H.264 clip."""
    count = max(1, round(secs * fps))
    with tempfile.TemporaryDirectory(prefix="clipper-scene-", ignore_cleanup_errors=True) as t:
        src = pathlib.Path(t) / "scene.html"
        src.write_text(page(design, secs), encoding="utf-8")
        chrome, part = _Chrome(pathlib.Path(t)), out.with_name(f".part-{out.name}")
        ff = subprocess.Popen(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "image2pipe", "-c:v", "mjpeg", "-framerate", str(fps), "-i", "-",
                               # JPEG pictures use the full colour range, the rest of the film the limited one; mixed, colours would jump
                               "-vf", "scale=in_range=full:out_range=limited,format=yuv420p", "-color_range", "tv",
                               "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", str(part)],
                              stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env={**os.environ, "PATH": film.PATH})
        try:
            chrome("Emulation.setDeviceMetricsOverride", width=film.W, height=film.H, deviceScaleFactor=1, mobile=False)
            chrome("Page.navigate", url=src.as_uri())
            for _ in range(100):
                if chrome.js("location.protocol==='file:'&&document.readyState==='complete'"):
                    break
                time.sleep(0.05)
            else:
                raise Problem("the scene did not load")
            chrome.js("document.fonts.ready.then(()=>{window.all=document.getAnimations();all.forEach(a=>a.pause());return all.length})")
            for i in range(count):
                chrome.js(f"all.forEach(a=>a.currentTime={i * 1000 / fps:.3f});new Promise(r=>requestAnimationFrame(()=>r(1)))")
                ff.stdin.write(base64.b64decode(chrome("Page.captureScreenshot", format="jpeg", quality=92)["data"]))
            ff.stdin.close()
            if ff.wait(300):
                raise Problem("ffmpeg could not join the scene's pictures")
            os.replace(part, out)
        except BrokenPipeError:
            raise Problem("ffmpeg stopped while filming the scene") from None
        finally:
            chrome.close()
            if ff.poll() is None:
                ff.kill()
                ff.wait()
            part.unlink(missing_ok=True)


def clip(video_id: str, design: dict, secs: float, draft: bool) -> pathlib.Path:
    """The filmed scene, made once for the same design, length and brand."""
    fps = 12 if draft else film.FPS
    tag = core.sha([design.get("html"), design.get("css"), round(secs, 3), fps, film.brand()])[:16]
    f = core.folder(video_id) / "scenes" / f"{tag}.mp4"
    if not f.exists():
        f.parent.mkdir(exist_ok=True)
        shoot(design, secs, fps, f)
    return f
