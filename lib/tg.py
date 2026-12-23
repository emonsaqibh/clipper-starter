"""Clipper's Telegram side: sending, and what a tap or a message means. Standard library only.

Sending is used by the telegram connector. `handle` is used only by the listener (scripts/telegram-listen.py): it accepts an
approval only from a listed person, in the right chat, for exactly the version that was sent. `answer` is the same yes from the
Studio (scripts/studio_desk.py), for exactly the version on the page. Both write it down with `_approve`.
"""
import json, mimetypes, os, pathlib, re, sys, urllib.error, urllib.request, uuid
import core, groups, switches
from core import Problem

BASE = os.environ.get("CLIPPER_TELEGRAM_API", "https://api.telegram.org")
MAX_VIDEO = 49 * 1024 * 1024   # Telegram lets a bot send 50 MB
LANG_BUTTONS = {"bb": ("Bangla", "bn", "bn"), "be": ("Bangla, English captions", "bn", "en"), "ee": ("English", "en", "en")}


# ---------------------------------------------------------------- calls to Telegram
def api(method: str, data: dict = None, file: tuple = None, timeout: int = 60) -> dict:
    """One Bot API call. The address holds the bot token, so it never appears in an error."""
    token = core.secret("telegram")
    if not token:
        raise Problem("the Telegram bot token is not saved; run: bash scripts/secret.sh telegram")
    url = f"{BASE}/bot{token}/{method}"
    data = {k: v for k, v in (data or {}).items() if v is not None}
    if file:
        field, path = file
        edge, body = uuid.uuid4().hex, b""
        for k, v in data.items():
            v = v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)
            body += f'--{edge}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
        kind = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        body += (f'--{edge}\r\nContent-Disposition: form-data; name="{field}"; filename="{path.name}"\r\n'
                 f"Content-Type: {kind}\r\n\r\n").encode() + path.read_bytes() + f"\r\n--{edge}--\r\n".encode()
        head = {"Content-Type": f"multipart/form-data; boundary={edge}"}
    else:
        body, head = json.dumps(data, ensure_ascii=False).encode(), {"Content-Type": "application/json"}
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=body, headers=head), timeout=timeout) as r:
            answer = json.load(r)
    except urllib.error.HTTPError as e:
        try:
            why = json.load(e).get("description", "")
        except Exception:
            why = ""
        raise Problem(f"Telegram refused {method} (HTTP {e.code}){': ' + why if why else ''}") from None
    except Exception as e:
        raise Problem(f"cannot reach Telegram ({type(e).__name__})") from None
    if not answer.get("ok"):
        raise Problem(f"Telegram refused {method}: {answer.get('description', 'no reason given')}")
    return answer["result"]


def chat() -> str:
    c = core.setting("TELEGRAM_CHAT_ID")
    if not c:
        raise Problem("TELEGRAM_CHAT_ID is empty in clipper.env (docs/SETUP.md, step 2)")
    return c


def buttons(rows: list) -> dict:
    return {"inline_keyboard": [[{"text": t, "callback_data": d} for t, d in row] for row in rows]}


def pieces(text: str, size: int = 3900) -> list:
    """Split a long text at line ends, so nothing an approver should read is ever cut off."""
    out, cur = [], ""
    for line in text.split("\n"):
        while len(line) > size:
            if cur:
                out.append(cur)
                cur = ""
            out.append(line[:size])
            line = line[size:]
        if len(cur) + len(line) + 1 > size:
            out.append(cur)
            cur = line
        else:
            cur = f"{cur}\n{line}" if cur else line
    return [p for p in out + [cur] if p.strip()]


def send(text: str, rows: list = None, reply_to: int = None) -> int:
    """Send a text, in several messages when long. Buttons go on the last one. Returns its message ID."""
    mid, parts = 0, pieces(text)
    if not parts:
        raise Problem("the message is empty")
    if core.dry():
        core.note_dry("telegram", {"text": text, "buttons": rows})
        return 0
    if core.paused():
        raise Problem("Clipper is paused (PAUSED file exists)")
    for i, part in enumerate(parts):
        last = i == len(parts) - 1
        mid = api("sendMessage", {"chat_id": chat(), "text": part, "link_preview_options": {"is_disabled": True},
                                  "reply_markup": buttons(rows) if rows and last else None,
                                  "reply_parameters": {"message_id": reply_to} if reply_to and i == 0 else None})["message_id"]
    return mid


