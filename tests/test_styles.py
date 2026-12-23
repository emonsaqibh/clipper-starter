"""Tests for the styles of a video: choosing one, drawing in it, and filming in the background. They run in a temporary folder with
made-up keys and a local stand-in for Telegram: nothing leaves this Mac.   .venv/bin/python tests/test_styles.py"""
import copy, http.server, importlib.util, json, os, pathlib, re, shutil, sys, tempfile, threading, unittest

REAL = pathlib.Path(__file__).resolve().parents[1]
TMP = pathlib.Path(tempfile.mkdtemp(prefix="clipper-styles-"))
os.environ["CLIPPER_ROOT"] = str(TMP)
SEEN = []


class Fake(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        SEEN.append((self.path.rsplit("/", 1)[1], json.loads(body) if body[:1] == b"{" else body))
        data = json.dumps({"ok": True, "result": {"message_id": len(SEEN)}}).encode()
        self.send_response(200); self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)

    def log_message(self, *a):
        pass


srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Fake)
threading.Thread(target=srv.serve_forever, daemon=True).start()
os.environ["CLIPPER_TELEGRAM_API"] = f"http://127.0.0.1:{srv.server_port}"
sys.path[:0] = [str(REAL / "lib"), str(REAL / "scripts")]
import animate, cinema, core, film, film_scenes, styled, styles, switches, tg  # noqa: E402
import engine, studio_desk  # noqa: E402
core.secret = lambda name: "made-up-key"
ROUNDS = []
engine.start_round = ROUNDS.append
styled.start = lambda: None                 # the tests film themselves
SETTINGS = {"CLIPPER_DRY_RUN": "0", "TELEGRAM_CHAT_ID": "77", "TELEGRAM_APPROVER_IDS": "7", "CLIPPER_PLATFORMS": "youtube", "CLIPPER_MONTHLY_USD": "0", "CLIPPER_MIN_SOURCES": "2"}
TAGS = ("ai", "b", "c", "d", "e")
SCRIPT = {"title": "Why mosquitoes pick you", "voice_language": "en", "caption_language": "en",
          "scenes": [{"voice": "Five people sit here.", "shot": "a sofa", "screen": "Only you"}, {"voice": "It bites you.", "shot": "a close-up"}],
          "post": {"title": "Why you", "description": "One reason.", "hashtags": {x: list(TAGS) for x in ("youtube", "facebook", "instagram")},
                   "hashtag_research": [{"tag": t, "what": "used a lot", "url": "https://x.test"} for t in TAGS]}}
SCENE = {"place": "room", "light": "night", "people": [{"id": "man", "look": "man", "at": [0, .3], "keys": [{"t": 1, "right": "up"}]}],
         "things": [{"id": "sofa", "model": "sofa", "at": [0, -.3]}, {"id": "cup", "parts": [{"shape": "box", "size": [.2, .2, .2]}, {"shape": "ball", "size": [.1, .1, .1], "at": [0, .1, 0], "cut": True}], "at": [1, .3]}],
         "camera": [{"t": 0, "on": "man", "frame": "wide"}, {"t": .5, "on": "man.hand", "frame": "close"}], "labels": [{"text": "Only you", "on": "man"}]}


def server(name):
    spec = importlib.util.spec_from_file_location(f"{name}_server", REAL / f"mcp/{name}/server.py")
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


def tap(data, message, who=7, rows=None):
    return tg.handle({"callback_query": {"id": "1", "from": {"id": who, "first_name": "Ann"}, "data": data,
                                         "message": {"message_id": message, "chat": {"id": 77}, "reply_markup": {"inline_keyboard": rows or []}}}})


