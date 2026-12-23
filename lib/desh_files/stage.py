"""Films one scene of the style Faceless 3D in Blender. lib/desh.py has checked the scene and starts this:
Blender -b --factory-startup --python stage.py -- job.json        (job.json: the scene as plain data, and which pictures to make)

A scene uses metres with x to the right, y up and z toward the camera; Blender has z up and looks along y, see at3()."""
import json, math, os, random, sys
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
bpy.ops.wm.read_factory_settings(use_empty=True)
from people import *
from bpy_extras.object_utils import world_to_camera_view

JOB = json.load(open(sys.argv[sys.argv.index("--") + 1], encoding="utf-8")); SPEC, SECS = JOB["scene"], JOB["secs"]
PLACE, LIGHT = SPEC["place"], SPEC["light"]; NIGHT, DAY = LIGHT == "night", LIGHT == "day"
S = bpy.context.scene; random.seed(5)


def smooth(k): k = min(1, max(0, k)); return k * k * (3 - 2 * k)


def floor(x, y): return .23 if PLACE == "yard" and .82 < y < 3 and abs(x) < 3.6 else .13 if PLACE == "street" and 2.2 < y < 3.8 else .075 if PLACE == "field" and -1.15 < y < .55 else 0


def at3(p): return V((p[0], -p[1], floor(p[0], -p[1]))) if len(p) == 2 else V((p[0], -p[2], p[1]))


# ---------------------------------------------------------------- building blocks
def box(at, size, m, bevel=.008, rot=(0, 0, 0), parent=None):
    x, y, z = (v / 2 for v in size)
    o = mesh("box", [(a * x, b * y, c * z) for a in (-1, 1) for b in (-1, 1) for c in (-1, 1)], [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)], m, parent, smooth=False)
    o.location, o.rotation_euler = at, rot
    if bevel: b = o.modifiers.new("b", "BEVEL"); b.width, b.segments = min(bevel, min(size) * .45), 2
    return o


def turned(profile, m, at=(0, 0, 0), parent=None, n=40):
    """profile: (radius, height) from below to above."""
    o = grid("turned", [[V((r * math.cos(2 * math.pi * i / n), r * math.sin(2 * math.pi * i / n), z)) for i in range(n)] for r, z in profile], m, parent, None, True, True)
    o.location = at; e = o.modifiers.new("e", "EDGE_SPLIT"); e.split_angle = .7
    return o


def rod(a, b, r, m, parent=None, r2=None): return sweep("rod", [(*a, r), (*(V(a).lerp(V(b), .5)), (r + (r2 or r)) / 2), (*b, r2 or r)], m, parent, 14, 2)
def hoop(at, r, thick, m, parent=None, axis="x", n=40):
    f = {"x": lambda c, s: (0, c, s), "y": lambda c, s: (c, 0, s), "z": lambda c, s: (c, s, 0)}[axis]
    return sweep("hoop", [(*(V(at) + V(f(math.cos(q), math.sin(q))) * r), thick) for q in (2 * math.pi * i / n for i in range(n + 1))], m, parent, 10, 2)


def worn(name, a, b, scale, rough=.8, bump=.3, stretch=(1, 1, 1)):
    """A material with uneven colour: earth, rust, old wood."""
    if old := bpy.data.materials.get(name): return old
    m = mat(name, a, rough); t = m.node_tree; bs = t.nodes["Principled BSDF"]
    co, mp, n, mx, k = (t.nodes.new("ShaderNode" + x) for x in ("TexCoord", "Mapping", "TexNoise", "Mix", "Bump"))
    mp.inputs["Scale"].default_value = stretch; n.inputs["Scale"].default_value, n.inputs["Detail"].default_value, n.inputs["Roughness"].default_value = scale, 6, .65
    mx.data_type = "RGBA"; mx.inputs[6].default_value, mx.inputs[7].default_value = rgb(a), rgb(b)
    r = t.nodes.new("ShaderNodeMapRange"); r.inputs[1].default_value, r.inputs[2].default_value = .38, .64
    for x, y in ((co.outputs["Object"], mp.inputs[0]), (mp.outputs[0], n.inputs["Vector"]), (n.outputs[0], r.inputs[0]), (r.outputs[0], mx.inputs[0]), (mx.outputs[2], bs.inputs["Base Color"]), (n.outputs[0], k.inputs["Height"]), (k.outputs[0], bs.inputs["Normal"])): t.links.new(x, y)
    k.inputs["Strength"].default_value, k.inputs["Distance"].default_value = bump, .02
    return m


def halo(at, r, color, strength, power=5, parent=None):
    m = bpy.data.materials.new("halo"); m.use_nodes = True; m.surface_render_method = "BLENDED"; t = m.node_tree; t.nodes.clear()
    o, mx, tr, em, g, d, p, k = (t.nodes.new("ShaderNode" + x) for x in ("OutputMaterial", "MixShader", "BsdfTransparent", "Emission", "NewGeometry", "VectorMath", "Math", "Math"))
    em.inputs[0].default_value = rgb(color); d.operation, p.operation, k.operation, p.use_clamp = "DOT_PRODUCT", "POWER", "MULTIPLY", True
    p.inputs[1].default_value, k.inputs[1].default_value = power, strength
    for a, b in ((g.outputs["Normal"], d.inputs[0]), (g.outputs["Incoming"], d.inputs[1]), (d.outputs["Value"], p.inputs[0]), (p.outputs[0], k.inputs[0]), (k.outputs[0], mx.inputs[0]), (tr.outputs[0], mx.inputs[1]), (em.outputs[0], mx.inputs[2]), (mx.outputs[0], o.inputs[0])): t.links.new(a, b)
    b = ball(at, r, m, parent); b.visible_shadow = False
    return b


def light(kind, at, power, color, size, to=None, parent=None):
    l = bpy.data.lights.new("l", kind); l.energy, l.color = power, color
    if kind == "AREA": l.size = size
    elif kind == "SUN": l.angle = size
    else: l.shadow_soft_size = size
    o = link(bpy.data.objects.new("l", l), None, parent); o.location = at
    if to: o.rotation_euler = (V(to) - V(at)).to_track_quat("-Z", "Y").to_euler()
    return o


WOOD, DARK, BAMBOO = worn("wood", "#80583A", "#5E3F2A", 4, .6, .25, (4, 4, .5)), worn("old wood", "#5E4330", "#3B2A1F", 5, .7, .4, (5, 5, .5)), worn("bamboo", "#A98B55", "#7C6238", 4, .55, .2, (3, 3, .6))
CLAY, STEEL, BRASS, INK = worn("clay", "#A4583A", "#7F4029", 3, .7, .2), mat("steel", "#A9B0B4", .25, coat=.4), mat("brass", "#B8913F", .3, coat=.3), mat("black", "#1B1B1D", .45)
LEAF, TRUNK, PALE = worn("banana leaf", "#48703C", "#2F5230", 2.5, .45, .1), worn("banana trunk", "#7C8450", "#4E4A2C", 3, .7, .2, (2, 2, .4)), mat("paper", "#EFE6CF", .8)
SWING, SPIN = [], []


# ---------------------------------------------------------------- things: each builder draws at 0,0,0 of an empty E, its foot on the ground
def bulb(E, drop=.4, power=60):
    rod((0, 0, 0), (0, 0, -drop + .06), .004, INK, E); turned([(.016, -drop + .02), (.02, -drop + .04), (.019, -drop + .08)], INK, parent=E)
    if DAY: ball((0, 0, -drop), (.031, .031, .04), mat("glass", "#E9E4D4", .15, coat=.5), E); return
    ball((0, 0, -drop), (.031, .031, .04), mat("bulb", "#FFD79A", .3, 26), E); halo((0, 0, -drop), .34, "#FFB45C", .4, 6, E); light("POINT", (0, -.02, -drop - .07), power, (1, .7, .38), .07, parent=E); SWING.append(E)


def pot(E, c): turned([tuple(q) for q in curve([(.07, 0), (.13, .05), (.165, .14), (.125, .23), (.06, .285), (.062, .32), (.085, .335)], 40)], c or CLAY, parent=E, n=64).modifiers.clear()


def banana(E, h, seed, count=8):
    r = random.Random(seed); sweep("trunk", [(0, 0, -.05, .12), (.02, 0, h * .5, .1), (.04, 0, h, .07)], TRUNK, E)
    for i in range(count):
        a = i * 2.4 + r.uniform(-.3, .3); ln, up = r.uniform(1.3, 1.9), r.uniform(.5, 1.0); d, side = V((math.cos(a), math.sin(a), 0)), V((-math.sin(a), math.cos(a), 0)); rows = []
        for j in range(19):
            t = j / 18; c = V((.04, 0, h - .1)) + d * ln * t * .9 + V((0, 0, up * math.sin(t * 2.3) - .55 * t * t)); w = .21 * math.sin(math.pi * min(1, .06 + t * .94)) ** .6
            rows.append([c + side * w * k + V((0, 0, .07 * abs(k) * (1 + .4 * math.sin(j * 2.1)))) for k in (-1, -.5, 0, .5, 1)])
        grid("leaf", rows, LEAF, E)