# ---------------------------------------------------------------- what an approver sees (built from the files)
def script_message(vid: str) -> str:
    s, facts = core.read(vid, "script.json"), core.read(vid, "facts.json")
    same = s["voice_language"] == s["caption_language"]
    out = [f"📝 {vid} · script to approve", s["title"],
           f"Voice: {core.LANGS[s['voice_language']]} · Captions: {core.LANGS[s['caption_language']]}", ""]
    for i, sc in enumerate(s["scenes"], 1):
        out.append(f"{i}. {sc['voice'].strip()}")
        if not same:
            out.append(f"   Caption: {sc['caption'].strip()}")
        out.append(f"   Shot: {sc['shot'].strip()}")
        if str(sc.get("screen") or "").strip():
            out.append("   On screen: " + " / ".join(x.strip() for x in sc["screen"].splitlines() if x.strip()))
    out += ["", "Facts checked:"]
    for c in facts.get("claims") or []:
        out.append(f"✓ {c['claim']}")
        out += [f"   {x['url']}" for x in c.get("sources") or []]
    if not facts.get("claims"):
        out.append("No facts are claimed in this script.")
    out += ["", "Post title: " + core.post_title(vid), "Post text:", core.post_text(vid)]
    return "\n".join(out)


def plan_message(vid: str) -> str:
    p, info = core.read(vid, "plan.json"), core.read(vid, "video.json")
    return "\n".join([f"🧭 {vid} · plan to approve", info.get("title", ""), "", f"Format: {p['format']} · {p['seconds']} seconds", f"Hook: {p['hook']}", "",
                      *[f"{i}. {b['what']} ({float(b['seconds']):g}s)" for i, b in enumerate(p["beats"], 1)], "", f"Look: {p['look']}", f"Why: {p['why']}"])


def video_message(vid: str) -> str:
    texts = core.post_text(vid)
    return "\n".join([f"🎬 {vid} · video to approve", "It will be posted on " + ", ".join(core.platforms()) + " as:", "",
                      core.post_title(vid), "", texts])


def ask(vid: str, stage: str) -> dict:
    """Send a script or a video to the approvers with its buttons, and remember exactly which version it was."""
    if core.is_dropped(vid):
        raise Problem(f"{vid} was dropped")
    bad = [] if stage == "plan" else core.script_problems(core.read(vid, "script.json")) or core.fact_problems(vid)
    if bad:
        raise Problem(f"{vid} is not ready to show: " + "; ".join(bad))
    if stage == "plan":
        mark = core.plan_print(vid)
        text = plan_message(vid)
    elif stage == "script":
        text, mark = script_message(vid), core.script_print(vid)
    elif stage == "video":
        why = core.approval_problem(vid, "script")
        if why and not core.dry():
            raise Problem(why)
        text, mark = video_message(vid), core.video_print(vid, draft=core.dry())
    else:
        raise Problem("stage must be plan, script or video")
    if not core.approval_problem(vid, stage):
        raise Problem(f"the {stage} of {vid} is already approved")
    before = (core.load("asked.json").get(vid) or {}).get(stage) or {}
    if before.get("print") == mark:
        raise Problem(f"exactly this {stage} was already sent on {core.nice(before['at'])}; wait for the answer")
    code, rows = stage[0], None
    rows = [[("✅ Approve", f"a:{vid}:{code}:{mark[:16]}"), ("✏️ Change", f"c:{vid}:{code}:{mark[:16]}")],
            [("🗑 Drop this video", f"d:{vid}:{code}:{mark[:16]}")]]
    if stage == "script":
        text, rows = text + "\n\n🎨 Choose the style of the video, then tap Approve.", style_rows(vid) + rows
    if stage == "video" and not core.dry():
        if core.paused():
            raise Problem("Clipper is paused (PAUSED file exists)")
        f = core.video_file(vid)
        if f.stat().st_size > MAX_VIDEO:
            raise Problem(f"{f.name} is larger than the 50 MB Telegram allows; render it again at a lower quality")
        api("sendVideo", {"chat_id": chat(), "caption": f"{vid} · {core.post_title(vid)}"[:1000], "supports_streaming": True},
            file=("video", f), timeout=300)
    mid = send(text, rows)
    if core.dry():
        return {"dry_run": True, "saved": "out/dry_run"}
    with core.change("asked.json") as d:
        d.setdefault(vid, {})[stage] = {"print": mark, "message": mid, "at": core.stamp()}
    return {"sent": True, "video": vid, "stage": stage}


