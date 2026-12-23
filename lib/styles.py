"""The styles a video can be made in. A person picks one when approving the script, in Telegram or in the Studio.

A style is a way of drawing (engine), its own captions, and, for the drawn ones, a kit of ready people and things in
looks/<style>.json, so that every video in it looks the same (the guides are docs/styles/).
The style of new videos is a switch in /studio.
"""
import base64, html, json, pathlib, re
import core
from core import Problem

HERE = pathlib.Path(__file__).resolve().parent
FONT = "'SF Bangla','Kohinoor Bangla','Inter','Helvetica Neue','Noto Sans Bengali',sans-serif"
ALL = {
    "cozy": {"name": "Cozy story", "icon": "☕", "engine": "design", "fps": 24, "rate": 24, "blurb": "Simple white people in a soft, warm picture book. Fits almost any topic."},
    "cave": {"name": "Stone age", "icon": "🔥", "engine": "design", "fps": 24, "rate": 24, "blurb": "Dry humour: today's life, told with cave people."},
    "history": {"name": "Old times", "icon": "🏰", "engine": "design", "fps": 24, "rate": 24, "blurb": "Colourful cartoon history: forts, nawabs and queens."},
    "meme": {"name": "Meme story", "icon": "😲", "engine": "design", "fps": 24, "rate": 24, "blurb": "Big heads, strong faces and hard cuts."},
    "summer": {"name": "Summer sky", "icon": "🌤️", "engine": "design", "fps": 24, "rate": 24, "blurb": "Hand-painted anime: blue sky, tall clouds, wind."},
    "myth": {"name": "Myths and kings", "icon": "👑", "engine": "design", "fps": 24, "rate": 24, "blurb": "A legend at sunset, with big portraits and gold."},
    "desh": {"name": "Faceless 3D", "icon": "🗿", "engine": "desh", "rate": 24, "blurb": "True 3D: faceless white figures in panjabi, lungi and saree, like a small documentary. Takes about half an hour to film."},
    "cinema": {"name": "Cinematic", "icon": "🎥", "engine": "cinema", "rate": 24, "blurb": "True 3D: faceless figures, real light and a moving camera. Takes about 3 hours to film."},
    "clay": {"name": "Clay friends", "icon": "🟠", "engine": "design", "fps": 30, "rate": 30, "blurb": "Soft, round, bouncy characters with big eyes."},
    "paper": {"name": "Paper theatre", "icon": "✂️", "engine": "design", "fps": 12, "rate": 24, "blurb": "Cut paper in layers, moving like stop motion."},
    "ink": {"name": "Ink doodle", "icon": "✏️", "engine": "design", "fps": 30, "rate": 30, "blurb": "Hand-drawn lines on white, with one red accent."},
    "tiny": {"name": "Tiny world", "icon": "🏠", "engine": "design", "fps": 30, "rate": 30, "blurb": "A small, detailed world seen from above."},
    "pixel": {"name": "Pixel quest", "icon": "👾", "engine": "design", "fps": 30, "rate": 30, "blurb": "The story as a retro game."},
    "flat": {"name": "Flat cartoon", "icon": "🎬", "engine": "", "blurb": "The look from before: flat drawings, pictures and cards."}}
FIRST = "cozy"
PART = re.compile(r"\[\[([a-z][a-z0-9-]{0,40})\]\]")


def options() -> dict:
    return {k: f"{s['icon']} {s['name']}" for k, s in ALL.items()}


def of(video_id: str) -> str:
    """The style of a video: what a person picked for it, or the one chosen for new videos. A video that was drawn before there
    were styles stays what it is."""
    import switches
    mine = core.read(video_id, "video.json").get("style")
    if mine in ALL:
        return mine
    return "flat" if core.read(video_id, "render.json") or core.read(video_id, "storyboard.json") else switches.get("style")


def settled(video_id: str) -> str:
    """The style this video is really made in. The yes to its script settles it, and so does saving a storyboard; before there were
    styles everything was flat."""
    mine = core.read(video_id, "video.json").get("style")
    return mine if mine in ALL else "flat"


def choose(video_id: str, key: str) -> str:
    """Settle the style: what a person picked, or what was ticked when they approved the script. It approves nothing. A finished video in
    another style has to be made and approved again."""
    if key not in ALL:
        raise Problem("this is not a style")
    if core.is_dropped(video_id) or core.load("posts.json").get(video_id):
        raise Problem(f"{video_id} is already scheduled, posted or dropped")
    info = core.read(video_id, "video.json")
    if info.get("style") != key:
        core.write_json(core.folder(video_id) / "video.json", {**info, "style": key})
    return ALL[key]["name"]


def label(key: str) -> str:
    return f"{ALL[key]['icon']} {ALL[key]['name']}"


def outdated(video_id: str) -> bool:
    """Was the finished video made in another style than the one chosen now?"""
    return core.read(video_id, "render.json").get("style", "flat") != of(video_id)


