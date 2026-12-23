"""The style Faceless 3D: faceless white figures in Bangladeshi clothes, filmed in true 3D by Blender (free, on this Mac).

Claude writes only the description of a scene, as plain data (docs/styles/desh.md). This file checks it and gives it to Blender
(desh_files/stage.py), which makes the pictures; Google Chrome then puts the captions and labels on them. No text of Claude's ever
becomes code: Blender reads numbers, colours and names from fixed lists.
"""
import base64, copy, html, json, math, os, pathlib, shutil, subprocess, tempfile, time
import animate, cinema, film
from core import Problem

HERE = pathlib.Path(__file__).resolve().parent / "desh_files"
BLENDER = [os.environ.get("CLIPPER_BLENDER", ""), "/Applications/Blender.app/Contents/MacOS/Blender", str(pathlib.Path.home() / "Applications/Blender.app/Contents/MacOS/Blender")]
FINE, ROUGH = {"percent": 67, "samples": 24, "bounce": True, "fps": 24, "at_once": 2}, {"percent": 30, "samples": 8, "bounce": False, "fps": 4, "at_once": 1}      # the film, and a quick draft of it
SECONDS = .9                             # for one picture of the film, about
VERSION = 1                              # a new number films every scene again
PLACES, LIGHTS = ("yard", "room", "tea_stall", "street", "field", "studio"), ("night", "evening", "day")
LOOKS = {"man": ("panjabi", "shirt", "lungi_shirt"), "old_man": ("panjabi", "shirt", "lungi_shirt"), "boy": ("shirt", "panjabi", "lungi_shirt"), "woman": ("saree", "kameez"), "girl": ("kameez", "saree")}
HANDS = ("side", "lap", "read", "hold", "give", "phone", "ear", "heart", "belly", "chin", "face", "head", "hip", "point", "wave", "up", "shrug", "work")
# model: (its middle, its top), both in metres above its foot
MODELS = {"pot": (.17, .33), "stool": (.3, .45), "bench": (.3, .45), "chair": (.45, .46), "table": (.6, .74), "bed": (.45, .5), "lantern": (.15, .36), "bulb": (-.4, 0), "cup": (.05, .1), "kettle": (.09, .2), "plate": (.03, .05), "phone": (0, .08),
          "letter": (0, .1), "newspaper": (0, .15), "book": (0, .1), "money": (0, .03), "coin": (0, .06), "sack": (.3, .7), "basket": (.12, .22), "bottle": (.08, .16), "parcel": (.15, .3), "clock": (0, .16), "tv": (.3, .56), "sign": (1.25, 1.55),
          "door": (1.0, 2.1), "fan": (-.38, 0), "hand_fan": (.2, .35), "mosquito": (0, .1), "rickshaw": (.8, 1.75), "boat": (.4, .7), "tree": (2.6, 3.9), "banana": (1.6, 2.6), "palm": (4.5, 6)}
STANDS = {"phone", "letter", "newspaper", "book", "money", "coin"}         # drawn around their middle, so on a table they are lifted by half their height
PERSON = {"id", "look", "wears", "colour", "lower", "check", "cap", "gamcha", "border", "blouse", "size", "at", "turn", "sits", "looks", "left", "right", "head", "lean", "talks", "keys"}
THING = {"id", "model", "parts", "colour", "size", "at", "turn", "tilt", "grow", "on", "held", "hand", "lift", "flies", "show", "keys"}
KEYS = {"person": {"t", "at", "turn", "looks", "left", "right", "head", "lean", "talks"}, "thing": {"t", "at", "turn", "tilt", "grow"}}


def blender() -> str:
    exe = next((b for b in BLENDER if b and pathlib.Path(b).exists()), None)
    if not exe:
        raise Problem("Blender is needed for the style Faceless 3D. It is free: brew install --cask blender")
    return exe


# ---------------------------------------------------------------- checking
class _Check(cinema._Check):
    def one(self, where, v, of):
        """Also right for a list or an object where a word belongs."""
        if not isinstance(v, str) or v not in of:
            self.say(where, f"must be one of {', '.join(of)}")


