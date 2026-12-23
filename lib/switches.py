"""What Clipper uses for each job: which engine makes the video, which voice speaks, who posts where.

A person changes these in Telegram with /studio. Only the listener writes them (lib/tg.py); Claude can read them.
To add a voice or a trend source, put one file in lib/voices or lib/sources: it shows up in /studio by itself.
"""
import importlib.util, pathlib
import core

HERE = pathlib.Path(__file__).resolve().parent
FILE = "switches.json"
ONOFF = {"on": "On", "off": "Off"}
VIDEO = {"claude": "Claude animations", "pictures": "Free pictures and cards", "mixed": "Animations, pictures and AI clips"}
SCENES = {"claude": {"design", "card"}, "pictures": {"file", "card"}, "mixed": {"design", "file", "card"}}
POSTERS = {"youtube": {"buffer": "Buffer", "youtube": "YouTube direct", "off": "Off"}, "instagram": {"buffer": "Buffer", "off": "Off"},
           "facebook": {"buffer": "Buffer", "meta": "Meta Business Suite", "off": "Off"}}
_LOADED = {}


def plugins(kind: str) -> dict:
    """Every file in lib/<kind>, by name. Files starting with _ are left out."""
    if kind not in _LOADED:
        out = {}
        for f in sorted((HERE / kind).glob("[a-z]*.py")):
            spec = importlib.util.spec_from_file_location(f"clipper_{kind}_{f.stem}", f)
            out[f.stem] = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(out[f.stem])
        _LOADED[kind] = out
    return _LOADED[kind]


def all_() -> dict:
    """Every switch: {key: {label, options, default}}."""
    import styles
    out = {"style": {"label": "🎨 Style of new videos", "options": styles.options(), "default": styles.FIRST},
           "video": {"label": "🎬 Flat cartoon uses", "options": VIDEO, "default": "claude"},
           "voice": {"label": "🎙 Voice", "options": {k: m.NAME for k, m in plugins("voices").items()}, "default": "elevenlabs"}}
    for p, who in POSTERS.items():
        out[p] = {"label": f"📤 {p.capitalize()}", "options": who, "default": "buffer"}
    out["planner"] = {"label": "🧭 Creative planner", "options": ONOFF, "default": "on"}
    out["plan_ok"] = {"label": "✋ Approve plans too", "options": ONOFF, "default": "off"}
    for k, m in plugins("sources").items():
        out[f"src_{k}"] = {"label": f"📈 {m.NAME}", "options": ONOFF, "default": "on"}
    return out


def get(key: str) -> str:
    s, v = all_()[key], core.load(FILE).get(key)
    return v if v in s["options"] else s["default"]


def choose(key: str, value: str) -> None:
    """Only for the listener, after a listed person tapped."""
    s = all_().get(key)
    if not s or value not in s["options"]:
        raise core.Problem("that is not a choice")
    with core.change(FILE) as d:
        d[key] = value


def voice():
    return plugins("voices")[get("voice")]


def sources() -> dict:
    return {k: m for k, m in plugins("sources").items() if get(f"src_{k}") == "on"}


def warning(key: str) -> str:
    """Why the current choice cannot work yet, or ''."""
    if key == "voice":
        why = [voice().problem(lang) for lang in core.LANGS]
        return why[0] if all(why) else ""
    if key.startswith("src_") and get(key) == "on":
        return plugins("sources")[key[4:]].problem()
    if key == "youtube" and get(key) == "youtube" and not core.secret("youtube-upload"):
        return "YouTube is not connected; run .venv/bin/python scripts/youtube_signin.py"
    if key == "facebook" and get(key) == "meta" and not (core.setting("META_PAGE_ID") and core.secret("meta")):
        return "Meta needs META_PAGE_ID in clipper.env and the key (bash scripts/secret.sh meta)"
    return ""


def now() -> dict:
    return {k: {"choice": get(k), "name": s["options"][get(k)]} for k, s in all_().items()}
