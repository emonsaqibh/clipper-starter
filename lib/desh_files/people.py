"""Faceless white figures in everyday Bangladeshi clothes, modelled in code. Runs inside Blender (see stage.py).
person() gives a Person that faces -y: .root to place, .head to turn, .reach() to move a hand or a foot."""
import math
import bmesh, bpy, numpy as np
from mathutils import Matrix, Vector, noise
from mathutils.bvhtree import BVHTree

lin = lambda v: v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4
rgb = lambda h: tuple(lin(int(h[i:i + 2], 16) / 255) for i in (1, 3, 5)) + (1,)
raw = lambda h: np.array([int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)])
V = Vector


# ---------------------------------------------------------------- materials
def mat(name, color, rough=.6, glow=0, sheen=0, weave=0, picture=None, coat=0, bump=None):
    m = bpy.data.materials.get(name)
    if m: return m
    m = bpy.data.materials.new(name); m.use_nodes = True
    t = m.node_tree; b = t.nodes["Principled BSDF"]; put = lambda k, v: setattr(b.inputs[k], "default_value", v)
    put("Base Color", rgb(color)); put("Roughness", rough); put("Sheen Weight", sheen); put("Coat Weight", coat)
    if glow: put("Emission Color", rgb(color)); put("Emission Strength", glow)
    uv = t.nodes.new("ShaderNodeUVMap")
    if picture:
        n = t.nodes.new("ShaderNodeTexImage"); n.image = picture
        t.links.new(uv.outputs[0], n.inputs[0]); t.links.new(n.outputs[0], b.inputs["Base Color"])
    if weave or bump:
        n = t.nodes.new("ShaderNodeTexImage"); n.image = bump or weave_picture()
        s = t.nodes.new("ShaderNodeMapping"); s.inputs["Scale"].default_value = (1, 1, 1) if bump else (28, 28, 28)
        t.links.new(uv.outputs[0], s.inputs[0]); t.links.new(s.outputs[0], n.inputs[0])
        k = t.nodes.new("ShaderNodeBump"); k.inputs["Strength"].default_value = weave or .6; k.inputs["Distance"].default_value = .002
        t.links.new(n.outputs[0], k.inputs["Height"]); t.links.new(k.outputs[0], b.inputs["Normal"])
    return m


def picture(name, a):
    """a: rows from the bottom up, colours 0 to 1."""
    im = bpy.data.images.get(name)
    if im: return im
    h, w = a.shape[:2]
    im = bpy.data.images.new(name, w, h)
    im.pixels.foreach_set(np.dstack([np.clip(a, 0, 1), np.ones((h, w))]).astype(np.float32).ravel())
    im.pack()
    return im


def weave_picture():
    y, x = np.mgrid[0:128, 0:128]
    g = .5 + .25 * np.sin(x * math.pi / 4) * np.sign(np.sin(y * math.pi / 8)) + .25 * np.sin(y * math.pi / 4)
    return picture("weave", np.repeat(g[..., None], 3, 2))


def threads(a, seed=1, k=.05):
    r = np.random.default_rng(seed)
    return a * (1 + k * r.standard_normal((a.shape[0], 1, 1)) + k * r.standard_normal((1, a.shape[1], 1)))


def lungi_picture(dark, light):
    """One square of the check is 1 x 1 in uv."""
    n = 512; s = np.linspace(0, 1, n, False)
    band = lambda a, b: ((s >= a) & (s < b)).astype(float)
    blue = band(.5, 1.0); lines = band(.06, .075) + band(.42, .435); pale = band(.56, .575) + band(.62, .66) + band(.73, .77) + band(.84, .88) + band(.925, .94)
    g, b = raw(dark), raw(light); p = b + (1 - b) * .6
    one = g * (1 - blue[:, None]) + b * blue[:, None]
    one = one * (1 - .75 * (pale + .6 * lines)[:, None]) + p * .75 * (pale + .6 * lines)[:, None]
    return picture(f"lungi {dark} {light}", threads((one[:, None] + one[None]) / 2, 2))


def gamcha_picture(red="#BE3B48"):
    """u is the width, v the length in metres; the ends carry stripes."""
    h, w = 1024, 256; v = np.linspace(0, 1, h, False)[:, None]; u = np.linspace(0, 1, w, False)[None]
    c = ((np.floor(v * 46) % 2) + (np.floor(u * 13) % 2)) / 2
    a = raw("#F0DAD2") * (1 - c[..., None]) + raw(red) * c[..., None]
    end = (v < .17) | (v > .83); d = np.minimum(v, 1 - v)
    for lo, hi, col in ((0, .17, red), (.045, .055, "#3C3F7A"), (.07, .085, "#F0DAD2"), (.1, .108, "#3C3F7A"), (.125, .14, "#F0DAD2")):
        a = np.where((((d >= lo) & (d < hi)) & end)[..., None], raw(col), a)
    return picture(f"gamcha {red}", threads(a, 3, .035))


def saree_picture(main, border):
    """v: metres from the border's edge, u: one motif."""
    h, w = 1024, 128; v = np.linspace(0, 1, h, False)[:, None]; u = np.linspace(0, 1, w, False)[None]
    a = np.ones((h, w, 1)) * raw(main)
    def lay(lo, hi, col):
        nonlocal a
        a = np.where(((v >= lo) & (v < hi) & (u >= 0))[..., None], raw(col), a)
    lay(0, .012, "#6B7440"); lay(.012, .075, border); lay(.03, .034, "#E0A94A"); lay(.052, .056, "#E0A94A"); lay(.075, .083, "#6B7440"); lay(.083, .175, "#DDB57C"); lay(.175, .18, "#A8623A")
    tooth = (v >= .083) & (v < .083 + .03 * (1 - np.abs(u * 2 - 1)) * .8)
    a = np.where(tooth[..., None], raw("#5F7447"), a)
    return picture(f"saree {main} {border}", threads(a, 4, .045))