def problems(scene, script: dict) -> list:
    """Why this scene cannot be filmed, in plain words. Empty = fine."""
    c = _Check()
    if not isinstance(scene, dict):
        return ["the scene must be an object"]
    if len(json.dumps(scene)) > 60_000:
        return ["the scene is longer than 60,000 characters"]
    c.only("scene", scene, {"place", "light", "wall", "floor", "bright", "people", "things", "camera", "labels"})
    c.one("place", scene.get("place"), PLACES)
    c.one("light", scene.get("light"), LIGHTS)
    for k in ("wall", "floor"):
        if k in scene:
            c.colour(k, scene[k])
    if "bright" in scene:
        c.num("bright", scene["bright"], -1.5, 1.5)
    lists = {k: scene.get(k) or [] for k in ("people", "things", "camera", "labels")}
    if any(not isinstance(v, list) or any(not isinstance(x, dict) for x in v) for v in lists.values()):
        return c.bad + ["people, things, camera and labels must be lists of objects"]
    people, things, camera, labels = lists.values()
    if len(people) > 5 or len(things) > 16 or not 1 <= len(camera) <= 6 or len(labels) > 6:
        c.say("scene", "at most 5 people, 16 things, 6 labels, and 1 to 6 camera shots")
    ids = [x.get("id") for x in people + things]
    if any(not isinstance(i, str) or not cinema.ID.fullmatch(i) for i in ids) or len(set(ids)) != len(ids):
        return c.bad + ["every person and thing needs its own id: small letters, digits and _"]
    if set(ids) & set(HANDS):
        return c.bad + ["an id cannot be the name of something a hand does"]
    men = {x["id"] for x in people}

    def target(where, v):
        if isinstance(v, str):
            n, _, part = v.partition(".")
            if n not in ids or part and (n not in men or part not in ("head", "hand")):
                c.say(where, f"{v} is not here")
        else:
            c.nums(where, v, (3,))

    def values(where, k, kind):
        if "at" in k:
            c.nums(f"{where} at", k["at"], (2, 3) if kind == "thing" else (2,), -30, 30)
        for n, count, most in (("tilt", 2, 360), ("head", 3, 60)):
            if n in k:
                c.nums(f"{where} {n}", k[n], (count,), -most, most)
        for n, lo, hi in (("turn", -720, 720), ("lean", -20, 40), ("talks", 0, 1), ("grow", 0, 12)):
            if n in k:
                c.num(f"{where} {n}", k[n], lo, hi)
        for n in ("left", "right"):
            if n in k and not (isinstance(k[n], str) and (k[n] in HANDS or k[n] in ids and k[n] != where)):
                c.nums(f"{where} {n} ({', '.join(HANDS)}, an id to touch, or a place)", k[n], (3,)) if isinstance(k[n], list) else c.say(where, f"{n} must be one of {', '.join(HANDS)}, or the id of what it touches")
        if "looks" in k:
            target(f"{where} looks", k["looks"])

    def keys(where, o, kind):
        last = 0
        ks = o.get("keys") or []
        if not isinstance(ks, list) or len(ks) > 12:
            return c.say(where, "keys must be a list of at most 12")
        for k in ks:
            if not isinstance(k, dict) or not c.num(f"{where} keys t", k.get("t"), .001, 1):
                return c.say(where, "each key is an object with a t, more than 0 and at most 1")
            c.only(f"{where} keys", k, KEYS[kind])
            if k["t"] <= last:
                c.say(where, "its keys must go forward in time")
            last = k["t"]
            values(where, k, kind)
            if isinstance(k.get("at"), list) and isinstance(o.get("at"), list) and len(k["at"]) != len(o["at"]):
                c.say(where, "every at must have the same count of numbers")

    for o in people:
        w = o["id"]
        c.only(w, o, PERSON)
        c.one(f"{w} look", o.get("look"), LOOKS)
        if "wears" in o:
            c.one(f"{w} wears", o["wears"], LOOKS.get(str(o.get("look")), ()))
        for k in ("colour", "lower", "check", "border", "blouse"):
            if k in o:
                c.colour(f"{w} {k}", o[k])
        if "gamcha" in o and not isinstance(o["gamcha"], bool):
            c.colour(f"{w} gamcha", o["gamcha"])
        if "cap" in o and not isinstance(o["cap"], bool):
            c.say(f"{w} cap", "must be true or false")
        if "at" not in o:
            c.say(w, "needs at: [x, z]")
        if "size" in o:
            c.num(f"{w} size", o["size"], .5, 1.3)
        if not isinstance(o.get("sits", False), bool):
            c.num(f"{w} sits", o["sits"], .2, .8)
        if o.get("sits") and any("at" in k for k in o.get("keys") or [] if isinstance(k, dict)):
            c.say(w, "cannot walk while sitting; make it two scenes")
        values(w, o, "person")
        keys(w, o, "person")
    for o in things:
        w = o["id"]
        c.only(w, o, THING)
        if ("model" in o) == ("parts" in o):
            c.say(w, "needs a model, or parts of its own, and not both")
        elif "model" in o:
            c.one(f"{w} model", o["model"], MODELS)
        else:
            cinema._parts(c, w, o["parts"])
            if isinstance(o["parts"], list) and any(isinstance(p, dict) and (p.get("cut") or p.get("join")) for p in o["parts"]):
                c.say(w, "parts cannot have cut or join in this style")
        if "at" not in o and not o.get("held"):
            c.say(w, "needs at: [x, z] or [x, y, z], or held")
        if "size" in o:
            c.num(f"{w} size", o["size"], .01, 10)
        if "lift" in o:
            c.num(f"{w} lift", o["lift"], -2, 3)
        if "colour" in o:
            c.colour(f"{w} colour", o["colour"])
        if "flies" in o and not isinstance(o["flies"], bool):
            c.say(f"{w} flies", "must be true or false")
        if "held" in o and str(o["held"]) not in men:
            c.say(w, f"{o['held']} is not a person here")
        c.one(f"{w} hand", o.get("hand", "r"), ("l", "r", "both"))
        if "on" in o:
            under = next((x for x in things if x["id"] == o["on"]), None)
            if not under or under is o or under.get("on") or under.get("held"):
                c.say(w, f"cannot stand on {o['on']}")
        if "show" in o:
            c.nums(f"{w} show", o["show"], (1, 2), 0, 2)
        values(w, o, "thing")
        keys(w, o, "thing")
    if sum(o.get("model") == "mosquito" for o in things) > 10:
        c.say("scene", "at most 10 mosquitoes")
    last = -1
    for i, s in enumerate(camera, 1):
        w = f"camera shot {i}"
        c.only(w, s, {"t", "on", "frame", "angle", "height", "move", "lens", "blur", "focus", "from", "to", "look", "look_to"})
        if not c.num(f"{w} t", s.get("t", 0), 0, .98) or s.get("t", 0) <= last or i == 1 and s.get("t", 0):
            c.say(w, "shots go forward in time and the first starts at t 0")
        last = s.get("t", 0) if isinstance(s.get("t", 0), (int, float)) else last
        c.one(f"{w} lens", s.get("lens", "normal"), cinema.LENSES)
        if "blur" in s:
            c.num(f"{w} blur", s["blur"], 0, 3)
        if "focus" in s:
            target(f"{w} focus", s["focus"])
        if "from" in s:
            c.nums(f"{w} from", s["from"], (3,))
            if "to" in s:
                c.nums(f"{w} to", s["to"], (3,))
            for k in ("look", "look_to"):
                if k == "look" or k in s:
                    target(f"{w} {k}", s.get(k))
        else:
            for x in s["on"] if isinstance(s.get("on"), list) and s["on"] and not isinstance(s["on"][0], (int, float)) else [s.get("on")]:
                target(f"{w} on", x)
            c.one(f"{w} frame", s.get("frame"), cinema.FRAMES)
            c.one(f"{w} move", s.get("move", "in"), cinema.MOVES)
            c.one(f"{w} height", s.get("height", "eye"), cinema.HEIGHTS)
            if "angle" in s:
                c.num(f"{w} angle", s["angle"], -180, 180)
    for i, s in enumerate(labels, 1):
        c.only(f"label {i}", s, {"text", "on", "t", "until", "size", "side"})
        if not isinstance(s.get("on"), str):
            c.say(f"label {i}", "needs on: an id")
        else:
            target(f"label {i} on", s["on"])
        if not isinstance(s.get("text"), str) or not s["text"].strip() or len(s["text"]) > 60:
            c.say(f"label {i}", "needs a text of at most 60 letters")
        for k, hi in (("t", 1), ("until", 2)):
            if k in s:
                c.num(f"label {i} {k}", s[k], 0, hi)
        c.one(f"label {i} size", s.get("size", ""), ("", "big", "small"))
        c.one(f"label {i} side", s.get("side", "up"), ("up", "left", "right"))
    new = sorted(animate.words(" ".join(str(x.get("text") or "") for x in labels)) - animate.script_words(script))
    if new:
        c.say("words that are not in the script", ", ".join(new[:12]) + ". Put them in the scene's screen text, then have the script checked again")
    return c.bad[:14]


