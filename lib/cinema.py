"""The cinematic style: a scene is people, things, light and a camera, described in plain data and filmed in true 3D.

Claude writes only the description (docs/CINEMA.md). This file checks it, turns it into a program for the graphics chip with numbers
and colours only, and films it in Google Chrome, picture by picture. No text of Claude's ever becomes code.
"""
import base64, json, math, os, pathlib, re, tempfile, time
import animate, film
from core import Problem

HERE = pathlib.Path(__file__).resolve().parent / "cinema_files"
FINE, ROUGH = {"scale": .667, "samples": 6, "fps": 24}, {"scale": .34, "samples": 4, "fps": 6}      # the film, and a quick draft of it
VERSION = 1                              # a new number films every scene again
SETS = {"room": 0, "shop": 1, "street": 2, "studio": 3, "office": 4}
ROOM = {"room": ((-2.6, 4.7), (.14, 3.15), (-1.15, 7)), "shop": ((-3, 3), (.14, 2.95), (-.75, 7)), "street": ((-30, 30), (.14, 9), (-2.2, 16)), "studio": ((-20, 20), (.10, 9), (-2.6, 16)), "office": ((-2.6, 4.7), (.14, 3.15), (-1.15, 7))}
WALLS = {"room": ("#5C7F82", "#8F6F4F", "#9C5F4C"), "shop": ("#8F8A6C", "#A98E6E", "#9C5F4C"), "street": ("#777777", "#777777", "#777777"), "studio": ("#4C6FA8", "#4C6FA8", "#4C6FA8"), "office": ("#A9B4B8", "#B9B2A6", "#5B6B7A")}
# light: main direction, its colour and power, soft fill, sky, how bright the window is, mist, lamps, exposure
LIGHTS = {"night": dict(dir=(-.36, .62, -.70), col=(.42, .62, 1), key=5.2, fill=.80, fillCol=(.62, .76, 1), skyTop=(.02, .035, .09), skyLow=(.10, .15, .30), glass=1.35, haze=1, lamp=1.1, spot=14, ex=1.55),
          "evening": dict(dir=(-.48, .42, -.70), col=(1, .60, .30), key=7.5, fill=1.0, fillCol=(.72, .72, 1), skyTop=(.16, .18, .40), skyLow=(1.05, .52, .26), glass=1.5, haze=.9, lamp=.95, spot=12, ex=1.45),
          "day": dict(dir=(-.40, .72, -.52), col=(1, .93, .80), key=9.5, fill=1.7, fillCol=(.86, .93, 1), skyTop=(.28, .52, .95), skyLow=(.80, .92, 1.05), glass=1.8, haze=.45, lamp=.18, spot=9, ex=1.25)}
# model: (function, colour, roughness, radius around the middle, height of the middle, height of its top)
MODELS = {"sofa": ("sofa", "#A56A43", .52, 1.85, .55, .49), "chair": ("chair", "#8A5F3E", .42, .62, .50, .48), "table": ("table", "#96683F", .42, .85, .40, .752), "low_table": ("lowtable", "#96683F", .42, .78, .20, .39),
          "counter": ("counter", "#8E5F3C", .45, 1.28, .50, .97), "lamp": ("lamp", "#333333", .5, .95, .87, 1.7), "pendant": ("pendant", "#333333", .5, .62, .35, .1), "plant": ("plant", "#3C7A45", .5, .98, .72, 1.2), "tree": ("tree", "#3C7A45", .7, 1.95, 1.65, 3.0),
          "phone": ("phone", "#22252B", .25, .10, 0, .08), "laptop": ("laptop", "#9AA0A8", .35, .27, .11, .02), "tv": ("tv", "#6B4A33", .45, 1.0, .68, 1.31), "sign": ("sign_", "#5B4030", .6, .98, .85, 1.62), "mosquito": ("", "#222222", .3, 1.15, -.05, .8),
          "cup": ("cup", "#C9C3B8", .28, .09, .045, .09), "plate": ("plate", "#D6D2C8", .30, .15, .03, .07), "sack": ("sack", "#C9B48A", .95, .50, .40, .80), "note": ("note", "#6E9A7A", .8, .09, 0, .002), "coin": ("coin", "#C9A24B", .3, .02, 0, .002),
          "parcel": ("parcel", "#B08A5B", .8, .33, .15, .30), "books": ("books", "#8C3B32", .6, .18, .05, .10), "bottle": ("bottle", "#A65A22", .25, .10, .075, .15), "bed": ("bed", "#5B7BA6", .9, 1.48, .5, .55), "door": ("door", "#7A5236", .5, 1.28, 1.07, 2.1),
          "clock": ("clock", "#333333", .4, .19, 0, .17), "bus": ("bus", "#B7322C", .35, 4.05, 1.4, 2.7), "heart": ("heart", "#C2273A", .3, .19, .10, .2), "brain": ("brain", "#D98F92", .45, .19, .09, .2)}