def scenes(video_id: str) -> list:
    """What the scenes of this video may be made of."""
    import switches
    engine = ALL[of(video_id)]["engine"]
    return [engine] if engine else sorted(switches.SCENES[switches.get("video")])


def about(video_id: str) -> dict:
    """For Claude: the style of this video and where to read how it is made."""
    k = of(video_id)
    return {"id": k, "name": ALL[k]["name"], "about": ALL[k]["blurb"], **({"read_first": f"docs/styles/{k}.md"} if ALL[k]["engine"] else {})}


def picker(f: pathlib.Path) -> pathlib.Path:
    """The picture of all styles, with Faceless 3D in it."""
    more = f.with_name(f"{f.stem}-desh.jpg")
    return more if more.exists() else f


def listed(video_id: str = "") -> list:
    """Every style with its picture, for the Studio."""
    now = of(video_id) if video_id else ""
    def picture(k):
        f = HERE / "looks" / f"{k}.jpg"
        return "data:image/jpeg;base64," + base64.b64encode(f.read_bytes()).decode() if f.exists() else ""
    return [{"id": k, "name": s["name"], "about": s["blurb"], "on": k == now, "picture": picture(k)} for k, s in ALL.items()]


# ---------------------------------------------------------------- the kits of the drawn styles
_KITS = {}


def kit(key: str) -> dict:
    if key not in _KITS:
        f = HERE / "looks" / f"{key}.json"
        _KITS[key] = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {"parts": {}, "css": "", "defs": "", "over": "", "guide": ""}
    return _KITS[key]


def missing(design: dict, key: str) -> list:
    """Kit parts asked for that do not exist."""
    return sorted({n for n in PART.findall(str(design.get("html") or "")) if n not in kit(key)["parts"]})


def dressed(design: dict, key: str) -> dict:
    """A design with the kit's parts, colours and effects put in."""
    if ALL.get(key, {}).get("engine") != "design":
        return design
    k = kit(key)
    used = [n for n in dict.fromkeys(PART.findall(str(design.get("html") or ""))) if n in k["parts"]]
    page = PART.sub(lambda m: k["parts"][m[1]]["html"] if m[1] in k["parts"] else "", str(design.get("html") or ""))
    if k.get("wrap"):
        page = k["wrap"].replace("[[scene]]", page)
    return {"html": f'<svg width="0" height="0" style="position:absolute"><defs>{k["defs"]}</defs></svg>{page}{k["over"]}', "css": k["css"] + "".join(k["parts"][n]["css"] for n in used) + str(design.get("css") or "")}