def palm(E, h, seed):
    r = random.Random(seed); bend = r.uniform(-.5, .5); sweep("trunk", [(0, 0, -.1, .16), (bend * .3, 0, h * .4, .12), (bend, 0, h, .1)], worn("palm trunk", "#6A5A48", "#463A2E", 3, .9, .5, (1, 1, 4)), E); v, f = [], []
    for i in range(15):
        a = i * 2.4; ln, up = r.uniform(1.7, 2.3), r.uniform(-.1, .9); d, side = V((math.cos(a), math.sin(a), 0)), V((-math.sin(a), math.cos(a), 0)); prev = None
        for j in range(1, 24):
            t = j / 24; c = V((bend, 0, h)) + d * ln * t + V((0, 0, up * t * 1.6 - 1.7 * t * t)); w = .5 * math.sin(math.pi * (.12 + .86 * t)) ** .7
            for s in (-1, 1): b = len(v); v += [c, c + d * .05, c + side * s * w + d * .2 - V((0, 0, .22 * w + .05))]; f.append((b, b + 1, b + 2))
            if prev: b = len(v); v += [prev - side * .012, prev + side * .012, c + side * .012, c - side * .012]; f.append((b, b + 1, b + 2, b + 3))
            prev = c
    mesh("fronds", v, f, worn("palm leaf", "#4B6E38", "#34522C", 2, .5, .1), E)


def tree(E, h, seed):
    r = random.Random(seed); sweep("trunk", [(0, 0, -.1, .2), (.06, 0, h * .3, .14), (0, 0, h * .62, .09)], worn("bark", "#5B4938", "#3C3026", 4, .95, .6, (2, 2, .5)), E); v, f = [], []
    blobs = [(V((r.uniform(-.9, .9), r.uniform(-.7, .7), h * .75 + r.uniform(-.5, .7))) * 1, r.uniform(.6, .95)) for _ in range(9)]
    for c, k in blobs:
        for _ in range(420):
            n = V((r.gauss(0, 1), r.gauss(0, 1), r.gauss(0, 1))).normalized(); p = c + n * k * r.uniform(.75, 1.05); a = V((r.gauss(0, 1), r.gauss(0, 1), r.gauss(0, 1))).normalized() * .085; q = n.cross(a).normalized() * .05; b = len(v); v += [p - a, p + q, p + a, p - q]; f.append((b, b + 1, b + 2, b + 3))
    mesh("leaves", v, f, worn("tree leaf", "#4F7A3E", "#33562F", 1.4, .55, .05), E)


def rickshaw(E, c):
    red, blue, green = c or mat("rickshaw red", "#B4312B", .35, coat=.5), mat("rickshaw blue", "#23639A", .35, coat=.5), mat("rickshaw green", "#2D7C50", .4, coat=.4)
    for x, y in ((-.42, .55), (.42, .55), (0, -.95)):
        hoop((x, y, .34), .32, .022, INK, E); hoop((x, y, .34), .29, .009, STEEL, E); rod((x - .04, y, .34), (x + .04, y, .34), .025, STEEL, E)
        for i in range(12): q = math.pi * i / 6; rod((x, y, .34), (x, y + .29 * math.cos(q), .34 + .29 * math.sin(q)), .0025, STEEL, E)
    rod((-.42, .55, .34), (.42, .55, .34), .018, INK, E); rod((0, .5, .36), (0, -.42, .4), .02, green, E); rod((0, -.42, .4), (0, -.5, .85), .018, green, E); rod((0, -.46, .72), (0, -.82, .82), .018, green, E); rod((0, -.42, .4), (0, -.8, .74), .018, green, E); rod((0, -.95, .34), (0, -.8, .98), .018, green, E)
    rod((-.25, -.72, 1.0), (.25, -.72, 1.0), .013, STEEL, E); box((0, -.52, .89), (.15, .24, .06), INK, .025, parent=E); hoop((0, -.45, .34), .09, .008, STEEL, E); rod((-.12, -.45, .27), (.12, -.45, .41), .01, STEEL, E)
    box((0, .45, .6), (.8, .62, .05), blue, .01, parent=E); box((0, .5, .72), (.76, .46, .16), red, .05, parent=E); box((0, .76, .98), (.76, .1, .42), red, .05, parent=E); box((0, .12, .46), (.7, .28, .035), blue, .01, parent=E)
    for x in (-.4, .4): box((x, .5, .75), (.035, .55, .24), blue, .015, parent=E); box((x, .55, .68), (.09, .72, .02), green, .008, parent=E)
    arch = curve([(.8, 1.02), (.89, 1.28), (.86, 1.55), (.68, 1.74), (.42, 1.8), (.16, 1.74)], 36); foot = V((0, .52, 1.0))
    grid("hood", [[V((x, y, z + .05 * (1 - (x / .43) ** 2))) for x in np.linspace(-.43, .43, 15)] for y, z in arch], red, E).modifiers.new("t", "SOLIDIFY").thickness = .012
    for x in (-.43, .43):
        grid("hood side", [[V((x, y, z)).lerp(foot + V((x, 0, 0)), j / 6) for j in range(7)] for y, z in arch], blue, E).modifiers.new("t", "SOLIDIFY").thickness = .01
        for i in range(0, 36, 7): y, z = arch[i]; rod((x * 1.02, foot.y, foot.z), (x * 1.02, y, z), .009, BRASS, E)
    for i, m in ((0, BRASS), (12, green), (24, green), (35, BRASS)): y, z = arch[i]; sweep("rib", [(x, y, z + .055 * (1 - (x / .43) ** 2), .014) for x in (-.43, -.25, 0, .25, .43)], m, E, 10)
    for x in (-.3, -.1, .1, .3): ball((x, .82, .84), (.055, .012, .055), BRASS, E)


def boat(E, c):
    m = c or worn("boat", "#4A3527", "#2C2019", 3, .6, .3, (1, 4, 4)); rows = []
    for t in np.linspace(-1, 1, 41):
        w, up = .46 * (1 - abs(t) ** 2.6) + .012, .62 * abs(t) ** 2.8; rows.append([V((t * 2.1, w * math.cos(q), up + .12 + .3 * (math.sin(q) + 0) * (1 - .35 * abs(t)))) for q in np.linspace(math.pi, 2 * math.pi, 17)])
    o = grid("hull", rows, m, E); o.modifiers.new("t", "SOLIDIFY").thickness = .035
    for x in (-1.0, -.5, 0, .5, 1.0): box((x, 0, .1 + .06 * abs(x)), (.2, .8 - .2 * abs(x), .025), BAMBOO, .006, parent=E)
    top = [[V((x, .43 * math.cos(q), .14 + .72 * math.sin(q))) for q in np.linspace(.05, math.pi - .05, 18)] for x in np.linspace(.15, 1.15, 12)]; grid("shade", top, worn("mat", "#B08F58", "#8A6B3E", 9, .9, .5), E).modifiers.new("t", "SOLIDIFY").thickness = .02


def chair(E, c):
    m = c or WOOD; box((0, 0, .44), (.42, .42, .035), m, parent=E)
    for x in (-.185, .185): box((x, -.185, .21), (.04, .04, .43), m, parent=E); box((x, .19, .46), (.04, .04, .92), m, parent=E)
    for z in (.62, .74, .86): box((0, .19, z), (.36, .022, .06), m, parent=E)


def table(E, c, w=1.1, d=.6, h=.74):
    m = c or WOOD; box((0, 0, h - .02), (w, d, .04), m, parent=E); box((0, 0, h - .09), (w - .1, d - .1, .08), m, parent=E)
    for x in (-1, 1):
        for y in (-1, 1): box((x * (w / 2 - .05), y * (d / 2 - .05), h / 2 - .03), (.055, .055, h - .06), m, parent=E)


def bed(E, c):
    table(E, None, 2.0, 1.15, .42); box((0, 0, .46), (1.92, 1.08, .09), c or worn("sheet", "#A9584A", "#8E4238", 6, .9, .2), .035, parent=E); box((-.72, 0, .55), (.34, .62, .12), mat("pillow", "#EDE8DC", .9, sheen=.3), .055, parent=E)
    for x in (-.99, .99): box((x, 0, .42 + (.2 if x < 0 else .05)), (.045, 1.15, .85 if x < 0 else .5), DARK, .015, parent=E)


def lantern(E, c):
    m = c or worn("lantern tin", "#7C2F28", "#4B2A22", 6, .45, .1); turned([(.075, 0), (.08, .01), (.08, .05), (.05, .065), (.045, .08)], m, parent=E); turned([(.035, .21), (.055, .23), (.05, .25), (.025, .28), (.022, .3)], m, parent=E)
    for x in (-.075, .075): rod((x, 0, .04), (x, 0, .25), .006, m, E)
    sweep("handle", [(-.075, 0, .25, .003), (-.06, 0, .36, .003), (.06, 0, .36, .003), (.075, 0, .25, .003)], STEEL, E, 8)
    turned([(.04, .08), (.055, .13), (.04, .21)], mat("lamp glass", "#FFC67A", .1, 0 if DAY else 5), parent=E)
    if not DAY: halo((0, 0, .14), .3, "#FFA94E", .42, 5, E); light("POINT", (0, -.09, .16), 14, (1, .62, .28), .05, parent=E)


