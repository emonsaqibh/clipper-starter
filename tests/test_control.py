"""Tests of approving in the Studio and of times per platform, with stand-ins for Buffer, YouTube and Telegram. Nothing leaves this
Mac.   .venv/bin/python tests/test_control.py"""
import datetime, http.server, importlib.util, json, os, pathlib, re, shutil, subprocess, sys, tempfile, threading, unittest, urllib.parse

REAL = pathlib.Path(__file__).resolve().parents[1]
TMP = pathlib.Path(tempfile.mkdtemp(prefix="clipper-control-")).resolve()
os.environ["CLIPPER_ROOT"] = str(TMP)
SEEN, REPLY = [], {}
BUFFER, TUBE = {}, {}              # what Buffer and YouTube have: {post: its time}, {video: its status}


class Services(http.server.BaseHTTPRequestHandler):
    def body(self):
        return self.rfile.read(int(self.headers.get("Content-Length") or 0))

    def do_POST(self):
        b = self.body()
        if self.path == "/token":
            return self.out({"access_token": "hour-key"})
        q = json.loads(b)["query"]
        SEEN.append(q)
        pid = (re.search(r'id: "(b-[a-z]+)"', q) or [0, ""])[1]
        if "editPost" in q:
            if REPLY.get("buffer") == "refuse":
                return self.out({"data": {"editPost": {"__typename": "InvalidInputError", "message": "not possible"}}})
            if REPLY.get("buffer") != "ignore":
                BUFFER[pid] = re.search(r'dueAt: "([^"]+)"', q)[1]
            if REPLY.get("buffer") == "lost":
                return self.out({}, 503)
            return self.out({"data": {"editPost": {"__typename": "PostActionSuccess", "post": {"id": pid, "dueAt": BUFFER.get(pid)}}}})
        if "deletePost" in q:
            BUFFER.pop(pid, None)
            return self.out({"data": {"deletePost": {"__typename": "DeletePostSuccess", "id": pid}}})
        self.out({"data": {"post": {"status": REPLY.get("status", "scheduled"), "dueAt": BUFFER.get(pid)}}})

    def do_PUT(self):
        d = json.loads(self.body())
        SEEN.append(("PUT", self.path, d))
        if REPLY.get("tube") != "ignore":
            TUBE[d["id"]] = d["status"]
        self.out({"id": d["id"], "status": TUBE[d["id"]]}, 503 if REPLY.get("tube") == "lost" else 200)

    def do_GET(self):
        vid = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)["id"][0]
        self.out({"items": [{"status": TUBE[vid]}] if vid in TUBE else []})

    def out(self, data, code=200):
        data = json.dumps(data).encode()
        self.send_response(code); self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)

    def log_message(self, *a):
        pass


srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Services)
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = f"http://127.0.0.1:{srv.server_port}"
os.environ.update(CLIPPER_BUFFER_API=BASE, CLIPPER_BUFFER_UPLOADS=BASE, CLIPPER_YOUTUBE_API=BASE, CLIPPER_YOUTUBE_TOKEN=BASE + "/token")
sys.path[:0] = [str(REAL / "scripts"), str(REAL / "lib")]
import studio_desk as desk, telegram_desk as menus  # noqa: E402
import live_control, posting, tg, youtube  # noqa: E402

core, Problem, DAY = desk.core, desk.Problem, datetime.timedelta(days=1)
KEYS = {"buffer": "made-up", "telegram": "made-up"}
core.secret = lambda name: KEYS.get(name, "")
import styles
styles.FIRST = "flat"                    # the films made up here are of the flat style; the others are in test_styles.py
SENT, ROUNDS, ASKED = [], [], []
tg.api = lambda method, data=None, file=None, timeout=60: SENT.append((method, data or {})) or {"message_id": 100 + len(SENT)}
desk.engine.start_round = ROUNDS.append
desk.settings.confirm = lambda what, lines: ASKED.append(what)
VID, OTHER = "CL-0001", "CL-0002"