WEIGHTS = {"demand": 4, "audience": 3, "proof": 2, "visual": 1}    # what makes a topic likely to be watched; adds up to 10


def score(t: dict) -> int:
    """0 to 100 from the scout's four marks. It is an estimate for sorting, not a forecast of views."""
    s = t.get("score")
    if not isinstance(s, dict) or any(not isinstance(s.get(k), (int, float)) or not 0 <= s[k] <= 10 for k in WEIGHTS):
        raise Problem("score needs demand, audience, proof and visual, each 0 to 10")
    return round(sum(s[k] * w for k, w in WEIGHTS.items()))


def ask_topics(topics: list) -> dict:
    """Send topic ideas, one message each. Ideas of a group use its languages; others get a button per language."""
    if not 1 <= len(topics) <= 6:
        raise Problem("send 1 to 6 topics at a time")
    for t in topics:
        if not all(str(t.get(k) or "").strip() for k in ("title", "why", "angle")):
            raise Problem("every topic needs title, why and angle")
        if t.get("group"):
            if groups.all_().get(t["group"], {}).get("state") != "active":
                raise Problem(f"{t['group']} is not an active group")
            score(t)
            if not [x for x in t.get("evidence") or [] if isinstance(x, dict) and str(x.get("source") or "").strip() and str(x.get("what") or "").strip()]:
                raise Problem("every topic of a group needs evidence that people want it: [{source, what, url}]")
    topics = sorted(topics, key=lambda t: score(t) if t.get("score") else 0, reverse=True)
    sent = []
    for t in topics:
        with core.change("topics.json") as d:
            if any(x["title"].strip().lower() == t["title"].strip().lower() for x in d.values()):
                continue   # never suggest the same one twice
            tid = f"T{len(d) + 1:04d}"
            d[tid] = {"title": t["title"].strip(), "why": t["why"].strip(), "angle": t["angle"].strip(),
                      "links": [str(u) for u in t.get("links") or []][:5], "state": "sent", "at": core.stamp(),
                      **({"score": score(t), "marks": t["score"]} if t.get("score") else {}), **({"group": t["group"]} if t.get("group") else {}),
                      **({"evidence": t["evidence"][:4]} if t.get("evidence") else {})}
        rows = [[(LANG_BUTTONS["bb"][0], f"t:{tid}:bb"), (LANG_BUTTONS["ee"][0], f"t:{tid}:ee")],
                [(LANG_BUTTONS["be"][0], f"t:{tid}:be"), ("Skip", f"t:{tid}:no")]]
        x, g = d[tid], groups.all_().get(t.get("group") or "", {})
        if g:
            rows = [[("✅ Make it", f"t:{tid}:go"), ("Skip", f"t:{tid}:no")]]
        marks = " · ".join(f"{k} {x['marks'][k]:g}" for k in WEIGHTS) if x.get("marks") else ""
        send("\n".join([f"💡 {x['title']}", *([f"Group: {g['name']}"] if g else []), *([f"Estimated pull: {x['score']}/100 ({marks})"] if marks else []), "",
                        f"Why now: {x['why']}", f"Angle: {x['angle']}", *[f"📈 {v['source']}: {v['what']} {v.get('url') or ''}".rstrip() for v in x.get("evidence") or []],
                        *x["links"], *([] if g else ["", "Make it in:"])]), rows)
        sent.append(tid)
    return {"sent": sent, "already_suggested": len(topics) - len(sent), "dry_run": core.dry()}