SCREENS = {"phone": ("q.xy/vec2(.0350,.0755)", 1), "laptop": ("vec2(s.x,s.y-.114)/vec2(.155,.100)", 1), "tv": ("(q.xy-vec2(0,.95))/vec2(.60,.34)", 1), "sign": ("(q.xy-vec2(0,1.35))/vec2(.395,.245)", 0)}
LOOKS = {"old_man": 0, "woman": 1, "man": 2, "girl": 3, "boy": 4, "woman_scarf": 5}
SIZE = {"old_man": 1.0, "woman": .96, "man": 1.03, "girl": .74, "boy": 1.0, "woman_scarf": .96}
SKIN = {"light": "#E2B08E", "medium": "#CE9670", "brown": "#B97C55", "dark": "#8F5A3A"}
HANDS = ("lap", "side", "up", "wave", "shrug", "chest", "phone", "ear", "point", "chin", "face", "hold", "give", "hip", "cheer", "head", "belly", "type")
SHAPES = {"box": 3, "ball": 3, "tube": 2, "cone": 3, "ring": 2, "stick": 1}
FRAMES, MOVES, HEIGHTS, LENSES = ("wide", "medium", "close", "macro"), ("in", "out", "left", "right", "orbit", "up", "down", "still"), ("low", "eye", "high", "top"), ("wide", "normal", "long")
HEX, ID = re.compile(r"#[0-9A-Fa-f]{6}"), re.compile(r"[a-z][a-z0-9_]{0,20}")
KEYS = {"person": {"t", "at", "turn", "left", "right", "looks", "head", "lean", "sit", "talks"}, "thing": {"t", "at", "turn", "tilt", "grow"}}


# ---------------------------------------------------------------- checking
class _Check:
    def __init__(self):
        self.bad = []

    def say(self, where, why):
        self.bad.append(f"{where}: {why}")

    def num(self, where, v, lo, hi):
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or not lo <= v <= hi:
            self.say(where, f"must be a number from {lo:g} to {hi:g}")
            return False
        return True

    def nums(self, where, v, counts, lo=-60, hi=60):
        if not isinstance(v, list) or len(v) not in counts:
            self.say(where, f"must be a list of {' or '.join(map(str, counts))} numbers")
            return False
        return all([self.num(where, x, lo, hi) for x in v])

    def one(self, where, v, of):
        if v not in of:
            self.say(where, f"must be one of {', '.join(map(str, of))}")

    def colour(self, where, v):
        if not isinstance(v, str) or not HEX.fullmatch(v):
            self.say(where, "must be a colour like #A56A43")

    def only(self, where, d, allowed):
        extra = sorted(set(d) - set(allowed))
        if extra:
            self.say(where, f"does not know {', '.join(map(str, extra[:5]))}; use {', '.join(sorted(allowed))}")


def texts(scene: dict) -> list:
    """Every word this scene shows."""
    out = [str(x.get("text") or "") for x in scene.get("labels") or [] if isinstance(x, dict)]
    for o in scene.get("things") or []:
        for s in (o.get("screens") or []) if isinstance(o, dict) else []:
            out += [str(x.get("text") if isinstance(x, dict) else x) for x in (s.get("lines") or [])] if isinstance(s, dict) else []
    return out


