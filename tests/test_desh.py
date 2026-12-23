"""Tests for the style Faceless 3D: its checks, its guide, and real films by Blender.
.venv/bin/python tests/test_desh.py"""
import copy, json, pathlib, re, sys, tempfile, unittest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_styles as base  # noqa: E402
import core, desh, film, film_scenes, styled, styles, switches  # noqa: E402,F401

SCENE = {"place": "yard", "light": "night", "people": [{"id": "man", "look": "man", "at": [-.4, 0], "right": "hold", "looks": "her", "keys": [{"t": .8, "left": "heart"}]}, {"id": "her", "look": "woman", "at": [.7, .1], "keys": [{"t": 1, "at": [.4, .1]}]}],
         "things": [{"id": "cup", "model": "cup", "held": "man"}, {"id": "own", "parts": [{"shape": "box", "size": [.2, .2, .2]}, {"shape": "stick", "size": [.02], "at": [0, 0, 0], "to": [0, .5, 0]}], "at": [1.2, .2]}],
         "camera": [{"t": 0, "on": ["man", "her"], "frame": "wide"}, {"t": .5, "on": "man.hand", "frame": "close"}], "labels": [{"text": "Only you", "on": "man"}]}
SMALL = {"percent": 12, "samples": 1, "bounce": False, "fps": 24, "at_once": 2}
STAGE = (desh.HERE / "stage.py").read_text(encoding="utf-8")


class Checks(unittest.TestCase):
    def bad(self, change):
        s = copy.deepcopy(SCENE)
        change(s)
        return " ".join(desh.problems(s, base.SCRIPT))

    def test_a_scene_is_checked(self):
        self.assertEqual(desh.problems(SCENE, base.SCRIPT), [])
        man, thing = (lambda **k: lambda s: s["people"][0].update(k)), (lambda **k: lambda s: s["things"][0].update(k))
        for change, word in ((lambda s: s.update(place="moon"), "place"), (man(look="cat"), "look"), (man(wears="saree"), "wears"), (lambda s: s["people"][0].pop("at"), "needs at"), (man(right="fly"), "right"), (man(right=5), "right"),
                             (thing(model="car"), "model"), (thing(id="man"), "own id"), (thing(held="own"), "not a person"), (thing(on="man"), "cannot stand"), (lambda s: s["camera"][0].update(on="nobody"), "not here"),
                             (lambda s: s["camera"][1].update(t=0), "forward"), (lambda s: s["labels"][0].update(text="Secret words"), "not in the script"), (lambda s: s["labels"][0].update(text=5), "text"), (man(colour="red;}"), "colour"),
                             (man(at=[0, float("nan")]), "number"), (man(at=[0, 1, 2]), "2 numbers"), (lambda s: s["people"][1].update(sits=True), "cannot walk"), (lambda s: s.update(script="x"), "does not know"), (lambda s: s["things"][1]["parts"][0].update(cut=True), "cut"),
                             (lambda s: s.update(people=[{"id": f"p{i}", "look": "man", "at": [0, 0]} for i in range(6)]), "at most"), (lambda s: s.update(camera=[]), "camera"), (thing(size="1);import os"), "number"), (lambda s: s["people"][0].update(id="heart"), "id cannot")):
            self.assertIn(word, self.bad(change))
        self.assertEqual(self.bad(man(right="own")), "")                     # a hand may touch a thing
        for junk in (None, [], "x", {"people": 5}, {"people": [5]}, {"place": [], "light": {}, "people": [{"id": "a", "look": [], "wears": {}, "keys": 5, "left": {}, "looks": {}}], "things": [{"id": "b", "model": [], "held": [], "on": {}, "hand": 5}], "camera": [{"on": {}, "frame": []}], "labels": [{"on": [], "size": []}]}):
            self.assertTrue(desh.problems(junk, base.SCRIPT))

    def test_no_words_of_claude_reach_blender_or_the_page_as_code(self):
        s = copy.deepcopy(SCENE)
        s["labels"][0]["text"] = "</script><b>"
        page = desh.page(s, 2, {"html": "", "css": ""}, "serif")
        self.assertEqual(page.count("</script>"), 1)
        self.assertNotIn("<b>", page)
        self.assertNotIn("</script>", json.dumps(desh.ready(s)))
        self.assertNotRegex(STAGE + (desh.HERE / "people.py").read_text(encoding="utf-8"), r"\beval\(|\bexec\(|subprocess|os\.system|urllib|__import__")

    def test_the_guide_the_checks_and_the_stage_know_the_same_names(self):
        text = (base.REAL / "docs" / "styles" / "desh.md").read_text(encoding="utf-8")
        for name in (*desh.PLACES, *desh.LIGHTS, *desh.LOOKS, *{w for x in desh.LOOKS.values() for w in x}, *desh.HANDS, *desh.MODELS):
            self.assertRegex(text, rf"\b{name}\b")
        self.assertIn("## Directing", text)
        made = re.search(r"^MAKE = \{(.*?)\n\n", STAGE, re.S | re.M)[1]
        self.assertEqual(set(re.findall(r'"(\w+)": (?:\w+[,}]|lambda E)', made)), set(desh.MODELS))
        self.assertEqual({h for h in desh.HANDS if f'"{h}": lambda' not in STAGE}, {"point"})
        self.assertEqual({p for p in desh.PLACES if not re.search(rf'"{p}": \w+', STAGE)}, set())
        example = json.loads(re.search(r"```json\n(.*?)```", text, re.S)[1])["desh"]
        self.assertEqual(desh.problems(example, base.SCRIPT), [])

    def test_it_can_be_picked(self):
        self.assertEqual(styles.label("desh"), "🗿 Faceless 3D")
        self.assertIn("desh", switches.known()["style"]["options"] if hasattr(switches, "known") else styles.options())
        self.assertTrue(next(s for s in styles.listed() if s["id"] == "desh")["picture"])
        for f in ("styles.jpg", "picker.jpg"):
            self.assertEqual(styles.picker(styles.HERE / "looks" / f).name, f.replace(".", "-desh."))
        self.assertEqual(styles.FIRST, "cozy")


