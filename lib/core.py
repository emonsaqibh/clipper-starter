"""Clipper's shared rules: settings, saved state, videos, approvals and money. Standard library only.

Every connector, the guard and the Telegram listener use this one file, so a rule is written once.
The two approvals are the heart of it:
- script approval = a listed person tapped Approve on exactly this script (its fingerprint);
- video approval  = a listed person tapped Approve on exactly this video file, script and post text.
Change anything afterwards and the fingerprint no longer matches, so the approval stops counting.
Approvals are written only for a person's tap in Telegram (scripts/telegram-listen.py) or click in the Studio (scripts/studio_desk.py,
used by the dashboard and the live site). Claude has no tool for it.
"""
import contextlib, datetime, fcntl, hashlib, json, os, pathlib, re, subprocess, urllib.parse
from zoneinfo import ZoneInfo

ROOT = pathlib.Path(os.environ.get("CLIPPER_ROOT") or pathlib.Path(__file__).resolve().parents[1])
STATE, VIDEOS, OUT = ROOT / "state", ROOT / "videos", ROOT / "out"
DRY = OUT / "dry_run"
TZ = ZoneInfo("Asia/Dhaka")
LANGS = {"bn": "Bangla", "en": "English"}
PLATFORMS = ("youtube", "facebook", "instagram")
# The most hashtags a post may have. Instagram takes 5 and always gets exactly 5. YouTube ignores all of them above 60
# (support.google.com/youtube/answer/6390658). Facebook publishes no limit; 30 is the number commonly given for it.
HASHTAGS = {"youtube": 60, "facebook": 30, "instagram": 5}
YOUTUBE_BYTES = 4700        # YouTube takes a description of 5,000 bytes (a Bangla letter is 3); the rest is for picture credits
VID = re.compile(r"^CL-\d{4}$")
MONITOR = "clipper-monitor"             # who approved, when it was a click in the Studio


class Problem(Exception):
    """An expected failure, with a message that says what to do."""


# ---------------------------------------------------------------- settings
def settings() -> dict:
    out = {}
    f = ROOT / "clipper.env"
    if f.exists():
        for line in f.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                out[k.strip()] = re.split(r"(?:^|\s)#", v, maxsplit=1)[0].strip()
    return out


def setting(key: str, default: str = "") -> str:
    return settings().get(key) or default


def number(key: str, default: float = 0) -> float:
    """A number setting. Anything unreadable counts as 0, so a typo never unlocks spending."""
    raw = setting(key, str(default))
    try:
        n = float(raw)
    except ValueError:
        return 0.0
    return n if n == n and 0 <= n < 1e9 else 0.0


def items(key: str) -> list:
    return [x.strip() for x in setting(key).split(",") if x.strip()]


def dry() -> bool:
    return setting("CLIPPER_DRY_RUN", "1") != "0"


def paused() -> bool:
    return (ROOT / "PAUSED").exists()


def secret(name: str) -> str:
    """A password or key from the macOS Keychain (service clipper-<name>). '' when it is not saved."""
    try:
        r = subprocess.run(["/usr/bin/security", "find-generic-password", "-s", f"clipper-{name}", "-a", "clipper", "-w"],
                           capture_output=True, text=True, timeout=20)
    except Exception:
        return ""
    return r.stdout.strip() if r.returncode == 0 else ""


# ---------------------------------------------------------------- time (12-hour clock for people)
def now() -> datetime.datetime:
    return datetime.datetime.now(TZ)


def stamp() -> str:
    return now().isoformat(timespec="seconds")


def nice(t) -> str:
    if isinstance(t, str):
        t = datetime.datetime.fromisoformat(t.replace("Z", "+00:00"))
    if t.tzinfo is None:
        t = t.replace(tzinfo=TZ)
    t = t.astimezone(TZ)
    return f"{t:%a} {t.day} {t:%b}, {t.hour % 12 or 12}:{t:%M} {'AM' if t.hour < 12 else 'PM'}"


# ---------------------------------------------------------------- saved state
def load(name: str) -> dict:
    f = STATE / name
    if not f.exists():
        return {}
    try:
        return json.loads(f.read_text(encoding="utf-8"))
    except ValueError:
        raise Problem(f"state/{name} is damaged; a person must look at it before Clipper carries on")


def write_json(path: pathlib.Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, path)


