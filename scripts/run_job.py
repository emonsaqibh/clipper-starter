"""Runs one Clipper job (a file in .claude/commands) with Claude and writes its log. Started by run-job.sh.

    run-job.sh <job> [schedule | manual | tap | chat]

One job of a kind at a time. When a tap comes in while a round is running, the round goes once more afterwards, so
nothing a person asked for is missed.
"""
import fcntl, pathlib, re, subprocess, sys, time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import engine
import limits
import orders
import send_videos
import studio_desk
import styled
from engine import core

LOGS = core.OUT / "logs"


def log(job, text):
    with (LOGS / f"{core.now():%Y-%m-%d}-{job}.log").open("a", encoding="utf-8") as f:
        f.write(f"{core.now():%Y-%m-%d %H:%M:%S} {text}\n")


def nothing_to_do(source) -> bool:
    """A scheduled round with nothing to do costs nothing: Claude is not started."""
    todo = engine.waiting()
    if core.dry() and source == "schedule":      # in dry run nobody is really asked, so these would come back every time
        todo = {x for x in todo if x[1] not in ("script ready", "video ready")}
    return not todo and not engine.changes_waiting()


def prepare(job) -> None:
    """What needs no Claude: start planned ideas in time and give videos their dates; fetch views before new ideas are
    looked for, so the scout knows what worked. A problem here never stops the job."""
    try:
        if job == "round":
            studio_desk.before_round()
        elif job == "topics" and not core.dry() and studio_desk.out_now():
            studio_desk.fetch()
    except Exception as e:
        log(job, f"  could not prepare {job}: {e if isinstance(e, core.Problem) else type(e).__name__}")


def run(job, source) -> bool:
    """False when it failed."""
    prepare(job)
    if job == "round" and nothing_to_do(source):
        return True
    why = limits.stop()
    if why:                             # the approver was told when the limit was reached (scripts/limits.py)
        log(job, f"skipped {job}: {why}")
        return True
    c = engine.job_model(job)
    log(job, f"=== start {job}" + (" (manual)" if source == "manual" else ""))
    steps = (engine.REPO / ".claude" / "commands" / f"{job}.md").read_text(encoding="utf-8")
    steps = re.sub(r"\A---\n.*?\n---\n", "", steps, flags=re.S)
    turn = engine.Turn(engine.JOB_SECS)
    try:
        done = turn.run(engine.command(c["model"], c["effort"]), engine.situation(f"the job {job}") + f"Run the Clipper job '{job}' now.\n\n{steps}")
    except Exception as e:
        done = {"ok": False, "why": f"{type(e).__name__}: {e}"}
    with (LOGS / f"{core.now():%Y-%m-%d}-{job}.log").open("a", encoding="utf-8") as f:
        f.write(f"  {engine.MODELS[c['model']]['name']}, {c['effort']} effort: {c['why']}\n" + "".join(f"  {x}\n" for x in (done.get("text") or "").splitlines()))
    if done["ok"]:
        log(job, f"=== done {job}")
        return True
    log(job, f"=== FAILED {job} ({done.get('why', '')})")
    subprocess.run([sys.executable, str(engine.REPO / "scripts" / "alert.py"), f"Clipper's job {job} failed", done.get("why", "")], timeout=120)
    return False


def main():
    job, source = (sys.argv[1:] + ["", ""])[:2]
    LOGS.mkdir(parents=True, exist_ok=True)
    if not re.fullmatch(r"[a-z][\w-]*", job) or not (engine.REPO / ".claude" / "commands" / f"{job}.md").is_file():
        sys.exit(f"there is no job {job!r}")
    source = source or "schedule"
    if core.paused():
        if source != "schedule":
            log(job, f"skipped {job}: Clipper is paused")
        print("Clipper is paused, so nothing was started.")
        return
    orders.start()                      # work from Telegram that was left when Clipper was paused or the Mac restarted
    styled.start()                      # and a cinematic video that is still being filmed
    again = LOGS / f".{job}.again"
    with (LOGS / f".{job}.lock").open("w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            if source != "schedule":
                again.touch()
            print(f"{job} is already running.")
            return
        again.unlink(missing_ok=True)
        began = time.time()
        good = run(job, source)
        while good and again.exists() and not core.paused():
            again.unlink()
            good = run(job, "tap")
        send_videos.send_new(began, lambda text: log(job, text))        # also after a round with nothing to do, and after a failed one
    sys.exit(0 if good else 1)


if __name__ == "__main__":
    main()