# ---------------------------------------------------------------- the listener: taps and messages coming in
def _inbox(kind: str, who: dict, **data) -> None:
    with core.change("inbox.json") as d:
        n = f"M{int(d.get('next', 1)):05d}"
        d["next"] = int(d.get("next", 1)) + 1
        d.setdefault("items", {})[n] = {"kind": kind, "from": who.get("first_name", ""), "from_id": str(who.get("id")),
                                        "at": core.stamp(), "done": False, **data}


def new_video(topic: dict, voice: str, captions: str) -> str:
    with core.change("videos.json") as d:
        d["next"] = int(d.get("next", 1))
        while (core.VIDEOS / f"CL-{d['next']:04d}").exists():
            d["next"] += 1
        vid = f"CL-{d['next']:04d}"
        d["next"] += 1
    (core.VIDEOS / vid / "media").mkdir(parents=True)
    core.write_json(core.VIDEOS / vid / "video.json", {"id": vid, "title": topic["title"], "voice_language": voice,
                    "caption_language": captions, "topic": topic, "group": topic.get("group", ""), "made": core.stamp()})
    return vid


# ---------------------------------------------------------------- groups and the studio menu
def ask_group(new: dict, gid: str = "") -> dict:
    """Send a new group, or a change to one, for a tap."""
    gid, g, mark = groups.keep_draft(new, gid)
    send("\n".join([f"📚 {gid} · group to approve", g["name"], "", f"Subject: {g['subject']}", f"For: {g['audience']}",
                    f"Voice: {core.LANGS[g['voice_language']]} · Captions: {core.LANGS[g['caption_language']]} · about {g['seconds']} seconds",
                    f"Posts: {groups.times_text(g['slots'])} (Dhaka)", *([f"Style: {g['style']}"] if g["style"] else [])]),
         [[("✅ Save", f"g:{gid}:ok:{mark}"), ("Not now", f"g:{gid}:no:{mark}")]])
    return {"group": gid, "sent": not core.dry(), "dry_run": core.dry()}


def groups_menu() -> tuple:
    all_ = groups.all_()
    lines = ["📚 Groups", ""] + [f"{k} · {g['name']} ({'on' if g['state'] == 'active' else 'paused'})\n   {groups.times_text(g['slots'])}" for k, g in all_.items()]
    rows = [[(f"{'⏸ Pause' if g['state'] == 'active' else '▶️ Turn on'} {g['name']}"[:60], f"g:{k}:{'paused' if g['state'] == 'active' else 'active'}:-")] for k, g in all_.items()]
    return "\n".join(lines + (["Tell me the subject of a new group, or what to change, in a normal message."] if all_ else ["None yet. Tell me a subject in a normal message."])), rows


def studio_menu(key: str = "") -> tuple:
    every = switches.all_()
    if key:
        s, now = every[key], switches.get(key)
        return f"{s['label']}: choose", [[(("✓ " if v == now else "") + name, f"e:{key}:{v}")] for v, name in s["options"].items()] + [[("‹ Back", "e")]]
    lines = ["🎛 Studio", ""]
    for k, s in every.items():
        warn = switches.warning(k)
        lines.append(f"{s['label']}: {s['options'][switches.get(k)]}" + (f"\n   ⚠️ {warn}" if warn else ""))
    b = [(s["label"], f"e:{k}") for k, s in every.items()]
    return "\n".join(lines + ["", "Tap one to change it."]), [b[i:i + 2] for i in range(0, len(b), 2)]


def _show(menu: tuple, message: int = None) -> None:
    """Answer a person's own command or tap. Also in dry run and while paused: nothing goes to anyone else."""
    text, rows = menu
    data = {"chat_id": chat(), "text": text, "reply_markup": buttons(rows)}
    api("editMessageText", {**data, "message_id": message}) if message else api("sendMessage", data)


def _studio_tap(part: list, message: int) -> dict:
    if len(part) > 1 and part[1] not in switches.all_():
        return {"answer": "I don't know this button."}
    if len(part) == 3:
        switches.choose(part[1], part[2])
    _show(studio_menu(part[1] if len(part) == 2 else ""), message)
    return {"answer": "Changed." if len(part) == 3 else ""}