class Films(base.Base):
    def small(self, **how):
        for k in ("FINE", "ROUGH"):
            self.addCleanup(setattr, desh, k, getattr(desh, k))
            setattr(desh, k, {**SMALL, **how})

    def test_every_place_and_model_can_be_filmed(self):
        for n, place in enumerate(desh.PLACES):
            mine = list(desh.MODELS)[n::len(desh.PLACES)]
            looks = [(k, w) for k, ws in desh.LOOKS.items() for w in ws][n::len(desh.PLACES)]
            s = {"place": place, "light": desh.LIGHTS[n % 3], "people": [{"id": f"p{i}", "look": k, "wears": w, "at": [i * .6 - .9, 0], "sits": bool((i + n) % 2), "left": desh.HANDS[(n * 3 + i) % 18], "right": desh.HANDS[(n * 3 + i + 9) % 18]} for i, (k, w) in enumerate(looks)],
                 "things": [{"id": f"t{i}", "model": m, "at": [i * .4 - 1, 1, .5]} for i, m in enumerate(mine)], "camera": [{"on": "p0", "frame": desh.cinema.FRAMES[n % 4]}]}
            with self.subTest(place=place), tempfile.TemporaryDirectory() as t:
                self.assertEqual(desh.problems(s, base.SCRIPT), [])
                self.assertTrue(desh.shoot(s, .04, {"html": "", "css": ""}, "serif", {**SMALL, "at_once": 1}, pathlib.Path(t) / "x"))

    def test_a_film_goes_on_where_it_stopped(self):
        self.small(fps=12)
        vid = self.approved("desh")
        self.voices(vid, False)
        core.write_json(core.folder(vid) / "storyboard.json", {"scenes": [{"desh": SCENE}] * 2})
        self.assertEqual(film.storyboard_problems(vid, [{"desh": SCENE}] * 2), [])
        self.assertTrue(film.storyboard_problems(vid, [{"cinema": base.SCENE}] * 2))
        said = film.render(vid, False)
        self.assertTrue(said["filming"] and not core.video_file(vid).exists())
        real, seen = film_scenes.stopper, []
        self.addCleanup(setattr, film_scenes, "stopper", real)
        film_scenes.stopper = lambda v: lambda: styled.pictures() >= 4
        self.assertFalse(film_scenes.one(vid))
        kept = {f: f.stat().st_mtime_ns for f in (core.folder(vid) / "scenes").glob("*/*.jpg")}
        self.assertEqual(len(kept), 4)
        shoot = desh.shoot
        desh.shoot = lambda *a: seen.append(all(f.stat().st_mtime_ns == t for f, t in kept.items() if f.exists())) or shoot(*a)
        self.addCleanup(setattr, desh, "shoot", shoot)
        film_scenes.stopper = real
        self.assertTrue(film_scenes.one(vid))
        self.assertTrue(seen and all(seen))
        self.assertEqual((core.read(vid, "render.json")["style"], core.where(vid)["stage"]), ("desh", "video ready"))
        check = film.check(vid)
        self.assertEqual((check["width"], check["height"], check["video"], check["audio"]), (1080, 1920, "h264", "aac"))
        self.assertAlmostEqual(check["seconds"], 1.2 + .9 + .7, delta=.25)
        self.assertFalse(list((core.folder(vid) / "scenes").glob("*/")))

    def test_a_draft_is_made_at_once(self):
        self.small(fps=4, at_once=1)
        vid = self.approved("desh")
        self.voices(vid, True)
        core.write_json(core.folder(vid) / "storyboard.json", {"scenes": [{"desh": SCENE}] * 2})
        done = film.render(vid, True)
        self.assertEqual((done["width"], done["height"], done["video"]), (1080, 1920, "h264"))

    def test_what_goes_wrong_is_said(self):
        was, desh.BLENDER = desh.BLENDER, ["/nowhere/Blender"]
        self.addCleanup(setattr, desh, "BLENDER", was)
        with tempfile.TemporaryDirectory() as t:
            with self.assertRaisesRegex(core.Problem, "Blender is needed"):
                desh.shoot(SCENE, .1, {"html": "", "css": ""}, "serif", SMALL, pathlib.Path(t) / "x")
            desh.BLENDER = was
            with self.assertRaisesRegex(core.Problem, "could not film this scene: KeyError"):
                desh.shoot({**SCENE, "place": "moon"}, .1, {"html": "", "css": ""}, "serif", SMALL, pathlib.Path(t) / "y")


if __name__ == "__main__":
    try:
        unittest.main()
    finally:
        base.shutil.rmtree(base.TMP, ignore_errors=True)
