"""Tests of the Studio and Analytics pages' engine, on a made-up Clipper.   .venv/bin/python tests/test_desk.py"""
import datetime, json, os, pathlib, shutil, sys, tempfile, unittest

REAL = pathlib.Path(__file__).resolve().parents[1]
TMP = pathlib.Path(tempfile.mkdtemp(prefix="clipper-desk-")).resolve()
os.environ["CLIPPER_ROOT"] = str(TMP)
sys.path.insert(0, str(REAL / "scripts"))
import studio_desk as desk  # noqa: E402

core, groups = desk.core, desk.groups
Problem, DAY = core.Problem, datetime.timedelta(days=1)
GROUP = {"name": "Daily AI tips", "subject": "AI tips", "audience": "Office workers", "voice_language": "en", "caption_language": "en",
         "seconds": 35, "slots": [{"day": d, "time": "20:00"} for d in groups.DAYS], "style": "friendly"}
ROUNDS = []
desk.engine.start_round = ROUNDS.append
ASKED = []
desk.settings.confirm = lambda what, lines: ASKED.append(what)


def posted(n, views, age, fmt="One trick", secs=30, gid="G01"):
    """A video that went out `age` days ago and has `views` a day later."""
    vid = f"CL-{n:04d}"
    due = core.now() - DAY * age
    core.write_json(core.VIDEOS / vid / "video.json", {"title": f"Video {n}", "group": gid, "topic": {}, "made": (due - DAY * 2).isoformat()})
    core.write_json(core.VIDEOS / vid / "plan.json", {"format": fmt, "seconds": secs, "hook": f"hook {n}"})
    with core.change("posts.json") as d:
        d[vid] = {"youtube": {"state": "scheduled", "due_at": due.isoformat(), "id": f"b{n}"}}
    if views:
        with core.change(desk.NUMBERS) as d:
            d[vid] = {"youtube": {f"{due + DAY:%Y-%m-%d}": {"views": views, "reactions": views // 10}}}
    return vid


class Desk(unittest.TestCase):
    def setUp(self):
        shutil.rmtree(TMP, ignore_errors=True)
        for d in ("videos", "state", "out/logs"):
            (TMP / d).mkdir(parents=True)
        self.env(0)
        ROUNDS.clear()

    def env(self, dry):
        (TMP / "clipper.env").write_text(f"CLIPPER_PLATFORMS=youtube\nCLIPPER_DRY_RUN={dry}\nCLIPPER_MONTHLY_USD=10\n")

    def free(self, n=0):
        """The n-th posting time that is at least two days away."""
        return [x["at"] for x in desk.slots() if desk.when(x["at"]) > core.now() + DAY * 2][n]

    def test_a_group(self):
        gid = desk.do("group", GROUP)["id"]
        self.assertEqual((gid, groups.all_()[gid]["state"]), ("G01", "active"))
        desk.do("group", {"id": gid, "seconds": 25})
        self.assertEqual((groups.all_()[gid]["seconds"], groups.all_()[gid]["name"]), (25, "Daily AI tips"))
        desk.do("group-on", {"id": gid, "on": False})
        self.assertEqual((groups.all_()[gid]["state"], desk.slots()), ("paused", []))
        desk.do("group", {"id": gid, "seconds": 30})
        self.assertEqual(groups.all_()[gid]["state"], "paused")            # a change does not turn it on
        with self.assertRaisesRegex(Problem, "seconds must be"):
            desk.do("group", {**GROUP, "seconds": 500})
        with self.assertRaisesRegex(Problem, "no longer exists"):
            desk.do("group-on", {"id": "G99", "on": True})

    def test_a_group_needs_a_yes_on_this_mac(self):
        def no(what, lines):
            raise Problem("nobody pressed Save")
        gid, was = desk.do("group", GROUP)["id"], desk.settings.confirm
        desk.settings.confirm = no
        try:
            for what, p in (("group", GROUP), ("group", {"id": gid, "seconds": 20})):
                with self.assertRaisesRegex(Problem, "nobody pressed"):
                    desk.do(what, p)
            self.assertEqual({k: g["seconds"] for k, g in groups.all_().items()}, {gid: 35})
            desk.do("group-on", {"id": gid, "on": False})                  # being more careful needs no window
            with self.assertRaisesRegex(Problem, "nobody pressed"):
                desk.do("group-on", {"id": gid, "on": True})
            self.assertEqual(groups.all_()[gid]["state"], "paused")
        finally:
            desk.settings.confirm = was

    def test_an_idea_becomes_a_video(self):
        desk.do("group", GROUP)
        key = desk.do("idea", {"title": "Sort your inbox in a minute", "group": "G01"})["id"]
        at = self.free()
        desk.do("plan", {"id": key, "at": at})
        vid = desk.do("make", {"id": key})["video"]
        info = core.read(vid, "video.json")
        self.assertEqual((info["group"], info["voice_language"], info["planned"]["at"], info["planned"]["by"]), ("G01", "en", at, "person"))
        self.assertEqual(ROUNDS, ["tap"])
        for what in ("make", "skip", "plan"):
            with self.assertRaisesRegex(Problem, "already answered"):
                desk.do(what, {"id": key, "at": at})
        self.assertEqual(len(core.all_videos()), 1)

    def test_paused_keeps_it_for_later(self):
        (TMP / "PAUSED").touch()
        key = desk.do("idea", {"title": "An idea"})["id"]
        with self.assertRaisesRegex(Problem, "choose a language"):
            desk.do("make", {"id": key})
        self.assertTrue(desk.do("make", {"id": key, "language": "bn"})["paused"])
        self.assertEqual(ROUNDS, [])

    def test_the_scouts_ideas(self):
        desk.do("group", GROUP)
        core.write_json(core.STATE / "topics.json", {"T1": {"title": "Scout's idea", "why": "x", "angle": "y", "state": "sent", "group": "G01", "score": 80, "at": core.stamp()}})
        desk.do("skip", {"id": "T1"})
        self.assertEqual(core.load("topics.json")["T1"]["state"], "skipped")
        desk.do("unskip", {"id": "T1"})
        vid = desk.do("make", {"id": "T1"})["video"]
        self.assertEqual((core.load("topics.json")["T1"]["state"], core.read(vid, "video.json")["topic"]["score"]), ("picked", 80))

    def test_dates_never_clash(self):
        desk.do("group", GROUP)
        ids = [desk.do("idea", {"title": f"Idea {i}", "group": "G01"})["id"] for i in range(4)]
        a, b = self.free(0), self.free(1)
        one = desk.do("make", {"id": ids[0]})["video"]
        desk.do("plan", {"id": ids[1], "at": a})
        with self.assertRaisesRegex(Problem, "already planned"):
            desk.do("plan", {"id": one, "at": a})
        desk.do("plan", {"id": one, "at": b})
        two = desk.do("make", {"id": ids[2]})["video"]
        got = {v: t.isoformat() for v, (t, _) in desk.dates().items()}
        self.assertEqual(got[one], b)
        self.assertEqual(len({got[one], got[two], a}), 3)
        self.assertEqual(core.read(two, "video.json")["planned"], {"at": got[two], "reads": core.nice(desk.when(got[two])), "by": "auto"})
        for at in ("2020-01-01T20:00", "2999-01-01T20:00", "soon"):
            with self.assertRaisesRegex(Problem, "at least 2 hours"):
                desk.do("plan", {"id": one, "at": at})
        desk.do("plan", {"id": one, "at": ""})
        self.assertEqual(desk.dates()[one][1], "auto")

    def test_a_missed_date_moves(self):
        desk.do("group", GROUP)
        vid = desk.do("make", {"id": desk.do("idea", {"title": "Late one", "group": "G01"})["id"]})["video"]
        desk._date(vid, core.now() - DAY, "person")
        desk.save_dates()
        self.assertGreater(desk.when(core.read(vid, "video.json")["planned"]["at"]), core.now())

    def test_dates_follow_the_groups_times(self):
        desk.do("group", GROUP)
        auto, own = (desk.do("make", {"id": desk.do("idea", {"title": t, "group": "G01"})["id"]})["video"] for t in ("Auto one", "Own one"))
        at = self.free(3)
        desk.do("plan", {"id": own, "at": at})
        desk.do("group", {"id": "G01", "slots": [{"day": d, "time": "09:15"} for d in groups.DAYS]})
        got = desk.dates()
        self.assertEqual((f"{got[auto][0]:%H:%M}", got[own][0].isoformat()), ("09:15", at))     # a date a person chose stays

    def test_the_jobs_prepare(self):
        import run_job
        desk.do("group", GROUP)
        key = desk.do("idea", {"title": "Due soon", "group": "G01"})["id"]
        desk.do("plan", {"id": key, "at": (core.now() + DAY).isoformat()})
        run_job.prepare("round")
        self.assertEqual(desk.ideas()[key]["state"], "picked")
        posted(50, 0, 2)
        was = desk._buffer
        desk._buffer = lambda: (_ for _ in ()).throw(Problem("no key yet"))
        try:
            run_job.prepare("topics")                                      # says so in the log, and the job goes on
        finally:
            desk._buffer = was
        self.assertIn("no key yet", next((TMP / "out/logs").glob("*topics.log")).read_text())

    def test_a_date_does_not_touch_approvals(self):
        desk.do("group", GROUP)
        vid = desk.do("make", {"id": desk.do("idea", {"title": "Approved one", "group": "G01"})["id"]})["video"]
        s = {"title": "t", "voice_language": "en", "caption_language": "en", "scenes": [{"voice": "a", "shot": "b"}], "post": {"title": "t", "description": "d", "hashtags": {x: ["x", "b", "c", "d", "e"] for x in ("youtube", "facebook", "instagram")},
                     "hashtag_research": [{"tag": t, "what": "used a lot", "url": "https://x.test"} for t in ("x", "b", "c", "d", "e")]}}
        core.write_json(core.VIDEOS / vid / "script.json", s)
        (core.VIDEOS / vid / "final.mp4").write_bytes(b"film")
        core.write_json(core.VIDEOS / vid / "render.json", {"script": core.script_print(vid)})
        was = core.script_print(vid), core.video_print(vid)
        desk.do("plan", {"id": vid, "at": self.free(2)})
        self.assertEqual((core.script_print(vid), core.video_print(vid)), was)

    def test_planned_ideas_start_in_time(self):
        desk.do("group", GROUP)
        near, far = (desk.do("idea", {"title": t, "group": "G01"})["id"] for t in ("Near one", "Far one"))
        desk.do("plan", {"id": near, "at": (core.now() + DAY * 2).isoformat()})
        desk.do("plan", {"id": far, "at": (core.now() + DAY * 20).isoformat()})
        self.assertEqual(len(desk.start_due()), 1)
        self.assertEqual([desk.ideas()[k]["state"] for k in (near, far)], ["picked", "idea"])

    def test_numbers(self):
        new, old = posted(1, 0, 2), posted(2, 0, 200)
        asked = []

        def read(vid):
            asked.append(vid)
            return {"youtube": {"numbers": [{"type": "views", "value": 120}, {"type": "reach", "value": 0}, {"type": "postCount", "value": 1}]}}
        self.assertEqual(desk.fetch(read), {"videos": 1})
        self.assertEqual(asked, [new])                                     # too old ones are left alone
        self.assertEqual(desk.fetch(read), {"videos": 0})                  # once a day is enough
        row = next(v for v in desk.posted() if v["id"] == new)
        self.assertEqual((row["views"], row["week"], sum(row["days"].values())), (120, 120, 120))
        self.assertIsNone(next(v for v in desk.posted() if v["id"] == old)["platforms"]["youtube"])

        def refused(vid):
            raise Problem("the key was refused")
        posted(3, 0, 1)
        with self.assertRaisesRegex(Problem, "refused"):
            desk.fetch(refused)
        self.assertIn("refused", desk.analytics()["fetched"]["problem"])
        self.env(1)
        with self.assertRaisesRegex(Problem, "dry run"):
            desk.fetch(read)

    def test_zero_is_not_a_number(self):
        posted(1, 0, 2)
        desk.fetch(lambda vid: {"youtube": {"numbers": [{"type": "views", "value": 0}]}})
        self.assertEqual(core.load(desk.NUMBERS), {})

    def test_lessons_need_enough_videos(self):
        desk.do("group", GROUP)
        for i in range(4):
            posted(i, 1000, 10 + i, "Before and after")
        for i in range(4, 7):
            posted(i, 400, 10 + i, "List")
        self.assertEqual(desk.lessons(desk.posted())["list"], [])
        posted(7, 400, 20, "List")
        posted(8, 90_000, 1, "List")                                       # too young to count
        got = desk.lessons(desk.posted())
        best = next(x for x in got["list"] if x["kind"] == "Before and after")
        self.assertEqual((best["times"], best["videos"], got["have"]), (2.5, 4, 8))
        self.assertEqual(len([x for x in got["list"] if x["trait"] == "format"]), 1)   # "List" is only its mirror image
        desk.write_lessons()
        text = desk.LESSONS.read_text()
        self.assertIn("“Before and after” videos get 2.5 times", text)
        self.assertNotIn("90,000", text)

    def test_drop(self):
        vid = posted(1, 0, -5)
        desk.do("drop", {"id": vid})
        self.assertEqual((core.is_dropped(vid), ROUNDS), (True, ["tap"]))
        for bad in ("../x", "CL-9999"):
            with self.assertRaises(Problem):
                desk.do("drop", {"id": bad})

    def test_only_what_waits_can_be_approved(self):
        desk.do("group", GROUP)
        vid = desk.do("make", {"id": desk.do("idea", {"title": "One idea", "group": "G01"})["id"]})["video"]
        with self.assertRaisesRegex(Problem, "does not wait for an answer"):
            desk.do("approve", {"id": vid, "stage": "script", "mark": "0" * 64})
        self.assertFalse((core.STATE / "approvals.json").exists())

    def test_the_pages(self):
        desk.do("group", GROUP)
        posted(1, 500, 4)
        desk.do("make", {"id": desk.do("idea", {"title": "One idea", "group": "G01"})["id"]})
        desk.do("goal", {"views": 5000})
        home, a = desk.home(), desk.analytics()
        self.assertEqual(sorted(v["stage"] for v in home["videos"]), ["picked", "posted"])
        self.assertEqual((a["goal"], len(a["rows"]), a["making"]["mine"], a["making"]["days"]), (5000, 1, 1, 2.0))
        self.assertEqual(desk.one("CL-0001")["numbers"]["views"], 500)
        json.dumps([home, a, desk.one("CL-0001")])
        with self.assertRaisesRegex(Problem, "whole number"):
            desk.do("goal", {"views": -1})


if __name__ == "__main__":
    try:
        unittest.main(exit=False)
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