def problems(scene, script: dict) -> list:
    """Why this scene cannot be filmed, in plain words. Empty = fine."""
    c = _Check()
    if not isinstance(scene, dict):
        return ["the scene must be an object"]
    if len(json.dumps(scene)) > 60_000:
        return ["the scene is longer than 60,000 characters"]
    c.only("scene", scene, {"place", "light", "wall", "floor", "curtain", "people", "things", "camera", "labels", "spot"})
    c.one("place", scene.get("place"), SETS)
    c.one("light", scene.get("light"), LIGHTS)
    for k in ("wall", "floor", "curtain"):
        if k in scene:
            c.colour(k, scene[k])
    lists = {k: scene.get(k) or [] for k in ("people", "things", "camera", "labels")}
    if any(not isinstance(v, list) or any(not isinstance(x, dict) for x in v) for v in lists.values()):
        return c.bad + ["people, things, camera and labels must be lists of objects"]
    people, things, camera, labels = lists.values()
    if len(people) > 8 or len(things) > 16 or not 1 <= len(camera) <= 6 or len(labels) > 8:
        c.say("scene", "at most 8 people, 16 things, 8 labels, and 1 to 6 camera shots")
    ids = [x.get("id") for x in people + things]
    if any(not isinstance(i, str) or not ID.fullmatch(i) for i in ids) or len(set(ids)) != len(ids):
        return c.bad + ["every person and thing needs its own id: small letters, digits and _"]
    men = {x["id"] for x in people}

    def target(where, v):
        if isinstance(v, str):
            n, _, part = v.partition(".")
            if n not in ids or part and (n not in men or part not in ("head", "hand", "body")):
                c.say(where, f"{v} is not here")
        else:
            c.nums(where, v, (3,))

    def keys(where, o, kind):
        last = -1
        for k in o.get("keys") or []:
            if not isinstance(k, dict) or not c.num(f"{where} keys t", k.get("t"), 0, 1):
                return
            c.only(f"{where} keys", k, KEYS[kind])
            if k["t"] <= last:
                c.say(where, "its keys must go forward in time")
            last = k["t"]
            values(where, k)
        if "show" in o:
            c.nums(f"{where} show", o["show"], (1, 2), 0, 2)

    def values(where, k):
        for n, counts, lim in (("at", (2, 3), 40), ("tilt", (2,), 360), ("head", (3,), 60)):
            if n in k:
                c.nums(f"{where} {n}", k[n], counts, -lim, lim)
        for n, lo, hi in (("turn", -720, 720), ("lean", -40, 60), ("sit", 0, 1), ("talks", 0, 1), ("grow", 0, 12)):
            if n in k:
                c.num(f"{where} {n}", int(k[n]) if isinstance(k[n], bool) else k[n], lo, hi)
        for n in ("left", "right"):
            if n in k and k[n] not in HANDS:
                c.nums(f"{where} {n} ({', '.join(HANDS)}, or a place)", k[n], (3,), -1, 1.2) if isinstance(k[n], list) else c.say(where, f"{n} must be one of {', '.join(HANDS)}")
        if "looks" in k:
            target(f"{where} looks", k["looks"])
    for o in people:
        w = o["id"]
        c.only(w, o, KEYS["person"] - {"t", "sit"} | {"id", "look", "size", "shirt", "trousers", "scarf", "skin", "skirt", "sits", "keys", "show"})
        c.one(f"{w} look", o.get("look"), LOOKS)
        c.one(f"{w} skin", o.get("skin", "medium"), SKIN)
        for k in ("shirt", "trousers", "scarf"):
            if k in o:
                c.colour(f"{w} {k}", o[k])
        if "at" not in o:
            c.say(w, "needs at: [x, z]")
        if "size" in o:
            c.num(f"{w} size", o["size"], .3, 2)
        if not isinstance(o.get("sits", False), bool):
            c.num(f"{w} sits", o["sits"], .2, 1.4)
        values(w, o)
        keys(w, o, "person")
    screens = 0
    for o in things:
        w = o["id"]
        c.only(w, o, KEYS["thing"] - {"t"} | {"id", "model", "parts", "size", "colour", "finish", "keys", "show", "on", "held", "hand", "lift", "flies", "screens"})
        if ("model" in o) == ("parts" in o):
            c.say(w, "needs a model, or parts of its own, and not both")
        elif "model" in o:
            c.one(f"{w} model", o["model"], MODELS)
        else:
            _parts(c, w, o["parts"])
        if "at" not in o and not o.get("held"):
            c.say(w, "needs at: [x, z] or [x, y, z], or held")
        if "size" in o:
            c.num(f"{w} size", o["size"], .01, 30)
        if "lift" in o:
            c.num(f"{w} lift", o["lift"], -.5, .5)
        if "colour" in o:
            c.colour(f"{w} colour", o["colour"])
        if "held" in o and o["held"] not in men:
            c.say(w, f"{o['held']} is not a person here")
        if o.get("hand", "r") not in ("l", "r"):
            c.say(w, "hand must be l or r")
        under = next((x for x in things if x["id"] == o.get("on")), None)
        if "on" in o and (not under or under is o or under.get("on") or under.get("held")):
            c.say(w, f"cannot stand on {o['on']}")
        values(w, o)
        keys(w, o, "thing")
        if "screens" in o:
            screens += 1
            s = o["screens"]
            if o.get("model") not in SCREENS:
                c.say(w, f"only {', '.join(SCREENS)} have a screen")
            if not isinstance(s, list) or not 1 <= len(s) <= 6 or any(not isinstance(x, dict) or not isinstance(x.get("lines"), list) or not 1 <= len(x["lines"]) <= 6 for x in s):
                c.say(w, "screens must be a list of 1 to 6 {t, lines: [1 to 6 lines]}")
            else:
                for x in s:
                    c.num(f"{w} screens t", x.get("t", 0), 0, 1)
                    for line in ([{"back": x["back"]}] if "back" in x else []) + [y for y in x["lines"] if isinstance(y, dict)]:
                        for k in ("back", "colour", "box"):
                            if k in line:
                                c.colour(f"{w} {k}", line[k])
    if screens > 4:
        c.say("scene", "at most 4 screens")
    if sum(o.get("model") == "mosquito" for o in things) > 10:
        c.say("scene", "at most 10 mosquitoes")
    last = -1
    for i, s in enumerate(camera, 1):
        w = f"camera shot {i}"
        c.only(w, s, {"t", "on", "frame", "angle", "height", "move", "lens", "blur", "focus", "follow", "from", "to", "look", "look_to"})
        if not c.num(f"{w} t", s.get("t", 0), 0, .98) or s.get("t", 0) <= last or i == 1 and s.get("t", 0):
            c.say(w, "shots go forward in time and the first starts at t 0")
        last = s.get("t", 0) if isinstance(s.get("t", 0), (int, float)) else last
        c.one(f"{w} lens", s.get("lens", "normal"), LENSES)
        if "blur" in s:
            c.num(f"{w} blur", s["blur"], 0, 2)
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
            c.one(f"{w} frame", s.get("frame"), FRAMES)
            c.one(f"{w} move", s.get("move", "in"), MOVES)
            c.one(f"{w} height", s.get("height", "eye"), HEIGHTS)
            if "angle" in s:
                c.num(f"{w} angle", s["angle"], -180, 180)
    for i, s in enumerate(labels, 1):
        c.only(f"label {i}", s, {"text", "on", "t", "until", "size", "side", "below", "plain"})
        target(f"label {i} on", s.get("on"))
        if not str(s.get("text") or "").strip() or len(str(s.get("text"))) > 60:
            c.say(f"label {i}", "needs a text of at most 60 letters")
        for k, hi in (("t", 1), ("until", 2)):
            if k in s:
                c.num(f"label {i} {k}", s[k], 0, hi)
        c.one(f"label {i} size", s.get("size", ""), ("", "big", "small"))
        if "side" in s:
            c.num(f"label {i} side", s["side"], -500, 500)
    if "spot" in scene:
        if not isinstance(scene["spot"], dict):
            c.say("spot", "must be {on: id}")
        else:
            c.only("spot", scene["spot"], {"on", "keys", "power"})
            target("spot on", scene["spot"].get("on"))
            for k in scene["spot"].get("keys") or []:
                if not isinstance(k, dict) or not c.num("spot keys t", k.get("t"), 0, 1) or not c.num("spot keys power", k.get("power"), 0, 2):
                    break
    new = sorted(animate.words(" ".join(texts(scene))) - animate.script_words(script))
    if new:
        c.say("words that are not in the script", ", ".join(new[:12]) + ". Put them in the scene's screen text, then have the script checked again")
    return c.bad[:14]