def ready(scene: dict) -> dict:
    """The scene with everything filled in that stage.py needs."""
    s = copy.deepcopy(scene)
    out = {k: s[k] for k in ("place", "light", "wall", "floor", "bright") if k in s}
    out["people"] = [{"keys": [], **p} for p in s.get("people") or []]
    out["things"] = []
    for o in s.get("things") or []:
        mid, top = MODELS.get(o.get("model"), (0, 0))
        if "parts" in o:
            top = max(p.get("at", [0, 0, 0])[1] + {"box": lambda z: z[1] / 2, "ball": lambda z: z[1] / 2, "tube": lambda z: z[1] / 2, "cone": lambda z: z[2] / 2, "ring": lambda z: z[0] + z[1], "stick": lambda z: z[0]}[p["shape"]](p["size"]) for p in o["parts"])
        stands = o.get("model") in STANDS and not o.get("held")
        out["things"].append({"keys": [], "at": [0, 0], **o, "mid": mid, "top": top, "lift": o.get("lift", 0) + (top * o.get("size", 1) if stands and (o.get("on") or len(o["at"]) == 2) else 0)})
    out["camera"] = [{"t": 0, **x} for x in s["camera"]]
    out["labels"] = [{"on": x["on"]} for x in s.get("labels") or []]
    return out


