"""Puts the live site together in out/live-site: the dashboard's own page, the web copy's additions and the functions."""
import pathlib
import shutil

WEB = pathlib.Path(__file__).resolve().parent
PAGE, SITE = WEB.parent / "dashboard" / "public", WEB.parent / "out" / "live-site"
# the same page away from the Mac: words about a window or a terminal there would be wrong. A sentence that changed is simply left.
AWAY, PASSWORD = "Your Mac did not answer. Is it on and awake?", "Other changes ask for your password, so Claude cannot make them."
WORDS = {"Press <b>Save</b> in the window that opened on this Mac": "Sending it to your Mac",
         "Look for the window on this Mac and press Save.": "Sending it to your Mac…",
         "Other changes wait for your yes in a window on this Mac, so Claude cannot make them.": PASSWORD,
         "The dashboard is not running. Start it again in your terminal.": AWAY,
         "The dashboard is not answering. Is it still running in your terminal?":
         "Nothing from your Mac yet. Is it on, and is control on? On the Mac: bash scripts/live.sh control on",
         "Restart the dashboard once to use this page: press Control-C in its terminal, then start it again.":
         "Your Mac did not answer. Is it on, and is control on? On the Mac: bash scripts/live.sh control on"}


def build(site=SITE):
    public = site / "public"
    for d in (public, site / "api"):
        shutil.rmtree(d, ignore_errors=True)
    shutil.copytree(PAGE, public, ignore=shutil.ignore_patterns(".*"))
    for f in ("live.js", "after.js", "live.css", "login.html"):
        shutil.copy2(WEB / "page" / f, public / f)
    shutil.copytree(WEB / "api", site / "api")
    for f in ("lib.js", "package.json", "vercel.json"):
        shutil.copy2(WEB / f, site / f)
    html = (public / "index.html").read_text(encoding="utf-8")
    for was, now in (('<script src="app.js"></script>', '<script src="live.js"></script>\n<script src="app.js"></script>\n<script src="after.js"></script>'),
                     ('<link rel="stylesheet" href="app.css">', '<link rel="stylesheet" href="app.css">\n<link rel="stylesheet" href="live.css">')):
        if html.count(was) != 1:
            raise SystemExit(f"dashboard/public/index.html changed: {was} is not there once, so web/build.py must be updated")
        html = html.replace(was, now)
    (public / "index.html").write_text(html, encoding="utf-8")
    app = (public / "app.js").read_text(encoding="utf-8")
    for was, now in WORDS.items():
        app = app.replace(was, now)
    (public / "app.js").write_text(app, encoding="utf-8")
    return site


if __name__ == "__main__":
    print(build())
