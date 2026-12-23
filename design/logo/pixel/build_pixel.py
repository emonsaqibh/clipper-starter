"""Clipper logo, pixel-screen version. Every pixel is drawn; light falls off per pixel around the lit ones."""
import math, os, shutil, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE)); sys.dont_write_bytecode = True
from build import srect, lin, rad, filt, inner, shot, resize, TILE, SQUARE

# 3-wide bar, 3 gap, stepped play button; blocks are counted from the centre
BLOCKS = {(c, r) for c in (-5, -4, -3) for r in range(-4, 5)} | {(1 + i, r) for i in range(5) for r in range(-(4 - i), 5 - i)}

def mix(a, b, t):
    a, b = [int(a[i:i+2], 16) for i in (1, 3, 5)], [int(b[i:i+2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x+(y-x)*t):02x}" for x, y in zip(a, b))

def pixel_logo(sub=1, shape=TILE, edge=True, block=37, gap=.15, scale=1.0):
    """sub: screen pixels per block side (1 chunky, 2 fine)."""
    p = block/sub; size = p*(1-gap); rx = size*.2
    lit, dark = [], []
    n = int(420/p) + 1
    for j in range(-n, n+1):
        for i in range(-n, n+1):
            # sub=1: a pixel sits on the centre; sub=2: the centre block is split in two
            x = 512 + (i*p if sub == 1 else (i + .5)*p - block/2)
            y = 512 + (j*p if sub == 1 else (j + .5)*p - block/2)
            bx, by = (x - 512)/block, (y - 512)/block
            b = (math.floor(bx + .5), math.floor(by + .5))
            if abs(x-512) > 415 or abs(y-512) > 395: continue
            rect = f'<rect x="{x-size/2:.1f}" y="{y-size/2:.1f}" width="{size:.1f}" height="{size:.1f}" rx="{rx:.1f}" '
            if b in BLOCKS:
                lit.append(rect + f'fill="{mix("#FFF3C0", "#FFBC25", min(1, max(0, (by+4.5)/9)))}"/>')
            else:
                d = min(math.hypot(max(0, abs(bx-c)-.5), max(0, abs(by-r)-.5)) for c, r in BLOCKS)
                spill = .34*math.exp(-d/.95)
                base = .62 - .2*(by+10)/20
                dark.append(rect + f'fill="{mix("#2A3443", "#FFB52A", spill)}" opacity="{min(1, base + spill):.2f}"/>')
    lit, dark = "".join(lit), "".join(dark)
    screen = srect(112, 132, 800, 760, 235, 2.4)
    defs = (lin("bg", (0, "#FFE38A", 1), (.5, "#FFC83D", 1), (1, "#F79A12", 1))
        + rad("vig", .5, .48, .62, (0, "#05070A", 0), (.6, "#05070A", .12), (1, "#05070A", .8))
        + filt("shell", inner((0, -22, 24, "#C95F00", .55), (0, 8, 8, "#FFF3C4", .6)))
        + filt("in", inner((0, 14, 16, "#000", .75), (0, -5, 4, "#8A97AB", .4)))
        + filt("lip", '<feDropShadow dx="0" dy="8" stdDeviation="5" flood-color="#FFF1BE" flood-opacity=".8"/>')
        + '<filter id="g1" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="11"/></filter>'
        + '<filter id="g2" x="-100%" y="-100%" width="300%" height="300%"><feGaussianBlur stdDeviation="48"/></filter>'
        + f'<clipPath id="scr"><path d="{screen}"/></clipPath><g id="lit">{lit}</g>')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1024 1024" width="1024" height="1024"><defs>{defs}</defs>'
        f'<path d="{shape}" fill="url(#bg)"' + (' filter="url(#shell)"' if edge else '') + '/>'
        f'<g transform="translate({512*(1-scale):.2f} {512*(1-scale):.2f}) scale({scale})"><path d="{screen}" fill="#080B10" filter="url(#lip)"/>'
        f'<g filter="url(#in)"><g clip-path="url(#scr)"><path d="{screen}" fill="#080B10"/>{dark}<path d="{screen}" fill="url(#vig)"/>'
        f'<use href="#lit" filter="url(#g2)" opacity=".42"/><use href="#lit" filter="url(#g1)" opacity=".6"/><use href="#lit"/></g></g></g></svg>')

# Small sizes, each drawn on its own device-pixel grid:
# size -> (device px per block, gap in device px, bar columns, gap columns, height of each play column in blocks)
SMALL = {64: (4, 1, 2, 2, (7, 5, 3, 1)), 48: (4, 1, 2, 1, (5, 3, 1)), 32: (2, 0, 2, 2, (7, 5, 3, 1)), 16: (1, 0, 2, 1, (6, 4, 2))}

