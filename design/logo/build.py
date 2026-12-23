"""Clipper logo ("Screen"): writes the SVG masters and every exported size. macOS, needs Google Chrome."""
import math, os, shutil, subprocess, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"

def srect(x, y, w, h, r, n=2.6, steps=40):
    """Rectangle with smooth, continuous-curvature corners."""
    pts = []
    for cx, cy, q in ((x+w-r, y+h-r, 0), (x+r, y+h-r, 1), (x+r, y+r, 2), (x+w-r, y+r, 3)):
        for i in range(steps+1):
            t = math.pi/2*(q + i/steps); c, s = math.cos(t), math.sin(t)
            pts.append(f"{cx+r*math.copysign(abs(c)**(2/n), c):.1f} {cy+r*math.copysign(abs(s)**(2/n), s):.1f}")
    return "M" + "L".join(pts) + "Z"

def inner(*layers):
    """Filter body stacking inner shadows/highlights: (dx, dy, blur, colour, opacity)."""
    o, last = "", "SourceGraphic"
    for i, (dx, dy, b, col, op) in enumerate(layers):
        o += (f'<feFlood flood-color="{col}" flood-opacity="{op}"/><feComposite in2="SourceAlpha" operator="out"/>'
              f'<feGaussianBlur stdDeviation="{b}"/><feOffset dx="{dx}" dy="{dy}"/>'
              f'<feComposite in2="SourceAlpha" operator="in" result="s{i}"/>'
              f'<feMerge result="m{i}"><feMergeNode in="{last}"/><feMergeNode in="s{i}"/></feMerge>')
        last = f"m{i}"
    return o

BOX = 'x="-30%" y="-30%" width="160%" height="160%" color-interpolation-filters="sRGB"'
def filt(id, body): return f'<filter id="{id}" {BOX}>{body}</filter>'
def lin(id, *stops, x2=0, y2=1):
    return f'<linearGradient id="{id}" x1="0" y1="0" x2="{x2}" y2="{y2}">' + "".join(
        f'<stop offset="{o}" stop-color="{c}" stop-opacity="{a}"/>' for o, c, a in stops) + '</linearGradient>'
def rad(id, cx, cy, r, *stops):
    return f'<radialGradient id="{id}" cx="{cx}" cy="{cy}" r="{r}">' + "".join(
        f'<stop offset="{o}" stop-color="{c}" stop-opacity="{a}"/>' for o, c, a in stops) + '</radialGradient>'
def pill(cx, cy, w, h, fill): return f'<rect x="{cx-w/2}" y="{cy-h/2}" width="{w}" height="{h}" rx="{w/2}" fill="{fill}"/>'

def wink(cx, cy, h, w, gap, fill):
    """Pill eye + play-button eye, optically centred on cx."""
    tw, r = h*.86, h*.13
    left = cx - (w + gap + tw)/2
    tx = left + w + gap
    return (pill(left + w/2, cy, w, h, fill) +
            f'<path d="M{tx+r:.1f} {cy-h/2+r*1.25:.1f}L{tx+r:.1f} {cy+h/2-r*1.25:.1f}L{tx+tw-r:.1f} {cy}Z" fill="{fill}" '
            f'stroke="{fill}" stroke-width="{2*r:.1f}" stroke-linejoin="round"/>')


TILE = srect(0, 0, 1024, 1024, 285, 2.35)
SQUARE = "M0 0H1024V1024H0Z"

def logo(shape=TILE, scale=1.0, eye=(214, 86, 112), glow=True, edge=True):
    """shape: outer tile; scale: size of the screen; eye: (height, bar width, gap)."""
    w, h = 800*scale, 760*scale
    eyes = wink(512, 512, eye[0]*scale, eye[1]*scale, eye[2]*scale, "url(#eye)")
    top, bot = 512 - eye[0]*scale/2, 512 + eye[0]*scale/2
    defs = (lin("bg", (0, "#FFE38A", 1), (.5, "#FFC83D", 1), (1, "#F79A12", 1))
        + rad("glass", .5, .05, 1.05, (0, "#313C4D", 1), (.55, "#151B24", 1), (1, "#0A0D12", 1))
        + f'<linearGradient id="eye" gradientUnits="userSpaceOnUse" x1="0" y1="{top}" x2="0" y2="{bot}"><stop offset="0" stop-color="#FFF0B5"/><stop offset="1" stop-color="#FFC02E"/></linearGradient>'
        + filt("shell", inner((0, -22, 24, "#C95F00", .55), (0, 8, 8, "#FFF3C4", .6)))
        + filt("in", inner((0, 14, 16, "#000", .7), (0, -5, 4, "#8A97AB", .45)))
        + filt("lip", '<feDropShadow dx="0" dy="8" stdDeviation="5" flood-color="#FFF1BE" flood-opacity=".8"/>')
        + '<filter id="glow" x="-100%" y="-100%" width="300%" height="300%"><feGaussianBlur stdDeviation="30"/></filter>')
    tile = f'<path d="{shape}" fill="url(#bg)"' + (' filter="url(#shell)"/>' if edge else '/>')
    body = (tile + f'<g filter="url(#lip)"><path d="{srect(512-w/2, 512-h/2, w, h, 235*scale, 2.4)}" fill="url(#glass)" filter="url(#in)"/></g>'
            + (f'<g filter="url(#glow)" opacity=".45">{eyes}</g>' if glow else "") + eyes)
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1024 1024" width="1024" height="1024"><defs>{defs}</defs>{body}</svg>'

MASTERS = {
    "clipper-icon": logo(),                                                  # 64 px and up
    "clipper-icon-small": logo(eye=(360, 138, 112), glow=False),             # 48 px and down
    "clipper-square": logo(SQUARE, edge=False),                              # iOS and stores: they round it themselves
    "clipper-avatar": logo(SQUARE, scale=.84, eye=(240, 96, 120), edge=False),  # profile pictures cropped to a circle
}

def shot(svg, png, opaque, size=1024):
    subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", f"--window-size={size},{size}",
        "--default-background-color=" + ("FFFFFFFF" if opaque else "00000000"), f"--screenshot={png}", "file://" + svg],
        check=True, capture_output=True)

def resize(src, px, dst):
    subprocess.run(["sips", "-z", str(px), str(px), src, "--out", dst], check=True, capture_output=True)

def main():
    png = os.path.join(HERE, "png"); os.makedirs(png, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        big = {}
        for name, svg in MASTERS.items():
            path = os.path.join(HERE, name + ".svg")
            with open(path, "w") as f: f.write(svg)
            big[name] = os.path.join(tmp, name + ".png")
            shot(path, big[name], name in ("clipper-square", "clipper-avatar"))
        pick = lambda px: big["clipper-icon" if px >= 64 else "clipper-icon-small"]
        for px in (16, 32, 48, 64, 128, 180, 192, 256, 512, 1024):
            resize(pick(px), px, os.path.join(png, f"icon-{px}.png"))
        resize(big["clipper-square"], 1024, os.path.join(png, "ios-app-icon-1024.png"))
        resize(big["clipper-avatar"], 640, os.path.join(png, "avatar-640.png"))
        iconset = os.path.join(tmp, "Clipper.iconset"); os.makedirs(iconset)
        for pt in (16, 32, 128, 256, 512):
            resize(pick(pt), pt, f"{iconset}/icon_{pt}x{pt}.png")
            resize(pick(pt*2), pt*2, f"{iconset}/icon_{pt}x{pt}@2x.png")
        subprocess.run(["iconutil", "-c", "icns", iconset, "-o", os.path.join(HERE, "Clipper.icns")], check=True)

if __name__ == "__main__":
    main()