def _pause(on: bool, who: dict) -> dict:
    f = core.ROOT / "PAUSED"
    if on:
        f.write_text(f"paused in Telegram by {who.get('id')} at {core.stamp()}\n", encoding="utf-8")
        return {"say": "⏸ Paused. Nothing is made, sent or scheduled. Posts that are already scheduled still go out. /resume turns me on."}
    f.unlink(missing_ok=True)
    return {"say": "▶️ On again." + (" Still in dry run: nothing is posted or paid for." if core.dry() else ""), "work": True, "command": True}


def _allowed(who: dict, where: dict) -> bool:
    return str(who.get("id")) in core.items("TELEGRAM_APPROVER_IDS") and str(where.get("id")) == core.setting("TELEGRAM_CHAT_ID")


def handle(update: dict) -> dict:
    """Act on one Telegram update. Returns {answer, alert, say, ask, clear, work}: what to tell the person, and
    whether Clipper now has something to do. People who are not listed are ignored and nothing is kept."""
    q = update.get("callback_query")
    if q:
        msg = q.get("message") or {}
        who, where = q.get("from") or {}, msg.get("chat") or {}
        if not _allowed(who, where):
            return {"answer": "You are not on Clipper's approver list.", "alert": True}
        part = str(q.get("data") or "").split(":")
        if part[0] == "y" and len(part) == 3:
            try:
                return _style_tap(part[1], part[2], msg)
            except Problem as e:
                return {"answer": str(e)[:190], "alert": True}
        if part[0] == "e":
            return _studio_tap(part, msg.get("message_id"))
        if part[0] == "g" and len(part) == 4:
            said = groups.settle(part[1], part[2], part[3])
            if part[2] in ("active", "paused"):
                _show(groups_menu(), msg.get("message_id"))
                return {"answer": said}
            return {"answer": said, "clear": True, "say": f"📚 {part[1]}: {said}"}
        if part[0] in ("w", "i"):
            try:
                return _desk().tap(part, msg.get("message_id"))
            except Problem as e:
                return {"answer": str(e)[:190], "alert": True}
        return _tap(":".join(part), who)
    m = update.get("message")
    if not m or not _allowed(m.get("from") or {}, m.get("chat") or {}):
        return {}
    text = str(m.get("text") or m.get("caption") or "").strip()
    if not text:
        return {"say": "I can only read text for now."}
    if text in ("/start", "/status"):
        return {"say": status_text()}
    if text in ("/studio", "/groups"):
        _show(studio_menu() if text == "/studio" else groups_menu())
        return {"answer": text}
    if text.split()[0].split("@")[0] in ("/schedule", "/ideas", "/idea"):
        try:
            return _desk().command(text)
        except Problem as e:
            return {"say": str(e)}
    if text in ("/pause", "/resume"):
        return _pause(text == "/pause", m["from"])
    reply = str((m.get("reply_to_message") or {}).get("message_id") or "")
    waiting = core.load("questions.json").get(reply)
    if waiting:
        with core.change("questions.json") as d:
            d.pop(reply, None)
        if waiting["stage"].startswith("time "):
            return _desk().typed(waiting["video"], waiting["stage"], text)
        _inbox("change", m["from"], video=waiting["video"], stage=waiting["stage"], text=text)
        return {"say": f"Got it. I'll change {waiting['video']} and send it again.", "work": True}
    _inbox("message", m["from"], text=text)
    return {"say": "Got it.", "work": True}


def _desk():
    """The /schedule and /ideas menus. Loaded only when used: they need the Studio's program in scripts/."""
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))
    import telegram_desk
    return telegram_desk


def mark(vid: str, stage: str) -> str:
    """The fingerprint of what would be approved now."""
    return {"plan": core.plan_print, "script": core.script_print, "video": core.video_print}[stage](vid)


def open_stage(v: dict) -> str:
    """What waits for a person's yes on this video (as core.where gives it): plan, script, video or ''."""
    if v["stage"] == "picked":
        return "plan" if "approv" in v["next"] else ""
    return {"script ready": "script", "script sent": "script", "video ready": "video", "video sent": "video"}.get(v["stage"], "")