def lace_picture():
    y, x = np.mgrid[0:256, 0:256] / 256
    d = np.maximum(np.abs(np.sin(math.pi * (x + y) * 4)), np.abs(np.sin(math.pi * (x - y) * 4)))
    return picture("lace", np.repeat((d ** 6)[..., None], 3, 2))


# ---------------------------------------------------------------- shapes
def link(o, m=None, parent=None):
    bpy.context.scene.collection.objects.link(o)
    if m: o.data.materials.append(m)
    if parent: o.parent = parent
    return o


def mesh(name, v, f, m=None, parent=None, uv=None, smooth=True):
    d = bpy.data.meshes.new(name); d.from_pydata([tuple(p) for p in v], [], f); d.update()
    if smooth: d.polygons.foreach_set("use_smooth", [True] * len(d.polygons))
    if uv:
        lay = d.uv_layers.new(name="UVMap")
        for i, q in enumerate(uv): lay.data[i].uv = q
    return link(bpy.data.objects.new(name, d), m, parent)


def empty(at=(0, 0, 0), parent=None):
    o = bpy.data.objects.new("empty", None); o.location = at; o.empty_display_size = .05
    return link(o, None, parent)


def grid(name, P, m, parent=None, uv=None, wrap=False, caps=False):
    """P[row][column] of points; uv(row, column) in the same steps."""
    R, C = len(P), len(P[0]); v = [p for row in P for p in row]; f, q = [], []
    for r in range(R - 1):
        for c in range(C if wrap else C - 1):
            d = (c + 1) % C
            f.append((r * C + c, r * C + d, (r + 1) * C + d, (r + 1) * C + c))
            if uv: q += [uv(r, c), uv(r, c + 1), uv(r + 1, c + 1), uv(r + 1, c)]
    if caps:
        f += [tuple(range(C))[::-1], tuple(range((R - 1) * C, R * C))]
        if uv: q += [(0, 0)] * (2 * C)
    return mesh(name, v, f, m, parent, q)


def curve(keys, n):
    """Catmull-Rom through rows of numbers."""
    k = np.array(keys, float); k = np.vstack([2 * k[0] - k[1], k, 2 * k[-1] - k[-2]]); out = []
    for t in np.linspace(0, len(keys) - 1, n):
        i = min(int(t), len(keys) - 2); t -= i; a, b, c, d = k[i:i + 4]
        out.append(.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t ** 3))
    return np.array(out)


def loft(name, keys, m, parent=None, n=96, rows=80, fold=None, caps=True, tile=.12):
    """keys: (z, half width, depth in front, depth behind, middle y). fold(angle, z) is added to the radius."""
    P = []
    for z, a, f, b, y in curve(keys, rows):
        row = []
        for i in range(n):
            q = 2 * math.pi * i / n; k = fold(q, z) if fold else 0
            c, s = math.cos(q), math.sin(q)
            row.append(V(((a + k) * math.copysign(abs(c) ** .9, c), y + ((f if s < 0 else b) + k) * math.copysign(abs(s) ** .9, s), z)))
        P.append(row)
    around = 2 * math.pi * .175 / tile
    return grid(name, P, m, parent, lambda r, c: (c / n * round(around), P[r][0].z / tile), True, caps)


def sweep(name, pts, m=None, parent=None, n=20, steps=6, caps=True, fold=None, tile=.12):
    """pts: (x, y, z, radius[, flatness across x]). A tube of changing width."""
    pts = [(*p, 1) if len(p) == 4 else p for p in pts]
    C = curve(pts, (len(pts) - 1) * steps + 1); P, side = [], None
    for i, p in enumerate(C):
        d = V(C[min(i + 1, len(C) - 1)][:3]) - V(C[max(i - 1, 0)][:3]); d.normalize()
        if side is None: side = V((1, 0, 0)) if abs(d.x) < .9 else V((0, 1, 0))
        side = (side - d * side.dot(d)).normalized(); up = d.cross(side)
        r = max(p[3], 1e-4)
        P.append([V(p[:3]) + (side * math.cos(q) * p[4] + up * math.sin(q)) * (r + (fold(q, i / len(C)) if fold else 0)) for q in (2 * math.pi * k / n for k in range(n))])
    return grid(name, P, m, parent, lambda r, c: (c / n * 3, r * .02 / tile), True, caps)


def ball(at, r, m=None, parent=None):
    r = (r,) * 3 if isinstance(r, (int, float)) else r
    P = [[V(at) + V((r[0] * math.sin(a) * math.cos(b), r[1] * math.sin(a) * math.sin(b), -r[2] * math.cos(a))) for b in (2 * math.pi * j / 24 for j in range(24))] for a in (max(1e-3, min(math.pi - 1e-3, math.pi * i / 16)) for i in range(17))]
    return grid("ball", P, m, parent, None, True, True)