@contextlib.contextmanager
def change(name: str):
    """Read, change and save one state file while no other Clipper process can."""
    STATE.mkdir(parents=True, exist_ok=True)
    with (STATE / f".{name}.lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        data = load(name)
        yield data
        write_json(STATE / name, data)


def note_dry(kind: str, data: dict) -> None:
    DRY.mkdir(parents=True, exist_ok=True)
    with (DRY / f"{now():%Y-%m-%d}-{kind}.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps({"at": stamp(), **data}, ensure_ascii=False) + "\n")


# ---------------------------------------------------------------- videos
def folder(video_id: str) -> pathlib.Path:
    if not VID.match(video_id or ""):
        raise Problem(f"{video_id!r} is not a video ID (they look like CL-0001)")
    d = VIDEOS / video_id
    if not d.is_dir():
        raise Problem(f"there is no video {video_id}")
    return d


def read(video_id: str, name: str) -> dict:
    f = folder(video_id) / name
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}


def sha(data) -> str:
    if not isinstance(data, bytes):
        data = json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(data).hexdigest()


def file_sha(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for part in iter(lambda: f.read(1 << 20), b""):
            h.update(part)
    return h.hexdigest()


def script_print(video_id: str) -> str:
    s = read(video_id, "script.json")
    if not s:
        raise Problem(f"{video_id} has no script yet")
    return sha(s)


def video_file(video_id: str, draft: bool = False) -> pathlib.Path:
    return folder(video_id) / ("draft.mp4" if draft else "final.mp4")


def video_print(video_id: str, draft: bool = False) -> str:
    f = video_file(video_id, draft)
    if not f.exists():
        raise Problem(f"{video_id} has no {'draft' if draft else 'finished'} video yet")
    texts = {p: post_text(video_id, p) for p in platforms()}
    return sha({"video": file_sha(f), "script": script_print(video_id), "posts": texts, "title": post_title(video_id)})


def held(video_id: str) -> list:
    """Platforms a person took this video off. It does not go out there until a person says so."""
    return [p for p in read(video_id, "video.json").get("hold") or [] if p in PLATFORMS]


def platforms() -> list:
    import switches
    return [p for p in (x.lower() for x in items("CLIPPER_PLATFORMS")) if p in PLATFORMS and switches.get(p) != "off"]


# ---------------------------------------------------------------- the plan (made before the script)
def plan_problems(p: dict) -> list:
    bad = [f"{k} is missing" for k in ("format", "hook", "look", "why") if not str(p.get(k) or "").strip()]
    if not isinstance(p.get("seconds"), int) or not 15 <= p["seconds"] <= 90:
        return bad + ["seconds must be 15 to 90"]
    beats = p.get("beats")
    if not isinstance(beats, list) or not 2 <= len(beats) <= 12:
        return bad + ["beats must be a list of 2 to 12 parts: {what, seconds}"]
    try:
        total = sum(float(b["seconds"]) for b in beats if str(b["what"]).strip())
    except (KeyError, TypeError, ValueError):
        return bad + ["every beat needs what and seconds"]
    if abs(total - p["seconds"]) > 0.15 * p["seconds"]:
        bad.append(f"the beats add up to {total:.0f} seconds, not {p['seconds']}")
    return bad


def plan_print(video_id: str) -> str:
    p = read(video_id, "plan.json")
    if not p:
        raise Problem(f"{video_id} has no plan yet")
    return sha(p)


def wanted_seconds(video_id: str) -> float:
    """The length this video should have: its plan, else its group, else the general setting."""
    import groups
    return read(video_id, "plan.json").get("seconds") or groups.of(video_id).get("seconds") or number("CLIPPER_SECONDS", 45)


# ---------------------------------------------------------------- script rules
def hashtag(t) -> str:
    return re.sub(r"[\s#]+", "", str(t))


LINK = r"(?:https?://|www\.)[^\s;,)]+|\b[a-z0-9-]+(?:\.[a-z0-9-]+)*\.[a-z]{2,}/[^\s;,)]*"
SOURCES = r"^\W*(?:তথ্যসূত্র|সূত্র|তথ্যের উৎস|উৎস|মূল গবেষণা|sources?|references?)\s*[:ঃ：–—-]"
AI = r"(?:\bAI|এআই|artificial intelligence|কৃত্রিম বুদ্ধিমত্তা)"
MADE = r"(?:made|created|generated|produced)"
AI_LINE = (rf"^\W*{MADE}\b[^.\n]{{0,25}}{AI}", rf"\b(?:video|reel|clip|short|content|voice|pictures?|images?|visuals?)\b[^.\n]{{0,30}}\b{MADE}\b[^.\n]{{0,25}}{AI}",
           rf"(?:^\W*|ভিডিও[^।\n]{{0,25}}){AI}[^।\n]{{0,25}}(?:তৈরি|বানানো|নির্মিত)")


def caption_problems(p: dict) -> list:
    """A caption has no links, no list of sources and no line about AI. The sources stay in the fact check."""
    bad = []
    for k in ("title", "description"):
        text = str(p.get(k) or "")
        if re.search(LINK, text, re.I):
            bad.append(f"post.{k} has a link; captions never have links")
        if re.search(SOURCES, text, re.I | re.M):
            bad.append(f"post.{k} lists its sources; they belong in the fact check, not in the caption")
        if any(re.search(x, text, re.I | re.M) for x in AI_LINE):
            bad.append(f"post.{k} says the video was made with AI; take that out")
    return bad


def hashtag_line(tags) -> str:
    return " ".join("#" + hashtag(t) for t in tags or [] if hashtag(t))


def hashtag_problems(p: dict) -> list:
    """Instagram: exactly 5, each with the research that chose it. The others: their own list, up to what the platform takes."""
    tags = p.get("hashtags")
    if not isinstance(tags, dict) or any(not isinstance(tags.get(x), list) for x in PLATFORMS):
        return ["post.hashtags must be {youtube: [...], facebook: [...], instagram: [...]}, a researched list for each platform"]
    bad = []
    for x, most in HASHTAGS.items():
        mine = [hashtag(t).lower() for t in tags[x]]
        if "" in mine or len(set(mine)) != len(mine):
            bad.append(f"post.hashtags.{x} has an empty hashtag or the same one twice")
        if x == "instagram" and len(mine) != most:
            bad.append(f"post.hashtags.instagram must have exactly {most}, not {len(mine)}")
        elif not 1 <= len(mine) <= most:
            bad.append(f"post.hashtags.{x} must have 1 to {most}, not {len(mine)}")
    found = p.get("hashtag_research")
    proven = {hashtag(r.get("tag")).lower() for r in (found if isinstance(found, list) else []) if isinstance(r, dict)
              and str(r.get("what") or "").strip() and str(r.get("url") or "").startswith("https://")}
    none = [hashtag(t) for t in tags["instagram"] if hashtag(t).lower() not in proven]
    if none:
        bad.append("post.hashtag_research needs {tag, what, url} (what a source showed, https link) for: " + ", ".join(none))
    size = len(f"{str(p.get('description') or '').strip()}\n\n{hashtag_line(tags['youtube'])}".encode())
    if size > YOUTUBE_BYTES:
        bad.append(f"description and YouTube hashtags are {size} bytes together, {YOUTUBE_BYTES} at most; use fewer YouTube hashtags or a shorter description")
    return bad


def script_problems(s: dict) -> list:
    """What is missing or wrong in a script, in plain words. Empty = complete."""
    bad = []
    if not str(s.get("title") or "").strip():
        bad.append("title is missing")
    for k in ("voice_language", "caption_language"):
        if s.get(k) not in LANGS:
            bad.append(f"{k} must be bn or en")
    scenes = s.get("scenes")
    if not isinstance(scenes, list) or not 2 <= len(scenes) <= 20:
        return bad + ["scenes must be a list of 2 to 20 scenes"]
    for i, sc in enumerate(scenes, 1):
        if not isinstance(sc, dict):
            bad.append(f"scene {i} is not an object")
            continue
        if not str(sc.get("voice") or "").strip():
            bad.append(f"scene {i} has no voice text")
        if len(str(sc.get("voice") or "")) > 600:
            bad.append(f"scene {i} is too long (600 characters at most); split it")
        if s.get("voice_language") != s.get("caption_language") and not str(sc.get("caption") or "").strip():
            bad.append(f"scene {i} needs a caption in {LANGS.get(s.get('caption_language'), 'the caption language')}")
        if not str(sc.get("shot") or "").strip():
            bad.append(f"scene {i} has no shot (what we see)")
        if len(str(sc.get("screen") or "")) > 400:
            bad.append(f"scene {i} has too many words on screen (400 characters at most)")
    p = s.get("post")
    if not isinstance(p, dict):
        return bad + ["post is missing (title, description, hashtags)"]
    if not 5 <= len(str(p.get("title") or "")) <= 100:
        bad.append("post.title must be 5 to 100 characters")
    if not str(p.get("description") or "").strip():
        bad.append("post.description is missing")
    return bad + caption_problems(p) + hashtag_problems(p)


def site(url: str) -> str:
    host = (urllib.parse.urlparse(str(url)).hostname or "").lower()
    parts = host.split(".")
    n = 3 if len(parts) >= 3 and len(parts[-1]) == 2 and parts[-2] in ("com", "co", "org", "net", "gov", "ac", "edu") else 2
    return ".".join(parts[-n:])


def fact_problems(video_id: str) -> list:
    """Why this script's facts are not ready. Empty = every claim is backed by sources."""
    facts, script = read(video_id, "facts.json"), read(video_id, "script.json")
    if not facts:
        return ["the facts have not been checked yet"]
    if facts.get("script") != script_print(video_id):
        return ["the script changed after the fact check; check it again"]
    bad = []
    missing = sorted(set(range(1, len(script["scenes"]) + 1)) - set(facts.get("scenes_checked") or []))
    if missing:
        bad.append(f"scenes not checked: {', '.join(map(str, missing))}")
    need = max(1, int(number("CLIPPER_MIN_SOURCES", 2)))
    for i, c in enumerate(facts.get("claims") or [], 1):
        name = f"claim {i} ({str(c.get('claim'))[:60]})"
        if c.get("verdict") != "supported":
            bad.append(f"{name} is {c.get('verdict') or 'not judged'}")
            continue
        good = [x for x in c.get("sources") or [] if str(x.get("url", "")).startswith("https://") and x.get("says")]
        if len({site(x["url"]) for x in good}) < (1 if any(x.get("primary") for x in good) else need):
            bad.append(f"{name} needs {need} different websites, or one primary source")
    return bad


# ---------------------------------------------------------------- post text (built here, never typed at posting time)
def credits(video_id: str) -> list:
    out = []
    used = {sc.get("file") for sc in read(video_id, "storyboard.json").get("scenes") or []}
    for name, m in read(video_id, "media.json").items():
        if name in used and m.get("credit") and m["credit"] not in out:
            out.append(m["credit"])
    return out


def post_title(video_id: str) -> str:
    return str(read(video_id, "script.json").get("post", {}).get("title") or "").strip()


def post_text(video_id: str, platform: str = "") -> str:
    """The text one platform gets. Without a platform: what a person reads before approving, with the hashtags of every platform."""
    p = read(video_id, "script.json").get("post") or {}
    parts = [str(p.get("description") or "").strip()]
    tags = p.get("hashtags") or {}
    if isinstance(tags, list):              # a script from before each platform had its own
        tags = {x: tags for x in PLATFORMS}
    for x in [platform] if platform else platforms():
        line = hashtag_line(tags.get(x))
        if line:
            parts.append(line if platform else f"On {x}: {line}")
    c = [re.sub(rf"[\s,;:]*(?:{LINK})", "", x, flags=re.I) for x in credits(video_id)]
    if c:
        parts.append("Pictures: " + "; ".join(c))
    return "\n\n".join(parts)


# ---------------------------------------------------------------- approvals
def approval(video_id: str, stage: str) -> dict:
    return (load("approvals.json").get(video_id) or {}).get(stage) or {}


def approval_problem(video_id: str, stage: str) -> str:
    """'' when a listed person approved exactly what is there now, otherwise why not."""
    if is_dropped(video_id):
        return f"{video_id} was dropped"
    a = approval(video_id, stage)
    if not a:
        return f"the {stage} of {video_id} has not been approved yet"
    if a.get("by_id") != MONITOR and str(a.get("by_id")) not in items("TELEGRAM_APPROVER_IDS"):
        return f"the {stage} approval came from someone who is no longer an approver"
    try:
        current = {"plan": plan_print, "script": script_print, "video": video_print}[stage](video_id)
    except Problem as e:
        return str(e)
    if a.get("print") != current:
        return f"the {stage} of {video_id} changed after it was approved; ask for approval again"
    return ""


def is_dropped(video_id: str) -> bool:
    return bool(load("dropped.json").get(video_id))


def ready_to_post(video_id: str) -> str:
    """'' when both approvals stand and the facts still hold, otherwise why not."""
    return approval_problem(video_id, "script") or "; ".join(script_problems(read(video_id, "script.json")) + fact_problems(video_id)) or approval_problem(video_id, "video")


# ---------------------------------------------------------------- money
def spent(month: str = "") -> float:
    return float((load("spend.json").get(month or f"{now():%Y-%m}") or {}).get("usd", 0))


def reserve(usd: float, what: str) -> None:
    """Take money from this month's budget before it is spent. Refuses when it does not fit."""
    cap, month = number("CLIPPER_MONTHLY_USD"), f"{now():%Y-%m}"
    with change("spend.json") as d:
        m = d.setdefault(month, {"usd": 0, "items": []})
        if m["usd"] + usd > cap + 1e-9:
            raise Problem(f"this costs about ${usd:.2f}, and ${max(0, cap - m['usd']):.2f} of the ${cap:.2f} "
                          "monthly budget is left (CLIPPER_MONTHLY_USD in clipper.env)")
        m["usd"] = round(m["usd"] + usd, 4)
        m["items"].append({"at": stamp(), "usd": round(usd, 4), "what": what})


# ---------------------------------------------------------------- where every video stands
def where(video_id: str) -> dict:
    """The stage of one video and who acts next. Worked out from the files, so it is never out of date."""
    s = read(video_id, "script.json")
    info = read(video_id, "video.json")
    base = {"id": video_id, "title": s.get("title") or info.get("title", ""), "voice": info.get("voice_language"),
            "captions": info.get("caption_language")}
    asked = load("asked.json").get(video_id) or {}
    posts = load("posts.json").get(video_id) or {}

    def at(stage, nxt, who):
        return {**base, "stage": stage, "next": nxt, "who": who}

    if is_dropped(video_id):
        live = [p for p, v in posts.items() if v.get("state") == "scheduled" and v.get("due_at", "") > stamp()]
        by_hand = {"meta": "Meta Business Suite, Planner", "youtube": "YouTube Studio, Content"}
        ours = [p for p in live if posts[p].get("by") not in by_hand]
        if ours:
            return at("dropped", f"cancel it in Buffer: {', '.join(ours)}", "clipper")
        where_ = sorted({by_hand[posts[p]["by"]] for p in live})
        return at("dropped", f"delete it in {' and in '.join(where_)}" if live else "nothing", "person" if live else "")
    if posts and all(v.get("state") == "scheduled" for v in posts.values()) and set(platforms()) <= {*posts, *held(video_id)}:
        return {**at("scheduled", "nothing", ""), "posts": {k: nice(v["due_at"]) for k, v in posts.items()}}
    if not s:
        import switches
        if switches.get("planner") == "on":
            if not read(video_id, "plan.json"):
                return at("picked", "plan the video", "clipper")
            if switches.get("plan_ok") == "on" and approval_problem(video_id, "plan"):
                if asked.get("plan", {}).get("print") == plan_print(video_id):
                    return at("picked", "approve the plan", "person")
                return at("picked", "ask for approval of the plan", "clipper")
        return at("picked", "write the script", "clipper")
    wrong = script_problems(s)
    if wrong:
        return {**at("script", "correct the script", "clipper"), "open": wrong}
    facts = fact_problems(video_id)
    if facts:
        return {**at("script", "check the facts, or correct the script", "clipper"), "open": facts}
    if approval_problem(video_id, "script"):
        if asked.get("script", {}).get("print") == script_print(video_id):
            return at("script sent", "approve the script", "person")
        return at("script ready", "ask for approval of the script", "clipper")
    import styled, styles
    now_ = styled.filming(video_id)
    if now_:
        return at("script approved", *now_)
    if not video_file(video_id).exists() or read(video_id, "render.json").get("script") != script_print(video_id) or styles.outdated(video_id):
        return at("script approved", "make the video", "clipper")
    if approval_problem(video_id, "video"):
        if asked.get("video", {}).get("print") == video_print(video_id):
            return at("video sent", "approve the video", "person")
        return at("video ready", "check the video, then ask for approval", "clipper")
    left = [p for p in platforms() if p not in posts and p not in held(video_id)]
    if not left:
        return at("approved", "choose when it goes out: it is off every platform", "person")
    return at("approved", f"schedule on {', '.join(left)}", "clipper")


def all_videos() -> list:
    return [where(d.name) for d in sorted(VIDEOS.glob("CL-*")) if VID.match(d.name)]