class Base(unittest.TestCase):
    def setUp(self):
        for d in ("state", "videos", "out"):
            shutil.rmtree(TMP / d, ignore_errors=True)
        (TMP / "PAUSED").unlink(missing_ok=True)
        (TMP / "clipper.env").write_text("\n".join(f"{k}={v}" for k, v in SETTINGS.items()), encoding="utf-8")
        shutil.copy(REAL / "brand.json", TMP / "brand.json")
        SEEN.clear(); ROUNDS.clear()
        styled.HERE = False

    def video(self, script=True):
        vid = tg.new_video({"title": "Why you", "why": "now", "angle": "a sofa"}, "en", "en")
        if script:
            core.write_json(core.folder(vid) / "script.json", SCRIPT)
            core.write_json(core.folder(vid) / "facts.json", {"script": core.script_print(vid), "scenes_checked": [1, 2], "claims": []})
        return vid

    def asked(self, vid):
        """Send the script; its message ID and buttons."""
        tg.ask(vid, "script")
        return core.load("asked.json")[vid]["script"]["message"], SEEN[-1][1]["reply_markup"]["inline_keyboard"]

    def approved(self, style):
        vid = self.video()
        message, rows = self.asked(vid)
        styles.choose(vid, style)
        tap(next(b["callback_data"] for r in rows for b in r if b["callback_data"].startswith("a:")), message)
        self.assertEqual(core.approval_problem(vid, "script"), "")
        return vid

    def voices(self, vid, draft):
        film.voice_folder(vid, draft).mkdir(exist_ok=True)
        for i, secs in ((1, 1.2), (2, .9)):
            film.ffmpeg("-f", "lavfi", "-i", f"sine=frequency=300:duration={secs}", film.voice_file(vid, i, draft))


class Choosing(Base):
    def test_new_videos_are_cozy_and_old_ones_stay(self):
        vid, old = self.video(), self.video()
        core.write_json(core.folder(old) / "storyboard.json", {"scenes": [{"card": {"heading": "Only you"}}] * 2})
        self.assertEqual((styles.of(vid), styles.of(old)), ("cozy", "flat"))
        switches.choose("style", "paper")
        self.assertEqual((styles.of(vid), styles.of(old)), ("paper", "flat"))
        self.assertEqual(film.storyboard_problems(old, core.read(old, "storyboard.json")["scenes"]), [])

    def test_the_script_comes_with_every_style_and_a_tick(self):
        vid = self.video()
        message, rows = self.asked(vid)
        flat = [(b["text"], b["callback_data"]) for r in rows for b in r]
        self.assertEqual([d.split(":")[2] for _, d in flat if d.startswith("y:")], [*styles.ALL, "see"])
        self.assertEqual([t for t, _ in flat if t.startswith("✓")], ["✓ ☕ Cozy story"])
        self.assertTrue(all(len(d.encode()) <= 64 for _, d in flat))
        self.assertTrue({"a", "c", "d"} <= {d[0] for _, d in flat})
        did = tap(f"y:{vid}:clay", message, rows=rows)
        self.assertIn("Clay friends", did["answer"])
        self.assertEqual((styles.of(vid), SEEN[-1][0]), ("clay", "editMessageReplyMarkup"))
        now = SEEN[-1][1]["reply_markup"]["inline_keyboard"]
        self.assertEqual([b["text"] for r in now for b in r if b["text"].startswith("✓")], ["✓ 🟠 Clay friends"])
        self.assertEqual(now[-2:], rows[-2:])                       # Approve, Change and Drop are still there
        self.assertTrue(core.approval_problem(vid, "script"))       # a style is not a yes
        n = len(SEEN)
        tap(f"y:{vid}:clay", message, rows=now)                     # nothing to change: Telegram would refuse it
        self.assertEqual(len(SEEN), n)
        yes = tap(next(d for _, d in flat if d.startswith("a:")), message, rows=now)
        self.assertIn("Style: 🟠 Clay friends", yes["say"])
        switches.choose("style", "ink")
        self.assertEqual(styles.of(vid), "clay")

    def test_approve_without_choosing_keeps_what_was_ticked(self):
        vid = self.video()
        message, rows = self.asked(vid)
        tap(rows[-2][0]["callback_data"], message)
        switches.choose("style", "pixel")
        self.assertEqual(core.read(vid, "video.json")["style"], "cozy")

    def test_only_the_right_person_and_the_newest_script(self):
        vid = self.video()
        message, rows = self.asked(vid)
        self.assertTrue(tap(f"y:{vid}:clay", message, who=8)["alert"])
        self.assertTrue(tap(f"y:{vid}:clay", message + 1)["alert"])
        self.assertTrue(tap(f"y:{vid}:marble", message)["alert"])
        self.assertTrue(tap("y:../x:clay", message)["alert"])
        core.write_json(core.folder(vid) / "script.json", {**SCRIPT, "title": "Other words"})
        self.assertTrue(tap(f"y:{vid}:clay", message)["alert"])
        self.assertEqual(styles.of(vid), "cozy")

    def test_a_look_at_the_styles(self):
        vid = self.video()
        message, rows = self.asked(vid)
        tap(f"y:{vid}:see", message, rows=rows)
        self.assertEqual(SEEN[-1][0], "sendPhoto")
        self.assertIn(b"\xff\xd8\xff", SEEN[-1][1])

    def test_the_studio_does_the_same(self):
        vid = self.video()
        self.asked(vid)
        v = studio_desk.one(vid)
        self.assertEqual([s["id"] for s in v["styles"] if s["on"]], ["cozy"])
        self.assertTrue(all(s["picture"].startswith("data:image/jpeg") for s in v["styles"]) and len(v["styles"]) == len(styles.ALL))
        self.assertEqual(studio_desk.style_words({"id": vid, "stage": "script", "style": "ink"}), ["Style: Ink doodle"])
        self.assertRaises(core.Problem, studio_desk.do, "approve", {"id": vid, "stage": "script", "mark": v["mark"], "style": "marble"})
        self.assertTrue(core.approval_problem(vid, "script"))
        said = studio_desk.do("approve", {"id": vid, "stage": "script", "mark": v["mark"], "style": "ink"})["said"]
        self.assertIn("Ink doodle", said)
        self.assertEqual((styles.of(vid), core.approval_problem(vid, "script")), ("ink", ""))
        self.assertEqual(studio_desk.one(vid)["styles"], [])

    def test_the_switch_is_in_the_studio_menu(self):
        text, rows = tg.studio_menu()
        self.assertIn("🎨 Style of new videos: ☕ Cozy story", text)
        self.assertIn("e:style", [d for r in rows for _, d in r])

    def test_every_style_has_a_picture_and_a_guide(self):
        for k, s in styles.ALL.items():
            self.assertTrue((styles.HERE / "looks" / f"{k}.jpg").exists(), k)
            if s["engine"]:
                self.assertTrue((REAL / "docs" / "styles" / f"{k}.md").exists(), k)
            if s["engine"] == "design":
                self.assertTrue(styles.kit(k)["parts"], k)


