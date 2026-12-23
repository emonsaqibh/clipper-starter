#!/usr/bin/env python3
"""Clipper's live dashboard: who is working, where every video stands, spending, runs and what needs a person.

    .venv/bin/python dashboard/server.py        # then open http://127.0.0.1:8788

Everything it shows is READ: the transcripts of sessions opened with Clipper's own
sign-ins (.claude-home), out/logs, out/dry_run, and the videos, approvals, settings and spending through lib/core.py, so
the page always agrees with Clipper's own rules. From it a person can chat with Clipper and choose the models
(scripts/engine.py), and change settings, keys and limits (scripts/settings.py), which are saved only after a yes in a
window macOS shows. In the Studio a person approves and reschedules videos. It answers only this
Mac (127.0.0.1) and only its own page. Standard library only.
"""
import calendar
import errno
import hashlib
import json
import math
import os
import pathlib
import re
import sys
import threading
import time
import urllib.parse
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "lib"), str(HERE.parent / "scripts")]
import core  # noqa: E402
import engine  # noqa: E402
import groups  # noqa: E402
import limits  # noqa: E402
import prices  # noqa: E402
import settings  # noqa: E402
import studio_desk  # noqa: E402
import switches  # noqa: E402
from prices import FAST_X, PRICES, PRICES_AS_OF, WEB_SEARCH_USD, price_of  # noqa: E402,F401

ROOT, OUT, TZ = core.ROOT, core.OUT, core.TZ
PORT = int(os.environ.get("CLIPPER_DASHBOARD_PORT", "8788"))
TRANSCRIPTS = ROOT / ".claude-home" / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str(ROOT))

SPECIALISTS = ["trend-scout", "creative-planner", "script-writer", "fact-checker", "video-maker", "publisher"]
SERVICES = ["telegram", "email", "studio", "buffer", "higgsfield", "notion", "planner", "trends", "meta", "youtube"]
ACTIVE_SECS = 120          # a transcript written to in the last 2 min = working
AGENT_STALE_SECS = 600     # an unfinished specialist silent for 10 min = stalled
MAX_EVENTS = 400


# ---------------------------------------------------------------- finished videos are large: fingerprint each once
_SHA, _file_sha = {}, core.file_sha


def cached_file_sha(path):
    st = path.stat()
    key = (st.st_mtime_ns, st.st_size)
    if _SHA.get(path, (None,))[0] != key:
        _SHA[path] = (key, _file_sha(path))
    return _SHA[path][1]


core.file_sha = cached_file_sha


# ---------------------------------------------------------------- helpers
def ts_iso(s):
    """ISO time with a zone (transcripts are UTC, guard.log is Dhaka) -> epoch seconds."""
    try:
        t = datetime.fromisoformat(str(s).replace("Z", "+00:00"))
        return (t if t.tzinfo else t.replace(tzinfo=TZ)).timestamp()
    except ValueError:
        return None


def ts_local(s, fmt):
    try:
        return datetime.strptime(s, fmt).replace(tzinfo=TZ).timestamp()
    except ValueError:
        return None


def today_start():
    return core.now().replace(hour=0, minute=0, second=0, microsecond=0).timestamp()


def is_job(name):
    """Clipper's jobs are the files in .claude/commands (looked up each time, so a new job counts at once)."""
    return bool(re.fullmatch(r"[\w-]+", str(name or ""))) and (ROOT / ".claude" / "commands" / f"{name}.md").is_file()


def service_of(tool):
    server = tool.split("__")[1] if tool.startswith("mcp__") and tool.count("__") >= 2 else ""
    return server if server in SERVICES else None


def short_tool(tool):
    return (tool.split("__")[-1] if tool.startswith("mcp__") else tool).replace("notion-", "")


def clip(s, n=300):
    s = re.sub(r"\s+", " ", str(s or "")).strip()
    return s if len(s) <= n else s[: n - 1] + "…"