def small_logo(px):
    u = 1024/px; cell, gap, bar, space, play = SMALL[px]
    rows, cols = play[0], bar + space + len(play)
    x0, y0 = (px - cols*cell)//2, (px - rows*cell)//2
    heights = [rows]*bar + [0]*space + list(play)
    rects = ""
    for c, h in enumerate(heights):
        for r in range((rows - h)//2, (rows - h)//2 + h):
            rects += (f'<rect x="{(x0+c*cell)*u:.2f}" y="{(y0+r*cell)*u:.2f}" width="{(cell-gap)*u:.2f}" height="{(cell-gap)*u:.2f}" '
                      f'fill="{mix("#FFF0B5", "#FFBF2E", r/(rows-1))}"/>')
    m = round(px*.1)  # frame width in whole device pixels
    screen = srect(m*u, m*u, 1024-2*m*u, 1024-2*m*u, 235, 2.4)
    defs = (lin("bg", (0, "#FFE38A", 1), (.5, "#FFC83D", 1), (1, "#F79A12", 1))
        + lin("glass", (0, "#1B222D", 1), (1, "#090C11", 1))
        + '<filter id="g" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="34"/></filter>')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1024 1024" width="1024" height="1024"><defs>{defs}</defs>'
        f'<path d="{TILE}" fill="url(#bg)"/><path d="{screen}" fill="url(#glass)"/><g filter="url(#g)" opacity=".45">{rects}</g>'
        f'<g shape-rendering="crispEdges">{rects}</g></svg>')

def adaptive_logo():
    """One SVG for web pages and browser tabs: shows the 64, 32 or 16 px drawing to suit the size it is displayed at."""
    parts = ""
    for px in (64, 32, 16):
        body = small_logo(px).split(">", 1)[1].rsplit("</svg>", 1)[0]
        for i in ("bg", "glass", "g"):
            body = body.replace(f'id="{i}"', f'id="{i}{px}"').replace(f"url(#{i})", f"url(#{i}{px})")
        if px == 64: body = body.replace(' shape-rendering="crispEdges"', "")  # even gaps at sizes like 30 px
        parts += f'<g class="s{px}">{body}</g>'
    # by size only: an SVG used as an image is not told the screen's pixel density
    css = (".s32,.s16{display:none}@media (max-width:28px){.s64{display:none}.s32{display:inline}}"
           "@media (max-width:18px){.s32{display:none}.s16{display:inline}}")
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1024 1024"><style>{css}</style>{parts}</svg>'

def write(name, svg):
    path = os.path.join(HERE, name + ".svg")
    with open(path, "w") as f: f.write(svg)
    return path

def main():
    png = os.path.join(HERE, "png"); os.makedirs(png, exist_ok=True)
    out = lambda name: os.path.join(png, name)
    shot(write("clipper-pixel", pixel_logo()), os.path.join(HERE, "clipper-pixel.png"), False)
    shot(write("clipper-pixel-fine", pixel_logo(2)), os.path.join(HERE, "clipper-pixel-fine.png"), False)
    write("clipper-pixel-web", adaptive_logo())
    with tempfile.TemporaryDirectory() as tmp:
        for px in (1024, 512, 256, 192, 180, 128):
            resize(os.path.join(HERE, "clipper-pixel.png"), px, out(f"icon-{px}.png"))
        for px in SMALL:
            svg = small_logo(px); write(f"clipper-pixel-{px}", svg)
            # shoot at the real size: no resampling, so every block lands on whole device pixels
            t = os.path.join(tmp, f"{px}.svg")
            with open(t, "w") as f: f.write(svg.replace('width="1024" height="1024">', f'width="{px}" height="{px}">', 1))
            shot(t, out(f"icon-{px}.png"), False, px)
        sq, av = os.path.join(tmp, "sq.png"), os.path.join(tmp, "av.png")
        shot(write("clipper-pixel-square", pixel_logo(shape=SQUARE, edge=False)), sq, True)
        shot(write("clipper-pixel-avatar", pixel_logo(shape=SQUARE, edge=False, block=46, scale=.84)), av, True)
        resize(sq, 1024, out("ios-app-icon-1024.png")); resize(av, 640, out("avatar-640.png"))
        iconset = os.path.join(tmp, "Clipper.iconset"); os.makedirs(iconset)
        for pt in (16, 32, 128, 256, 512):
            for px, tag in ((pt, ""), (pt*2, "@2x")):
                shutil.copy(out(f"icon-{px}.png"), f"{iconset}/icon_{pt}x{pt}{tag}.png")
        subprocess.run(["iconutil", "-c", "icns", iconset, "-o", os.path.join(HERE, "Clipper.icns")], check=True)

if __name__ == "__main__":
    main()