def cup(E, c): turned([(.024, 0), (.03, .004), (.036, .08)], c or mat("tea", "#A85A22", .12, coat=.8), parent=E, n=28); turned([(.0355, .08), (.037, .082), (.038, .096), (.0365, .096), (.0355, .085)], mat("glass rim", "#E6D9C2", .1, coat=.8), parent=E, n=28)
def kettle(E, c): turned([tuple(q) for q in curve([(.09, 0), (.115, .02), (.12, .07), (.08, .15), (.045, .165), (.042, .175)], 30)], c or STEEL, parent=E); ball((0, 0, .188), .014, INK, E); sweep("spout", [(-.1, 0, .05, .022), (-.16, 0, .08, .016), (-.19, 0, .16, .011)], c or STEEL, E); sweep("handle", [(-.06, 0, .15, .008), (-.06, 0, .27, .008), (.06, 0, .27, .008), (.06, 0, .15, .008)], INK, E)
def plate(E, c): turned([(.06, 0), (.085, .004), (.125, .02), (.128, .024), (.12, .021), (.08, .009)], c or STEEL, parent=E); ball((0, 0, .02), (.085, .085, .045), worn("rice", "#F2EDE0", "#D9D2BE", 60, .9, .9), E); ball((.045, -.05, .045), (.03, .026, .018), mat("curry", "#A5481E", .35, coat=.4), E)
def phone(E, c): box((0, 0, 0), (.072, .009, .15), c or INK, .008, parent=E); box((0, -.0048, 0), (.066, .001, .142), mat("phone screen", "#BFD8F2", .2, 0 if DAY else 3.2), .0004, parent=E); (None if DAY else light("POINT", (0, -.07, 0), .4, (.7, .84, 1), .05, parent=E))


def letter(E, c, w=.15, h=.2, lines=9):
    s = [[V((w * (x / 10 - .5), .006 * math.cos(x / 10 * math.pi * 2) - .01 * math.sin(z / 16 * math.pi), h * (.5 - z / 16))) for x in range(11)] for z in range(17)]; o = grid("sheet", s, c or PALE, E); o.modifiers.new("t", "SOLIDIFY").thickness = .0008; ink = mat("writing", "#3B4668", .8)
    for i in range(lines):
        z = h * (.36 - i * .75 / lines); row = [[V((-w * .39 + w * (.78 if i % 4 != 3 else .47) * k / 40, -.0172, z + d + .0016 * math.sin(k * 2.1 + i * 2))) for k in range(41)] for d in (0, .0016)]; grid("line", row, ink, E)


def book(E, c):
    m = c or mat("book", "#7C2F34", .6)
    for s in (-1, 1): box((s * .075, .008, 0), (.15, .006, .21), m, .002, (0, 0, -s * .18), E); box((s * .072, -.006, 0), (.138, .018, .195), PALE, .003, (0, 0, -s * .18), E)


def note(E, c):
    m = c or mat("money", "#8FAF8C", .8)
    for i in range(5): box((0, i * .0016, 0), (.146, .001, .066), m, 0, (0, .05 * (i - 2), 0), E)
    ball((0, -.0012, 0), (.018, .0006, .022), mat("money mark", "#4E6B57", .8), E)


def coin(E, c): turned([(.055, -.004), (.058, 0), (.055, .004)], c or mat("gold", "#D9A93C", .2, coat=.5), parent=E, n=72).rotation_euler = (math.pi / 2, 0, 0); hoop((0, -.004, 0), .048, .0025, mat("gold", "#D9A93C"), E, "y", 60); hoop((0, -.004, 0), .02, .003, mat("gold", "#D9A93C"), E, "y")
def sack(E, c): turned([tuple(q) for q in curve([(.2, 0), (.27, .04), (.28, .3), (.24, .5), (.1, .6), (.07, .63), (.12, .7)], 40)], c or worn("jute", "#B79A66", "#94784A", 30, .95, .8), parent=E, n=48).modifiers.clear()
def basket(E, c): turned([(.16, 0), (.2, .02), (.27, .2), (.285, .21), (.27, .215), (.19, .04)], c or worn("cane", "#B58D4F", "#7F5D2E", 26, .8, .9, (1, 1, 3)), parent=E); [ball((.13 * math.cos(q), .13 * math.sin(q), .15), (.075, .075, .07), mat("fruit", "#D98B2B", .4, coat=.3), E) for q in (0, 1.26, 2.5, 3.8, 5.0)]; ball((0, 0, .18), .078, mat("fruit", "#D98B2B", .4), E)
def bottle(E, c): turned([(.03, 0), (.034, .004), (.034, .09), (.014, .115), (.013, .13)], c or mat("brown glass", "#7A3E17", .12, coat=.8), parent=E); turned([(.017, .13), (.017, .155)], mat("cap", "#EDE8DC", .5), parent=E); turned([(.0347, .025), (.0347, .078)], PALE, parent=E)
def parcel(E, c): m = c or worn("card", "#B08A5B", "#9A7548", 5, .9, .1); box((0, 0, .15), (.42, .32, .3), m, parent=E); box((0, 0, .15), (.05, .324, .304), mat("tape", "#D8C49A", .4), .001, parent=E)
def clock(E, c): turned([(.15, 0), (.16, .01), (.16, .035), (.145, .04)], c or DARK, parent=E).rotation_euler = (math.pi / 2, 0, 0); turned([(.143, .034), (.143, .037)], PALE, parent=E).rotation_euler = (math.pi / 2, 0, 0); [box((.12 * math.sin(q), -.0385, .12 * math.cos(q)), (.008, .003, .022), INK, 0, (0, q, 0), E) for q in (math.pi * i / 6 for i in range(12))]; box((.03, -.042, .022), (.012, .003, .09), INK, 0, (0, .95, 0), E); box((-.012, -.045, .045), (.008, .003, .125), INK, 0, (0, -.25, 0), E)
def tv(E, c): box((0, 0, .3), (.86, .05, .52), INK, .01, parent=E); box((0, -.026, .305), (.82, .002, .47), mat("tv screen", "#6FA3D8", .3, 2.6), 0, parent=E); box((0, 0, .02), (.3, .2, .025), INK, parent=E); light("AREA", (0, -.08, .3), 9, (.55, .75, 1), .6, (0, -3, .3), E)
def sign(E, c): [box((x, 0, .75), (.05, .05, 1.5), BAMBOO, parent=E) for x in (-.36, .36)]; box((0, -.035, 1.25), (.95, .025, .6), c or worn("sign board", "#E9E2CC", "#D6CBAE", 3, .7, .1), parent=E)
def door(E, c): m = c or worn("door paint", "#3F6F73", "#2C4E52", 3, .6, .2, (2, 2, .5)); [box((x, 0, 1.03), (.09, .14, 2.06), DARK, parent=E) for x in (-.5, .5)]; box((0, 0, 2.08), (1.1, .14, .1), DARK, parent=E); [(box((x, 0, 1.0), (.44, .04, 2.0), m, parent=E), box((x, -.024, .5), (.3, .012, .7), m, parent=E), box((x, -.024, 1.45), (.3, .012, .7), m, parent=E)) for x in (-.225, .225)]; ball((.05, -.04, 1.0), .02, BRASS, E)
def fan(E, c): rod((0, 0, 0), (0, 0, -.35), .014, STEEL, E); R = empty((0, 0, -.38), E); turned([(.05, -.05), (.11, -.03), (.11, .03), (.05, .05)], c or STEEL, parent=R); [box((.4 * math.cos(q), .4 * math.sin(q), 0), (.62, .13, .008), c or STEEL, .003, (.1, 0, q), R) for q in (0, 2 * math.pi / 3, 4 * math.pi / 3)]; SPIN.append(R)
def hand_fan(E, c): turned([(.15, -.004), (.152, 0), (.15, .004)], c or worn("cane fan", "#C69A4E", "#A7472F", 9, .8, .4), (0, 0, .2), E).rotation_euler = (math.pi / 2, 0, 0); rod((0, 0, -.08), (0, 0, .34), .008, BAMBOO, E); hoop((0, 0, .2), .15, .006, mat("red cloth", "#A8301F", .8), E, "y")


def mosquito(E, c):
    m, g = c or mat("mosquito", "#2A2522", .5), mat("wing", "#C9D4DC", .2, coat=.5); ball((0, 0, 0), (.09, .16, .1), m, E); ball((0, -.2, -.02), .07, m, E); sweep("tail", [(0, .1, 0, .06), (0, .3, -.06, .055), (0, .52, -.16, .02)], m, E); rod((0, -.25, -.04), (0, -.52, -.16), .012, m, E, .004)
    for i in range(3): hoop((0, .2 + i * .09, -.03 - i * .035), .056 - i * .008, .012, mat("stripe", "#E8E2D6", .6), E, "y", 16)
    for s in (-1, 1):
        for y in (-.08, .02, .12): sweep("leg", [(s * .05, y, -.05, .009), (s * .28, y * 2, .12, .008), (s * .4, y * 3, -.42, .005)], m, E, 6)
        W = empty((s * .04, 0, .08), E); W["wing"] = s; grid("wing", [[V((s * .5 * t * math.cos(a), .08 + .5 * t * math.sin(a) + .1 * t, 0)) for a in (-.25, .1, .45)] for t in np.linspace(.02, 1, 6)], g, W)