# ---------------------------------------------------------------- captions: a few words at a time, each when it is said
CAPTIONS = {
    "cozy": (".cap{top:1400px}.cap p{font:800 80px/1.4 F;color:#1F2A44;-webkit-text-stroke:18px #FFFDF4;paint-order:stroke fill;stroke-linejoin:round}", "0%{opacity:0;transform:translateY(12px)}100%{opacity:1;transform:none}", .2),
    "cave": (".cap{top:1400px}.cap p{font:800 82px/1.4 F;color:#FFF3DC;-webkit-text-stroke:16px #1D1A24;paint-order:stroke fill;stroke-linejoin:round}", "0%{opacity:0}40%,100%{opacity:1}", .1),
    "history": (".cap{top:1400px}.cap p{font:800 74px/1.36 F;color:#3A1A10;background:#FBF1DA;padding:22px 46px 18px;border:7px solid #1D1A24;border-radius:16px;box-shadow:0 10px 0 #8A231F}", "0%{opacity:.25}100%{opacity:1}", .14),
    "meme": (".cap{top:1400px}.cap p{font:900 88px/1.4 F;color:#fff;-webkit-text-stroke:20px #1D1A24;paint-order:stroke fill;stroke-linejoin:round}", "0%{opacity:0;transform:scale(.4) rotate(-4deg)}55%{opacity:1;transform:scale(1.14)}100%{opacity:1;transform:none}", .22),
    "summer": (".cap{top:1400px}.cap p{font:800 80px/1.4 F;color:#fff;-webkit-text-stroke:14px #17406B;paint-order:stroke fill;stroke-linejoin:round;filter:drop-shadow(0 8px 14px rgba(10,40,80,.4))}", "0%{opacity:0;transform:translateX(-14px)}100%{opacity:1;transform:none}", .22),
    "myth": (".cap{top:1400px}.cap p{font:800 80px/1.4 F;color:#FFE3A0;-webkit-text-stroke:16px #26110F;paint-order:stroke fill;stroke-linejoin:round}", "0%{opacity:0;filter:blur(6px)}100%{opacity:1;filter:blur(0)}", .28),
    "desh": (".cap{top:1404px}.cap p{font:700 74px/1.4 F;color:#FFF8EA;text-shadow:0 2px 4px rgba(20,12,4,.8),0 4px 30px rgba(20,12,4,.75)}", "0%{opacity:0;transform:translateY(8px)}100%{opacity:1;transform:none}", .18),
    "cinema": (".cap{top:1408px}.cap p{font:700 74px/1.4 F;color:#fff;text-shadow:0 2px 5px rgba(0,0,0,.75),0 4px 34px rgba(0,0,0,.8)}", "0%{opacity:0;filter:blur(8px);transform:translateY(10px)}100%{opacity:1;filter:blur(0);transform:none}", .2),
    "clay": (".cap{top:1390px}.cap p{font:800 82px/1.4 F;color:#fff;-webkit-text-stroke:15px #3A2350;paint-order:stroke fill;stroke-linejoin:round;filter:drop-shadow(0 10px 0 #3A2350) drop-shadow(0 14px 14px rgba(58,35,80,.35))}", "0%{opacity:0;transform:scale(.3)}45%{opacity:1;transform:scale(1.16)}100%{opacity:1;transform:none}", .28),
    "paper": (".cap{top:1330px;filter:drop-shadow(4px 9px 8px rgba(58,20,32,.42))}.cap p{padding:26px 54px 22px;background:#FFFDF7;color:#1D2A4D;font:700 77px/1.36 F;transform:rotate(-1.2deg);clip-path:polygon(0 7%,9% 0,24% 5%,41% 1%,58% 6%,76% 0,91% 5%,100% 1%,98.6% 34%,100% 66%,98.8% 95%,86% 100%,69% 95%,52% 100%,33% 95%,17% 100%,1% 95%,1.4% 62%,0 36%)}", "0%{opacity:0;transform:translateY(16px)}100%{opacity:1;transform:none}", .17),
    "ink": (".cap{top:1476px}.cap p{font:800 82px/1.4 F;color:#17171C;-webkit-text-stroke:20px #fff;paint-order:stroke fill}", "0%{opacity:0;clip-path:inset(-20% 100% -20% 0)}1%{opacity:1;clip-path:inset(-20% 100% -20% 0)}100%{opacity:1;clip-path:inset(-20% -5% -20% 0)}", .2),
    "tiny": (".cap{top:1440px}.cap p{font:800 74px/1.36 F;color:#2A2350;background:#fff;padding:20px 44px 18px;border-radius:34px;box-shadow:0 12px 0 rgba(30,38,140,.55)}", "0%{opacity:.28}100%{opacity:1}", .14),
    "pixel": (".cap{top:1410px}.cap p{font:800 74px/1.4 F;color:#fff;text-shadow:6px 6px 0 #1B1433;background:#2A1B5E;padding:34px 40px 30px;min-width:912px;box-shadow:0 0 0 6px #1B1433,0 0 0 18px #fff,0 0 0 24px #1B1433}", "0%{opacity:0}1%,100%{opacity:1}", .02)}


def groups_of(text: str, start: float, talk: float, end: float, most: int = 24) -> list:
    """[(from, until, [(word, when)])]: the words of one scene, spread over its voice. Longer words take longer, and so does a pause."""
    words = text.split()
    pause = lambda w: 6 if re.search(r"[.!?।…]\W*$", w) else 3 if re.search(r"[,;:—–-]\W*$", w) else 0
    weight = [len(w) + 1 + pause(w) for w in words]
    whole, at, timed = sum(weight) or 1, start, []
    for w, n in zip(words, weight):
        timed.append((w, at))
        at += talk * n / whole
    out, cur = [], []
    for i, (w, t) in enumerate(timed):
        if cur and (len(" ".join(x for x, _ in cur)) + 1 + len(w) > most or pause(cur[-1][0]) == 6):
            out.append(cur)
            cur = []
        cur.append((w, t))
    if cur:
        out.append(cur)
    return [(g[0][1], out[i + 1][0][1] if i + 1 < len(out) else end, g) for i, g in enumerate(out)]


def captions(key: str, groups: list) -> dict:
    """The captions of a scene in this style, as html and css that move by themselves."""
    css, move, secs = CAPTIONS[key]
    css = (css.replace(" F;", f" {FONT};").replace(" F}", f" {FONT}}}") + f"@keyframes capword{{{move}}}@keyframes capshow{{0%,100%{{opacity:1}}}}.cap{{position:absolute;left:0;right:0;height:210px;display:grid;place-items:center;opacity:0;z-index:50}}"
           f".cap p{{white-space:nowrap;margin:0}}.cap b{{display:inline-block;font-weight:inherit;margin:0 9px;animation:capword {secs}s ease-out both}}")
    page = ""
    for a, b, words in groups:
        size = sum(len(w) + 1 for w, _ in words)
        fit = f"zoom:{24 / size:.3f};" if size > 26 else ""
        page += (f'<div class="cap" style="animation:capshow {max(b - a, .05):.3f}s linear {a:.3f}s"><p style="{fit}">' + "".join(f'<b style="animation-delay:{max(0, t - .03):.3f}s">{html.escape(w)}</b>' for w, t in words) + "</p></div>")
    return {"html": page, "css": css}