def at(days=3, hour=20):
    return (core.now() + DAY * days).replace(hour=hour, minute=0, second=0, microsecond=0)


def script(title="Can fish sleep?"):
    tags = ["a", "b", "c", "d", "e"]
    return {"title": title, "voice_language": "en", "caption_language": "en", "scenes": [{"voice": "One.", "shot": "x"}, {"voice": "Two.", "shot": "y"}],
            "post": {"title": title, "description": "A story.", "hashtags": {x: tags for x in core.PLATFORMS},
                     "hashtag_research": [{"tag": t, "what": "used", "url": "https://x.test"} for t in tags]}}


def tap(data, who=7):
    return tg.handle({"callback_query": {"id": "1", "from": {"id": who, "first_name": "Ann"}, "data": data, "message": {"message_id": 5, "chat": {"id": 77}}}})


def write(text, who=7, **more):
    return tg.handle({"message": {"from": {"id": who, "first_name": "Ann"}, "chat": {"id": 77}, "text": text, **more}})


class Control(unittest.TestCase):
    def setUp(self):
        for d in ("state", "videos", "out"):
            shutil.rmtree(TMP / d, ignore_errors=True); (TMP / d).mkdir()
        (TMP / "PAUSED").unlink(missing_ok=True)
        self.env()
        for x in (SEEN, REPLY, SENT, ROUNDS, ASKED, BUFFER, TUBE):
            x.clear()
        KEYS["youtube-upload"] = json.dumps({"id": "c", "secret": "s", "refresh": "r", "name": "T", "scope": " ".join(youtube.SCOPES)})
        posting._MAY["t"] = -1e9
        self.new(VID)

    def env(self, dry=0):
        (TMP / "clipper.env").write_text(f"CLIPPER_DRY_RUN={dry}\nCLIPPER_PLATFORMS=youtube,facebook,instagram\nTELEGRAM_CHAT_ID=77\nTELEGRAM_APPROVER_IDS=7\n")

    def new(self, vid):
        core.write_json(core.VIDEOS / vid / "video.json", {"id": vid, "title": "Can fish sleep?", "voice_language": "en", "caption_language": "en", "topic": {}})
        core.write_json(core.VIDEOS / vid / "script.json", script())
        core.write_json(core.VIDEOS / vid / "facts.json", {"script": core.script_print(vid), "scenes_checked": [1, 2], "claims": []})

    def film(self, vid=VID):
        core.video_file(vid).write_bytes(b"film")
        core.write_json(core.VIDEOS / vid / "render.json", {"script": core.script_print(vid)})

    def scheduled(self, vid=VID, due=None, **by):
        """Waiting on all three: YouTube itself, and Buffer for the others."""
        due = due or at()
        with core.change("posts.json") as d:
            d[vid] = {p: {"state": "scheduled", "id": "yt1" if p == "youtube" else f"b-{p}", "due_at": due.isoformat(), **({"by": "youtube"} if p == "youtube" else {})} for p in core.PLATFORMS}
        BUFFER.update({f"b-{p}": due.astimezone(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z") for p in ("facebook", "instagram")})
        TUBE["yt1"] = {"privacyStatus": "private", "publishAt": due.astimezone(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "embeddable": True, "license": "youtube",
                       "publicStatsViewable": True, "selfDeclaredMadeForKids": False, "containsSyntheticMedia": True, "uploadStatus": "processed"}

    def times(self, vid=VID):
        return {r["platform"]: (r["state"], r["at"]) for r in next(v for v in desk.home()["videos"] if v["id"] == vid)["times"]}

    def mark(self):
        return desk.one(VID)["mark"]

    # ---------------------------------------------------------------- approving
    def test_a_click_in_the_studio_approves_and_telegram_says_so(self):
        tg.ask(VID, "script")
        SENT.clear()
        self.assertEqual(desk.one(VID)["ask"], "script")
        desk.do("approve", {"id": VID, "stage": "script", "mark": self.mark()})
        self.assertEqual(core.approval_problem(VID, "script"), "")
        self.assertEqual((core.where(VID)["stage"], ROUNDS, ASKED), ("script approved", ["tap"], []))      # one click, no window
        self.assertEqual([m for m, _ in SENT], ["editMessageReplyMarkup", "sendMessage"])                  # the old buttons are gone
        self.assertIn("approved by you on Clipper Monitor", SENT[-1][1]["text"])
        self.assertIn("already approved", tap(f"a:{VID}:s:{core.script_print(VID)[:16]}")["answer"])

    def test_a_tap_in_telegram_shows_in_the_studio(self):
        tg.ask(VID, "script")
        self.assertEqual(tap(f"a:{VID}:s:{core.script_print(VID)[:16]}")["answer"], "Approved.")
        self.assertEqual(desk.one(VID)["ask"], "")

    def test_only_the_version_on_the_page(self):
        old = self.mark()
        s = script("Another title")
        core.write_json(core.VIDEOS / VID / "script.json", s)
        core.write_json(core.VIDEOS / VID / "facts.json", {"script": core.script_print(VID), "scenes_checked": [1, 2], "claims": []})
        for bad in (old, "", core.script_print(VID)[:8]):
            with self.assertRaisesRegex(Problem, "changed since you opened it"):
                desk.do("approve", {"id": VID, "stage": "script", "mark": bad})
        with self.assertRaisesRegex(Problem, "does not wait"):
            desk.do("approve", {"id": VID, "stage": "video", "mark": old})
        self.assertTrue(core.approval_problem(VID, "script"))

    def test_nothing_unchecked_can_be_approved(self):
        (core.VIDEOS / VID / "facts.json").unlink()
        self.assertEqual(desk.one(VID)["ask"], "")
        with self.assertRaisesRegex(Problem, "does not wait"):
            desk.do("approve", {"id": VID, "stage": "script", "mark": core.script_print(VID)})

    def test_a_video_and_a_later_change(self):
        desk.do("approve", {"id": VID, "stage": "script", "mark": self.mark()})
        self.film()
        self.assertEqual(desk.one(VID)["ask"], "video")
        desk.do("approve", {"id": VID, "stage": "video", "mark": self.mark()})
        self.assertEqual((core.ready_to_post(VID), core.where(VID)["stage"]), ("", "approved"))
        core.video_file(VID).write_bytes(b"another film")
        self.assertIn("changed after", core.ready_to_post(VID))

    def test_asking_for_a_change(self):
        tg.ask(VID, "script")
        for bad in ("", " x "):
            with self.assertRaisesRegex(Problem, "say what should change"):
                desk.do("change", {"id": VID, "stage": "script", "mark": self.mark(), "text": bad})
        desk.do("change", {"id": VID, "stage": "script", "mark": self.mark(), "text": "Make it shorter"})
        item = next(iter(core.load("inbox.json")["items"].values()))
        self.assertEqual((item["kind"], item["video"], item["stage"], item["text"], ROUNDS), ("change", VID, "script", "Make it shorter", ["tap"]))
        v = desk.one(VID)
        self.assertEqual((v["change"], v["ask"]), ("Make it shorter", ""))

    def test_telegram_being_away_does_not_undo_it(self):
        was, tg.api = tg.api, lambda *a, **k: (_ for _ in ()).throw(Problem("cannot reach Telegram"))
        try:
            desk.do("approve", {"id": VID, "stage": "script", "mark": self.mark()})
        finally:
            tg.api = was
        self.assertEqual(core.approval_problem(VID, "script"), "")

    def test_the_live_site_asks_for_the_password(self):
        class Dash:
            studio_desk, settings, scrub, core = desk, desk.settings, staticmethod(lambda x: x), desk.core
        was = desk.settings.confirm
        try:
            c = live_control.Control(Dash, "key")
            with core.change(live_control.TURNED) as d:
                d["control"] = True
            order = {"area": "studio", "what": "approve", "body": {"id": VID, "stage": "script", "mark": self.mark()}}
            code, got = c.obey(order)
            self.assertEqual((code, got["confirm"]["what"]), (428, f"Approve the script of {VID}?"))
            self.assertTrue(core.approval_problem(VID, "script"))
            self.assertEqual(c.obey({**order, "yes": got["confirm"]["mark"]})[0], 200)
            self.assertEqual(core.approval_problem(VID, "script"), "")
        finally:
            desk.settings.confirm = was

    # ---------------------------------------------------------------- a post that waits is moved where it is
    def test_moving_all_platforms_also_on_youtube(self):
        self.scheduled()
        new = at(4, 18)
        got = desk.do("plan", {"id": VID, "at": new.strftime("%Y-%m-%dT%H:%M")})
        self.assertEqual(got["moved"], ["youtube", "facebook", "instagram"])
        self.assertEqual({p: t for p, (_, t) in self.times().items()}, {p: new.isoformat() for p in core.PLATFORMS})
        put = next(x[2] for x in SEEN if x[0] == "PUT")
        self.assertEqual(put["status"], {"privacyStatus": "private", "embeddable": True, "license": "youtube", "publicStatsViewable": True, "selfDeclaredMadeForKids": False,
                                         "containsSyntheticMedia": True, "publishAt": new.astimezone(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")})
        edits = [q for q in SEEN if "editPost" in q]
        self.assertEqual(len(edits), 2)
        self.assertFalse([q for q in SEEN if "createPost" in q or "deletePost" in q or "text:" in q])       # a text corrected in Buffer stays

    def test_moving_one_platform(self):
        self.scheduled()
        new = at(5, 9)
        desk.do("plan", {"id": VID, "at": new.isoformat(), "platforms": ["youtube"]})
        t = self.times()
        self.assertEqual((t["youtube"][1], t["facebook"][1]), (new.isoformat(), at().isoformat()))
        self.assertFalse([q for q in SEEN if "editPost" in q])

    def test_an_old_youtube_sign_in_says_what_to_do_and_the_others_move(self):
        self.scheduled()
        KEYS["youtube-upload"] = json.dumps({"id": "c", "secret": "s", "refresh": "r", "name": "T"})
        posting._MAY["t"] = -1e9
        new = at(4, 18)
        with self.assertRaisesRegex(Problem, r"Facebook, Instagram changed to .*YouTube was not changed: .*youtube_signin.py"):
            desk.do("plan", {"id": VID, "at": new.isoformat()})
        t = self.times()
        self.assertEqual((t["youtube"][1], t["instagram"][1]), (at().isoformat(), new.isoformat()))
        self.assertIn("sign in once more", next(r for r in desk.one(VID)["times"] if r["platform"] == "youtube")["why"])

    def test_only_what_the_service_has_counts(self):
        self.scheduled()
        for p, key in (("youtube", "tube"), ("facebook", "buffer")):
            REPLY[key] = "ignore"
            with self.assertRaisesRegex(Problem, "did not take"):
                desk.do("plan", {"id": VID, "at": at(4).isoformat(), "platforms": [p]})
            self.assertEqual(self.times()[p][1], at().isoformat())
            REPLY[key] = "lost"                                             # the answer got lost, but the change was made
            desk.do("plan", {"id": VID, "at": at(4).isoformat(), "platforms": [p]})
            self.assertEqual(self.times()[p][1], at(4).isoformat())
        REPLY["buffer"] = "refuse"
        with self.assertRaisesRegex(Problem, "not possible"):
            desk.do("plan", {"id": VID, "at": at(5).isoformat(), "platforms": ["facebook"]})

    def test_what_is_out_stays(self):
        self.scheduled()
        TUBE["yt1"] = {"privacyStatus": "public"}
        with self.assertRaisesRegex(Problem, "too late"):
            desk.do("plan", {"id": VID, "at": at(4).isoformat(), "platforms": ["youtube"]})
        with core.change("posts.json") as d:
            d[VID]["facebook"]["due_at"] = (core.now() - DAY).isoformat()
        with self.assertRaisesRegex(Problem, "already out on Facebook"):
            desk.do("plan", {"id": VID, "at": at(4).isoformat(), "platforms": ["facebook"]})
        v = next(v for v in desk.home()["videos"] if v["id"] == VID)
        self.assertEqual((v["stage"], v["at"]), ("scheduled", at().isoformat()))                          # still to go out elsewhere

    def test_times_that_cannot_be(self):
        self.scheduled(); self.new(OTHER)
        for bad, why in ((core.now() + datetime.timedelta(minutes=5), "20 minutes"), (at(200), "90 days")):
            with self.assertRaisesRegex(Problem, why):
                desk.do("plan", {"id": VID, "at": bad.isoformat()})
        with self.assertRaisesRegex(Problem, f"{VID} already goes out on YouTube"):
            desk.do("plan", {"id": OTHER, "at": at().isoformat(), "platforms": ["youtube"]})
        with self.assertRaisesRegex(Problem, "platform does not exist"):
            desk.do("plan", {"id": VID, "at": at(4).isoformat(), "platforms": ["myspace"]})
        (TMP / "PAUSED").touch()
        with self.assertRaisesRegex(Problem, "paused"):
            desk.do("plan", {"id": VID, "at": at(4).isoformat()})
        self.assertEqual(SEEN, [])

    def test_dry_run_changes_nothing(self):
        self.scheduled(); self.env(1)
        self.assertTrue(desk.do("plan", {"id": VID, "at": at(4).isoformat()})["dry_run"])
        self.assertTrue(desk.do("off", {"id": VID, "platform": "youtube"})["dry_run"])
        self.assertEqual((SEEN, self.times()["youtube"]), ([], ("scheduled", at().isoformat())))

    # ---------------------------------------------------------------- before it is scheduled
    def test_a_time_of_its_own_for_one_platform(self):
        desk.do("plan", {"id": VID, "at": at(3).isoformat()})
        desk.do("plan", {"id": VID, "at": at(5, 9).isoformat(), "platforms": ["youtube"]})
        self.assertEqual(self.times(), {"youtube": ("planned", at(5, 9).isoformat()), "facebook": ("planned", at(3).isoformat()), "instagram": ("planned", at(3).isoformat())})
        self.assertEqual((posting.due_for(VID, "youtube"), posting.due_for(VID, "facebook")), (at(5, 9), at(3)))
        desk.save_dates()                                                   # a round leaves it alone
        self.assertEqual(posting.due_for(VID, "youtube"), at(5, 9))
        desk.do("plan", {"id": VID, "at": "", "platforms": ["youtube"]})
        self.assertEqual(posting.due_for(VID, "youtube"), at(3))
        desk.do("plan", {"id": VID, "at": at(5, 9).isoformat(), "platforms": ["youtube"]})
        desk.do("plan", {"id": VID, "at": at(6).isoformat()})               # one time for all replaces it
        self.assertEqual(posting.due_for(VID, "youtube"), at(6))

    def test_taking_it_off_and_putting_it_back(self):
        desk.do("approve", {"id": VID, "stage": "script", "mark": self.mark()}); self.film()
        desk.do("approve", {"id": VID, "stage": "video", "mark": self.mark()}); ROUNDS.clear()
        self.scheduled()
        self.assertIn("private", desk.do("off", {"id": VID, "platform": "youtube"})["note"])
        self.assertNotIn("publishAt", TUBE["yt1"])
        desk.do("off", {"id": VID, "platform": "facebook"})
        self.assertEqual((sorted(core.load("posts.json")[VID]), "b-facebook" in BUFFER, core.where(VID)["stage"]), (["instagram"], False, "scheduled"))
        for name, args in (("youtube", (VID, at(4).isoformat())), ("buffer", (VID, "x", at(4).isoformat()))):   # Clipper does not put it back by itself
            spec = importlib.util.spec_from_file_location(f"t_{name}", REAL / f"mcp/{name}/server.py")
            m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
            if name == "youtube":
                desk.tg.switches.choose("youtube", "youtube")
            else:
                m._platform = lambda channel: "facebook"
            with self.assertRaisesRegex(Exception, "a person took"):
                m.schedule_video(*args)
        self.assertEqual(ROUNDS, [])
        desk.do("plan", {"id": VID, "at": at(6).isoformat(), "platforms": ["youtube"]})
        self.assertEqual((core.held(VID), core.where(VID)["next"], posting.due_for(VID, "youtube"), ROUNDS), (["facebook"], "schedule on youtube", at(6), ["tap"]))

    def test_off_everywhere_waits_for_a_person(self):
        desk.do("approve", {"id": VID, "stage": "script", "mark": self.mark()}); self.film()
        desk.do("approve", {"id": VID, "stage": "video", "mark": self.mark()})
        for p in core.PLATFORMS:
            desk.do("off", {"id": VID, "platform": p})
        self.assertEqual((core.where(VID)["stage"], core.where(VID)["who"]), ("approved", "person"))

    def test_dropping_takes_it_off_youtube_too(self):
        self.scheduled()
        desk.do("drop", {"id": VID})
        self.assertNotIn("publishAt", TUBE["yt1"])
        self.assertEqual(core.where(VID)["next"], "cancel it in Buffer: facebook, instagram")

    # ---------------------------------------------------------------- the same in Telegram
    def test_the_schedule_in_telegram(self):
        self.scheduled()
        self.assertEqual(write("/schedule"), {"answer": "/schedule"})
        self.assertIn("YouTube: ", SENT[-1][1]["text"])
        tap(f"w:{VID}"); tap(f"w:{VID}:youtube")
        rows = [b["callback_data"] for r in SENT[-1][1]["reply_markup"]["inline_keyboard"] for b in r]
        self.assertTrue(all(len(x.encode()) <= 64 for x in rows))
        pick = next(x for x in rows if re.search(r":\d{12}$", x))
        tap(pick)
        self.assertEqual(self.times()["youtube"][1][:16].replace("-", "").replace("T", "").replace(":", ""), pick[-12:])
        tap(f"w:{VID}:facebook:off")
        self.assertEqual(self.times()["facebook"][0], "off")
        tap(f"w:{VID}:facebook:back")
        self.assertEqual(self.times()["facebook"][0], "planned")
        for bad in (f"w:{VID}:myspace", "w:../x", f"w:{VID}:all:off", f"w:{VID}:youtube:zzz"):
            self.assertIn("don't know", tap(bad)["answer"])
        tap(f"w:{VID}:drop")
        self.assertFalse(core.is_dropped(VID))                              # it asks first
        tap(f"w:{VID}:drop:yes")
        self.assertTrue(core.is_dropped(VID))

    def test_strangers_change_nothing(self):
        self.scheduled()
        self.assertIn("not on", tap(f"w:{VID}:drop:yes", who=8)["answer"])
        self.assertEqual(write("/schedule", who=8), {})
        self.assertFalse(core.is_dropped(VID))

    def test_a_typed_time(self):
        self.scheduled()
        ask = tap(f"w:{VID}:instagram:type")["ask"]
        with core.change("questions.json") as d:
            d["50"] = {k: ask[k] for k in ("video", "stage")}
        new = at(4, 18)
        self.assertIn("Instagram", write(f"{new:%d %b} 6 pm", reply_to_message={"message_id": 50})["say"])
        self.assertEqual(self.times()["instagram"][1], new.isoformat())
        self.assertFalse((core.load("inbox.json").get("items")))            # it is a time, not a wish for Clipper

    def test_how_people_write_a_time(self):
        now = core.now()
        nxt = lambda n: (now + DAY * n).date()
        for text, day, clock in (("tomorrow 6 pm", nxt(1), "18:00"), ("Tomorrow at 8:30 PM", nxt(1), "20:30"), (f"{nxt(3)} 20:15", nxt(3), "20:15"), (f"{nxt(4):%d %B}, 9 am", nxt(4), "09:00"),
                                 (f"{nxt(4):%b %d} 12 pm", nxt(4), "12:00"), (f"{nxt(2):%A} 7pm", nxt(2), "19:00"), (f"{nxt(2)}T21:00", nxt(2), "21:00")):
            t = menus.read_time(text)
            self.assertEqual((t.date(), f"{t:%H:%M}") if t else None, (day, clock), text)
        for bad in ("soon", "24 Dec", "after lunch 5 pm", "13 pm", "31 Feb 5 pm", "99:99"):
            self.assertIsNone(menus.read_time(bad), bad)

    def test_ideas_in_telegram(self):
        self.assertIn("Added", write("/idea Do whales sing")["say"])
        write("/ideas")
        key = next(iter(desk.ideas()))
        tap(f"i:{key}")
        self.assertIn(f"i:{key}:bn", json.dumps(SENT[-1][1]))
        self.assertIn("started", tap(f"i:{key}:bn")["answer"])
        self.assertIn("already answered", tap(f"i:{key}:no")["answer"])

    # ---------------------------------------------------------------- groups Clipper suggests, and what Clipper itself may do
    def test_a_suggested_group_in_the_studio(self):
        g = {"name": "Tips", "subject": "s", "audience": "a", "voice_language": "en", "caption_language": "en", "seconds": 30, "slots": [{"day": "sun", "time": "20:00"}], "style": ""}
        tg.ask_group(g)
        p = desk.home()["proposals"][0]
        with self.assertRaisesRegex(Problem, "changed or was answered"):
            desk.do("proposal", {"id": p["id"], "yes": True, "mark": "x"})
        desk.do("proposal", {"id": p["id"], "yes": True, "mark": p["mark"]})
        self.assertEqual((desk.groups.all_()[p["id"]]["state"], desk.home()["proposals"], len(ASKED)), ("active", [], 1))

    def test_clippers_own_tools(self):
        spec = importlib.util.spec_from_file_location("t_planner", REAL / "mcp/planner/server.py")
        planner = importlib.util.module_from_spec(spec); spec.loader.exec_module(planner)
        self.scheduled()
        planner.set_time(VID, at(4).isoformat(), "youtube")
        self.assertEqual(self.times()["youtube"][1], at(4).isoformat())
        planner.take_off(VID, "instagram", "Ann asked for it")
        self.assertEqual(self.times()["instagram"][0], "off")
        self.assertIn("due_at", planner.next_slot(VID, "facebook"))
        self.assertFalse([t for t in dir(planner) if "approve" in t.lower()])                              # no tool can approve

    @unittest.skipUnless((REAL / "hooks/guard.py").exists(), "no guard in this copy")
    def test_the_guard_knows_the_new_tools(self):
        for want, tool, who in ((0, "set_time", ""), (0, "set_time", "publisher"), (0, "take_off", "publisher"), (0, "next_slot", "publisher")):
            r = subprocess.run(["python3", str(REAL / "hooks/guard.py")], text=True, capture_output=True, env={**os.environ, "CLAUDE_CONFIG_DIR": str(TMP / ".claude-home")},
                               input=json.dumps({"tool_name": f"mcp__planner__{tool}", "tool_input": {}, "agent_type": who}))
            self.assertEqual(r.returncode, want, (tool, who, r.stderr))


if __name__ == "__main__":
    try:
        unittest.main(verbosity=1)
    finally:
        srv.shutdown(); shutil.rmtree(TMP, ignore_errors=True)