class Standing(Base):
    def test_another_style_means_another_video(self):
        vid = self.approved("ink")
        self.assertEqual(core.where(vid)["next"], "make the video")
        core.video_file(vid).write_bytes(b"film")
        core.write_json(core.folder(vid) / "render.json", {"script": core.script_print(vid), "style": "ink"})
        self.assertEqual(core.where(vid)["stage"], "video ready")
        styles.choose(vid, "paper")
        self.assertEqual(core.where(vid)["next"], "make the video")

    def test_a_video_from_before_stands_where_it_stood(self):
        vid = self.video()
        with core.change("approvals.json") as d:
            d[vid] = {"script": {"print": core.script_print(vid), "by_id": "7"}}
        core.video_file(vid).write_bytes(b"film")
        core.write_json(core.folder(vid) / "render.json", {"script": core.script_print(vid)})
        self.assertEqual((core.where(vid)["stage"], styles.of(vid)), ("video ready", "flat"))

    def test_a_posted_video_keeps_its_style(self):
        vid = self.approved("ink")
        with core.change("posts.json") as d:
            d[vid] = {"youtube": {"state": "scheduled", "due_at": core.stamp()}}
        self.assertRaises(core.Problem, styles.choose, vid, "clay")

    def test_while_it_is_filmed_nobody_has_to_do_anything(self):
        vid = self.approved("cinema")
        core.write_json(core.folder(vid) / "storyboard.json", {"scenes": [{"cinema": SCENE}] * 2})
        core.write_json(core.folder(vid) / styled.FILMING, {"mark": styled._mark(vid), "total": 200, "done": 50})
        w = core.where(vid)
        self.assertEqual((w["stage"], w["who"]), ("script approved", ""))
        self.assertIn("25%", w["next"])
        self.assertEqual((styled.waiting(), engine.waiting()), ([vid], set()))
        core.write_json(core.folder(vid) / styled.FILMING, {"mark": styled._mark(vid), "total": 200, "failed": "no Chrome"})
        self.assertEqual((core.where(vid)["who"], styled.waiting()), ("person", []))
        styles.choose(vid, "clay")                                   # what was being filmed is not wanted any more
        self.assertEqual((core.where(vid)["next"], styled.waiting()), ("make the video", []))