def _parts(c: _Check, w: str, parts) -> None:
    if not isinstance(parts, list) or not 1 <= len(parts) <= 24 or any(not isinstance(p, dict) for p in parts):
        return c.say(w, "parts must be a list of 1 to 24 shapes")
    for i, p in enumerate(parts, 1):
        x = f"{w} part {i}"
        c.only(x, p, {"shape", "at", "size", "turn", "to", "colour", "finish", "round", "join", "cut"})
        c.one(f"{x} shape", p.get("shape"), SHAPES)
        if p.get("shape") in SHAPES and c.nums(f"{x} size", p.get("size"), (SHAPES[p["shape"]],), .001, 40) and p["shape"] == "stick":
            c.nums(f"{x} to", p.get("to"), (3,))
        c.nums(f"{x} at", p.get("at", [0, 0, 0]), (3,))
        if "turn" in p:
            c.nums(f"{x} turn", p["turn"], (3,), -360, 360)
        if "colour" in p:
            c.colour(f"{x} colour", p["colour"])
        c.one(f"{x} finish", p.get("finish", "matte"), ("matte", "shiny", "glow"))
        for k in ("round", "join"):
            if k in p:
                c.num(f"{x} {k}", p[k], 0, 2)
    if parts[0].get("cut"):
        c.say(w, "the first part cannot be a cut")