def melt(parts, voxel, rounds, m, parent=None, name="skin"):
    """Join closed shapes into one smooth skin."""
    bm = bmesh.new()
    for o in parts:
        bm.from_mesh(o.data); bpy.data.objects.remove(o)
    d = bpy.data.meshes.new(name); bm.to_mesh(d); bm.free()
    o = link(bpy.data.objects.new(name, d))
    a = o.modifiers.new("r", "REMESH"); a.mode, a.voxel_size, a.use_smooth_shade = "VOXEL", voxel, True
    b = o.modifiers.new("s", "SMOOTH"); b.factor, b.iterations = .5, rounds
    d = bpy.data.meshes.new_from_object(o.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    o.modifiers.clear(); o.data = d; d.materials.clear(); d.materials.append(m)
    d.polygons.foreach_set("use_smooth", [True] * len(d.polygons)); o.parent = parent
    return o


def crease(o, amount, scale, ends=.05):
    """Soft, uneven folds pushed into a surface, but not at its upper and lower edge."""
    zs = [v.co.z for v in o.data.vertices]; lo, hi, full = min(zs), max(zs), amount
    new = []
    for q, n in [(v.co.copy(), v.normal.copy()) for v in o.data.vertices]:       # read first, then write: every write makes Blender count the normals again
        p = V((q.x * scale[0], q.y * scale[1], q.z * scale[2]))
        new.extend(q + n * full * min(1, max(0, min(q.z - lo, hi - q.z) / ends)) * (noise.noise(p) + .5 * noise.noise(p * 2.1 + V((9, 3, 1)))))
    o.data.vertices.foreach_set("co", new); o.data.update()


def cloth(name, edges, m, parent, body, off=.012, rows=90, cols=26, fold=.005, waves=5, thick=.004, length=None, wide=None, mask=None):
    """A strip between two guide lines, pushed out of the bodies it would cut into. edges: two lists of points."""
    A, B = curve(edges[0], rows), curve(edges[1], rows)
    P = np.array([[A[r] + (B[r] - A[r]) * c / (cols - 1) for c in range(cols)] for r in range(rows)])
    trees = [BVHTree.FromPolygons([v.co for v in o.data.vertices], [p.vertices for p in o.data.polygons]) for o in body]
    def push(extra):
        for r in range(rows):
            for c in range(cols):
                gap = off + (extra * (1 + math.sin(waves * 2 * math.pi * c / (cols - 1) + 1.3 * math.sin(r * .05))) if extra else 0)
                for t in trees:
                    q, nrm, _, d = t.find_nearest(V(P[r, c]))
                    s = (V(P[r, c]) - q).dot(nrm)
                    if d < .2 and (s < gap): P[r, c] = q + nrm * gap
    push(0)
    for _ in range(10):
        Q = P.copy(); Q[1:-1] = (P[:-2] + P[2:] + 2 * P[1:-1]) / 4; Q[:, 1:-1] = (Q[:, :-2] + Q[:, 2:] + 2 * Q[:, 1:-1]) / 4; P = Q
    push(fold)
    Q = P.copy(); Q[1:-1] = (P[:-2] + P[2:] + 2 * P[1:-1]) / 4; P = Q
    # free cloth, away from the body, falls in folds too
    along = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(P[:, cols // 2], axis=0), axis=1))])
    if length: along = along / along[-1] * length
    w = wide or 1
    o = grid(name, [[V(p) for p in row] for row in P], m, parent, (lambda r, c: (c / (cols - 1) * w, along[r])) if wide else (lambda r, c: (along[r] / .026, np.linalg.norm(P[r, min(c, cols - 1)] - P[r, 0]))))
    s = o.modifiers.new("thick", "SOLIDIFY"); s.thickness, s.offset = thick, 0
    s = o.modifiers.new("soft", "SUBSURF"); s.levels = s.render_levels = 1
    return o


# ---------------------------------------------------------------- the person
class Person:
    """limbs: {name: (joint, middle joint, end)} of a figure that stands straight with hanging arms."""
    def __init__(self, limbs, hand_scale):
        self.root = empty(); self.scale, self.rest, self.wrap = hand_scale, {k: tuple(V(p) for p in v) for k, v in limbs.items()}, None
        arm = bpy.data.armatures.new("limbs"); self.rig = link(bpy.data.objects.new("limbs", arm), None, self.root)
        bpy.context.view_layer.objects.active = self.rig
        bpy.ops.object.mode_set(mode="EDIT")
        for k, (a, b, c) in self.rest.items():
            for n, p, q in (("upper", a, b), ("lower", b, c), ("end", c, c + V((0, 0, -.1)))):
                e = arm.edit_bones.new(f"{n}.{k}"); e.head, e.tail = p, q
        bpy.ops.object.mode_set(mode="OBJECT")
        for b in self.rig.pose.bones: b.rotation_mode = "QUATERNION"

    def wear(self, o, limb, part=None):
        """Bind a shape, modelled on the straight limb, to that limb. Without a part it bends in the middle."""
        o.parent = self.root; z = self.rest[limb][1].z
        g = {n: o.vertex_groups.new(name=f"{n}.{limb}") for n in ("upper", "lower", "end")}
        for v in o.data.vertices:
            if part: g[part].add([v.index], 1, "REPLACE"); continue
            k = min(1, max(0, (z + .06 - v.co.z) / .12)); k = k * k * (3 - 2 * k)
            g["upper"].add([v.index], 1 - k, "REPLACE"); g["lower"].add([v.index], k, "REPLACE")
        a = o.modifiers.new("limb", "ARMATURE"); a.object = self.rig
        return o

    def reach(self, limb, end, bend, fingers=None, palm=None):
        """Put a wrist or an ankle somewhere (the person's own space). bend: where the elbow or knee points; fingers, palm: directions."""
        a, b0, c0 = self.rest[limb]; s = -1 if a.x < 0 else 1; w = V(end); up, lo = (b0 - a).length, (c0 - b0).length
        d = w - a; far = max(abs(up - lo) + .02, min(d.length, (up + lo) * .999)); d.normalize(); w = a + d * far
        x = (up * up - lo * lo + far * far) / (2 * far); h = math.sqrt(max(0, up * up - x * x))
        e = V(bend); e = (e - d * e.dot(d)).normalized(); b = a + d * x + e * h
        down = V((0, 0, -1)); r1, r2 = down.rotation_difference(b - a).to_matrix(), down.rotation_difference(w - b).to_matrix(); r3 = Matrix.Identity(3)
        if fingers:
            f = V(fingers).normalized(); p = V(palm); p = (p - f * p.dot(f)).normalized(); q = V((-s, 0, 0))
            r3 = Matrix((f, p, f.cross(p))).transposed() @ Matrix((down, q, down.cross(q)))
        for n, new, old, r in (("upper", a, a, r1), ("lower", b, b0, r2), ("end", w, c0, r3)):
            pb = self.rig.pose.bones[f"{n}.{limb}"]; m = pb.bone.matrix_local
            basis = m.inverted() @ Matrix.Translation(new) @ r.to_4x4() @ Matrix.Translation(-old) @ m
            pb.location, pb.rotation_quaternion = basis.to_translation(), basis.to_quaternion()
        return w

    def hand(self, side, curl, m):
        """A plain hand: four fingers and a thumb, bent by curl (0 to 1)."""
        s = -1 if side == "r" else 1; k = self.scale; at = self.rest["arm." + side][2]; med = -s; parts = []
        parts.append(sweep("palm", [(0, 0, .05 * k, .026 * k, .8), (0, 0, 0, .027 * k, .8), (0, 0, -.035 * k, .038 * k, .5), (0, -.002, -.075 * k, .042 * k, .38), (0, -.002, -.098 * k, .036 * k, .34)]))
        for i, (y, ln) in enumerate(((-.031, .072), (-.0105, .08), (.0105, .075), (.03, .058))):
            p = V((0, y * k, -.088 * k)); ang = .12 + curl * .35; pts = [(*p, .0112 * k)]
            for j, part in enumerate((.42, .32, .26)):
                p = p + V((med * math.sin(ang), (y * .12), -math.cos(ang))) * ln * part * k; pts.append((*p, (.0105, .0098, .0085)[j] * k)); ang += .22 + curl * .75
            parts += [sweep("finger", pts, n=12), ball(p, .0088 * k)]
        t = [(0, -.02 * k, -.022 * k, .017 * k), (med * .012 * k, -.045 * k, -.048 * k, .0145 * k), (med * (.02 + .012 * curl) * k, -.055 * k, -.078 * k, .0118 * k), (med * (.026 + .022 * curl) * k, -.052 * k, -.102 * k, .0095 * k)]
        parts += [sweep("thumb", t, n=12), ball(t[-1][:3], .0096 * k)]
        o = melt(parts, .0036, 5, m, name="hand")
        o.data.transform(Matrix.Translation(at)); return self.wear(o, "arm." + side, "end")


def blouse(colour):
    """Red cloth where the shape is covered, the figure's own white where it is not."""
    if old := bpy.data.materials.get("blouse and skin " + colour): return old
    m = mat("blouse and skin " + colour, colour, .7); t = m.node_tree; b = t.nodes["Principled BSDF"]
    a, k, c = (t.nodes.new("ShaderNode" + n) for n in ("Attribute", "Math", "Mix"))
    a.attribute_name, k.operation, k.inputs[1].default_value, c.data_type = "blouse", "GREATER_THAN", 0, "RGBA"
    c.inputs[6].default_value, c.inputs[7].default_value = rgb("#F2F1EE"), rgb(colour)
    t.links.new(a.outputs["Fac"], k.inputs[0]); t.links.new(k.outputs[0], c.inputs[0]); t.links.new(c.outputs[2], b.inputs["Base Color"])
    return m


SKIN = lambda: mat("figure", "#F2F1EE", .42, coat=.12)


def head(p, at, k, neck):
    """A smooth head without a face, that turns on its neck."""
    H = empty(at, p.root); H.rotation_mode = "XYZ"
    keys = [(-.002, .012, .012, .012, -.062), (.006, .034, .026, .03, -.058), (.03, .05, .045, .06, -.046), (.065, .0625, .083, .078, -.012), (.105, .0715, .096, .093, .0), (.145, .0765, .098, .1, .002),
            (.18, .0735, .09, .096, .003), (.21, .058, .068, .075, .005), (.228, .035, .04, .047, .006), (.236, .006, .008, .008, .006)]
    parts = [loft("skull", [tuple(v * k for v in r) for r in keys], None, n=48, rows=60)]
    parts.append(sweep("neck", [(0, .03, -neck, .062 * k), (0, .022, -neck * .6, .056 * k), (0, .012, 0, .053 * k), (0, .01, .06, .05 * k)], n=32))
    for s in (-1, 1): parts.append(ball((s * .0745 * k, .014, .098 * k), (.0085 * k, .017 * k, .029 * k)))
    o = melt(parts, .0055, 9, SKIN(), H, "head")
    return H


def feet(p, k, sole):
    for side, s in (("r", -1), ("l", 1)):
        ankle = p.rest["leg." + side][2]; F = Matrix.Translation((ankle.x, ankle.y - .035 * k, 0)) @ Matrix.Rotation(s * .16, 4, "Z")
        parts = [sweep("foot", [(0, .075, .045, .012), (0, .06, .05, .036, .85), (0, .01, .062, .046, .85), (0, -.06, .05, .037, 1.12), (0, -.12, .037, .025, 1.75), (0, -.155, .032, .017, 2.3)], n=24),
                 sweep("ankle", [(0, .035, .045, .038), (0, .035, .12, .036), (0, .035, .2, .037)], n=24)]
        for i in range(5): parts.append(ball((-s * (.034 - i * .0175), -.172 + abs(i - .6) * .0085, .03), (.0118 - i * .0012, .02, .0105)))
        all_ = [melt(parts, .0055, 5, SKIN(), None, "foot")]; all_[0].data.transform(Matrix.Scale(k, 4))
        m = mat("sole " + sole, sole, .55)
        out = [(math.copysign(1, math.cos(q)) * abs(math.cos(q)) ** .8 * (.047 if math.sin(q) < 0 else .037) * k, (-.045 + .15 * math.sin(q)) * k) for q in (2 * math.pi * i / 40 for i in range(40))]
        o = grid("sole", [[V((a, b, z)) for a, b in out] for z in (.001, .02)], m, None, None, True, True); o.modifiers.new("b", "BEVEL").width = .004; all_.append(o)
        for y, r, wide, tip in ((-.125, .047, .02, .042), (-.045, .049, .022, .078)):
            row = [[V((r * k * math.cos(q), (y + w + .012 * math.sin(q)) * k, .014 + (tip + .006) * k * math.sin(q) ** .8)) for q in (math.pi * i / 24 for i in range(25))] for w in (-wide, 0, wide)]
            o = grid("strap", row, m); t = o.modifiers.new("t", "SOLIDIFY"); t.thickness = .005; all_.append(o)
        for o in all_: o.data.transform(F); p.wear(o, "leg." + side, "end")


def legs(p, m, wide, hem):
    """Trousers: a tube on every leg, that bends in the knee."""
    for side, s in (("r", -1), ("l", 1)):
        a, b, c = p.rest["leg." + side]; w = wide
        wr = lambda q, t: .0035 * math.sin(30 * t + 1.3 * math.sin(q + 1)) * (1 if t > .4 else .3)
        o = sweep("trousers", [(a.x * .75, a.y, a.z + .06, .07 * w), (a.x * .92, a.y, a.z - .02, .092 * w), (a.x, a.y, a.z - .15, .094 * w), (b.x, b.y, b.z + .08, .078 * w), (b.x, b.y, b.z - .08, .072 * w), (c.x, c.y, c.z + .12, .066 * w * hem), (c.x, c.y, c.z + .012, .066 * w * hem), (c.x, c.y, c.z + .03, .05 * w * hem)], m, None, 40, 9, True, wr)
        crease(o, .006, (9, 9, 14)); p.wear(o, "leg." + side)


def lap(p, m, seat, w, floor, fold):
    """A lungi or a skirt of someone who sits: over the thighs to the knees and down. floor: where the ground is, seen from the hip bones."""
    z = p.rest["leg.r"][0].z; hem = floor + .11
    rows = curve([(.03, z + .1, .82, .118), (.0, z + .02, 1.0, .125), (-.16, z + .008, 1.08, .102), (-.33, z + .004, 1.1, .09), (-.425, z - .035, 1.1, .085), (-.452, z - .13, 1.08, .088), (-.455, (z + hem) / 2 - .03, 1.07, .092), (-.45, hem, 1.1, .1), (-.45, hem - .012, 1.09, .098)], 70)
    P, n = [], 120
    for i, (y, h, a, b) in enumerate(rows):
        j, k = max(i - 1, 0), min(i + 1, len(rows) - 1); d = V((0, rows[k][0] - rows[j][0], rows[k][1] - rows[j][1])).normalized(); up = V((0, d.z, -d.y)); up = up if i else V((0, -1, 0))
        P.append([V((0, y, h)) + V((1, 0, 0)) * math.copysign(abs(math.cos(q)) ** .8, math.cos(q)) * a * w * .195 - up * math.copysign(abs(math.sin(q)) ** .85, math.sin(q)) * b
                  + (V((1, 0, 0)) * math.cos(q) - up * math.sin(q)) * fold * min(1, i / 40) * math.sin(9 * q + i * .05) - up * .012 * math.cos(2 * q) * 0 for q in (2 * math.pi * c / n for c in range(n))])
    along = [0]
    for i in range(1, len(P)): along.append(along[-1] + (P[i][0] - P[i - 1][0]).length)
    return grid("lap", P, m, p.root, lambda r, c: (c / n * 8, along[r] / .155), True, True), along


def flap(p, m, w, z, down):
    """The front of a shirt that lies over the thighs of someone who sits."""
    rows = [(-.095, z + .2), (-.125, z + .15), (-.18, z + .137), (-.27, z + .127), (-.29 - down, z + .112)]; P = []
    for y, h in curve(rows, 30):
        P.append([V((w * x, y + .006 * math.sin(x * 9), h - .085 * abs(x) ** 5 + .004 * math.sin(x * 14 + y * 20))) for x in np.linspace(-1, 1, 40)])
    o = grid("flap", P, m, p.root, lambda r, c: (c * .09, r * .09)); o.modifiers.new("t", "SOLIDIFY").thickness = .006


def rest_pose(p):
    for side, s in (("r", -1), ("l", 1)):
        a, b, c = p.rest["arm." + side]
        p.reach("arm." + side, (a.x + s * .075, -.045, a.z - (a.z - c.z) * .975), (s * .4, .8, 0), (s * .03, -.12, -1), (-s, .25, 0))


def man(top="panjabi", colour="#DCCDB0", lower="lungi", dark="#174B45", light="#3F6FB5", cap=True, gamcha="#BE3B48", beard=False, sole="#4A2F22", seat=None, big=1.0):
    arm = lambda s: ((s * .19, .01, 1.38), (s * .19, .01, 1.095), (s * .19, .01, .833)); leg = lambda s: ((s * .092, .03, .88), (s * .1, .03, .475), (s * .105, .035, .075))
    p = Person({"arm.r": arm(-1), "arm.l": arm(1), "leg.r": leg(-1), "leg.l": leg(1)}, 1.0); shirt = top == "shirt"
    linen = mat("cotton " + colour, colour, .85, sheen=.25, weave=.35)
    p.neck, p.face, p.hips = 1.508, .12, .88
    p.head = head(p, (0, -.004, 1.508), 1.05 * big, .1)
    if cap:
        lace = mat("tupi", "#F4F2EC", .8, bump=lace_picture()); k = 1.065 * big
        c = [(.158, .0785, .0985, .1035, .003), (.162, .0795, .0995, .1045, .003), (.185, .0775, .0965, .102, .004), (.21, .07, .086, .092, .005), (.23, .054, .066, .071, .006), (.241, .032, .04, .044, .006), (.245, .004, .005, .005, .006)]
        loft("tupi", [tuple(v * k for v in r) for r in c], lace, p.head, rows=40, tile=.09, caps=False)
        sweep("tupi edge", [(.0793 * k * math.cos(q), k * (.003 + (.0993 if math.sin(q) < 0 else .1044) * math.sin(q)), .1592 * k, .003) for q in (2 * math.pi * i / 32 for i in range(33))], lace, p.head, n=8, steps=3)
    if beard:
        hair = mat("beard", "#A39F96", .95, sheen=.4); k = 1.05 * big
        o = loft("beard", [tuple(v * k for v in r) for r in [(-.075, .006, .008, .006, -.075), (-.06, .024, .022, .016, -.072), (-.03, .044, .04, .03, -.06), (.0, .056, .052, .045, -.046), (.03, .062, .058, .055, -.034), (.055, .064, .055, .05, -.028), (.07, .06, .045, .04, -.03)]], hair, p.head, n=64, rows=50, fold=lambda q, z: .0022 * math.sin(26 * q))
        crease(o, .006, (30, 30, 18), .01)
    keys = [(.7, .222, .15, .15, 0), (.71, .222, .15, .15, 0), (.9, .211, .143, .14, 0), (1.08, .204, .138, .132, 0), (1.24, .209, .138, .132, 0), (1.33, .207, .13, .127, .002), (1.395, .183, .108, .112, .006), (1.443, .134, .084, .092, .01), (1.47, .083, .067, .076, .012), (1.488, .064, .06, .068, .012)]
    if seat is not None or shirt: keys = [((.87 if seat is not None else .78), .214, .16, .158, 0), ((.88 if seat is not None else .79), .216, .162, .16, 0), (.95, .206, .143, .142, 0), *keys[3:]]
    pull = lambda q, z: .007 * max(0, 1.05 - z) / .35 * math.sin(5 * q + 1.1 + 2 * math.sin(3 * z)) + .003 * math.sin(9 * q + z * 6) * max(0, 1.2 - z)
    body = loft("shirt", keys, linen, p.root, 128, 110, pull); crease(body, .013, (8, 8, 4.5), .08); crease(body, .003, (20, 20, 11), .1)
    ring = lambda a, b: [(.0665 * math.cos(q), .008 + .064 * math.sin(q) + (.003 if math.sin(q) > -.9 else 0), 1.494 + .006 * math.sin(q) + b, .0145, a) for q in (-math.pi / 2 + .1 + (2 * math.pi - .2) * i / 30 for i in range(31))]
    sweep("collar", ring(.32, 0), linen, p.root, n=14, steps=3)
    if shirt:
        for s in (-1, 1):
            o = mesh("collar leaf", [(s * .004, -.066, 1.492), (s * .058, -.036, 1.503), (s * .075, -.062, 1.468), (s * .032, -.094, 1.435)], [(0, 1, 2, 3)], linen, p.root, [(0, 0), (.3, 0), (.3, .3), (0, .3)]); o.modifiers.new("t", "SOLIDIFY").thickness = .006
    tree = BVHTree.FromPolygons([v.co for v in body.data.vertices], [q.vertices for q in body.data.polygons])
    front = lambda x, z, off=0: V((x, tree.ray_cast(V((x, -1, z)), V((0, 1, 0)))[0].y - off, z)); low = (.9 if shirt else 1.215)
    o = grid("placket", [[front(x, z, .0025) for x in np.linspace(-.0165, .0165, 5)] for z in np.linspace(low, 1.462, 30)], linen, p.root, lambda r, c: (c * .06, r * .1)); o.modifiers.new("t", "SOLIDIFY").thickness = .004
    for z in np.arange(low + .055, 1.45, .055 if not shirt else .085): ball(front(0, z, .006), (.0058, .003, .0058), mat("button", "#EDE6D6", .3), p.root)
    if shirt:
        o = grid("pocket", [[front(x, z, .003) for x in np.linspace(.055, .14, 8)] for z in np.linspace(1.2, 1.3, 8)], linen, p.root, lambda r, c: (c * .1, r * .1)); o.modifiers.new("t", "SOLIDIFY").thickness = .004
    for side, s in (("r", -1), ("l", 1)):
        a, b, w = p.rest["arm." + side]
        wr = lambda q, t: .0035 * math.sin(26 * t + 1.5 * math.sin(q + 1)) * (1 if t > .15 else 0) + .002 * math.sin(3 * q + 9 * t)
        o = sweep("sleeve", [(a.x - s * .075, a.y, a.z + .008, .028), (a.x - s * .045, a.y, a.z + .002, .047), (a.x - s * .014, a.y, a.z - .02, .056), (a.x, a.y, a.z - .075, .0585), (a.x, a.y, a.z - .17, .0565), (b.x, b.y, b.z, .054), (b.x, b.y, b.z - .1, .051), (b.x, b.y, b.z - .19, .0475), (w.x, w.y, w.z + .012, .046), (w.x, w.y, w.z + .008, .041), (w.x, w.y, w.z + .03, .028)], linen, None, 40, 9, True, wr)
        crease(o, .007, (10, 10, 15), .06); p.wear(o, "arm." + side); p.hand(side, .4, SKIN())
    if lower == "lungi":
        check = mat(f"lungi {dark} {light}", dark, .8, sheen=.2, weave=.25, picture=lungi_picture(dark, light))
        if seat is not None: lap(p, check, seat, 1.0, .88 - .09 - seat, .006)
        else:
            def hang(q, z):
                k = min(1, max(0, (.74 - z) / .5)); k = k * k * (3 - 2 * k); d = (q - 1.44 * math.pi + math.pi) % (2 * math.pi) - math.pi
                return k * (.007 * math.sin(6 * q + .8) + .006 * math.sin(11 * q + 2.4 * z)) + .024 * k * math.exp(-(d / .16) ** 2) * (1 if d < 0 else .25) - .014 * k * math.exp(-((d - .2) / .1) ** 2)
            p.wrap = loft("lungi", [(.115, .2, .15, .145, 0), (.12, .204, .154, .149, 0), (.35, .202, .15, .146, 0), (.6, .204, .145, .146, 0), (.72, .196, .13, .13, 0), (.8, .178, .112, .112, 0), (.95, .16, .1, .1, 0)], check, p.root, 192, 90, hang, True, .155)
    else:
        m = mat("trousers " + dark, dark, .85, sheen=.15, weave=.3); legs(p, m, 1.0, 1.0)
        loft("hips", [(.8, .1, .08, .09, .01), (.83, .165, .118, .125, .006), (.9, .185, .125, .128, .004), (1.0, .18, .12, .122, 0)], m, p.root, 96, 30)
    if seat is not None: flap(p, linen, .2, .88 - .012, .06 if not shirt else 0)
    feet(p, 1.0, sole)
    if gamcha:
        red = mat("gamcha " + gamcha, gamcha, .9, sheen=.3, weave=.3, picture=gamcha_picture(gamcha))
        line = lambda x, w: [(x + w, -.17, 1.02), (x + w * .8, -.165, 1.12), (x + w * .5, -.15, 1.24), (x + w * .1, -.11, 1.36), (x, -.05, 1.44), (x, .03, 1.45), (x, .11, 1.38), (x + w * .4, .15, 1.26), (x + w, .155, 1.1)]
        g = cloth("gamcha", (line(.062, .0), line(.17, .025)), red, p.root, [body], .014, 100, 30, .0065, 3, .004, 1.0, 1.0)
        for c in range(30): ball(g.data.vertices[c].co + V((0, 0, -.009)), (.0016, .0016, .012), mat("fringe " + gamcha, gamcha, .9), p.root)
    rest_pose(p)
    return p


def woman(wears="saree", colour="#CF6259", border="#B8342B", blouse_="#A8301F", sole="#A9714A", seat=None, big=1.0):
    arm = lambda s: ((s * .155, .012, 1.322), (s * .155, .012, 1.06), (s * .155, .012, .82)); leg = lambda s: ((s * .08, .025, .85), (s * .085, .025, .455), (s * .085, .031, .068)); saree = wears == "saree"
    p = Person({"arm.r": arm(-1), "arm.l": arm(1), "leg.r": leg(-1), "leg.l": leg(1)}, .88)
    p.neck, p.face, p.hips = 1.433, .115, .85
    over = blouse_ if saree else colour; red = mat("blouse cloth " + over, over, .8, sheen=.3, weave=.3)
    p.head = head(p, (0, -.004, 1.433), .99 * big, .11)
    keys = [(.9, .12, .085, .09, 0), (.98, .134, .096, .096, 0), (1.08, .138, .104, .096, 0), (1.17, .152, .128, .096, 0), (1.235, .16, .142, .096, 0), (1.29, .164, .128, .097, .001), (1.335, .152, .1, .093, .005), (1.37, .108, .077, .08, .01), (1.395, .066, .06, .066, .013), (1.42, .05, .05, .054, .015)]
    body = loft("torso", keys, blouse(over), p.root, 160, 130)
    edge = body.data.attributes.new("blouse", "FLOAT", "POINT")
    for i, v in enumerate(body.data.vertices):
        neck = (1.272 + abs(v.co.x) * 1.1) if saree else 1.352 + abs(v.co.x) * .3
        edge.data[i].value = min(v.co.z - (1.09 if saree else 0), (neck if v.co.y < 0 else 1.352 if saree else 1.375) - v.co.z)
    for side, s in (("r", -1), ("l", 1)):
        a, b, w = p.rest["arm." + side]; q24 = [2 * math.pi * j / 24 for j in range(25)]
        p.wear(sweep("arm", [(a.x, a.y, a.z, .042), (a.x, a.y, a.z - .1, .041), (b.x, b.y, b.z + .06, .036), (b.x, b.y, b.z, .033), (b.x, b.y, b.z - .06, .0335), (b.x, b.y, b.z - .15, .0275), (w.x, w.y, w.z, .0225), (w.x, w.y, w.z - .012, .021)], SKIN(), None, 28, 8), "arm." + side)
        rows = [(a.x - s * .06, a.y, a.z + .012, .02), (a.x - s * .035, a.y, a.z + .01, .036), (a.x - s * .01, a.y, a.z - .012, .05), (a.x, a.y, a.z - .07, .0525)]
        rows += [(a.x, a.y, a.z - .15, .0505), (a.x, a.y, a.z - .158, .049), (a.x, a.y, a.z - .15, .043)] if saree else [(a.x, a.y, a.z - .16, .05), (b.x, b.y, b.z, .046), (b.x, b.y, b.z - .11, .044), (b.x, b.y, b.z - .118, .042), (b.x, b.y, b.z - .11, .037)]
        o = sweep("sleeve", rows, red, None, 32, 8, True, lambda q, t: .0015 * math.sin(2 * q + 12 * t)); crease(o, .004 if not saree else .002, (12, 12, 16), .03); p.wear(o, "arm." + side)
        for i, col in enumerate(("#B5281E", "#1E6B45", "#D9A441", "#1E6B45", "#B5281E")):
            z = w.z + .024 + i * .0085; p.wear(sweep("bangle", [(w.x + .031 * math.cos(t), w.y + .031 * math.sin(t), z, .0038) for t in q24], mat("bangle " + col, col, .18, coat=.6), None, 8, 2), "arm." + side, "lower")
        p.hand(side, .35, SKIN())
    silk = mat(f"saree {colour} {border}", colour, .62, sheen=.35, weave=.2, picture=saree_picture(colour, border))
    if saree and seat is None:
        def hang(q, z):
            k = min(1, max(0, (1.0 - z) / .75)); d = (q - 1.53 * math.pi + math.pi) % (2 * math.pi) - math.pi; g = math.exp(-(d / .5) ** 2)
            return g * (.003 + .017 * k) * math.sin(d * 21 + .5) + (1 - g) * k * .009 * math.sin(8 * q + 3 * z) + .008 * g * k
        skirt = p.wrap = loft("skirt", [(.026, .209, .188, .174, 0), (.03, .212, .192, .178, 0), (.15, .2, .168, .164, 0), (.45, .188, .137, .15, 0), (.72, .19, .13, .152, 0), (.86, .184, .124, .147, 0), (.96, .158, .112, .125, 0), (1.01, .146, .108, .11, 0)], silk, p.root, 256, 110, hang, True)
        lay = skirt.data.uv_layers[0].data
        for l in skirt.data.loops: lay[l.index].uv = (lay[l.index].uv.x * 4.6, max(.001, skirt.data.vertices[l.vertex_index].co.z - .026))
    elif saree:
        skirt, along = lap(p, silk, seat, .97, .85 - .085 - seat - .08, .007); lay = skirt.data.uv_layers[0].data
        for l in skirt.data.loops: lay[l.index].uv = (lay[l.index].uv.x * 4.6, max(.001, along[-1] - lay[l.index].uv.y * .155))
    else:
        pale = mat("salwar " + border, border, .8, sheen=.3, weave=.25); legs(p, pale, .9, .85); loft("hips", [(.78, .1, .08, .09, .01), (.81, .15, .11, .115, .006), (.95, .15, .105, .11, 0)], pale, p.root, 96, 24)
        flow = lambda q, z: max(0, 1.0 - z) * (.03 * math.sin(7 * q + .6) + .012 * math.sin(13 * q + 3 * z))
        if seat is None: skirt = p.wrap = loft("kameez", [(.46, .225, .175, .17, 0), (.465, .228, .178, .173, 0), (.65, .208, .155, .155, 0), (.85, .185, .13, .14, 0), (.98, .15, .108, .11, 0), (1.07, .143, .108, .101, 0), (1.14, .15, .12, .1, 0)], red, p.root, 192, 90, flow, True)
        else: skirt = loft("kameez", [(.82, .182, .125, .142, 0), (.83, .184, .127, .144, 0), (.9, .172, .12, .13, 0), (.98, .15, .108, .11, 0), (1.07, .143, .108, .101, 0), (1.14, .15, .12, .1, 0)], red, p.root, 160, 60); flap(p, red, .185, .85 - .012, .16)
    feet(p, .88, sole)
    if saree:
        low = [(.1, .16, .9), (-.06, .175, .84), (-.19, .07, .76), (-.18, -.07, .7), (-.08, -.13, .82), (.035, -.13, 1.0), (.11, -.12, 1.175), (.15, -.075, 1.315), (.16, .0, 1.365), (.175, .08, 1.31), (.215, .135, 1.1), (.235, .165, .8), (.24, .175, .52)]
        high = [(.1, .12, 1.08), (-.05, .1, 1.1), (-.13, .05, 1.12), (-.145, -.05, 1.15), (-.1, -.11, 1.2), (-.03, -.12, 1.27), (.035, -.085, 1.335), (.075, -.045, 1.375), (.085, .01, 1.39), (.08, .08, 1.34), (.07, .13, 1.1), (.06, .175, .8), (.06, .185, .52)]
        if seat is not None:
            low[:5] = [(.1, .15, .96), (-.06, .16, .95), (-.17, .07, .94), (-.165, -.07, .955), (-.08, -.125, .985)]; low[11:] = [(.23, .16, .95), (.23, .165, .86)]; high[11:] = [(.06, .165, .95), (.06, .17, .86)]
        cloth("drape", (low, high), silk, p.root, [body, skirt], .011, 190, 44, .0045, 5, .0035)
    else:
        soft = mat(f"orna {border}", border, .7, sheen=.4, weave=.2)
        line = lambda x, w: [(x + w, -.2, .8), (x + w, -.19, .95), (x + w * .8, -.185, 1.08), (x + w * .5, -.17, 1.2), (x + w * .1, -.1, 1.31), (x, -.045, 1.375), (x, .02, 1.385), (x, .09, 1.32), (x + w * .4, .13, 1.18), (x + w, .16, 1.0), (x + w, .19, .82)]
        cloth("orna", (line(.05, 0), line(.135, .03)), soft, p.root, [body, skirt], .012, 120, 30, .008, 4, .0035)
    rest_pose(p)
    return p
