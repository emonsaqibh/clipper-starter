"""Tests for the six illustrated styles: their kits, guides and captions, and a real film in each.
.venv/bin/python tests/test_worlds.py"""
import pathlib, re, sys, unittest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_styles as base  # noqa: E402
import animate, core, film, styles  # noqa: E402

SIX = ("cozy", "cave", "history", "meme", "summer", "myth")
PLACE = {"cozy": "street", "cave": "cave", "history": "fort", "meme": "street", "summer": "sky", "myth": "terrace"}


class Kits(unittest.TestCase):
    def test_every_part_can_be_filmed(self):
        for key in SIX:
            k = styles.kit(key)
            names = {f"{w}-{x}" for w in ("grandpa", "mother", "father", "girl", "boy") for x in ("stand", "walk", "sit", "point", "hold", "cheer", "think", "happy", "laughing", "worried", "shocked", "sad", "doubtful", "sleepy")}
            self.assertLessEqual(names | {PLACE[key]}, set(k["parts"]), key)
            moves = []
            for n, p in k["parts"].items():
                self.assertEqual(animate.problems({"html": p["html"], "css": ""}, base.SCRIPT) if len(p["html"]) < animate.MOST else [], [], f"{key} {n}")
                self.assertNotRegex(p["html"] + p["css"], r"nan|None|\{|\bm\d+\b" if not p["css"] else r"nan|None", f"{key} {n}")
                used, made = set(re.findall(r'class="(\w+)"', p["html"])), set(re.findall(r"@keyframes (\w+)", p["css"]))
                self.assertEqual(used, made, f"{key} {n}")
                self.assertNotIn("linear both", p["css"], f"{key} {n}")
                self.assertLessEqual(set(re.findall(r"url\(#(\w+)\)", p["html"])), set(re.findall(r'id="(\w+)"', p["html"])), f"{key} {n}")
                moves += made
            self.assertEqual(len(moves), len(set(moves)), key)

    def test_the_guide_names_every_part_and_nothing_else(self):
        for key in SIX:
            text, parts = (base.REAL / "docs" / "styles" / f"{key}.md").read_text(encoding="utf-8"), set(styles.kit(key)["parts"])
            named = {n for n in styles.PART.findall(text) if not n.startswith("who-") and n != "name"}
            self.assertLessEqual(named, parts, key)
            self.assertEqual({n for n in parts if n.split("-")[0] not in ("grandpa", "mother", "father", "girl", "boy")} - named, set(), key)
            self.assertIn("## Directing", text)


class Films(base.Base):
    def one(self, key):
        vid = self.approved(key)
        self.voices(vid, True)
        scene = {"design": {"html": f"<svg viewBox='0 0 1080 1920' style='position:absolute;inset:0'>[[{PLACE[key]}]]<g transform='translate(400 900)'><g class='come'>[[boy-walk]][[boy-happy]]</g></g><g transform='translate(760 900)'>[[mother-point]][[mother-shocked]]</g></svg>",
                            "css": ".come{animation:come 1s both}@keyframes come{from{transform:translateX(-300px)}}"}}
        self.assertEqual(film.storyboard_problems(vid, [scene, scene]), [])
        core.write_json(core.folder(vid) / "storyboard.json", {"scenes": [scene, scene]})
        done = film.render(vid, True)
        self.assertEqual((done["width"], done["height"], done["video"], done["audio"]), (1080, 1920, "h264", "aac"))
        self.assertAlmostEqual(done["seconds"], 1.2 + .9 + .7, delta=.25)


for _k in SIX:
    setattr(Films, f"test_a_film_in_{_k}", lambda self, k=_k: self.one(k))


if __name__ == "__main__":
    try:
        unittest.main()
    finally:
        base.shutil.rmtree(base.TMP, ignore_errors=True)