def box_shape(E, parts):
    for i, p in enumerate(parts):
        x, y, z = p.get("at", [0, 0, 0]); at, size, c, f = V((x, -z, y)), p["size"], p.get("colour", "#B8B2A8"), p.get("finish", "matte"); m = mat(f"own {c} {f}", c, {"matte": .7, "shiny": .2, "glow": .5}[f], 6 if f == "glow" else 0, coat=.6 if f == "shiny" else 0)
        T = empty(at, E); a, b, d = (math.radians(v) for v in p.get("turn", [0, 0, 0])); T.rotation_euler = (a, d, b); k = p["shape"]
        if k == "box": box((0, 0, 0), (size[0], size[2], size[1]), m, p.get("round", .006), parent=T)
        elif k == "ball": ball((0, 0, 0), (size[0] / 2, size[2] / 2, size[1] / 2), m, T)
        elif k == "tube": turned([(size[0], -size[1] / 2), (size[0], size[1] / 2)], m, parent=T)
        elif k == "cone": turned([(max(size[0], .0005), -size[2] / 2), (max(size[1], .0005), size[2] / 2)], m, parent=T)
        elif k == "ring": hoop((0, 0, 0), size[0], size[1], m, T, "y")
        else: q = p["to"]; rod((0, 0, 0), V((q[0], -q[2], q[1])) - at, size[0], m, T)


MAKE = {"pot": pot, "stool": lambda E, c: (turned([(.15, .4), (.17, .41), (.17, .44), (.15, .45)], c or WOOD, parent=E), [rod((.11 * math.cos(q), .11 * math.sin(q), .41), (.16 * math.cos(q), .16 * math.sin(q), 0), .017, c or WOOD, E) for q in (.8, 2.37, 3.94, 5.5)]),
        "bench": lambda E, c: ([box((0, y, .43), (1.5, .1, .035), c or DARK, parent=E) for y in (-.12, 0, .12)], [box((x, y, .21), (.05, .05, .42), c or DARK, parent=E) for x in (-.65, .65) for y in (-.12, .12)]), "chair": chair, "table": table, "bed": bed,
        "lantern": lantern, "bulb": lambda E, c: bulb(E), "cup": cup, "kettle": kettle, "plate": plate, "phone": phone, "letter": letter, "newspaper": lambda E, c: letter(E, c or mat("newsprint", "#D9D5CA", .9), .42, .3, 14), "book": book, "money": note, "coin": coin, "sack": sack, "basket": basket,
        "bottle": bottle, "parcel": parcel, "clock": clock, "tv": tv, "sign": sign, "door": door, "fan": fan, "hand_fan": hand_fan, "mosquito": mosquito, "rickshaw": rickshaw, "boat": boat, "tree": lambda E, c: tree(E, 3.6, 3), "banana": lambda E, c: banana(E, 2.1, 4), "palm": lambda E, c: palm(E, 5.5, 5)}


def put(model, at, turn=0, size=1, colour=None):
    E = empty(at); MAKE[model](E, mat("colour " + colour, colour, .5) if colour else None); E.rotation_euler, E.scale = (0, 0, turn), (size,) * 3
    return E


# ---------------------------------------------------------------- places
def ground(a, b, scale=1.6, rough=.85, bump=.03, name="earth"):
    n = 60; grid("ground", [[V((-16 + 32 * c / n, -11 + 34 * r / n, bump * noise.noise(V((c * .7, r * .7, 0))) - bump * .45)) for c in range(n + 1)] for r in range(n + 1)], worn(name, a, b, scale, rough, .5))


def tin(x0, x1, z0, z1, y, m, slope=None):
    k = int((x1 - x0) / .0125); xs = [x0 + (x1 - x0) * i / k for i in range(k + 1)]
    rows = [[V((x, a, z + .014 * math.sin(x * 20 * math.pi))) for x in xs] for a, z in slope] if slope else [[V((x, y + .012 * math.sin(x * 20 * math.pi), z)) for x in xs] for z in (z0, z1)]
    grid("tin", rows, m).modifiers.new("t", "SOLIDIFY").thickness = .004


def yard():
    ground("#6E5A48", "#463A31"); MUD, OLD = worn("mud", "#8D7458", "#6B563F", 2.2, .9, .35), DARK; TIN = worn("tin", SPEC.get("wall", "#4F7F7C"), "#7C5A42", 1.1, .5, .15, (1, 1, .35)); ROOF = worn("roof", "#6E6259", "#4C3B32", 1.3, .55, .2); D = (.42, 1.34)
    box((0, 1.95, .1), (7.2, 2.3, .26), MUD, .07); tin(-3.4, D[0], .23, 2.75, 1.75, TIN); tin(D[1], 3.4, .23, 2.75, 1.75, TIN); tin(D[0], D[1], 2.2, 2.75, 1.75, TIN)
    for z in (.95, 1.75): box(((-3.4 + D[0]) / 2, 1.72, z), (3.4 + D[0], .04, .06), OLD); box(((3.4 + D[1]) / 2, 1.72, z), (3.4 - D[1], .04, .06), OLD)
    for x in D: box((x, 1.72, 1.22), (.085, .12, 1.98), OLD)
    box((.88, 1.72, 2.2), (1.05, .12, .09), OLD); box((.88, 1.72, .245), (1.0, .14, .05), OLD); box((D[0] + .03, 2.17, 1.2), (.04, .86, 1.9), OLD)
    box((.9, 3.6, 1.4), (4.4, .05, 2.8), worn("inner wall", "#B98F62", "#96704A", 1.5, .9, .2)); box((1.0, 3.45, 1.55), (1.6, .28, .035), OLD)
    for x, k, c in ((.45, .6, None), (.75, .5, "#B8913F"), (1.05, .7, None), (1.35, .5, "#B8913F")): put("pot", (x, 3.45, 1.568), 0, k, c)
    light("POINT", (.95, 2.75, 2.1), 14 if DAY else 42, (1, .66, .33), .25); tin(-3.8, 3.8, 0, 0, 0, ROOF, ((.35, 2.52), (1.8, 2.98), (3.8, 3.6)))
    for x in (-2.75, -.95, 1.95, 3.1): rod((x, .98, .1), (x, .98, 2.72), .042, BAMBOO)
    rod((-3.7, .98, 2.68), (3.7, .98, 2.68), .04, BAMBOO); bulb(empty((-.28, .62, 2.56)), .43, 75)
    put("pot", (-2.25, 1.3, .23)); put("pot", (-1.88, 1.18, .23), 0, .8); put("pot", (2.3, 1.35, .23), 0, .9)
    for x, y, h, i in ((-3.7, .4, 2.0, 1), (-4.2, 2.6, 2.7, 2), (4.0, .5, 2.2, 3), (4.4, 2.8, 2.9, 4)): banana(empty((x, y, 0)), h, i)
    palm(empty((-2.4, 8, 0)), 6.2, 7); palm(empty((2.9, 9.5, 0)), 7.4, 8); palm(empty((.2, 12, 0)), 6.8, 9)