def _approve(vid: str, stage: str, current: str, name: str, by: str) -> str:
    with core.change("approvals.json") as d:
        d.setdefault(vid, {})[stage] = {"print": current, "by": name, "by_id": by, "at": core.stamp()}
    nxt = {"plan": "I'll write the script now.", "script": "I'll make the video now.", "video": "I'll schedule it now."}[stage]
    return f"✅ {vid}: {stage} approved by {name}, {core.nice(core.now())}. {nxt}"


def style_rows(vid: str) -> list:
    """The buttons above Approve: every style, a tick at the one this video will be made in, and a look at all of them."""
    import styles
    now = styles.of(vid)
    b = [(("✓ " if k == now else "") + name, f"y:{vid}:{k}") for k, name in styles.options().items()] + [("👀 See the styles", f"y:{vid}:see")]
    return [b[i:i + 2] for i in range(0, len(b), 2)]


def _style_tap(vid: str, key: str, msg: dict) -> dict:
    """A tap on a style, under the script that waits for a yes. It approves nothing."""
    import styles
    asked = (core.load("asked.json").get(vid) or {}).get("script") or {} if core.VID.match(vid) else {}
    if not asked or asked.get("message") != msg.get("message_id") or asked.get("print") != core.script_print(vid) or not core.approval_problem(vid, "script"):
        return {"answer": "This is an older message. The style is chosen under the newest script that waits for you.", "alert": True, "clear": True}
    if key == "see":
        api("sendPhoto", {"chat_id": chat(), "caption": "The styles. Tap one under the script, then Approve."}, file=("photo", styles.picker(styles.HERE / "looks" / "styles.jpg")))
        return {"answer": ""}
    if key != styles.of(vid) or not core.read(vid, "video.json").get("style"):
        was = styles.of(vid)
        styles.choose(vid, key)
        if key != was:                          # Telegram refuses a change that changes nothing
            rest = [[(b["text"], b["callback_data"]) for b in row] for row in (msg.get("reply_markup") or {}).get("inline_keyboard") or [] if not row[0]["callback_data"].startswith("y:")]
            api("editMessageReplyMarkup", {"chat_id": chat(), "message_id": msg["message_id"], "reply_markup": buttons(style_rows(vid) + rest)})
    return {"answer": f"{styles.label(key)}. Tap Approve to make the video."}


def _yes(vid: str, stage: str, current: str, name: str, by: str) -> str:
    """The yes to a script also settles the style: what is ticked now stays, whatever is chosen for new videos later."""
    if stage != "script":
        return _approve(vid, stage, current, name, by)
    import styles
    styles.choose(vid, styles.of(vid))
    return f"{_approve(vid, stage, current, name, by)} Style: {styles.label(styles.of(vid))}."


def tell(vid: str, stages: tuple, say: str = "") -> None:
    """Telegram stays the same as the Studio: the buttons under what was answered there go away, and the chat says so. A
    Telegram that cannot be reached never undoes what the person did."""
    if core.dry():
        return core.note_dry("telegram", {"text": say}) if say else None
    asked = core.load("asked.json").get(vid) or {}
    calls = [("editMessageReplyMarkup", {"message_id": asked[s]["message"], "reply_markup": {"inline_keyboard": []}}) for s in stages if (asked.get(s) or {}).get("message")]
    for method, data in calls + ([("sendMessage", {"text": say})] if say else []):
        try:
            api(method, {"chat_id": chat(), **data}, timeout=15)
        except Problem:
            continue