# ---------------------------------------------------------------- from data to a program: numbers, and nothing else, go into it
def _f(x) -> str:
    return f"{float(x):.5f}"


def _v(xs) -> str:
    return f"vec{len(xs)}({','.join(_f(x) for x in xs)})"


def _rgb(h: str) -> list:
    return [(int(h[i:i + 2], 16) / 255) ** 2.2 for i in (1, 3, 5)]


def _paint(h: str, finish: str, rough: float = .6) -> str:
    return _v([*_rgb(h), {"shiny": .22, "glow": 3.2}.get(finish, rough)])


def _own(n: int, parts: list, pal: list) -> tuple:
    """A thing made of simple shapes: (its function, its radius)."""
    code, far = ["vec2 r=vec2(1e3,0);float d;vec3 a;"], .02
    for p in parts:
        at, size, shape = p.get("at", [0, 0, 0]), p["size"], p["shape"]
        pal.append(_paint(p.get("colour", "#B8B2A8"), p.get("finish", "matte")))
        i = 100 + len(pal) - 1
        if not p.get("cut"):
            reach = {"box": lambda: math.hypot(*size) / 2, "ball": lambda: max(size) / 2, "tube": lambda: math.hypot(size[0], size[1] / 2), "cone": lambda: math.hypot(max(size[:2]), size[2] / 2), "ring": lambda: sum(size), "stick": lambda: size[0]}[shape]()
            far = max(far, math.dist([0, 0, 0], at) + reach, math.dist([0, 0, 0], p.get("to", [0, 0, 0])) + size[0])
        code.append(f"a=q-{_v(at)};" + "".join(f"a.{ax}=R({_f(sign * math.radians(t))})*a.{ax};" for ax, t, sign in zip(("yz", "xz", "xy"), p.get("turn", [0, 0, 0]), (1, -1, 1)) if t))
        half = [x / 2 for x in size]
        rnd = min(p.get("round", 0), *(half if shape == "box" else [size[0], size[1] / 2] if shape == "tube" else [9])) * .98 if shape in ("box", "tube") else 0
        code.append({"box": lambda: f"d=box(a,{_v(half)},{_f(rnd)});", "ball": lambda: f"d=ell(a,{_v(half)});", "tube": lambda: f"d=cyl(a,{_f(size[0])},{_f(size[1] / 2)},{_f(rnd)});",
                     "cone": lambda: f"d=max((length(a.xz)-mix({_f(size[0])},{_f(size[1])},clamp(a.y/{_f(size[2])}+.5,0.,1.)))*.85,abs(a.y)-{_f(size[2] / 2)});",
                     "ring": lambda: f"d=length(vec2(length(a.xy)-{_f(size[0])},a.z))-{_f(size[1])};", "stick": lambda: f"d=cap(q,{_v(at)},{_v(p['to'])},{_f(size[0])},{_f(size[0])});"}[shape]())
        if p.get("cut"):
            code.append("r.x=max(r.x,-d);")
        elif p.get("join"):
            code.append(f"r=vec2(smin(r.x,d,{_f(max(p['join'], .001))}),d<r.x?{i}.:r.y);")
        else:
            code.append(f"r=U(r,vec2(d,{i}.));")
    return f"vec2 own{n}(vec3 q){{{''.join(code)}return vec2(r.x*.9,r.y);}}", far


def ready(scene: dict) -> dict:
    """The scene with everything filled in that the director (cinema_files/direct.js) needs."""
    s = {"people": [], "things": [], "labels": scene.get("labels") or [], "spot": scene.get("spot"), "camera": [{"t": 0, **c} for c in scene["camera"]]}
    for p in scene.get("people") or []:
        s["people"].append({"keys": [], **p, "size": p.get("size", 1) * SIZE[p["look"]]})
    for n, o in enumerate(scene.get("things") or []):
        m = MODELS.get(o.get("model"))
        rad = m[3] if m else _own(n, o["parts"], [])[1]
        s["things"].append({"keys": [], **{k: v for k, v in o.items() if k != "parts"}, "size": o.get("size", .08 if o.get("model") == "mosquito" else 1), "n": n, "rad": rad, "mid": m[4] if m else 0, "top": m[5] if m else rad,
                            **({"screens": [{"t": 0, **x} for x in o["screens"]]} if o.get("screens") else {})})
    return s