def room():
    W, F = worn("plaster " + SPEC.get("wall", ""), SPEC.get("wall", "#6F9A93"), "#5B7F7B" if "wall" not in SPEC else SPEC["wall"], .9, .9, .12), worn("cement", SPEC.get("floor", "#8C5A48"), "#74483A" if "floor" not in SPEC else SPEC["floor"], 1.2, .35, .06); TRIM = DARK
    box((0, -1.6, -.05), (6.4, 14, .1), F, 0); y = 1.9; x0, x1, z0, z1 = -1.55, -.45, 1.0, 2.15
    for a, b, c, d in ((-3.1, x0, 0, 3.1), (x1, 3.1, 0, 3.1), (x0, x1, 0, z0), (x0, x1, z1, 3.1)): box(((a + b) / 2, y, (c + d) / 2), (b - a, .16, d - c), W, 0)
    for x in (-3.1, 3.1): box((x, -2.8, 1.55), (.12, 9.6, 3.1), W, 0)
    box((0, 0, 3.12), (6.4, 4.2, .06), worn("ceiling", "#B9AC94", "#A3967E", 1, .95, .05), 0); box((0, y - .09, .07), (6.2, .02, .14), TRIM, 0)
    for x in (x0, x1): box((x, y - .04, (z0 + z1) / 2), (.07, .14, z1 - z0 + .07), TRIM)
    for z in (z0, z1): box(((x0 + x1) / 2, y - .04, z), (x1 - x0 + .07, .14, .07), TRIM)
    for i in range(1, 8): rod((x0 + (x1 - x0) * i / 8, y, z0), (x0 + (x1 - x0) * i / 8, y, z1), .009, INK)
    for s, x in ((-1, x0), (1, x1)): box((x + s * .22, y - .2, (z0 + z1) / 2), (.5, .03, z1 - z0), worn("shutter", "#3F6F63", "#2F554C", 3, .6, .2, (1, 1, .4)), rot=(0, 0, s * .5))
    banana(empty((-1.9, 4.2, -.3)), 1.9, 5); banana(empty((-.2, 5.2, -.3)), 2.2, 6)
    box((1.55, y - .2, 1.72), (1.3, .26, .035), TRIM)
    for m, x, k, c in (("pot", 1.1, .5, None), ("bottle", 1.4, 1.3, None), ("lantern", 1.7, .75, None), ("pot", 2.0, .42, "#B8913F")): put(m, (x, y - .22, 1.738), 0, k, c)
    box((.3, y - .085, 1.75), (.36, .008, .5), PALE, 0); box((.3, y - .092, 1.87), (.31, .004, .22), worn("print", "#4F8A6A", "#C46B3A", 5, .7, 0), 0)
    for i in range(12): box((.18 + (i % 4) * .08, y - .091, 1.7 - (i // 4) * .055), (.03, .003, .025), INK, 0)
    if SPEC.get("ceiling_fan", True): fan(empty((.4, .2, 3.09)), None)
    bulb(empty((.9, .55, 3.09)), .75, 95)


def stall():
    ground("#7B6650", "#544536"); y = 1.0; box((0, y + 1.5, 1.4), (3.7, .06, 2.8), worn("planks", "#77543A", "#4F3727", 3, .7, .4, (6, 1, .5)))
    for i in range(14): box((-1.72 + i * .265, y - .3, .48), (.25, .05, .92), WOOD, .01)
    box((0, y, .96), (3.75, .72, .07), DARK, .015)
    for x in (-1.85, 1.85): rod((x, y - .35, 0), (x, y - .35, 2.75), .05, BAMBOO); rod((x, y + 1.5, 0), (x, y + 1.5, 3.0), .05, BAMBOO)
    tin(-2.2, 2.2, 0, 0, 0, worn("roof", "#7A6A5E", "#4C3B32", 1.3, .55, .2), ((-.55, 2.5), (y + 1.7, 3.05))); CO = ("#D98B2B", "#E9DDC2", "#A8301F", "#C9A24B", "#6E8F5C")
    for z in (1.42, 1.98):
        box((0, y + 1.3, z), (3.5, .28, .035), DARK)
        for i in range(12): r = random.random(); x = -1.55 + i * .28; turned([(.085, 0), (.09, .01), (.09, .2), (.06, .235)], mat("jar " + CO[i * 3 % 5], CO[i * 3 % 5], .25, coat=.7), (x, y + 1.3, z + .018), n=24); turned([(.066, .235), (.066, .27)], mat("lid", "#A8301F", .4), (x, y + 1.3, z + .018), n=24)
    turned([(.2, 0), (.22, .02), (.2, .22), (.16, .25)], CLAY, (.95, y, .995)); ball((.95, y, 1.24), (.14, .14, .02), mat("embers", "#FF6A20", .8, 0 if DAY else 5)); put("kettle", (.95, y, 1.25), .3, 1.5)
    for i in range(5): put("cup", (-.2 + i * .1, y - .15 + .05 * (i % 2), .995))
    for i in range(3): box((-1.3 + i * .27, y, 1.08), (.24, .3, .16), mat("biscuit " + CO[i], CO[i], .5), .02)
    for j in range(2):
        for i in range(12): q = i * 2.4; sweep("banana", [(-1.5 + j * .35 + .02 * math.cos(q), y - .3 + .02 * math.sin(q), 2.2 - i * .02, .012), (-1.5 + j * .35 + .07 * math.cos(q), y - .3 + .07 * math.sin(q), 2.12 - i * .02, .02), (-1.5 + j * .35 + .06 * math.cos(q), y - .3 + .06 * math.sin(q), 2.03 - i * .02, .009)], mat("ripe banana", "#D9B23A", .5), n=8)
    bulb(empty((.35, y - .4, 2.6)), .42, 80); banana(empty((-3.2, 2.2, 0)), 2.5, 2); tree(empty((3.6, 3.2, 0)), 4.6, 3); palm(empty((-1.2, 9, 0)), 7, 6); palm(empty((3, 11, 0)), 7.6, 8)


def street():
    ground("#6A6763", "#55524F", 2.5, .6, .015, "road"); box((0, 3.0, .05), (30, 1.6, .16), worn("kerb", "#948B7E", "#766E63", 2, .9, .3), .02); COL = ("#C9A24B", "#5E8F8B", "#B5674B", "#7F8FA8", "#A9B07A"); x = -8.6
    for i in range(6):
        w = 2.55 + .35 * (i % 3); h = 4.2 + 1.3 * ((i * 7) % 4); c = COL[i % 5]; W = worn("house " + c, c, "#8D7F6A", .8, .9, .2); box((x + w / 2, 5.3, h / 2), (w - .03, 3, h), W, .02); m = x + w / 2
        box((m, 3.77, 1.2), (w - .5, .05, 2.2), worn(f"shutter {i % 3}", ("#6F7F86", "#4F7A6A", "#8A5A44")[i % 3], "#5A4A40", 2, .45, .1, (1, 1, .2)), .01)
        for k in range(16): box((m, 3.735, .2 + k * .135), (w - .52, .02, .02), INK, 0)
        box((m, 3.45, 2.62), (w - .2, .75, .04), (worn("awning", "#A8301F", "#7E3A2C", 3, .8, .1), worn("awning b", "#2D6F5A", "#275246", 3, .8, .1))[i % 2], .01, (.28, 0, 0)); box((m, 3.72, 3.0), (w - .4, .06, .42), mat(f"board {i % 4}", ("#E9DDC2", "#23639A", "#D9A93C", "#EDE8DC")[i % 4], .6), .01)
        for z in np.arange(3.9, h - .6, 1.3):
            for dx in (-.6, .6): lit = NIGHT and random.random() < .55 or LIGHT == "evening" and random.random() < .35; box((m + dx, 3.79, z), (.6, .04, .85), mat("window lit", "#FFC67A", .4, 2.4) if lit else mat("window dark", "#33434A", .2, coat=.5), .01); [rod((m + dx - .3 + .1 * j, 3.75, z - .42), (m + dx - .3 + .1 * j, 3.75, z + .42), .006, INK) for j in range(7)]
        x += w
    for x in (-2.7, 3.3):
        rod((x, 2.4, 0), (x, 2.4, 6), .09, worn("pole", "#8D877C", "#6D675E", 2, .9, .2)); box((x, 2.4, 5.5), (1.2, .08, .08), DARK)
        if not DAY: rod((x, 2.4, 4.3), (x, 1.5, 4.5), .025, INK); halo((x, 1.45, 4.45), .8, "#FFC070", .45, 5); ball((x, 1.45, 4.47), (.13, .2, .05), mat("street lamp", "#FFD79A", .4, 16)); light("POINT", (x, 1.4, 4.2), 300, (1, .72, .42), .2)
    for i in range(5): z = 5.55 + .05 * i; sweep("wire", [(-9, 2.0 + .1 * i, z + .3, .008), (-2.7, 2.0 + .1 * i, z, .008), (.3, 2.0 + .1 * i, z - .5, .008), (3.3, 2.0 + .1 * i, z, .008), (9, 2.0 + .1 * i, z + .3, .008)], INK, n=6)


def field():
    G = worn("wet field", "#5F6B3E", "#7A6A45", 1.4, .55, .3); ground("#5F6B3E", "#7A6A45", 1.4, .55, .02, "wet field"); box((0, -.3, .0), (30, 1.7, .15), worn("path", "#8B7355", "#6B563F", 2, .95, .4), .05); r, v, f = random.Random(3), [], []
    for y in [2.0 + .3 * i for i in range(26)] + [-3.6, -3.2, -2.8]:
        for i in range(70 if y > 0 else 40):
            x, yy = -8.5 + i * (17 / (70 if y > 0 else 40)) + r.uniform(-.06, .06), y + r.uniform(-.06, .06)
            for _ in range(7): a, h = r.uniform(0, 6.3), r.uniform(.28, .5) * (1 if y > 0 else .7); d = V((math.cos(a), math.sin(a), 0)); s = V((-d.y, d.x, 0)) * .009; p = V((x, yy, 0)) + d * .02; b = len(v); v += [p - s, p + s, p + d * .07 + V((0, 0, h * .6)) + s, p + d * .07 + V((0, 0, h * .6)) - s, p + d * .2 + V((0, 0, h))]; f += [(b, b + 1, b + 2, b + 3), (b + 3, b + 2, b + 4)]
    mesh("rice", v, f, worn("rice leaf", "#7FA046", "#56792F", 1.2, .5, 0)); box((0, 15.5, .02), (60, 8, .02), mat("river", "#5F7F92", .08, coat=.6), 0)
    for i in range(26): x = -15 + i * 1.2; o = ball((x, 22 + r.uniform(-1, 1), .6), (r.uniform(.9, 1.6), .8, r.uniform(.9, 1.9)), worn("far trees", "#3F5F3F", "#2F4A35", .8, .95, .6))
    for x, y, h, i in ((-3.4, 9, 6.4, 1), (-2.3, 10.5, 7.4, 2), (3.6, 11, 7.0, 3), (5.4, 9.5, 6, 4)): palm(empty((x, y, 0)), h, i)
    put("boat", (1.2, 13.2, .05), .15)


def studio():
    c = SPEC.get("wall", "#3E5C66"); m = mat("studio " + c, c, .85); rows = [[V((x, y, z)) for x in (-14, 14)] for y, z in [(-12, 0), (2.2, 0)] + [(2.2 + 1.6 * math.sin(q), 1.6 - 1.6 * math.cos(q)) for q in np.linspace(.1, math.pi / 2, 14)] + [(3.8, 12)]]; grid("sweep", rows, m)


{"yard": yard, "room": room, "tea_stall": stall, "street": street, "field": field, "studio": studio}[PLACE]()


# ---------------------------------------------------------------- light and sky
def sky(low, mid, high, power):
    w = bpy.data.worlds.new("w"); S.world = w; w.use_nodes = True; t = w.node_tree; bg = t.nodes["Background"]; co, sp, ramp = (t.nodes.new("ShaderNode" + x) for x in ("TexCoord", "SeparateXYZ", "ValToRGB")); e = ramp.color_ramp.elements
    e[0].position, e[0].color, e[1].position, e[1].color = 0, rgb(low), .55, rgb(high); e.new(.18).color = rgb(mid)
    t.links.new(co.outputs["Generated"], sp.inputs[0]); t.links.new(sp.outputs[2], ramp.inputs[0]); t.links.new(ramp.outputs[0], bg.inputs[0]); bg.inputs[1].default_value = power


INSIDE = PLACE == "room"
if NIGHT:
    sky("#8C6A6E", "#4C5C80", "#1D3354", .7 if not INSIDE else .45)
    if PLACE == "studio": light("AREA", (-2.6, -2.6, 3.6), 260, (1, .8, .6), 1.4, (0, 0, 1)); light("AREA", (3.6, .8, 2.6), 150, (.5, .66, 1), 1.4, (0, 0, 1.2)); light("AREA", (0, -5, 1.5), 22, (1, .9, .8), 3, (0, 0, 1))
    elif INSIDE: light("AREA", (-1.0, 3.4, 2.4), 60, (.5, .66, 1), 1.0, (-.4, 0, .6)); light("AREA", (-1.6, -4.2, 2.6), 45, (.72, .8, 1), 2.6, (0, .5, 1)); light("AREA", (1.4, -4.4, 1.7), 34, (1, .84, .68), 2.6, (.2, .5, 1.1))
    else:
        light("AREA", (-4.5, -4, 5), 210, (.55, .7, 1), 3.5, (0, .5, 1)); light("AREA", (4.6, .2, 3.2), 95, (.5, .66, 1), 1.6, (0, .3, 1.2)); light("AREA", (.6, -4.5, 1.6), 26, (1, .84, .68), 3, (.2, .5, 1.2))
        ball((-1.6, 60, 27), .95, mat("moon", "#F3EBD6", .9, 3)); halo((-1.6, 59, 27), 4.4, "#A9BDE0", .3, 4)
        if PLACE == "field": light("SUN", (0, 0, 9), .55, (.6, .74, 1), .02, (2, -3, 0))
elif LIGHT == "evening":
    sky("#F0A468", "#E9A07E", "#6F7FA3", .85 if not INSIDE else .6)
    if INSIDE: light("AREA", (-2.2, 4.6, 2.6), 420, (1, .58, .28), .7, (.6, -.6, .5)); light("AREA", (.8, -4.4, 2.2), 70, (1, .86, .74), 2.8, (0, .5, 1))
    else: light("SUN", (-6, -4.5, 3.4), 3.2, (1, .62, .34), .03, (0, 0, .8)); light("AREA", (4, -3, 3), 90, (.72, .78, 1), 3, (0, .3, 1)); (None if PLACE in ("studio",) else (ball((3.4, 60, 8), 1.8, mat("sun", "#FFD9A0", .9, 6)), halo((3.4, 59, 8), 8, "#FFB070", .4, 4)))
else:
    sky("#DCE8EC", "#B9D6EA", "#4F8FCB", .62 if not INSIDE else .8)
    if INSIDE: light("AREA", (-1.8, 4.2, 3.2), 520, (1, .95, .86), .9, (.3, -.4, .4)); light("AREA", (.6, -4.4, 2.6), 170, (1, .97, .93), 3, (0, .5, 1))
    else: light("SUN", (-3.5, -4.5, 6.5), 5.2, (1, .91, .77), .012, (0, 0, .5)); light("AREA", (3.6, -4, 2.6), 70, (.86, .93, 1), 3, (0, .3, 1))


# ---------------------------------------------------------------- who acts how
KINDS = {"man": (man, dict(), 1), "old_man": (man, dict(beard=True, colour="#ECE8DE", dark="#5B2E3C", light="#B9774E", gamcha=None), .97), "boy": (man, dict(top="shirt", lower="trousers", colour="#C95B45", dark="#39465C", cap=False, gamcha=None, big=1.2), .72), "woman": (woman, dict(), 1), "girl": (woman, dict(wears="kameez", colour="#D9809A", border="#F1E3C8", big=1.18), .74)}


def dress(p):
    f, o, k = KINDS[p["look"]]; o = dict(o); w = p.get("wears")
    if f is man:
        if w == "shirt": o.update(top="shirt", lower="trousers", cap=False, gamcha=None, **({} if p["look"] == "boy" else dict(colour="#7FA3C4", dark="#33394A")))
        elif w == "panjabi": o.update(top="panjabi", lower="lungi" if p["look"] != "boy" else "trousers")
        elif w == "lungi_shirt": o.update(top="shirt", lower="lungi", dark="#174B45" if p["look"] == "boy" else o.get("dark", "#174B45"))
        for a, b in (("colour", "colour"), ("lower", "dark"), ("check", "light"), ("cap", "cap")):
            if a in p: o[b] = p[a]
        if "gamcha" in p: o["gamcha"] = "#BE3B48" if p["gamcha"] is True else p["gamcha"] or None
    else:
        if w: o["wears"] = w
        if w == "kameez" and p["look"] == "woman": o.update(colour="#3E7F78", border="#E7C66B")
        for a, b in (("colour", "colour"), ("border", "border"), ("blouse", "blouse_")):
            if a in p: o[b] = p[a]
    k *= p.get("size", 1); sits = p.get("sits"); seat = None if not sits else (.45 if sits is True else sits) / k
    return f(seat=seat, **o), k, seat


def between(o, name, t, default, quick=None):
    """(value before, value after, 0 to 1). quick: the change takes at most so many seconds and is done at the key's time."""
    ks = [(0, o[name] if name in o else default)] + [(k["t"], k[name]) for k in o.get("keys", []) if name in k]
    a = ks[0]
    for b in ks[1:]:
        if t < b[0]:
            start = max(a[0], b[0] - quick / SECS) if quick else a[0]
            return a[1], b[1], smooth((t - start) / max(1e-6, b[0] - start))
        a = b
    return a[1], a[1], 0


def num(o, name, t, default, quick=None):
    a, b, k = between(o, name, t, default, quick); f = lambda x, y: x + (y - x) * k
    return [f(x, y) for x, y in zip(a, b)] if isinstance(a, list) else f(a, b)


def ahead(d, s):
    """A direction an arm can really take: not through the chest and not behind the back."""
    n = d.length; d = d.normalized(); d = V((s * max(s * d.x, -.3), min(d.y, -.25 if s * d.x < .5 else .2), d.z)); return d.normalized() * n


def pose(A, side, what, t):
    """(wrist, where the elbow points, fingers, palm) in the person's own space."""
    p, s = A["p"], -1 if side == "r" else 1; a, b, c = p.rest["arm." + side]; k = a.z / 1.38; P = lambda x, y, z: V((s * x * k, y * k, z * k)); D = lambda x, y, z: V((s * x, y, z)); neck = p.neck / 1.508
    if isinstance(what, str) and what in ACT or isinstance(what, list):
        target = p.root.matrix_world.inverted() @ (spot(what, t) if isinstance(what, str) else at3(what)); d = ahead(target - a, s); return a + d - d.normalized() * .09 * k, D(.5, .5, -.8), d + V((0, -.3, 0)), D(-.7, 0, -.4)
    if what == "point":
        d = ahead(A["aim"] - a, s).normalized(); return a + d * (a.z - c.z) * .97, D(.6, .3, -.7), d, V((0, 0, -1))
    beat = math.sin(t * SECS * 2 * math.pi * 1.6)
    if what == "lap" and A["seat"] is None: what = "side"
    return {"side": lambda: (V((a.x + s * .075 * k, -.045, a.z - (a.z - c.z) * .975)), D(.4, .8, 0), D(.03, -.12, -1), D(-1, .25, 0)),
            "lap": lambda: (V((s * .1 * k, -.3 * k, p.hips + .135 * k)), D(.6, .4, -.6), D(-.3, -.9, -.12), V((0, 0, -1))),
            "read": lambda: (P(.105, -.33, 1.125), D(.75, .25, -.75), D(-.25, -.3, .9), D(-.9, .3, 0)),
            "hold": lambda: (P(.1, -.31, 1.12), D(.7, .3, -.75), D(-.2, -.75, .5), D(-.9, 0, .1)),
            "give": lambda: (P(.1, -.45, 1.16), D(.5, .3, -.8), D(-.1, -.95, .15), D(-.25, 0, 1)),
            "phone": lambda: (P(.045, -.31, 1.2), D(.7, .3, -.75), D(-.25, -.45, .85), D(-.2, .85, .4)),
            "ear": lambda: (V((s * .125 * k, -.05, p.neck + .0)), D(.8, -.1, -.6), D(-.12, .12, 1), D(-1, .1, 0)),
            "heart": lambda: (P(.05, -.225, 1.225), D(.75, .3, -.6), D(-.86, .02, .42), D(-.05, 1, .1)),
            "belly": lambda: (P(.085, -.235, 1.03), D(.8, .3, -.5), D(-.95, -.02, .1), D(0, 1, 0)),
            "chin": lambda: (V((s * .055, -.2 * k, p.neck - .085 * k)), D(.6, -.1, -.8), D(-.35, .3, .85), D(-.1, 1, .1)),
            "face": lambda: (V((s * .085, -.2 * k, p.neck - .02)), D(.7, -.2, -.7), D(-.3, .12, .95), D(-.2, 1, 0)),
            "head": lambda: (V((s * .15, -.07 * k, p.neck + .13)), D(1, -.2, -.1), D(-.65, .2, .7), D(-.8, .3, -.5)),
            "hip": lambda: (P(.225, -.02, 1.0), D(1, .35, 0), D(-.45, -.75, -.35), D(-.8, .5, 0)),
            "wave": lambda: (P(.33 + .05 * beat, -.2, 1.5), D(.8, .2, -.6), D(.12 + .4 * beat, -.05, 1), V((0, -1, 0))),
            "up": lambda: (P(.3, -.06, 1.86), D(1, .1, 0), D(.12, -.02, 1), D(-.5, -.8, 0)),
            "shrug": lambda: (P(.35, -.24, 1.14), D(.4, .5, -.7), D(.75, -.6, .15), D(.1, 0, 1)),
            "work": lambda: (P(.13, -.36 - .03 * s * beat, .98 + .035 * s * beat), D(.7, .35, -.6), D(-.25, -.9, -.3), D(-.4, 0, -1))}[what]()


ACT, FPS = {}, JOB["fps"]
for p in SPEC["people"]:
    q, k, seat = dress(p); q.root.scale = (k,) * 3; q.head.rotation_mode = "XYZ"; ACT[p["id"]] = {"kind": "person", "o": p, "p": q, "k": k, "seat": seat, "aim": V((0, -4, 1.4)), "n": len(ACT)}
    if q.wrap:
        q.wrap.shape_key_add(name="Basis"); top = max(v.co.z for v in q.wrap.data.vertices)
        for name, s in (("front", -1), ("back", 1)):       # the cloth is pulled by the foot that is in front, and by the one behind
            key = q.wrap.shape_key_add(name=name); key.slider_max = 2
            for i, v in enumerate(q.wrap.data.vertices): key.data[i].co.y += s * .25 * max(0, 1 - v.co.z / top / .92) ** 1.05 * smooth(s * v.co.y / .1 + .35)
for o in SPEC["things"]:
    E = empty(); E.rotation_mode = "QUATERNION"; m = mat("colour " + o["colour"], o["colour"], .5) if o.get("colour") else None
    (box_shape(E, o["parts"]) if "parts" in o else MAKE[o["model"]](E, m)); ACT[o["id"]] = {"kind": "thing", "o": o, "e": E, "n": len(ACT)}


def ground_at(A, t):
    a, b, k = between(A["o"], "at", t, [0, 0]); return at3(a).lerp(at3(b), k)


def spot(name, t):
    """Where something is, for a look, a hand or the camera."""
    n, _, part = name.partition("."); A = ACT[n]
    if A["kind"] == "thing": return A["e"].matrix_world.translation + V((0, 0, A["o"].get("mid", 0) * A["e"].scale.z))
    p = A["p"]; M = p.root.matrix_world
    if part == "head": return M @ V((0, 0, p.neck + p.face))
    if part == "hand": return A.get("wrist", {}).get(A.get("busy", "r")) or M @ V((-.1, -.3, 1.1))
    return M @ V((0, 0, p.neck * .86))


def move_people(t):
    now = t * SECS
    for A in ACT.values():
        if A["kind"] != "person": continue
        o, p, k = A["o"], A["p"], A["k"]; here, soon = ground_at(A, t), ground_at(A, min(1, t + .02)); was = ground_at(A, max(0, t - .02)); go = V((soon.x - was.x, soon.y - was.y, 0)); speed = go.length / (.04 * SECS); A["speed"] = speed
        turn = math.radians(num(o, "turn", t, 0, .8))
        if speed > .06 and not any("turn" in q for q in o.get("keys", [])): w = smooth(speed / .35); want = math.atan2(go.x, -go.y); turn += (((want - turn) + math.pi) % (2 * math.pi) - math.pi) * w
        gone, step = 0, (.34 if p.wrap else .52) * k; last = ground_at(A, 0)
        for i in range(1, 41): q = ground_at(A, t * i / 40); gone += (V((q.x, q.y)) - V((last.x, last.y))).length; last = q
        big = smooth(speed / .45); phase = gone / (step * 2); feet = {}
        for side, off in (("r", 0), ("l", .5)):
            f = (phase + off + .25) % 1; reach = step / k / 2; y, up = (reach * (1 - 4 * f), 0) if f < .5 else (reach * (-1 + 2 * smooth((f - .5) * 2)), .075 * math.sin((f - .5) * 2 * math.pi)); feet[side] = (y * big, up * big)
        bob = -.018 * big * abs(math.cos(phase * 2 * math.pi)); b = math.sin(now * 1.85 + A["n"] * 1.3); lean = math.radians(num(o, "lean", t, 0, .8)); high = (A["seat"] + .09 - p.hips) * k if A["seat"] is not None else bob
        p.root.location, p.root.rotation_euler = here + V((0, 0, high)), (lean, 0, turn); p.root.scale = (k, k * (1 + .004 * b), k); bpy.context.view_layer.update()
        for side, s in (("r", -1), ("l", 1)):
            a, m, c = p.rest["leg." + side]
            if A["seat"] is not None: p.reach("leg." + side, (s * .11, -.45, c.z - high / k), (s * .05, -1, .2))
            else: p.reach("leg." + side, (c.x, c.y - feet[side][0], c.z + feet[side][1] - bob / k), (0, -1, 0))
        A["feet"] = {n: v[0] for n, v in feet.items()}
        if p.wrap: K = p.wrap.data.shape_keys.key_blocks; K["front"].value, K["back"].value = max(0, max(A["feet"].values()) / .27), max(0, -min(A["feet"].values()) / .27)
    bpy.context.view_layer.update()
    for A in ACT.values():
        if A["kind"] != "person": continue
        o, p, now = A["o"], A["p"], t * SECS; inv = p.root.matrix_world.inverted(); eye = V((0, 0, p.neck + p.face)); a, b, k = between(o, "looks", t, None, .7)
        def angles(v):
            q = inv @ (spot(v if "." in v or ACT[v]["kind"] == "thing" else v + ".head", t) if isinstance(v, str) else at3(v)) - eye if v is not None else V((0, -1, -.03)); return V((max(-.75, min(.6, -math.atan2(q.z, math.hypot(q.x, q.y)))), max(-1.25, min(1.25, math.atan2(q.x, -q.y))), 0)), q + eye
        (x, xa), (y, ya) = angles(a), angles(b); h = x.lerp(y, k); A["aim"] = xa.lerp(ya, k); e = num(o, "head", t, [0, 0, 0], .7); talk = num(o, "talks", t, 0, .3); n = A["n"] * 2.1
        nod = .045 * talk * (math.sin(now * 7.1 + n) + .6 * math.sin(now * 11.3 + n)); p.head.rotation_euler = (h.x + math.radians(e[1]) + .012 * math.sin(now * .9 + n) + nod, math.radians(e[2]) + .05 * talk * math.sin(now * 3.1 + n), h.y + math.radians(e[0]) + .02 * math.sin(now * .63 + n) + .05 * talk * math.sin(now * 2.3 + n)); A["wrist"], A["hand"] = {}, {}
        for side, name in (("r", "right"), ("l", "left")):
            u, v, k = between(o, name, t, "lap" if A["seat"] is not None else "side", .8); m, n2 = pose(A, side, u, t), pose(A, side, v, t); q = [i.lerp(j, k) for i, j in zip(m, n2)]; s = -1 if side == "r" else 1
            if u != v: q[0] = q[0] + V((s * .05, -.09, 0)) * math.sin(math.pi * k)
            if (v if k > .5 else u) == "side":
                phase = A["feet"]["l" if side == "r" else "r"] / .26; q[0].y -= .17 * phase; q[0].z += .03 * abs(phase)
            q[0] = q[0] + V((0, 0, .004 * math.sin(now * 1.85 + n))) + V((.012 * math.sin(now * 5.3 + n), 0, .02 * math.sin(now * 4.1 + n + s))) * talk
            w = p.reach("arm." + side, q[0], q[1], q[2], q[3]); f, pa = V(q[2]).normalized(), V(q[3]); pa = (pa - f * pa.dot(f)).normalized(); M = p.root.matrix_world
            A["hand"][side] = (M @ (w + f * .075 * p.scale + pa * .022), (M.to_3x3() @ f).normalized(), (M.to_3x3() @ pa).normalized()); A["wrist"][side] = A["hand"][side][0]
            if (v if k > .5 else u) not in ("side", "lap"): A["busy"] = side
    bpy.context.view_layer.update()


FLAT = {"phone", "letter", "newspaper", "book", "money", "hand_fan", "coin"}


def move_things(t):
    now = t * SECS
    for A in sorted((a for a in ACT.values() if a["kind"] == "thing"), key=lambda a: "on" in a["o"]):
        o, E = A["o"], A["e"]; size = o.get("size", .08 if o.get("model") == "mosquito" else 1) * num(o, "grow", t, 1); turn = math.radians(num(o, "turn", t, 0)); tilt = num(o, "tilt", t, [0, 0]); rot = Matrix.Rotation(turn, 4, "Z") @ Matrix.Rotation(math.radians(tilt[0]), 4, "X") @ Matrix.Rotation(math.radians(tilt[1]), 4, "Y"); show = o.get("show")
        if show: size *= smooth((now - show[0] * SECS) / .3 + (1 if show[0] == 0 else 0)) * (1 - smooth((now - show[1] * SECS) / .25) if len(show) > 1 else 1)
        if o.get("held"):
            H = ACT[o["held"]]; h = H["hand"]; side = o.get("hand", "r"); flat = o.get("model") in FLAT
            if side == "both": pos = (h["r"][0] + h["l"][0]) / 2; up = (h["r"][1] + h["l"][1]).normalized(); front = (spot(o["held"] + ".head", t) - pos).normalized()
            else: pos, up, front = h[side]
            if not flat: up = V((0, 0, 1)); pos = pos - V((0, 0, .04 if side != "both" else 0))
            front = (front - up * front.dot(up)); front = front.normalized() if front.length > .05 else V((0, -1, 0)); y = -front; x = y.cross(up); M = Matrix((x, y, up)).transposed().to_4x4()
            if side != "both" and flat and h[side][2].z > .6:              # on an open hand it stands up, or nobody would see it
                up, y, x = V((0, 0, 1)), V((0, 1, 0)), V((1, 0, 0)); M = Matrix((x, y, up)).transposed().to_4x4(); pos = pos + up * (o.get("top", .05) * size + .012)
            elif side != "both" and o.get("model") in ("coin", "money"): pos = pos + up * .05
            if side == "both" and flat: pos = pos + up * .05
            E.matrix_world = Matrix.Translation(pos + V((0, 0, o.get("lift", 0)))) @ M @ rot @ Matrix.Scale(max(size, 1e-4), 4)
        else:
            pos = ground_at(A, t)
            if o.get("on"): B = ACT[o["on"]]; a, b, k = between(o, "at", t, [0, 0]); q = V((a[0], -a[-1], 0)).lerp(V((b[0], -b[-1], 0)), k); pos = B["e"].matrix_world @ V((q.x, q.y, B["o"].get("top", 0))); rot = B["e"].matrix_world.to_quaternion().to_matrix().to_4x4() @ rot
            if len(o.get("at", [])) == 3 and o.get("model") in ("mosquito",) or o.get("flies"):
                n = A["n"] * 1.7; pos = pos + V((.05 * math.sin(now * 3.1 + n), .04 * math.sin(now * 2.3 + n * 2), .04 * math.sin(now * 4.3 + n))); q = ground_at(A, min(1, t + .03)) - ground_at(A, max(0, t - .03))
                if q.length > .02: rot = Matrix.Rotation(math.atan2(q.x, -q.y), 4, "Z") @ rot
            E.matrix_world = Matrix.Translation(pos + V((0, 0, o.get("lift", 0)))) @ rot @ Matrix.Scale(max(size, 1e-4), 4)
        for W in E.children:
            if "wing" in W: W.rotation_euler.y = -W["wing"] * (.35 + .75 * math.sin(now * 61 + W["wing"]))
    for i, E in enumerate(SWING): E.rotation_euler = (.02 * math.sin(now * 2.2 + i), .035 * math.sin(now * 1.9 + i), 0)
    for E in SPIN: E.rotation_euler.z = now * 9
    bpy.context.view_layer.update()


# ---------------------------------------------------------------- the camera
CAMERA = bpy.data.cameras.new("cam"); CAM = link(bpy.data.objects.new("cam", CAMERA)); S.camera = CAM; CAMERA.dof.use_dof = True
TALL, LENS = {"wide": 2.95, "medium": 1.65, "close": .85, "macro": .36}, {"wide": 32, "normal": 50, "long": 80}
BOUNDS = {"room": ((-2.85, 2.85), (-6.5, 1.5), (.15, 2.95)), "tea_stall": ((-9, 9), (-14, .5), (.12, 9))}.get(PLACE, ((-14, 14), (-14, 6), (.12, 9)))


def film_at(t):
    shots = SPEC["camera"]; i = max(j for j, c in enumerate(shots) if t >= c["t"] - 1e-9); c = shots[i]; end = shots[i + 1]["t"] if i + 1 < len(shots) else 1; k = min(1, (t - c["t"]) / max(1e-6, end - c["t"])); lens = LENS[c.get("lens", "normal")]; look = lambda v: spot(v, t) if isinstance(v, str) else at3(v)
    if "from" in c:
        q = smooth(k); eye = at3(c["from"]).lerp(at3(c.get("to", c["from"])), q); to = look(c["look"]).lerp(look(c.get("look_to", c["look"])), q); tall = 2 * (to - eye).length * 18 / lens
    else:
        on = c["on"]; on = on if isinstance(on, list) and on and not isinstance(on[0], (int, float)) else [on]; frame, move = c["frame"], c.get("move", "in"); pts = []
        for v in on:
            if isinstance(v, str) and "." not in v and ACT[v]["kind"] == "person": A = ACT[v]; h = {"wide": .53, "medium": .8, "close": .9, "macro": .93}[frame] * (A["p"].neck + .24); pts.append(A["p"].root.matrix_world @ V((0, 0, h)))
            else: pts.append(look(v))
        to = sum(pts, V((0, 0, 0))) / len(pts); apart = max((V((a.x - b.x, a.y - b.y)).length for a in pts for b in pts), default=0); tall = max(TALL[frame], (apart + .75) * 16 / 9 if len(pts) > 1 else 0); ang = c.get("angle", 0); d = tall / 2 * lens / 18; high = {"low": -.2, "eye": .05, "high": .42, "top": 1.15}[c.get("height", "eye")]; q = k - .5; e = .72 * k + .28 * smooth(k)
        d *= {"in": 1.1 - .22 * e, "out": .9 + .22 * e}.get(move, 1); ang += {"left": 14 * q, "right": -14 * q, "orbit": 46 * q}.get(move, 0); up = {"up": .3, "down": -.3}.get(move, 0) * q * tall; a = math.radians(ang)
        eye = to + V((math.sin(a) * math.cos(high), -math.cos(a) * math.cos(high), math.sin(high))) * d + V((0, 0, up)); to = to - V((0, 0, .05 * tall)); eye = eye - V((0, 0, .03 * tall))
    hand = V((math.sin(t * SECS * .9), math.sin(t * SECS * .7 + 1), math.sin(t * SECS * 1.1 + 2))) * .004 * tall
    eye = V(min(max(v, lo), hi) for v, (lo, hi) in zip(eye + hand, BOUNDS)); eye.z = max(eye.z, floor(eye.x, eye.y) + .1); CAM.location, CAM.rotation_euler = eye, (to - eye).to_track_quat("-Z", "Y").to_euler()
    focus = look(c["focus"]) if "focus" in c else to; CAMERA.lens, CAMERA.dof.focus_distance, CAMERA.dof.aperture_fstop = lens, max(.1, (focus - eye).length), {True: 2.2, False: 3.2}[tall > 1.2] / max(.05, c.get("blur", 1)); bpy.context.view_layer.update()


# ---------------------------------------------------------------- filming
r = S.render; r.engine, r.resolution_x, r.resolution_y, r.resolution_percentage, r.use_persistent_data = "BLENDER_EEVEE", 1080, 1920, JOB["percent"], True
S.eevee.taa_render_samples, S.eevee.use_raytracing = JOB["samples"], JOB["bounce"]
S.view_settings.view_transform, S.view_settings.look, S.view_settings.exposure = "AgX", "AgX - High Contrast" if DAY else "AgX - Medium High Contrast", SPEC.get("bright", 0) + {"night": .45, "evening": .1, "day": .3}[LIGHT]
r.image_settings.file_format, r.image_settings.quality = "JPEG", 95
for i in JOB["frames"]:
    out = f"{JOB['out']}/{i:05d}.jpg"
    if os.path.exists(out): continue
    t = i / JOB["fps"] / SECS; move_people(t); move_things(t); move_people(t) if any(isinstance(p.get(n), str) for p in SPEC["people"] for n in ("looks", "left", "right")) or any("keys" in p for p in SPEC["people"]) else None; move_things(t); film_at(t)
    where = []
    for l in SPEC["labels"]:
        p = l["on"]; v = spot(p if "." in p or ACT[p]["kind"] == "thing" else p + ".head", t)
        if p in ACT and ACT[p]["kind"] == "thing": v = v + V((0, 0, (ACT[p]["o"].get("top", 0) - ACT[p]["o"].get("mid", 0)) * ACT[p]["e"].scale.z))
        q = world_to_camera_view(S, CAM, v); where.append([round(q.x, 4), round(1 - q.y, 4), round(q.z, 3)])
    json.dump(where, open(f"{JOB['out']}/{i:05d}.json", "w")); r.filepath = f"{JOB['out']}/.{JOB['name']}.jpg"; bpy.ops.render.render(write_still=True); os.replace(r.filepath, out)
print("FILMED", len(JOB["frames"]), flush=True)