def answer(vid: str, act: str, stage: str, seen: str, text: str = "") -> str:
    """A click in the Studio: act a = approve, c = change. seen = the fingerprint of the version on the page."""
    core.folder(vid)
    v = core.where(vid)
    if stage not in ("plan", "script", "video") or open_stage(v) != stage:
        raise Problem(f"the {stage} of {vid} does not wait for an answer now; it says: {v['stage']}, {v['next']}")
    current = mark(vid, stage)
    if len(seen) < 16 or not current.startswith(seen):
        raise Problem("it changed since you opened it; look at the newest version first")
    name = "you on Clipper Monitor"
    if act == "a":
        say = _yes(vid, stage, current, name, core.MONITOR)
    else:
        text = text.strip()
        if not 3 <= len(text) <= 3000:
            raise Problem("say what should change")
        with core.change("approvals.json") as d:
            (d.get(vid) or {}).pop(stage, None)
        _inbox("change", {"first_name": "Clipper Monitor", "id": core.MONITOR}, video=vid, stage=stage, text=text)
        say = f"✏️ {vid}: you asked on Clipper Monitor to change the {stage}: “{text[:600]}”. I'll change it and send it again."
    tell(vid, (stage,), say)
    return say


def _tap(data: str, who: dict) -> dict:
    part = data.split(":")
    if part[0] == "t" and len(part) == 3:
        return _topic_tap(part[1], part[2])
    if len(part) != 4 or part[0] not in "acd" or part[2] not in ("p", "s", "v") or not core.VID.match(part[1]):
        return {"answer": "I don't know this button."}
    act, vid, stage, seen = part[0], part[1], {"p": "plan", "s": "script", "v": "video"}[part[2]], part[3]
    if not (core.VIDEOS / vid).is_dir():
        return {"answer": f"{vid} no longer exists.", "alert": True}
    if core.is_dropped(vid):
        return {"answer": f"{vid} was already dropped.", "clear": True}
    name = who.get("first_name") or str(who.get("id"))
    if act == "d":
        with core.change("dropped.json") as d:
            d[vid] = {"by": name, "by_id": str(who["id"]), "at": core.stamp()}
        return {"answer": "Dropped.", "clear": True, "say": f"🗑 {vid} dropped by {name}.", "work": True}
    try:
        current = mark(vid, stage)
    except Problem as e:
        return {"answer": str(e)[:190], "alert": True}
    asked = ((core.load("asked.json").get(vid) or {}).get(stage) or {}).get("print", "")
    if not seen or len(seen) != 16 or not current.startswith(seen) or asked != current:
        return {"answer": "This is an older version. Please use the newest message.", "alert": True, "clear": True}
    if act == "a" and not core.approval_problem(vid, stage):
        return {"answer": f"The {stage} was already approved.", "clear": True}
    if act == "c":
        with core.change("approvals.json") as d:
            (d.get(vid) or {}).pop(stage, None)
        return {"answer": "What should change?", "clear": True, "work": False,
                "ask": {"text": f"✏️ {vid}: what should change in the {stage}? Reply to this message.", "video": vid, "stage": stage}}
    return {"answer": "Approved.", "clear": True, "work": True, "say": _yes(vid, stage, current, name, str(who["id"]))}


def _topic_tap(tid: str, choice: str) -> dict:
    with core.change("topics.json") as d:
        t = d.get(tid)
        if not t:
            return {"answer": "This idea no longer exists."}
        if t["state"] != "sent":
            return {"answer": "You already answered this one.", "clear": True}
        g = groups.all_().get(t.get("group") or "", {})
        if choice == "go" and g:
            voice, captions = g["voice_language"], g["caption_language"]
            label = f"{core.LANGS[voice]}, for {g['name']}"
        elif choice in LANG_BUTTONS:
            label, voice, captions = LANG_BUTTONS[choice]
        else:
            t["state"] = "skipped"
            return {"answer": "Skipped.", "clear": True}
        t["state"] = "picked"
        topic = dict(t)
    vid = new_video(topic, voice, captions)
    return {"answer": "Good choice.", "clear": True, "work": True, "say": f"👍 {vid}: “{topic['title']}” in {label}. I'll start on it."}


def status_text() -> str:
    live = [v for v in core.all_videos() if v["stage"] not in ("dropped", "scheduled")]
    head = "Clipper is paused." if core.paused() else "Clipper is in dry run: nothing is posted or paid for." if core.dry() else "Clipper is working."
    if not live:
        return head + "\nNo videos in progress. Send me a topic any time."
    return "\n".join([head, ""] + [f"{v['id']} · {v['title']}\n   {v['stage']} → {'you: ' if v['who'] == 'person' else ''}{v['next']}" for v in live[:20]])