# ---------------------------------------------------------------- captions and labels, put on the pictures by Chrome
def page(scene: dict, secs: float, words: dict, font: str) -> str:
    """words = {html, css}: the captions, moved by css like in every other style."""
    labels, men = "", {p["id"] for p in scene.get("people") or []}
    for x in scene.get("labels") or []:
        a, b = x.get("t", 0) * secs, min(x.get("until", 1), 1) * secs
        labels += f'<div class="lb {x.get("size", "")}" data-side="{x.get("side", "up")}" data-gap="{250 if x["on"].partition(".")[0] in men else 110}" data-from="{a:.3f}" data-until="{b:.3f}"><i></i><span>{html.escape(x["text"])}</span></div>'
    css = (f"*{{box-sizing:border-box;margin:0}}html,body{{width:{film.W}px;height:{film.H}px;overflow:hidden;background:#000;font-family:{font}}}#f{{position:absolute;inset:0;width:{film.W}px;height:{film.H}px}}"
           "#shade{position:absolute;inset:0;background:linear-gradient(transparent 62%,rgba(8,6,4,.34) 78%,rgba(8,6,4,.5))}"
           ".lb{position:absolute;left:0;top:0;opacity:0}.lb span{position:absolute;white-space:nowrap;font-weight:700;font-size:54px;line-height:1.25;color:#16130F;background:#F6F1E6;padding:14px 28px 10px;border-radius:6px}"
           ".lb.big span{font-size:92px;padding:18px 36px 12px}.lb.small span{font-size:42px;padding:10px 22px 7px}.lb i{position:absolute;background:#F6F1E6}")
    move = ("window.place=(where,now)=>{document.querySelectorAll('.lb').forEach((e,i)=>{const [x,y,z]=where[i]||[0,0,-1],a=+e.dataset.from,b=+e.dataset.until,s=e.lastChild,l=e.firstChild,side=e.dataset.side,"
            "k=Math.min(1,Math.max(0,(now-a)/.3))*Math.min(1,Math.max(0,b>=" f"{secs - .01:.3f}" "?1:(b-now)/.2));e.style.opacity=now>=a&&now<=b&&z>0?k:0;const W=s.offsetWidth,H=s.offsetHeight,px=x*1080,py=y*1920;let cx,cy;"
            "if(side==='up'){cx=px-W/2;cy=py-e.dataset.gap-H}else if(side==='left'){cx=px-240-W;cy=py-H/2}else{cx=px+240;cy=py-H/2}cx=Math.max(40,Math.min(1040-W,cx));cy=Math.max(170,Math.min(1340-H,cy));"
            "s.style.transform=`translate(${cx}px,${cy+(1-k)*14}px)`;const ex=side==='up'?Math.max(cx+16,Math.min(cx+W-16,px)):side==='left'?cx+W:cx,ey=side==='up'?cy+H:cy+H/2,q=side==='up'?(e.dataset.gap>200?.62:.85):.55,dx=(px-ex)*q,dy=(py-ey)*q,n=Math.hypot(dx,dy);"
            "l.style.cssText=`width:${n*k}px;height:4px;transform-origin:0 50%;transform:translate(${ex}px,${ey-2}px) rotate(${Math.atan2(dy,dx)}rad)`})}")
    return ("<!doctype html><meta charset=utf-8><meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; img-src data:; style-src 'unsafe-inline'; script-src 'unsafe-inline'\">"
            f"<style>{css}</style><style>{words['css']}</style><img id=f><div id=shade></div>{labels}{words['html']}<script>{move}</script>")


