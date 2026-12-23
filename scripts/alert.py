"""Tell the approvers in Telegram that a job failed. Used by run-job.sh."""
import pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "lib"))
import core, tg
try:
    tg.send(f"⚠️ {sys.argv[1]}\n\n{sys.argv[2][-1200:]}")
    print("alert sent" if not core.dry() else "dry run: alert saved")
except Exception as e:
    print(f"alert not sent: {e}")