def program(scene: dict) -> str:
    """The program that draws this scene."""
    people, things, pal, own, body = scene.get("people") or [], scene.get("things") or [], [], [], []
    wall, floor, curtain = (scene.get(k) or WALLS[scene["place"]][i] for i, k in enumerate(("wall", "floor", "curtain")))
    light, np_, nt = scene["light"], max(1, len(people)), max(1, len(things))
    screen, slots, shade, mos, balls = [], 0, [], [], []
    turn = lambda k: f"q.xz=R(-tr[{k}].x)*q.xz;q.yz=R(tr[{k}].y)*q.yz;q.xy=R(tr[{k}].z)*q.xy;"
    for k, o in enumerate(things):
        name = o.get("model")
        if name == "mosquito":
            mos.append(k)
            balls.append((k, "vec3(0)", 1.32))
            body.append(f"if((vis&{256 << k})!=0){{vec3 q=(p-tp[{k}].xyz)/tp[{k}].w;float b=length(q-vec3(0,-.05,-.1))-1.2;if(b>.3)r=U(r,vec2(b*tp[{k}].w,0.));else{{{turn(k)}vec2 m=mosquito(q,tp[{k}].w,tr[{k}].w,wings);r=U(r,vec2(m.x*tp[{k}].w,m.y));}}}}")
            continue
        if name:
            fn, colour, rough, rad, mid, _ = MODELS[name]
            pal.append(_paint(o.get("colour", colour), o.get("finish", "matte"), rough))
            call, centre = f"{fn}(q,{100 + len(pal) - 1}.)", mid
        else:
            code, rad = _own(k, o["parts"], pal)
            own.append(code)
            call, centre = f"own{k}(q)", 0
        fix = ""
        balls.append((k, f"vec3(0,{_f(centre)},0)", rad * 1.08))
        if name in SCREENS:
            fix = f"if(m.y==60.)m.y={200 + k}.;"
            uv, lit = SCREENS[name]
            screen.append(f"if(k=={k}){{vec3 q=(p-tp[{k}].xyz)/tp[{k}].w;{turn(k)}vec3 s=q-vec3(0,.012,-.115);s.yz=R(-.28)*s.yz;vec2 u=clamp({uv}*.5+.5,.004,.996);u.y=1.-u.y;"
                          + (f"return vec4((u+vec2({slots % 2}.,{slots // 2}.))*.5,0,{lit}.);}}" if o.get("screens") else "return vec4(-1.,-1.,0,0);}"))
            slots += bool(o.get("screens"))
        if name == "pendant":
            shade.append(f"{{vec3 q=(p-tp[{k}].xyz)/tp[{k}].w;if(q.y<.11&&q.y>-.12&&length(q.xz)<mix(.24,.05,(q.y+.1)/.2))return true;}}")
        body.append(f"if((vis&{256 << k})!=0){{vec3 q=(p-tp[{k}].xyz)/tp[{k}].w;float b=length(q-vec3(0,{_f(centre)},0))-{_f(rad * 1.04)};if(b>{_f(max(rad * .06, .02))})r=U(r,vec2(b*tp[{k}].w,0.));else{{{turn(k)}vec2 m={call};{fix}r=U(r,vec2(m.x*tp[{k}].w,m.y));}}}}")
    colour = lambda key, default: ",".join(_v(_rgb(p.get(key, default(p)))) for p in people) or "vec3(0)"
    consts = [f"#define NP {np_}", f"#define NT {nt}", f"#define SET {SETS[scene['place']]}", f"#define NMOS {max(1, len(mos))}", f"#define NIGHT {_f({'night': 1, 'evening': .7, 'day': 0}[light])}", f"#define LAMPON {_f(LIGHTS[light]['lamp'])}",
              f"#define FAR {_f(34 if scene['place'] in ('street', 'studio') else 11)}", f"#define OPEN {int(scene['place'] in ('street', 'studio'))}"]
    late = [f"const vec3 WALL={_v(_rgb(wall))},FLOOR={_v(_rgb(floor))},CURTAIN={_v(_rgb(curtain))},AMB={_v([.020, .027, .038] if light == 'night' else [.05, .045, .05] if light == 'evening' else [.12, .13, .14])},SCARF={_v(_rgb(next((p['scarf'] for p in people if p.get('scarf')), '#6E8F86')))};",
            f"const int STYLE[NP]=int[NP]({','.join(str(LOOKS[p['look']]) for p in people) or '0'});", f"const float SKIRT[NP]=float[NP]({','.join('1.' if p.get('skirt') else '0.' for p in people) or '0.'});",
            f"const vec3 SHIRT[NP]=vec3[NP]({colour('shirt', lambda p: '#C9A24B')});", f"const vec3 PANTS[NP]=vec3[NP]({colour('trousers', lambda p: p.get('shirt', '#3A4660') if p.get('skirt') else '#3A4660')});",
            f"const vec3 SKIN[NP]=vec3[NP]({','.join(_v(_rgb(SKIN[p.get('skin', 'medium')])) for p in people) or 'vec3(0)'});", f"const vec4 PAL[{max(1, len(pal))}]=vec4[{max(1, len(pal))}]({','.join(pal) or 'vec4(0)'});"]
    crowd = f"for(int i=0;i<{len(people)};i++)if((vis&(1<<i))!=0)r=U(r,person(p,i));" if people else ""
    find = "".join(f"{{float d=length(p-tp[{k}].xyz);if(tp[{k}].w>0.&&d<b){{b=d;q=(p-tp[{k}].xyz)/tp[{k}].w;{turn(k)}}}}}" for k in mos)
    # a ray looks only at what it can meet: each person and thing sits in a ball, and vis says which balls count now
    who = f"for(int i=0;i<{len(people)};i++)if(fp[i].w>0.)TEST(fp[i].xyz+vec3(0,.02*fp[i].w,0),1.22*fp[i].w,1<<i)" if people else ""
    each = who + "".join(f"if(tp[{k}].w>0.)TEST(tp[{k}].xyz+tp[{k}].w*{c},tp[{k}].w*{_f(r)},{256 << k})" for k, c, r in balls)
    aim = lambda name, args, test: f"void {name}({args}){{vis=0;" + re.sub(r"TEST\((.*?),([^,]*?),([^,]*?)\)(?=if|for|$)", lambda m: test.format(c=m[1], r=m[2], bit=m[3]), each) + "}"
    maps = ["int vis=0;", *own, f"vec2 map(vec3 p,bool wings){{vec2 r=shell(p);{crowd}{''.join(body)}return r;}}", aim("aim", "vec3 o,vec3 d,float far", "{{vec3 c={c}-o;float r={r},b=dot(c,d),q=dot(c,c)-b*b;if(q<r*r&&b>-r&&b<far+r)vis|={bit};}}"), aim("near", "vec3 p", "{{vec3 c={c}-p;float r={r};if(dot(c,c)<r*r)vis|={bit};}}"), f"vec3 mosAt(vec3 p){{vec3 q=vec3(9);float b=1e9;{find}return q;}}", f"bool shadeIn(vec3 p){{{''.join(shade)}return false;}}",
            f"vec4 screenAt(int k,vec3 p){{{''.join(screen)}return vec4(-1.,-1.,0,0);}}"]
    src = (HERE / "main.glsl").read_text(encoding="utf-8")
    for mark, text in (("//@HEAD", "#version 300 es\nprecision highp float; precision highp int;\n" + "\n".join(consts)), ("//@CONST", "\n".join(late)), ("//@MODELS", (HERE / "models.glsl").read_text(encoding="utf-8")), ("//@MAP", "\n".join(maps))):
        src = src.replace(mark, text, 1)
    return src.replace("vec3 c=texture(scr,u.xy).rgb;", "vec3 c=u.x<0.?vec3(.012,.016,.026):texture(scr,u.xy).rgb;")