# ---------------------------------------------------------------- filming
def shoot(scene: dict, secs: float, words: dict, font: str, how: dict, folder: pathlib.Path, stop=lambda: False) -> bool:
    """Film a scene into `folder`, one picture after another. Pictures already there are kept, so it can be stopped and go on
    later. True when every picture is there."""
    count, bare = max(1, round(secs * how["fps"])), folder / "bare"
    bare.mkdir(parents=True, exist_ok=True)
    done = lambda i: (folder / f"{i:05d}.jpg").exists()
    todo = [i for i in range(count) if not done(i)]
    if not todo:
        shutil.rmtree(bare, ignore_errors=True)
        return True
    exe, jobs = blender(), []
    left = [i for i in todo if not (bare / f"{i:05d}.jpg").exists()]
    with tempfile.TemporaryDirectory(prefix="clipper-desh-", ignore_cleanup_errors=True) as t:
        tmp = pathlib.Path(t)
        try:
            for n in range(min(how["at_once"], len(left))):
                job = {"scene": ready(scene), "secs": secs, "out": str(bare), "name": f"part{n}", "frames": left[n::how["at_once"]], **{k: how[k] for k in ("fps", "percent", "samples", "bounce")}}
                (tmp / f"job{n}.json").write_text(json.dumps(job), encoding="utf-8")
                log = (tmp / f"log{n}.txt").open("w")
                jobs.append((subprocess.Popen([exe, "-b", "--factory-startup", "--offline-mode", "--python-exit-code", "7", "--python", str(HERE / "stage.py"), "--", str(tmp / f"job{n}.json")], stdin=subprocess.DEVNULL, stdout=log, stderr=log), log))
            return _dress(scene, secs, words, font, how, folder, bare, todo, jobs, tmp, stop)
        finally:
            for p, log in jobs:
                if p.poll() is None:
                    p.terminate()
                    try:
                        p.wait(10)
                    except subprocess.TimeoutExpired:
                        p.kill()
                        p.wait()
                log.close()


def _dress(scene, secs, words, font, how, folder, bare, todo, jobs, tmp, stop) -> bool:
    """Wait for each picture of Blender's and put the captions on it."""
    src = tmp / "scene.html"
    src.write_text(page(scene, secs, words, font), encoding="utf-8")
    chrome = animate._Chrome(tmp)
    try:
        chrome("Emulation.setDeviceMetricsOverride", width=film.W, height=film.H, deviceScaleFactor=1, mobile=False)
        chrome("Page.navigate", url=src.as_uri())
        for _ in range(200):
            if chrome.js("location.protocol==='file:'&&document.readyState==='complete'"):
                break
            time.sleep(.05)
        chrome.js("(async()=>{window.all=document.getAnimations();all.forEach(a=>a.pause());await document.fonts.ready;return 1})()")
        for i in todo:
            pic, since = bare / f"{i:05d}.jpg", time.time()
            while True:
                if stop():
                    return False
                if pic.exists():
                    break
                over = [p.poll() for p, _ in jobs]
                if any(x not in (None, 0) for x in over) or all(x is not None for x in over) and not pic.exists():
                    raise Problem(f"Blender could not film this scene: {_why(tmp)}")
                if time.time() - since > 300:
                    raise Problem("Blender made no picture for five minutes")
                time.sleep(.05)
            at, where = i / how["fps"], json.loads(pic.with_suffix(".json").read_text(encoding="utf-8"))
            said = chrome.js(f"(async()=>{{try{{const f=document.getElementById('f');f.src='data:image/jpeg;base64,{base64.b64encode(pic.read_bytes()).decode()}';await f.decode();all.forEach(a=>a.currentTime={at * 1000:.3f});place({json.dumps(where)},{at:.5f});return 1}}catch(e){{return 'ERROR '+e.message}}}})()")
            if said != 1:
                raise Problem(f"the captions could not be put on the picture: {str(said)[:300]}")
            part = folder / f".{i:05d}.part"
            part.write_bytes(base64.b64decode(chrome("Page.captureScreenshot", format="jpeg", quality=94)["data"]))
            os.replace(part, folder / f"{i:05d}.jpg")
            pic.unlink()
            pic.with_suffix(".json").unlink(missing_ok=True)
    finally:
        chrome.close()
    shutil.rmtree(bare, ignore_errors=True)
    return True


def _why(tmp: pathlib.Path) -> str:
    lines = [x.strip() for f in sorted(tmp.glob("log*.txt")) for x in f.read_text(encoding="utf-8", errors="replace").splitlines() if "Error" in x and "Deprecat" not in x and "script failed" not in x]
    return lines[-1][:250] if lines else "it stopped without saying why"


join = cinema.join