class Storyboards(Base):
    def bad(self, change):
        s = copy.deepcopy(SCENE)
        change(s)
        return " ".join(cinema.problems(s, SCRIPT))

    def test_a_cinema_scene_is_checked(self):
        self.assertEqual(cinema.problems(SCENE, SCRIPT), [])
        for change, word in ((lambda s: s.update(place="moon"), "place"), (lambda s: s["people"][0].update(look="cat"), "look"), (lambda s: s["people"][0].pop("at"), "needs at"),
                             (lambda s: s["things"][0].update(model="car"), "model"), (lambda s: s["things"][0].update(id="man"), "own id"), (lambda s: s["camera"][0].update(on="nobody"), "not here"),
                             (lambda s: s["camera"][1].update(t=0), "forward"), (lambda s: s["labels"][0].update(text="Secret words"), "not in the script"), (lambda s: s["people"][0].update(shirt="red;}"), "colour"),
                             (lambda s: s["things"][1]["parts"][0].update(size=[1, "1.);discard;", 1]), "number"), (lambda s: s["people"][0].update(at=[0, float("nan")]), "number"),
                             (lambda s: s.update(script="x"), "does not know"), (lambda s: s.update(people=[{"id": f"p{i}", "look": "man", "at": [0, 0]} for i in range(9)]), "at most"), (lambda s: s.update(camera=[]), "camera")):
            self.assertIn(word, self.bad(change))

    def test_only_numbers_reach_the_program(self):
        s = copy.deepcopy(SCENE)
        s["labels"][0]["text"] = "</script><b>"
        page = cinema.page(s, 2, {"html": "", "css": ""}, "serif")
        self.assertEqual(page.count("</script>"), 1)
        self.assertNotIn("Only", cinema.program(SCENE))
        self.assertFalse(re.search(r"//@(HEAD|CONST|MODELS|MAP)", cinema.program(SCENE)))

    def test_each_style_takes_only_its_own_scenes(self):
        vid = self.approved("paper")
        good = {"design": {"html": "<svg viewBox='0 0 1080 1920'>[[sofa]]<g class='me'>[[boy-shocked]]</g></svg><p>Only you</p>", "css": ".me{animation:up 1s both}@keyframes up{from{opacity:0}}"}}
        self.assertEqual(film.storyboard_problems(vid, [good, good]), [])
        said = " ".join(film.storyboard_problems(vid, [{"cinema": SCENE}, {"design": {"html": "[[dragon]] Secret", "css": ""}}]))
        for word in ("docs/styles/paper.md", "dragon", "secret"):
            self.assertIn(word, said)
        styles.choose(vid, "cinema")
        self.assertEqual(film.storyboard_problems(vid, [{"cinema": SCENE}] * 2), [])
        self.assertTrue(film.storyboard_problems(vid, [good, good]))

    def test_the_tools_know_the_style(self):
        studio, vid = server("studio"), self.approved("paper")
        self.assertEqual(studio.get_video(vid)["style"]["read_first"], "docs/styles/paper.md")
        self.assertEqual(studio.get_video(vid)["scenes_may_be"], ["design"])
        scene = {"design": {"html": "<p>Only you</p>", "css": ""}}
        studio.save_storyboard(vid, [scene, scene])
        self.assertEqual(styles.of(vid), "paper")
        studio.save_storyboard(vid, [{**scene, "style": "clay"}, scene])        # a person asked for it in words
        self.assertEqual(styles.of(vid), "clay")

    def test_words_come_when_they_are_said(self):
        g = styles.groups_of("Five people sit here. But it bites only you, always.", 0, 4, 4.4)
        self.assertEqual(" ".join(w for _, _, ws in g for w, _ in ws), "Five people sit here. But it bites only you, always.")
        self.assertEqual((g[0][0], g[-1][1]), (0, 4.4))
        times = [t for _, _, ws in g for _, t in ws]
        self.assertEqual(times, sorted(times))
        self.assertTrue(all(a[1] == b[0] for a, b in zip(g, g[1:])))
        self.assertIn("&lt;b&gt;", styles.captions("ink", styles.groups_of("a <b> c", 0, 1, 1))["html"])