# ---------------------------------------------------------------- filming
class _Chrome(animate._Chrome):
    """The same hidden Chrome window, with the graphics chip on. Still no network."""
    FLAGS = ("--use-angle=metal", "--enable-gpu", "--ignore-gpu-blocklist")


def page(scene: dict, secs: float, words: dict, font: str) -> str:
    """words = {html, css}: the captions, moved by css like in every other style."""
    read = lambda n: (HERE / n).read_text(encoding="utf-8")
    light = LIGHTS[scene["light"]]
    if scene["place"] not in ("room", "office"):      # no window there: the light comes over the shoulder of the camera
        light = {**light, "dir": (light["dir"][0] - .1, light["dir"][1], .62), "key": light["key"] * (.22 if scene["place"] == "studio" and scene["light"] == "night" else .5), "fill": light["fill"] * (.42 if scene["place"] == "studio" and scene["light"] == "night" else .8)}
    n = math.hypot(*light["dir"])
    data = {"SPEC": ready(scene), "SECS": secs, "ROOM": ROOM[scene["place"]], "FONT": font, "SCENE": program(scene), "NMOS": max(1, sum(o.get("model") == "mosquito" for o in scene.get("things") or [])),
            "LIGHT": {**light, "dir": [x / n for x in light["dir"]], "lamps": [[-1.38, 3.05, -1.25, light["lamp"] * 1.5]] if scene["place"] == "street" and scene["light"] != "day" else [[.6, 2.75, .7, light["lamp"] * 1.4]] if scene["place"] in ("shop", "office") else [[2.4, 3.0, 2.2, light["lamp"] * 1.2]] if scene["place"] == "studio" else []}}
    safe = lambda x: json.dumps(x, ensure_ascii=False).replace("<", "\\u003c")
    css = (f"*{{box-sizing:border-box;margin:0}}html,body{{width:{film.W}px;height:{film.H}px;overflow:hidden;background:#000;font-family:{font}}}#c{{position:absolute;inset:0;width:{film.W}px;height:{film.H}px}}"
           ".lb{position:absolute;white-space:nowrap;font-weight:800;font-size:56px;line-height:1.3;color:#fff;background:rgba(10,14,22,.80);padding:14px 30px 12px;border-radius:14px}.lb.big{font-size:92px;padding:16px 38px 12px}.lb.small{font-size:42px;padding:11px 24px 9px}"
           "#labels i{position:absolute;height:3px;background:#fff;transform-origin:0 50%;border-radius:2px}")
    return (f"<!doctype html><meta charset=utf-8><meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'\"><style>{css}</style><style>{words['css']}</style>"
            f"<canvas id=c width={film.W} height={film.H}></canvas><div id=labels></div>{words['html']}<script>" + "".join(f"const {k}={safe(v)};" for k, v in data.items()) + read("post.js") + read("direct.js") + read("run.js") + "</script>")


