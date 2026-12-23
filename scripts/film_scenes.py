"""Films the final version of videos in true 3D in the background, one after the other. It takes about three hours for a
cinematic one, and half an hour for one in the style Faceless 3D.

lib/styled.py starts this when a video is ready for it, and every job looks whether it has to go on (run_job.py), for example after
a restart of the Mac. It stops while Clipper is paused, and when the video was dropped or its script, storyboard or style changed.
When a video is ready it starts a round, which checks it and sends it to a person.
"""
import fcntl, os, pathlib, subprocess, sys, time

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1] / "lib"), str(pathlib.Path(__file__).resolve().parent)]
import core, film, styled  # noqa: E402

LOCK = core.OUT / "logs" / ".film-scenes.lock"


def note(vid: str, **new) -> None:
    f = core.folder(vid) / styled.FILMING
    if f.exists():
        core.write_json(f, {**core.read(vid, styled.FILMING), **new})


def stopper(vid: str):
    """Asked before every picture: must it stop? Every few seconds it also writes down how far it is."""
    last = [0.0]

    def stop() -> bool:
        if time.time() - last[0] < 5:
            return False
        last[0] = time.time()
        if core.paused() or core.is_dropped(vid) or styled.filming(vid)[1:] != ("",):
            return True
        note(vid, done=styled.pictures())
        return False
    return stop


def one(vid: str) -> bool:
    """True when there is something for a person or a round to do: the video is ready, or it could not be made."""
    styled.HERE = stopper(vid)
    try:
        done = film.render(vid, False)
    except core.Problem as e:
        note(vid, failed=str(e)[:300])
        return True
    except Exception as e:
        note(vid, failed=f"{type(e).__name__}: {e}"[:300])
        return True
    if done.get("stopped"):
        return False
    (core.folder(vid) / styled.FILMING).unlink(missing_ok=True)
    return True


def main() -> None:
    LOCK.parent.mkdir(parents=True, exist_ok=True)
    with LOCK.open("w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return                              # it already runs
        awake = subprocess.Popen(["/usr/bin/caffeinate", "-i", "-w", str(os.getpid())])       # the Mac may not fall asleep in the middle
        os.nice(10)
        try:
            while not core.paused() and (todo := styled.waiting()):
                if one(todo[0]):
                    if why := core.read(todo[0], styled.FILMING).get("failed"):
                        subprocess.run([sys.executable, str(pathlib.Path(__file__).with_name("alert.py")), f"{todo[0]} could not be filmed", why], timeout=120)
                    else:
                        import engine
                        engine.start_round("tap")
        finally:
            awake.terminate()


if __name__ == "__main__":
    main()