class Filming(Base):
    def test_a_drawn_style_makes_a_whole_video(self):
        vid = self.approved("clay")
        self.voices(vid, True)
        scene = {"design": {"html": "<svg viewBox='0 0 1080 1920' style='position:absolute;inset:0'>[[room]]<g transform='translate(500 1192)'>[[boy-happy]]</g></svg>", "css": ""}}
        core.write_json(core.folder(vid) / "storyboard.json", {"scenes": [scene, scene]})
        done = film.render(vid, True)
        self.assertEqual((done["width"], done["height"], done["video"], done["audio"]), (1080, 1920, "h264", "aac"))
        self.assertAlmostEqual(done["seconds"], 1.2 + .9 + .7, delta=.25)

    def test_a_cinematic_film_goes_on_where_it_stopped(self):
        fine, cinema.FINE = cinema.FINE, {"scale": .1, "samples": 1, "fps": 24}
        self.addCleanup(setattr, cinema, "FINE", fine)
        vid = self.approved("cinema")
        self.voices(vid, False)
        core.write_json(core.folder(vid) / "storyboard.json", {"scenes": [{"cinema": SCENE}] * 2})
        said = film.render(vid, False)
        self.assertTrue(said["filming"] and said["about_minutes"] >= 1)
        self.assertFalse(core.video_file(vid).exists())
        n = [0]

        def after_ten():
            n[0] += 1
            return n[0] > 10
        real, film_scenes.stopper = film_scenes.stopper, lambda v: after_ten
        self.addCleanup(setattr, film_scenes, "stopper", real)
        self.assertFalse(film_scenes.one(vid))
        kept = list((core.folder(vid) / "scenes").glob("*/*.jpg"))
        self.assertEqual((len(kept), styled.pictures()), (10, 10))
        before = {f: f.stat().st_mtime_ns for f in kept}
        shot, shoot = [], cinema.shoot
        cinema.shoot = lambda s, secs, w, f, how, folder, stop: shot.append(all(x.stat().st_mtime_ns == t for x, t in before.items() if x.exists())) or shoot(s, secs, w, f, how, folder, stop)
        self.addCleanup(setattr, cinema, "shoot", shoot)
        film_scenes.stopper = real
        self.assertTrue(film_scenes.one(vid))
        self.assertTrue(all(shot))
        self.assertEqual((core.read(vid, "render.json")["style"], core.where(vid)["stage"]), ("cinema", "video ready"))
        self.assertFalse((core.folder(vid) / styled.FILMING).exists() or list((core.folder(vid) / "scenes").glob("*/")))
        check = film.check(vid)
        self.assertEqual((check["width"], check["height"], check["video"]), (1080, 1920, "h264"))

    def test_filming_stops_when_it_must(self):
        vid = self.approved("cinema")
        core.write_json(core.folder(vid) / "storyboard.json", {"scenes": [{"cinema": SCENE}] * 2})
        core.write_json(core.folder(vid) / styled.FILMING, {"mark": styled._mark(vid), "total": 9, "done": 0})
        self.assertFalse(film_scenes.stopper(vid)())
        (TMP / "PAUSED").write_text("x")
        self.assertTrue(film_scenes.stopper(vid)())
        (TMP / "PAUSED").unlink()
        styles.choose(vid, "ink")
        self.assertTrue(film_scenes.stopper(vid)())

    def test_what_goes_wrong_is_said(self):
        vid = self.approved("cinema")
        core.write_json(core.folder(vid) / "storyboard.json", {"scenes": [{"cinema": SCENE}] * 2})
        core.write_json(core.folder(vid) / styled.FILMING, {"mark": styled._mark(vid), "total": 9, "done": 0})
        self.assertTrue(film_scenes.one(vid))                        # there is no voice
        self.assertIn("voice", core.where(vid)["next"])
        self.assertEqual(core.where(vid)["who"], "person")


if __name__ == "__main__":
    try:
        unittest.main()
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