def shoot(scene: dict, secs: float, words: dict, font: str, how: dict, folder: pathlib.Path, stop=lambda: False) -> bool:
    """Film a scene into `folder`, one picture after another. Pictures already there are kept, so it can be stopped and go on
    later. True when every picture is there."""
    count = max(1, round(secs * how["fps"]))
    folder.mkdir(parents=True, exist_ok=True)
    todo = [i for i in range(count) if not (folder / f"{i:05d}.jpg").exists()]
    if not todo:
        return True
    with tempfile.TemporaryDirectory(prefix="clipper-cinema-", ignore_cleanup_errors=True) as t:
        src = pathlib.Path(t) / "scene.html"
        src.write_text(page(scene, secs, words, font), encoding="utf-8")
        chrome = _Chrome(pathlib.Path(t))
        try:
            chrome("Emulation.setDeviceMetricsOverride", width=film.W, height=film.H, deviceScaleFactor=1, mobile=False)
            chrome("Page.navigate", url=src.as_uri())
            for _ in range(200):
                if chrome.js("location.protocol==='file:'&&document.readyState==='complete'"):
                    break
                time.sleep(.05)
            said = chrome.js(f"(async()=>{{try{{window.all=document.getAnimations();all.forEach(a=>a.pause());return await setup({how['scale']})}}catch(e){{return 'ERROR '+e.message}}}})()")
            if said != "ready":
                raise Problem(f"the 3D scene could not be drawn: {str(said)[:300]}")
            for i in todo:
                if stop():
                    return False
                at = i / how["fps"]
                said = chrome.js(f"(async()=>{{try{{all.forEach(a=>a.currentTime={at * 1000:.3f});await shootFrame({at:.5f},{how['samples']},{8 if how['scale'] > .5 else 3},{.5 / how['fps'] if how['fps'] > 12 else .02},1);return 1}}catch(e){{return 'ERROR '+e.message}}}})()")
                if said != 1:
                    raise Problem(f"the 3D scene stopped: {str(said)[:300]}")
                part = folder / f".{i:05d}.part"
                part.write_bytes(base64.b64decode(chrome("Page.captureScreenshot", format="jpeg", quality=94)["data"]))
                os.replace(part, folder / f"{i:05d}.jpg")
        finally:
            chrome.close()
    return True


def join(folder: pathlib.Path, fps: int, out: pathlib.Path) -> None:
    part = out.with_name(f".part-{out.name}")
    try:
        film.ffmpeg("-framerate", fps, "-i", folder / "%05d.jpg", "-vf", "scale=in_range=full:out_range=limited,format=yuv420p", "-color_range", "tv", "-c:v", "libx264", "-preset", "medium", "-crf", "17", part)
        os.replace(part, out)
    finally:
        part.unlink(missing_ok=True)