def result_text(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return " ".join(c.get("text", "") for c in content if isinstance(c, dict))
    return ""


# ---------------------------------------------------------------- usage and API cost
# On the Claude plan nothing here is billed per token; with an API key (Settings) it is. The cost shown is what the same
# tokens would cost on the Claude API at list price (USD per million tokens), so runs, agents and models
# can be compared. The prices are in scripts/prices.py.
def model_label(model):
    """claude-opus-5-5 -> Opus 5.5 (the price table's name; otherwise made from the id)."""
    _, p = price_of(model)
    if p and p.get("name"):
        return p["name"]
    parts = re.sub(r"^claude-|\[.*$", "", model).split("-")
    return " ".join([parts[0].title(), ".".join(x for x in parts[1:] if x.isdigit())]).strip() or model


def model_labels(cost_by_model):
    """{model id: cost} -> display names, the one that cost most first."""
    out = []
    for m, _ in sorted(cost_by_model.items(), key=lambda kv: -kv[1]):
        n = model_label(m)
        if n not in out:
            out.append(n)
    return out


def usage_record(t, model, u, job):
    """One API response -> [t, model, input, output, cache write 5m, cache write 1h, cache read,
    thinking, web searches, cost USD, job, speed]. None for empty or synthetic messages."""
    if model.startswith("<") or not model:
        return None
    n = lambda v: int(v) if isinstance(v, (int, float)) else 0
    inp, out, cr = n(u.get("input_tokens")), n(u.get("output_tokens")), n(u.get("cache_read_input_tokens"))
    cc = u.get("cache_creation") if isinstance(u.get("cache_creation"), dict) else {}
    w1 = n(cc.get("ephemeral_1h_input_tokens"))
    w5 = n(cc.get("ephemeral_5m_input_tokens"))
    if not cc:                       # older transcripts: only the total; Claude Code's default is 5 minutes
        w5 = n(u.get("cache_creation_input_tokens"))
    think = n((u.get("output_tokens_details") or {}).get("thinking_tokens")) if isinstance(u.get("output_tokens_details"), dict) else 0
    web = n((u.get("server_tool_use") or {}).get("web_search_requests")) if isinstance(u.get("server_tool_use"), dict) else 0
    if not (inp or out or cr or w5 or w1 or web):
        return None
    cost = prices.cost(model, inp, out, w5, w1, cr, web, u.get("speed") == "fast")
    return [t, model, inp, out, w5, w1, cr, think, web, cost, job, u.get("speed") or "standard"]


# ---------------------------------------------------------------- transcripts (read as they grow)
class Transcript:
    """One Claude Code transcript (.jsonl), read incrementally."""

    def __init__(self, path, actor, session):
        self.path, self.actor, self.session = path, actor, session
        self.meta = {}              # subagent .meta.json (set by Store)
        self.reset()

    def reset(self):
        self.offset = 0
        self.first = self.last = None
        self.tools = {}             # tool_use_id -> tool name
        self.events = []
        self.calls = []             # (service, ts, ok / error / guard, tool, message)
        self.job, self.jobs, self.job_marks = None, [], []
        self.last_text = ""
        self.tool_count = self.error_count = 0
        self.spawns = {}            # tool_use_id -> (subagent_type, description, ts)
        self.spawn_done = {}        # tool_use_id -> ts
        self.entry = None           # claude-desktop / cli / sdk-cli (a job)
        self.usage = {}             # message id -> usage record (see usage_record)
        self.chat = False

    def update(self):
        try:
            size = self.path.stat().st_size
        except OSError:
            return
        if size < self.offset:
            self.reset()
        if size == self.offset:
            return
        with self.path.open("rb") as f:
            f.seek(self.offset)
            chunk = f.read(size - self.offset)
        end = chunk.rfind(b"\n")
        if end < 0:
            return
        self.offset += end + 1
        for raw in chunk[: end + 1].splitlines():
            try:
                self.line(json.loads(raw))
            except Exception:
                continue                # a line this version does not know

    def ev(self, t, kind, text, level="info", service=None):
        self.events.append({"t": t, "kind": kind, "actor": self.actor, "text": text,
                            "level": level, "service": service, "session": self.session})

    def start(self, t, job):
        self.job = job
        self.job_marks.append((t, job))
        if job not in self.jobs:
            self.jobs.append(job)
        self.ev(t, "job", f"Job /{job} started")

    def line(self, d):
        if d.get("type") not in ("user", "assistant"):
            return
        t = ts_iso(d.get("timestamp", ""))
        if t is None:
            return
        self.first = self.first or t
        self.last = t
        self.entry = self.entry or d.get("entrypoint")
        message = d.get("message") or {}
        content = message.get("content")
        if d["type"] == "assistant" and isinstance(message.get("usage"), dict) and message.get("id"):
            rec = usage_record(t, message.get("model") or "", message["usage"], self.job)   # one line per block: keep one
            if rec:
                self.usage[message["id"]] = rec
        if d["type"] == "user" and isinstance(content, str) and re.match(r"<clipper-now>\nWhere: (?!the job )", content):
            self.chat = True                # a message from the dashboard chat or Telegram (engine.situation)
            return
        if d["type"] == "user" and isinstance(content, str) and len(content) < 9000:
            m = (re.search(r"Run the Clipper job '([\w-]+)'", content)
                 or re.search(r"<command-name>/?([\w:-]+)</command-name>", content))
            if m and is_job(m.group(1)):
                self.start(t, m.group(1))
            return
        if not isinstance(content, list):
            return
        for b in content:
            if not isinstance(b, dict):
                continue
            if b.get("type") == "text" and d["type"] == "assistant" and b.get("text", "").strip():
                self.last_text = b["text"]
            elif b.get("type") == "tool_use":
                name, inp = b.get("name", ""), b.get("input") or {}
                self.tools[b.get("id")] = name
                self.tool_count += 1
                if name in ("Agent", "Task") and inp.get("subagent_type"):
                    self.spawns[b.get("id")] = (inp["subagent_type"], inp.get("description", ""), t)
                elif name == "Skill" and is_job(inp.get("skill")):
                    self.start(t, inp["skill"])
            elif b.get("type") == "tool_result":
                self.result(t, b)

    def result(self, t, b):
        tid = b.get("tool_use_id")
        name, err = self.tools.get(tid, ""), bool(b.get("is_error"))
        msg = clip(result_text(b.get("content")), 240)
        if tid in self.spawns:
            self.spawn_done[tid] = t
        guard = err and ("Clipper guard" in msg or "PreToolUse" in msg)     # refused here: the service was never reached
        if err and not guard:
            self.error_count += 1
        svc = service_of(name)
        if svc:
            self.calls.append((svc, t, "guard" if guard else "error" if err else "ok", short_tool(name), msg))
            if not guard:               # the guard's own log has its blocks
                self.ev(t, "call", short_tool(name) + (f" failed: {msg}" if err else ""), "error" if err else "info", svc)
        elif err and not guard and name in ("Agent", "Task", "Skill"):
            self.ev(t, "error", f"{name} failed: {msg}", "warn")


class Store:
    def __init__(self):
        self.files, self.metas = {}, {}

    def scan(self):
        mains, subs = [], []
        if not TRANSCRIPTS.is_dir():
            return mains, subs
        for p in TRANSCRIPTS.glob("*.jsonl"):
            tr = self.files.setdefault(p, None) or Transcript(p, "clipper", p.stem)
            self.files[p] = tr
            tr.update()
            mains.append(tr)
            for sp in (TRANSCRIPTS / p.stem / "subagents").glob("agent-*.jsonl"):
                meta = self.meta(sp.with_suffix(".meta.json"))
                tr2 = self.files.setdefault(sp, None) or Transcript(sp, "unknown", p.stem)
                tr2.actor, tr2.meta = meta.get("agentType", "unknown"), meta
                self.files[sp] = tr2
                tr2.update()
                subs.append(tr2)
        return mains, subs

    def meta(self, path):
        try:
            st = path.stat().st_mtime
            if self.metas.get(path, (None,))[0] != st:
                self.metas[path] = (st, json.loads(path.read_text()))
            return self.metas[path][1]
        except (OSError, ValueError):
            return {}


STORE = Store()


# ---------------------------------------------------------------- other sources
def guard_blocks():
    """out/logs/guard.log: what the guard refused. Its ALLOW lines only say a call was let through, not that it worked."""
    out = []
    try:
        lines = (OUT / "logs" / "guard.log").read_text(errors="replace").splitlines()[-3000:]
    except OSError:
        return out
    for line in lines:
        m = re.match(r"(\S+) BLOCK (.*)", line)
        t = ts_iso(m.group(1)) if m else None
        if t is not None:
            svc = next((s for s in SERVICES if re.search(rf"\b{s}\b", m.group(2), re.I)), None)
            out.append({"t": t, "kind": "block", "actor": "guard", "text": "Blocked: " + m.group(2), "level": "warn", "service": svc})
    return out


def dry_events():
    """out/dry_run/<date>-<kind>.jsonl: what would have been sent or posted."""
    out = []
    for p in sorted(core.DRY.glob("*.jsonl"))[-20:]:
        kind = re.sub(r"^\d{4}-\d\d-\d\d-", "", p.stem)
        for line in p.read_text(encoding="utf-8", errors="replace").splitlines()[-200:]:
            try:
                t = ts_iso(json.loads(line).get("at", ""))
            except (ValueError, AttributeError):
                continue
            if t:
                out.append({"t": t, "kind": "call", "actor": "clipper", "text": f"Dry run: {kind} saved, not sent",
                            "level": "info", "service": kind if kind in SERVICES else None})
    return out


def job_runs():
    """From scripts/run-job.sh logs: out/logs/YYYY-MM-DD-<job>.log"""
    runs, events = [], []
    for p in sorted((OUT / "logs").glob("*.log")):
        if p.name == "guard.log":
            continue
        try:
            lines = p.read_text(errors="replace").splitlines()
        except OSError:
            continue
        cur = None
        for line in lines:
            m = re.match(r"(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d) (.*)", line)
            if not m:
                if cur is not None and cur["state"] == "running":
                    cur["out"].append(line)
                continue
            t = ts_local(m.group(1), "%Y-%m-%d %H:%M:%S")
            msg = m.group(2)
            if (s := re.match(r"=== start (\S+)( \(manual\))?", msg)):
                cur = {"job": s.group(1), "start": t, "end": None, "state": "running", "log": p.name, "out": [],
                       "manual": bool(s.group(2))}
                runs.append(cur)
                events.append({"t": t, "kind": "job", "actor": "scheduler", "job": cur["job"],
                               "text": f"Job /{cur['job']} started" + (" by hand" if cur["manual"] else ""), "level": "info"})
            elif (s := re.match(r"=== done (\S+)", msg)) and cur:
                cur.update(end=t, state="done")
                events.append({"t": t, "kind": "job", "actor": "scheduler",
                               "text": f"Job /{s.group(1)} finished", "level": "ok"})
            elif (s := re.match(r"=== FAILED (\S+)(.*)", msg)):
                if cur:
                    cur.update(end=t, state="failed")
                events.append({"t": t, "kind": "job", "actor": "scheduler",
                               "text": f"Job /{s.group(1)} FAILED{s.group(2)}", "level": "error"})
            elif msg.startswith("skipped") or msg.startswith("unknown job"):
                j = re.match(r"(?:skipped|unknown job) (\S+?):?(?:\s|$)", msg)
                events.append({"t": t, "kind": "job", "actor": "scheduler", "text": msg[:1].upper() + msg[1:],
                               "level": "warn", "job": j.group(1) if j else None, "skip": True})
    for r in runs:
        r.pop("out")
    return runs, events


def final_status(text):
    m = re.search(r'"status"\s*:\s*"(done|needs_info|blocked)"', text or "")
    return m.group(1) if m else None


# ---------------------------------------------------------------- insights: weekly analytics and campaigns
# Clipper writes one JSON file per record (docs/INSIGHTS.md in the Clipper repo):
#   out/insights/analytics/<concern>-<week start>.json  after /report and /analyse
#   out/insights/campaigns/<notion page id>.json         when a campaign is planned or moves on
# The monitor only reads them; they reach the page as the paged lists "analytics" and "campaigns".


# ---------------------------------------------------------------- usage summary
USAGE_RUN_DAYS = 120      # per-run rows go this far back; daily totals go back to the first transcript


def usage_summary(mains, subs):
    """Clipper's token use and API-equivalent cost: daily buckets (day x agent x model x job), hourly buckets for today
    and yesterday, and one row per session and per specialist run. Dhaka days. Every session in .claude-home counts:
    only Clipper uses that folder."""
    main_by_sid = {tr.session: tr for tr in mains}

    def job_at(tr, t):
        if tr.actor == "clipper":
            return None
        parent = main_by_sid.get(tr.session)
        if not parent:
            return None
        j = None
        for mt, mj in parent.job_marks:
            if mt <= t + 1:
                j = mj
        return j or ("chat" if parent.chat else None)

    days, hours, runs, unpriced, seen_models = {}, {}, [], set(), set()
    h_from = today_start() - 86400
    run_from = time.time() - USAGE_RUN_DAYS * 86400
    first = None
    sess = {}                 # session id -> run row (Clipper's own use plus every brief it handed out)

    def add(row, r, cost):
        row["n"] += 1
        row["i"] += r[2]; row["o"] += r[3]; row["w5"] += r[4]; row["w1"] += r[5]; row["r"] += r[6]
        row["th"] += r[7]; row["ws"] += r[8]; row["c"] += cost or 0
        if r[11] == "fast":
            row["fast"] = row.get("fast", 0) + 1

    def blank(**k):
        return {**k, "n": 0, "i": 0, "o": 0, "w5": 0, "w1": 0, "r": 0, "th": 0, "ws": 0, "c": 0.0}

    for tr in mains + subs:
        if not tr.usage:
            continue
        recs = sorted(tr.usage.values(), key=lambda r: r[0])
        sid = tr.session
        is_sub = tr.actor != "clipper"
        parent = main_by_sid.get(sid)
        if parent is None:
            continue
        run = blank(kind="agent" if is_sub else "session", actor=tr.actor, sid=sid[:8], start=recs[0][0], end=recs[-1][0],
                    desc=(tr.meta.get("description", "") if is_sub else ""), models={})
        sp = sess.get(sid)
        if sp is None:
            sp = sess[sid] = blank(kind="session", actor="clipper", sid=sid[:8], start=recs[0][0], end=recs[-1][0],
                                   models={}, agents={}, kmodels={})
        for r in recs:
            t, model = r[0], r[1]
            first = t if first is None else min(first, t)
            seen_models.add(model)
            if r[9] is None:
                unpriced.add(model)
            job = (r[10] or ("chat" if tr.chat else None)) if not is_sub else job_at(tr, t)
            day = datetime.fromtimestamp(t, TZ).strftime("%Y-%m-%d")
            k = (day, tr.actor, model, job or "")
            add(days.setdefault(k, blank(d=day, a=tr.actor, m=model, j=job or "")), r, r[9])
            if t >= h_from:
                h = int(t // 3600 * 3600)
                add(hours.setdefault((h,) + k[1:], blank(h=h, a=tr.actor, m=model, j=job or "")), r, r[9])
            add(run, r, r[9])
            run["models"][model] = run["models"].get(model, 0) + (r[9] or 0)
            add(sp, r, r[9])
            sp["models"][model] = sp["models"].get(model, 0) + (r[9] or 0)
            sp["start"], sp["end"] = min(sp["start"], t), max(sp["end"], t)
            if is_sub:
                sp["agents"][tr.actor] = sp["agents"].get(tr.actor, 0) + (r[9] or 0)
            else:
                sp["kmodels"][model] = sp["kmodels"].get(model, 0) + (r[9] or 0)
        if is_sub:
            run["job"] = job_at(tr, recs[0][0]) or ""
            if run["end"] >= run_from:
                runs.append(run)
    sessions = []
    for sid, sp in sess.items():
        tr = main_by_sid.get(sid)
        if sp["end"] < run_from:
            continue
        sp["jobs"] = (tr.jobs or (["chat"] if tr.chat else [])) if tr else []
        sp["chat"] = bool(tr and tr.chat)
        sp["headless"] = bool(tr and (tr.entry in ("sdk-cli", "sdk-py", "sdk-ts") or (tr.job is not None and tr.entry != "claude-desktop")))
        sp["briefs"] = len(tr.spawns) if tr else 0
        sessions.append(sp)

    def rnd(rows):
        for x in rows:
            x["c"] = round(x["c"], 6)
            if "models" in x:
                x["models"] = {m: round(c, 6) for m, c in x["models"].items()}
            for f in ("agents", "kmodels"):
                if f in x:
                    x[f] = {a: round(c, 6) for a, c in x[f].items()}
        return rows
    prices = {}
    for m in sorted(seen_models | {"claude-opus-5-6", "claude-sonnet-5-6", "claude-haiku-5-5"}):
        k, p = price_of(m)
        if p:
            prices[m] = {**p, "id": k}
    return {
        "days": rnd(sorted(days.values(), key=lambda x: (x["d"], x["a"], x["m"]))),
        "hours": rnd(sorted(hours.values(), key=lambda x: x["h"])),
        "runs": rnd(sorted(runs, key=lambda x: x["start"], reverse=True)),
        "sessions": rnd(sorted(sessions, key=lambda x: x["start"], reverse=True)),
        "prices": prices, "prices_as_of": PRICES_AS_OF, "fast_x": FAST_X, "web_search_usd": WEB_SEARCH_USD,
        "unpriced": sorted(unpriced), "first": first, "today": datetime.now(TZ).strftime("%Y-%m-%d"),
        "run_days": USAGE_RUN_DAYS,
    }


# ---------------------------------------------------------------- runs (one row per run)
MAX_RUN_ROWS = 60


def run_rows(sessions, runs, usage, now):
    """One row per run. A scheduled or hand-started job shows up twice in what Clipper writes: once in
    run-job.sh's log (start, end, failed or not) and once as the Claude Code session it started (briefs,
    service calls, cost). Match them by job name and time and merge them. A log entry with no session
    (it failed or was skipped before Claude started) and a session with no log entry (opened by hand)
    keep a row of their own."""
    cost = {s["sid"]: s for s in usage.get("sessions", [])}
    jr = sorted((r for r in runs if r.get("start")), key=lambda r: r["start"])
    used, rows = set(), []
    for s in sorted(sessions, key=lambda s: s["start"]):
        match = None
        if s["jobs"]:
            cands = [r for r in jr if id(r) not in used and r["job"] in s["jobs"]
                     and r["start"] - 60 <= s["start"] <= (r["end"] or now) + 60]
            if cands:
                match = min(cands, key=lambda r: abs(s["start"] - r["start"]))
                used.add(id(match))
        blocked = any(b["result"] == "blocked" for b in s["briefs"])
        if match and match["state"] == "failed":
            state = "failed"
        elif s["active"] or (match and match["state"] == "running"):
            state = "running"
        else:
            state = "blocked" if blocked else "done"
        u = cost.get(s["id"])
        rows.append({
            "key": "s-" + s["id"], "sid": s["id"], "job": s["jobs"][0] if s["jobs"] else None,
            "title": "/" + ", /".join(s["jobs"]) if s["jobs"] else "Chat" if s.get("chat") else "Interactive session",
            "type": "chat" if s.get("chat") and not match else
                    ("by_hand" if match and match.get("manual") else "scheduled") if (match or s["headless"]) else "interactive",
            "start": match["start"] if match else s["start"],
            "end": (match["end"] if match else (None if s["active"] else s["last"])) or (None if state == "running" else s["last"]),
            "session_start": s["start"], "state": state, "briefs": s["briefs"], "calls": s["calls"],
            "errors": s["errors"] + (1 if state == "failed" else 0),
            "cost": u["c"] if u else None, "tokens": (u["i"] + u["o"] + u["w5"] + u["w1"] + u["r"]) if u else None,
            # which models the run used (Clipper and its specialists), and Clipper's own
            "models": model_labels(u["models"]) if u else [], "kmodels": model_labels(u["kmodels"]) if u else [],
            "log": match["log"] if match else None, "logged": bool(match),
            "notes": s["notes"], "_summary": match.get("summary") if match else None,
        })
    for r in jr:
        if id(r) in used:
            continue
        rows.append({
            "key": f"j-{r['job']}-{int(r['start'])}", "sid": None, "job": r["job"], "title": "/" + r["job"],
            "type": "by_hand" if r.get("manual") else "scheduled", "start": r["start"], "end": r["end"],
            "session_start": None, "state": r["state"], "briefs": None, "calls": None,
            "errors": 1 if r["state"] == "failed" else 0, "cost": None, "tokens": None, "models": [], "kmodels": [],
            "log": r["log"], "logged": True,
            "notes": [], "_summary": r.get("summary"),
            "note": ("run-job.sh stopped before Claude started a session." if r["state"] == "failed"
                     else "Claude is starting…" if r["state"] == "running"
                     else "No Claude session was recorded for this run."),
        })
    rows.sort(key=lambda x: x["start"], reverse=True)
    return rows


# ---------------------------------------------------------------- settings, videos and money, by Clipper's own rules
NEEDED = {"CLIPPER_SUBJECT": "subject", "CLIPPER_AUDIENCE": "audience", "CLIPPER_MONTHLY_USD": "monthly budget",
          "CLIPPER_CLIPS_PER_DAY": "clips per day", "TELEGRAM_CHAT_ID": "Telegram chat",
          "TELEGRAM_APPROVER_IDS": "Telegram approvers"}


def mode():
    s = core.settings()
    return {"paused": core.paused(), "dry_run": core.dry(), "subject": s.get("CLIPPER_SUBJECT", ""),
            "audience": s.get("CLIPPER_AUDIENCE", ""), "platforms": core.platforms(),
            "switches": {k: switches.get(k) for k in switches.all_()},
            "groups": [{"id": k, "name": g["name"], "on": g["state"] == "active"} for k, g in groups.all_().items()],
            # names only: the page never shows the Telegram IDs themselves
            "missing": [label for k, label in NEEDED.items() if s.get(k, "") in ("", "0")]}


def videos(bad):
    """Every video and who acts next. One damaged video is reported, and the others still show."""
    out = []
    for d in sorted(core.VIDEOS.glob("CL-*"), reverse=True):
        if not core.VID.match(d.name):
            continue
        try:
            out.append(core.where(d.name))
        except Exception as e:
            bad.append({"t": time.time(), "level": "error", "where": d.name, "text": f"{d.name} could not be read: {e}"})
    return out


def money():
    month = f"{core.now():%Y-%m}"
    items = (core.load("spend.json").get(month) or {}).get("items") or []
    return {"spent": core.spent(), "cap": core.number("CLIPPER_MONTHLY_USD"), "month": f"{core.now():%B}",
            "items": [{"t": ts_iso(i.get("at", "")), "usd": i.get("usd", 0), "what": i.get("what", "")} for i in items[-20:]][::-1],
            "clips": core.load("clips.json").get(f"{core.now():%Y-%m-%d}", 0), "clips_cap": int(core.number("CLIPPER_CLIPS_PER_DAY"))}


# ---------------------------------------------------------------- the snapshot
def tokens(recs):
    return sum(r[2] + r[3] + r[4] + r[5] + r[6] for r in recs)


def sub_state(tr, now):
    return "done" if tr.meta.get("finished") else "running" if now - tr.last < AGENT_STALE_SECS else "stalled"


def session_rows(mains, subs, now):
    by_tool = {tr.meta.get("toolUseId"): tr for tr in subs if tr.meta.get("toolUseId")}
    out = []
    for tr in mains:
        if tr.first is None:
            continue
        briefs = []
        for tid, (agent, desc, t) in tr.spawns.items():
            sub = by_tool.get(tid)
            if sub is not None and sub.first is not None:
                use, state = list(sub.usage.values()), sub_state(sub, now)
                cost = {}
                for r in use:
                    cost[r[1]] = cost.get(r[1], 0) + (r[9] or 0)
                briefs.append({"agent": agent, "desc": desc, "start": sub.first, "end": sub.last, "state": state,
                               "result": final_status(sub.last_text) if state == "done" else None, "tools": sub.tool_count,
                               "errors": sub.error_count, "tokens": tokens(use) if use else None,
                               "cost": round(sum(cost.values()), 6) if use else None, "models": model_labels(cost)})
            else:
                briefs.append({"agent": agent, "desc": desc, "start": t, "end": tr.spawn_done.get(tid),
                               "state": "done" if tid in tr.spawn_done else "running", "result": None, "tools": 0,
                               "errors": 0, "tokens": None, "cost": None, "models": []})
        briefs.sort(key=lambda b: b["start"])
        out.append({"id": tr.session[:8], "start": tr.first, "last": tr.last, "job": tr.job, "jobs": tr.jobs, "chat": tr.chat,
                    "headless": (tr.entry or "").startswith("sdk-"), "active": engine.answering(tr.session) if tr.chat else now - tr.last < ACTIVE_SECS,
                    "tools": tr.tool_count, "agents": len(tr.spawns), "briefs": briefs, "notes": [],
                    "calls": len(tr.calls) + sum(len(by_tool[i].calls) for i in tr.spawns if i in by_tool),
                    "errors": tr.error_count + sum(b["errors"] for b in briefs)})
    return sorted(out, key=lambda s: s["last"], reverse=True)


def agent_rows(subs, t0, now):
    agents = {n: {"name": n, "state": "never", "runs_today": 0, "runs_total": 0, "last": None, "history": [],
                  "errors_today": 0} for n in SPECIALISTS}
    for tr in subs:
        a = agents.get(tr.actor)
        if a is None or tr.first is None:
            continue
        state = sub_state(tr, now)
        a["history"].append({"start": tr.first, "end": tr.last, "state": state, "desc": tr.meta.get("description", ""),
                             "result": final_status(tr.last_text) if state == "done" else None,
                             "model": tr.meta.get("model", ""), "tools": tr.tool_count, "errors": tr.error_count,
                             "session": tr.session[:8], "summary": tr.last_text[:3000] if state == "done" else ""})
        a["runs_total"] += 1
        if tr.first >= t0:
            a["runs_today"] += 1
            a["errors_today"] += tr.error_count
    for a in agents.values():
        a["history"] = sorted(a["history"], key=lambda r: r["start"], reverse=True)[:12]
        if a["history"]:
            last = a["last"] = a["history"][0]
            a["state"] = ("running" if any(r["state"] == "running" for r in a["history"]) else "stalled" if last["state"] == "stalled"
                          else last["result"] if last["result"] in ("blocked", "needs_info") else "idle")
            for r in a["history"][1:]:
                r["summary"] = ""              # only the last one is shown in full
    return agents


def service_rows(trs, blocks, t0):
    services = {s: {"name": s, "state": "never", "calls_today": 0, "errors_today": 0, "last_call": None, "last_ok": None,
                    "last_error": None, "last_block": None, "note": "", "used_by": set()} for s in SERVICES}
    for t, svc, status, tool, msg, actor in sorted((c[1], c[0], c[2], c[3], c[4], tr.actor) for tr in trs for c in tr.calls):
        s = services[svc]
        s["used_by"].add(actor)
        if status == "guard":
            continue
        s["last_call"] = {"t": t, "tool": tool, "ok": status == "ok"}
        if status == "ok":
            s["last_ok"] = t
        else:
            s["last_error"] = {"t": t, "tool": tool, "msg": msg}
        if t >= t0:
            s["calls_today"] += 1
            s["errors_today"] += status == "error"
    for b in blocks:
        if b["service"]:
            services[b["service"]]["last_block"] = {"t": b["t"], "msg": b["text"]}
    for s in services.values():
        s["used_by"] = sorted(s["used_by"])
        if s["last_error"] and s["last_error"]["t"] > (s["last_ok"] or 0):
            s["state"] = "error"
            if re.search(r"auth|401|403|sign.?in|token", s["last_error"]["msg"], re.I):
                s["note"] = "Needs sign-in"
        elif s["last_ok"]:
            s["state"] = "ok"
    return services


def find_problems(now, md, cash, vids, runs, services, agents, blocks):
    out = []

    def add(t, level, where, text):
        out.append({"t": t, "level": level, "where": where, "text": text})
    if md["paused"]:
        add(now, "warn", "PAUSED", "Clipper is paused, so nothing runs. Turn it on in Settings, under Controls.")
    if md["missing"]:
        add(now, "warn", "setup", f"Setup is not finished. Still empty or 0 in clipper.env: {', '.join(md['missing'])}.")
    if cash["cap"] and cash["spent"] >= cash["cap"] * 0.9:
        add(now, "warn", "videos", f"${cash['spent']:.2f} of the ${cash['cap']:.2f} budget for {cash['month']} is used.")
    for v in vids:
        if v["who"] == "person":
            add(now, "warn", "videos", f"{v['id']} {v['title']}: {v['next']}.")
    for r in runs:
        if r["state"] == "failed" and r["start"] >= now - 3 * 86400:
            add(r["end"] or r["start"], "error", f"/{r['job']}", f"Job /{r['job']} failed. See out/logs/{r['log']}.")
    for s in services.values():
        if s["state"] == "error":
            e = s["last_error"]
            add(e["t"], "error", s["name"], f"The last call ({e['tool']}) failed: {e['msg']}")
    for a in agents.values():
        if a["state"] in ("stalled", "blocked"):
            add(a["last"]["end"], "error" if a["state"] == "blocked" else "warn", a["name"],
                f"{'Blocked' if a['state'] == 'blocked' else 'Stopped answering'} on: {a['last']['desc']}")
    recent = {}
    for b in blocks:                            # the same refusal many times is one problem
        if b["t"] > now - 86400:
            recent[b["text"]] = (b["t"], recent.get(b["text"], (0, 0))[1] + 1)
    for text, (t, n) in recent.items():
        add(t, "warn", "guard", text + (f" ({n} times in 24 hours)" if n > 1 else ""))
    return out


def snapshot():
    now, t0, bad = time.time(), today_start(), []

    def part(what, fn, default):
        """A damaged file is shown as a problem instead of taking the whole page down."""
        try:
            return fn()
        except Exception as e:
            bad.append({"t": now, "level": "error", "where": "setup", "text": f"Could not read {what}: {e}"})
            return default
    mains, subs = STORE.scan()
    md = part("the settings", mode, {"paused": core.paused(), "dry_run": True, "subject": "", "audience": "", "platforms": [], "switches": {}, "groups": [], "missing": []})
    vids = videos(bad)
    cash = part("the spending", money, {"spent": 0, "cap": 0, "month": "", "items": [], "clips": 0, "clips_cap": 0})
    blocks = guard_blocks()
    runs, jev = job_runs()
    usage = usage_summary(mains, subs)
    sessions = session_rows(mains, subs, now)
    agents = agent_rows(subs, t0, now)
    services = service_rows(mains + subs, blocks, t0)
    active = [s for s in sessions if s["active"]]

    events = [e for tr in mains + subs for e in tr.events] + blocks + jev + part("the dry run messages", dry_events, [])
    for tr in subs:
        if tr.first is None:
            continue
        desc = tr.meta.get("description", "")
        events.append({"t": tr.first, "kind": "agent", "actor": tr.actor, "level": "info", "text": f"Started: {desc}"})
        if tr.meta.get("finished"):
            r = final_status(tr.last_text)
            events.append({"t": tr.last, "kind": "agent", "actor": tr.actor, "text": f"Finished ({r or 'returned'}): {desc}",
                           "level": {"blocked": "error", "needs_info": "warn"}.get(r, "ok")})
    events = sorted((e for e in events if e.get("t")), key=lambda e: e["t"], reverse=True)[:MAX_EVENTS]
    problems = bad + find_problems(now, md, cash, vids, runs, services, agents, blocks)
    problems.sort(key=lambda p: (p["level"] == "error", p["t"] or 0), reverse=True)

    h0 = (int(now) // 3600) * 3600 - 23 * 3600
    hourly = [{"t": h0 + i * 3600, "calls": 0, "errors": 0, "briefs": 0, "blocks": 0} for i in range(24)]

    def count(t, *keys):
        i = int((t - h0) // 3600)
        if 0 <= i < 24:
            for k in keys:
                hourly[i][k] += 1
    for tr in mains + subs:
        for c in tr.calls:
            if c[2] != "guard":
                count(c[1], "calls", *(["errors"] if c[2] == "error" else []))
    for tr in subs:
        if tr.first:
            count(tr.first, "briefs")
    for b in blocks:
        count(b["t"], "blocks")
    rows = run_rows(sessions, runs, usage, now)[:MAX_RUN_ROWS]
    return {"now": now, "mode": md, "videos": vids, "money": cash,
            "clipper": {"state": "working" if active else "paused" if md["paused"] else "idle", "active": active[:3],
                        "last": sessions[0]["last"] if sessions else None, "sessions": len(sessions),
                        "runs_today": sum(1 for s in sessions if s["start"] >= t0)},
            "agents": agents, "services": services, "events": events, "problems": problems[:40], "hourly": hourly,
            "jobs": sorted(({k: r[k] for k in ("job", "start", "end", "state", "log")} for r in runs), key=lambda r: r["start"], reverse=True)[:10],
            "usage": usage, "runs": [{k: v for k, v in r.items() if k not in ("_summary", "notes")} for r in rows]}


EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")


def scrub(o):
    """Email addresses never reach the page."""
    if isinstance(o, dict):
        return {k: scrub(v) for k, v in o.items()}
    if isinstance(o, list):
        return [scrub(v) for v in o]
    return EMAIL_RE.sub("[email]", o) if isinstance(o, str) else o


# ---------------------------------------------------------------- paged lists (/api/list)
# The page streams the live parts only; each table asks for one page at a time, filtered and searched here. A row carries
# _k (its key), _t (its time), _q (text to search), _s (the tabs it belongs to) and _f (exact-match filters).
SNAPSHOT_EVENTS = 40
PAGE_SIZE, MAX_PAGE_SIZE = 25, 100
DHAKA = 6 * 3600              # UTC+6 all year
LISTS = {}


def _q(*parts):
    return " ".join(str(p) for p in parts if p).lower()


def _version(o):
    return hashlib.md5(json.dumps(o, separators=(",", ":"), default=str).encode()).hexdigest()[:12]


def split_lists(data):
    """The full snapshot -> (what the page streams, the paged lists)."""
    ev, lists = data["events"], {}
    lists["events"] = [dict(e, _k=f"{e['t']}|{e['kind']}|{e['actor']}|{e['text'][:40]}", _t=e["t"],
                            _q=_q(e["text"], e["actor"], e.get("service")),
                            _s=[s for s, ok in (("problems", e["level"] in ("error", "warn")), ("agents", e["kind"] in ("agent", "job")),
                                                ("calls", e["kind"] in ("call", "block"))) if ok],
                            _f={"actor": e["actor"], "service": e.get("service") or ""}) for e in ev]
    lists["runs"] = [dict(r, _k=r["key"], _t=r["start"], _s=[r["type"]], _f={},
                          _q=_q(r["title"], r["sid"], r["type"], r["state"],
                                " ".join(f"{b['agent']} {b['desc']}" for b in r["briefs"] or []))) for r in data["runs"]]
    out = {k: {"v": _version(v), "items": v} for k, v in lists.items()}
    out["usage"] = {"v": _version(data["usage"]), "data": data["usage"]}
    view = {k: v for k, v in data.items() if k not in ("runs", "usage")}
    view["events"] = ev[:SNAPSHOT_EVENTS]
    view["err_actor"] = {}
    for e in ev:                              # newest first: who made each service's latest failed call
        if e["level"] == "error" and e.get("service"):
            view["err_actor"].setdefault(e["service"], e["actor"])
    view["lists"] = {"events": {"v": out["events"]["v"], "n": len(ev), "actors": sorted({e["actor"] for e in ev}),
                                "err24": sum(1 for e in ev if e["level"] == "error" and data["now"] - e["t"] < 86400)},
                     "runs": {"v": out["runs"]["v"], "n": len(lists["runs"])}, "usage": {"v": out["usage"]["v"]}}
    return view, out


def time_window(rng, a, b, now):
    """The date filter: (from, to) in epoch seconds, or None for any time. Days are Dhaka days."""
    day = lambda s: calendar.timegm(time.strptime(s, "%Y-%m-%d")) - DHAKA
    if rng == "today":
        return (int(now + DHAKA) // 86400 * 86400 - DHAKA, math.inf)
    if rng in ("24h", "7d", "30d"):
        return (now - {"24h": 1, "7d": 7, "30d": 30}[rng] * 86400, math.inf)
    if rng == "custom":
        try:
            return (day(a) if a else -math.inf, day(b) + 86400 if b else math.inf)
        except ValueError:
            return None
    return None


def query_list(lst, p, now):
    """One page of a list. p: page, size, q, range, from, to, seg, focus (key of a row whose page to show),
    f.<field> (exact match on the row's _f)."""
    if "data" in lst:                         # usage: not a table, sent whole when the Usage page asks
        return {"v": lst["v"], "data": lst["data"]}
    items = lst["items"]
    for k, v in p.items():
        if k.startswith("f.") and v != "":
            items = [x for x in items if str(x["_f"].get(k[2:], "")) == v]
    total = len(items)
    win = time_window(p.get("range") or "all", p.get("from") or "", p.get("to") or "", now)
    q = (p.get("q") or "").strip().lower()
    base = [x for x in items if (win is None or (x["_t"] and win[0] <= x["_t"] < win[1])) and (not q or q in x["_q"])]
    counts = {"all": len(base)}
    for x in base:
        for s in x["_s"]:
            counts[s] = counts.get(s, 0) + 1
    seg = p.get("seg") or "all"
    rows = base if seg == "all" else [x for x in base if seg in x["_s"]]
    try:
        size = min(MAX_PAGE_SIZE, max(1, int(p.get("size") or PAGE_SIZE)))
    except ValueError:
        size = PAGE_SIZE
    try:
        page = int(p.get("page") or 1)
    except ValueError:
        page = 1
    pages = max(1, math.ceil(len(rows) / size))
    if p.get("focus"):
        i = next((i for i, x in enumerate(rows) if x["_k"] == p["focus"]), None)
        if i is not None:
            page = i // size + 1
    page = min(max(1, page), pages)
    out = [{k: v for k, v in x.items() if k[0] != "_" or k == "_k"} for x in rows[(page - 1) * size:page * size]]
    return {"v": lst["v"], "items": out, "total": total, "count": len(rows), "counts": counts,
            "page": page, "pages": pages, "size": size}


CODE = [pathlib.Path(__file__).resolve(), pathlib.Path(engine.__file__).resolve(), pathlib.Path(core.__file__).resolve(),
        *(pathlib.Path(m.__file__).resolve() for m in (limits, prices, settings, studio_desk, studio_desk.tg, studio_desk.posting))]


def times(files):
    return [f.stat().st_mtime_ns for f in files if f.exists()]


def build():
    """Changes when the page or this program changes. An open page that sees a new one loads itself again."""
    return _version(times(sorted((HERE / "public").iterdir()) + CODE))


def renew():
    """Start this program again, in the same terminal, once its code has changed, reads correctly and nobody is being answered."""
    first = last = times(CODE)
    while True:
        time.sleep(1)
        now = times(CODE)
        if now == first or now != last or engine.LIVE:
            last = now
            continue
        try:
            for f in CODE:
                compile(f.read_text(encoding="utf-8"), str(f), "exec")
        except (SyntaxError, ValueError, OSError):
            continue                            # half written: wait for the rest
        print("Updated: starting again.", flush=True)
        os.execv(sys.executable, [sys.executable, *sys.argv])


LOCK = threading.Lock()
CACHE = {"t": 0, "body": b"{}"}


def current():
    """The snapshot as JSON, worked out at most every 1.5 seconds however many pages are open."""
    with LOCK:
        if time.time() - CACHE["t"] > 1.5:
            view, lists = split_lists(scrub(snapshot()))
            view["build"] = build()
            LISTS.clear()
            LISTS.update(lists)
            CACHE.update(t=time.time(), body=json.dumps(view, separators=(",", ":"), default=str).encode())
        return CACHE["body"]


# ---------------------------------------------------------------- the chat and the models (scripts/engine.py)
def chat_home():
    """What the chat needs before a conversation is open."""
    alive = OUT / "telegram.alive"
    return {"threads": scrub(engine.threads()), "models": [{"id": k, "name": m["name"], "note": m["note"]} for k, m in engine.MODELS.items()],
            "efforts": engine.EFFORTS, "choices": engine.choices(), "team": engine.team(), "paused": core.paused(), "dry_run": core.dry(),
            "telegram": {"listening": alive.exists() and time.time() - alive.stat().st_mtime < 150, "chat": bool(core.setting("TELEGRAM_CHAT_ID")),
                         "approvers": len(core.items("TELEGRAM_APPROVER_IDS"))}}


def chat_thread(tid):
    t = engine.thread(tid)
    turn = engine.LIVE.get(tid)
    return scrub({"id": t["id"], "title": t["title"], "messages": t["messages"], "busy": engine.busy(t), "live": turn.live if turn else None})


def chat_do(what, p):
    """The only things this page can change: conversations and the choice of models."""
    s = lambda k: p[k] if isinstance(p.get(k), str) else ""
    if what == "send":
        if s("id") in engine.OUTSIDE:
            raise core.Problem("this conversation is in Telegram; write there")
        return {"id": engine.send(s("id"), s("text"), s("model") or "smart", s("effort") or "smart")[0]}
    if what == "stop":
        turn = engine.LIVE.get(s("id"))
        if turn:
            turn.stop()
        return {"ok": True}
    if what == "delete":
        engine.delete(s("id"))
        return {"ok": True}
    if what == "models":
        engine.choose(s("who"), s("model"), s("effort"))
        return {"choices": engine.choices(), "team": engine.team()}
    return None


PUBLIC = HERE / "public"
STATIC = {"/": ("index.html", "text/html; charset=utf-8"), "/index.html": ("index.html", "text/html; charset=utf-8"),
          "/app.css": ("app.css", "text/css; charset=utf-8"), "/app.js": ("app.js", "text/javascript; charset=utf-8"),
          "/clipper-icon.svg": ("clipper-icon.svg", "image/svg+xml")}


class Handler(BaseHTTPRequestHandler):
    """GET shows; POST is only for the chat, the models, the settings and the studio, and only from this page itself."""

    def log_message(self, *a):
        pass

    def send(self, code, body, ctype):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.end_headers()
        self.wfile.write(body)

    def json(self, code, data):
        self.send(code, json.dumps(data, ensure_ascii=False).encode(), "application/json")

    def local(self):
        """This Mac by its own name only: a website that points its name at 127.0.0.1 cannot read the page."""
        return (self.headers.get("Host") or "").rsplit(":", 1)[0].lower() in ("127.0.0.1", "localhost")

    def do_POST(self):
        # Another website open in the same browser can send requests here too. It cannot send our header or JSON without
        # asking first (and is never allowed), and its Origin gives it away.
        h = self.headers
        if not self.local() or h.get("Origin") != f"http://{h.get('Host')}" or h.get("X-Clipper") != "1" \
                or (h.get("Content-Type") or "").split(";")[0] != "application/json":
            self.close_connection = True
            return self.send(403, b"not allowed", "text/plain")
        try:
            size = int(h.get("Content-Length") or 0)
            p = json.loads(self.rfile.read(size)) if 0 < size <= 200_000 else None
        except ValueError:
            p = None
        if not isinstance(p, dict):
            self.close_connection = True
            return self.json(400, {"error": "that could not be read"})
        path = urllib.parse.urlsplit(self.path).path
        try:
            res = chat_do(path.removeprefix("/api/chat/"), p) if path.startswith("/api/chat/") else \
                settings.do(path.removeprefix("/api/settings/"), p) if path.startswith("/api/settings/") else \
                studio_desk.do(path.removeprefix("/api/studio/"), p) if path.startswith("/api/studio/") else None
        except core.Problem as e:
            return self.json(409, {"error": str(e)})
        except Exception as e:
            return self.json(500, {"error": f"Something went wrong ({type(e).__name__})"})
        return self.json(200, res) if res is not None else self.send(404, b"not found", "text/plain")

    def chat(self, path, p):
        try:
            if path == "/api/chat":
                return self.json(200, chat_home())
            if path == "/api/chat/thread":
                return self.json(200, chat_thread(p.get("id", "")))
            if path == "/api/chat/live":
                return self.live(p.get("id", ""))
        except (core.Problem, ValueError, KeyError) as e:
            return self.json(404, {"error": str(e)})
        self.send(404, b"not found", "text/plain")

    def studio(self, path, p):
        """The Studio and Analytics pages (scripts/studio_desk.py)."""
        try:
            if path == "/api/studio":
                return self.json(200, scrub(studio_desk.home()))
            if path == "/api/studio/analytics":
                return self.json(200, scrub(studio_desk.analytics()))
            if path == "/api/studio/video":
                return self.json(200, scrub(studio_desk.one(p.get("id", ""))))
            if path == "/api/studio/film" and core.VID.match(p.get("id", "")):
                return self.film(core.video_file(p["id"]))
        except core.Problem as e:
            return self.json(404, {"error": str(e)})
        except Exception as e:
            return self.json(500, {"error": f"Something went wrong ({type(e).__name__})"})
        self.send(404, b"not found", "text/plain")

    def film(self, f):
        """A finished video, in the parts the player asks for, so a person can jump to any moment."""
        if not f.is_file():
            return self.send(404, b"not found", "text/plain")
        size = f.stat().st_size
        m = re.fullmatch(r"bytes=(\d+)-(\d*)", self.headers.get("Range") or "")
        a = int(m[1]) if m else 0
        b = min(int(m[2]) if m and m[2] else size - 1, size - 1)
        if a > b:
            self.send_response(416)
            self.send_header("Content-Range", f"bytes */{size}")
            self.send_header("Content-Length", "0")
            return self.end_headers()
        self.send_response(206 if m else 200)
        for k, v in (("Content-Type", "video/mp4"), ("Content-Length", str(b - a + 1)), ("Accept-Ranges", "bytes"), ("Cache-Control", "no-store"),
                     ("X-Content-Type-Options", "nosniff"), *((("Content-Range", f"bytes {a}-{b}/{size}"),) if m else ())):
            self.send_header(k, v)
        self.end_headers()
        try:
            with f.open("rb") as src:
                src.seek(a)
                left = b - a + 1
                while left > 0 and (part := src.read(min(left, 1 << 18))):
                    self.wfile.write(part)
                    left -= len(part)
        except OSError:
            return                              # the player closed it

    def live(self, tid):
        """Server-sent events: the answer as it is written."""
        turn = engine.LIVE.get(tid)
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        version = -1
        try:
            while turn:
                seen, now = turn.wait(version, 15)
                self.wfile.write(b": ping\n\n" if seen == version else b"data: " + json.dumps(scrub(now), ensure_ascii=False).encode() + b"\n\n")
                self.wfile.flush()
                version = seen
                if now["state"] == "done":
                    return
                time.sleep(0.06)
            self.wfile.write(b'data: {"state": "done"}\n\n')
        except OSError:
            return                              # the page was closed; the answer carries on

    def do_GET(self):
        if not self.local():
            return self.send(403, b"not allowed", "text/plain")
        url = urllib.parse.urlsplit(self.path)
        if url.path == "/api/chat" or url.path.startswith("/api/chat/"):
            return self.chat(url.path, {k: v[0] for k, v in urllib.parse.parse_qs(url.query).items()})
        if url.path == "/api/studio" or url.path.startswith("/api/studio/"):
            return self.studio(url.path, {k: v[0] for k, v in urllib.parse.parse_qs(url.query).items()})
        if url.path == "/api/settings":
            try:
                return self.json(200, settings.view())
            except core.Problem as e:
                return self.json(409, {"error": str(e)})
        if url.path in STATIC:
            name, ctype = STATIC[url.path]
            return self.send(200, (PUBLIC / name).read_bytes(), ctype)
        if url.path == "/api/snapshot":
            return self.send(200, current(), "application/json")
        if url.path == "/api/list":
            current()
            p = {k: v[0] for k, v in urllib.parse.parse_qs(url.query).items()}
            with LOCK:
                lst = LISTS.get(p.pop("name", ""))
            res = query_list(lst, p, time.time()) if lst else {"error": "No such list."}
            return self.send(200 if lst else 404, json.dumps(res).encode(), "application/json")
        if url.path == "/api/stream":
            return self.stream()
        self.send(404, b"not found", "text/plain")

    def stream(self):
        """Server-sent events: a fresh snapshot whenever something changed."""
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        last, beat = None, time.time()
        try:
            while True:
                body = current()
                sig = SIG_RE.sub(b"", body)     # times that only say "now" are not a change
                if sig != last:
                    self.wfile.write(b"data: " + body + b"\n\n")
                    last, beat = sig, time.time()
                elif time.time() - beat > 15:
                    self.wfile.write(b": ping\n\n")
                    beat = time.time()
                self.wfile.flush()
                time.sleep(2)
        except OSError:
            return                              # the page was closed


SIG_RE = re.compile(rb'"now":[\d.]+,|"t":[\d.]+,"level":"(?:warn|error)","where":"(?:PAUSED|setup|videos)",')


def main():
    try:
        srv = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    except OSError as e:
        if e.errno != errno.EADDRINUSE:
            raise
        sys.exit(f"Port {PORT} is already in use. The dashboard is probably running: open http://127.0.0.1:{PORT}")
    srv.daemon_threads = True
    print(f"Clipper dashboard on http://127.0.0.1:{PORT}  (Control-C stops it)", flush=True)
    threading.Thread(target=renew, daemon=True).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        settings.login_stop()
        engine.stop_all()                       # an answer never carries on with nobody there to read it


if __name__ == "__main__":
    main()
