"""The live site's tests: its real functions on this Mac, with a made-up store and a made-up Clipper.   .venv/bin/python tests/test_live.py"""
import base64, gzip, hashlib, hmac, http.client, importlib.util, json, os, pathlib, shutil, subprocess, sys, tempfile, time, unittest

REAL = pathlib.Path(__file__).resolve().parents[1]
TMP = pathlib.Path(tempfile.mkdtemp(prefix="clipper-live-")).resolve()
os.environ["CLIPPER_ROOT"] = str(TMP)


def use(name, path):
    spec = importlib.util.spec_from_file_location(name, REAL / path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


push, web = use("push_live", "scripts/push_live.py"), use("web_build", "web/build.py")
core, dash = push.core, push.dash
core.write_json(core.VIDEOS / "CL-0001" / "video.json", {"title": "Can fish sleep? ask ann@example.com", "voice_language": "bn", "caption_language": "en"})
SITE = web.build(TMP / "site")


class Live(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.node = subprocess.Popen(["node", str(REAL / "tests/live_site.mjs"), str(SITE)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        cls.at = cls.node.stdout.readline().strip()
        cls.closed = [cls.ask(m, p, {})[0] for m, p in (("GET", "/api/part?name=snapshot"), ("GET", "/api/stream"), ("POST", "/api/push"), ("POST", "/api/login"))]
        cls.ask("GET", "/test/ready")
        cls.cookie = cls.ask("POST", "/api/login", {"password": "a long test password"})[2].split(";")[0]

    @classmethod
    def tearDownClass(cls):
        cls.node.stdin.close()
        cls.node.wait(10)
        cls.node.stdout.close()

    @classmethod
    def ask(cls, method, path, body=None, **headers):
        c = http.client.HTTPConnection(cls.at.removeprefix("http://"), timeout=20)
        c.request(method, path, None if body is None else json.dumps(body), {"Content-Type": "application/json", **{k.replace("_", "-"): v for k, v in headers.items()}})
        r = c.getresponse()
        out = r.status, r.read(), r.getheader("Set-Cookie") or ""
        c.close()
        return out

    def part(self, name):
        code, body, _ = self.ask("GET", "/api/part?name=" + name, Cookie=self.cookie)
        self.assertEqual(code, 200, name)
        return gzip.decompress(base64.b64decode(json.loads(body)["z"]))

    def test_closed_until_set_up(self):
        self.assertEqual(self.closed, [503] * 4)

    def test_only_with_the_password(self):
        until, sign = self.cookie.split("=")[1].split(".")
        for bad in ("", "__Host-clipper=1.x", f"__Host-clipper={int(until) + 9}.{sign}", f"__Host-clipper=1.{sign}"):
            for path in ("/api/part?name=snapshot", "/api/stream"):
                self.assertEqual(self.ask("GET", path, Cookie=bad)[0], 401, bad)
        flags = self.ask("POST", "/api/login", {"password": "a long test password"})[2]
        for f in ("HttpOnly", "Secure", "SameSite=Strict"):
            self.assertIn(f, flags)

    def test_guessing_is_stopped(self):
        codes = [self.ask("POST", "/api/login", {"password": "guess"}, x_test_ip="9.9.9.9")[0] for _ in range(11)]
        self.assertEqual(codes, [401] * 10 + [429])
        self.assertEqual(self.ask("POST", "/api/login", {"password": "a long test password"}, x_test_ip="9.9.9.9")[0], 429)

    def test_only_the_mac_sends(self):
        good = {"meta": {"at": 1, "v": {}}, "set": {}}
        self.assertEqual(self.ask("POST", "/api/push", good)[0], 401)
        self.assertEqual(self.ask("POST", "/api/push", good, Cookie=self.cookie)[0], 401)
        self.assertEqual(self.ask("POST", "/api/push", {"meta": {"at": 1}, "set": {"evil": "x"}}, Authorization="Bearer mac")[0], 400)
        with self.assertRaises(push.Refused):
            push.Pusher(push.Site(self.at, "wrong")).step(time.time())

    def test_a_change_arrives_at_once(self):
        p, t = push.Pusher(push.Site(self.at, "mac")), time.time()
        self.assertTrue(p.step(t))
        self.assertFalse(p.step(t + 2))                                     # nothing changed, so nothing is sent
        self.assertTrue(p.step(t + 310))                                    # a sign of life
        self.assertFalse(p.watched)
        snap = json.loads(self.part("snapshot"))
        self.assertEqual([v["id"] for v in snap["videos"]], ["CL-0001"])
        self.assertEqual(json.loads(self.part("events"))["v"], snap["lists"]["events"]["v"])
        self.assertIs(json.loads(self.part("videos"))["CL-0001"]["file"], False)
        for name in ("snapshot", "events", "runs", "usage", "studio", "analytics", "videos"):
            self.assertNotIn(b"ann@example.com", self.part(name), name)
        c = http.client.HTTPConnection(self.at.removeprefix("http://"), timeout=20)
        c.request("GET", "/api/stream", headers={"Cookie": self.cookie})
        r = c.getresponse()

        def event():
            while not (line := r.readline()).startswith(b"data: "):
                self.assertTrue(line, "the line was closed")
            return json.loads(line[6:])
        self.assertIn("z", event())
        video = core.VIDEOS / "CL-0001" / "video.json"
        was = video.read_text()
        try:
            core.write_json(video, {"title": "Do whales sing?", "voice_language": "bn", "caption_language": "en"})
            dash.CACHE["t"] = 0
            began = time.time()
            self.assertFalse(p.step(t + 315))                               # nobody is known to look yet: at most every 20 seconds
            dash.CACHE["t"] = 0
            began = time.time()
            self.assertTrue(p.step(t + 340))
            d = event()
            took = time.time() - began
        finally:
            video.write_text(was)
            dash.CACHE["t"] = 0
            c.close()
        self.assertIn("whales", gzip.decompress(base64.b64decode(d["z"])).decode())
        self.assertLess(took, 1)
        self.assertTrue(p.watched)                                          # somebody looks, so the Mac sends faster
        print(f"a change reached the page in {took * 1000:.0f} ms (without the internet in between)")

    def test_the_free_store_is_enough(self):
        class Busy:                                                         # somebody looks all day and something always changes
            sent = 0

            def post(self, data):
                self.sent += 1
                return {"watched": True}
        site, n = Busy(), iter(range(10 ** 6))
        p = push.Pusher(site)
        was, push.quick, push.slow = (push.quick, push.slow), lambda: {"snapshot": (next(n), b"")}, dict
        try:
            for t in range(86400 * 20000, 86400 * 20001, 2):
                p.step(t)
        finally:
            push.quick, push.slow = was
        self.assertLess(site.sent * 3 * 31, 350_000)                        # of 500,000 a month, and only on the worst day

    def test_tables_are_the_same_as_on_the_mac(self):
        now = 1_800_000_000
        items = [{"_k": f"k{i}", "_t": now - i * 7000 if i % 9 else None, "_q": f"row {i} {'fish' if i % 4 else 'whale'}", "_s": ["problems"] if i % 3 == 0 else ["calls", "agents"],
                  "_f": {"actor": f"a{i % 2}", "service": ""}, "text": f"Row {i}"} for i in range(130)]
        lst = {"v": "1", "items": items}
        asks = [{}, {"page": "2"}, {"page": "99", "size": "10"}, {"size": "500"}, {"size": "x", "page": "y"}, {"size": "0", "page": "-3"}, {"q": " WHALE "}, {"seg": "problems"}, {"seg": "none"},
                {"range": "today"}, {"range": "24h"}, {"range": "7d", "seg": "calls"}, {"range": "custom", "from": "2027-01-10", "to": "2027-01-12"}, {"range": "custom", "from": "bad"},
                {"range": "custom", "to": "2027-01-12"}, {"focus": "k77"}, {"focus": "no"}, {"f.actor": "a1", "q": "fish"}, {"f.nothing": "z"}]
        page = json.loads(self.ask("POST", "/test/query", {"list": lst, "asks": asks, "now": now})[1])
        for p, got in zip(asks, page, strict=True):
            self.assertEqual(got, dash.query_list(lst, p, now), p)

    def test_the_page(self):
        html = (SITE / "public/index.html").read_text()
        order = [html.index(f'<script src="{f}">') for f in ("live.js", "app.js", "after.js")]
        self.assertEqual(order, sorted(order))
        was, app = ((d / "app.js").read_text().splitlines() for d in (REAL / "dashboard/public", SITE / "public"))
        self.assertEqual(len(was), len(app))                                # the dashboard's own page, only some words differ
        for words in web.WORDS:
            self.assertTrue(any(words in x for x in was), f"web/build.py looks for words that are gone: {words}")
            self.assertFalse([x for x in app if words in x])
        self.assertTrue(any(x.startswith("const Chat = ") for x in app) and any(x.startswith("function fromTg(") for x in app))      # after.js uses them
        self.assertFalse([f for f in SITE.rglob("*") if f.is_file() and f.suffix not in (".js", ".json", ".html", ".css", ".svg")])


class Control(unittest.TestCase):
    """What a person does on the page, all the way to this Mac and back."""
    ask, part = classmethod(Live.ask.__func__), Live.part

    @classmethod
    def setUpClass(cls):
        Live.setUpClass.__func__(cls)
        cls.c = push.live_control.Control(dash, "mac")
        cls.real, cls.c.window = cls.c.window, lambda what, lines: cls.asked.append(what)
        cls.asked, cls.kept = [], {}
        cls.p = push.Pusher(push.Site(cls.at, "mac"), cls.c)
        cls.old = dash.settings.keep, dash.settings.signed_in, dash.settings.background, core.secret
        dash.settings.keep = cls.kept.__setitem__
        dash.settings.signed_in = dash.settings.background = lambda *a: False
        core.secret = lambda name: ""
        cls.p.watched = True
        push.Ears(cls.p, cls.at, "mac").start()

    @classmethod
    def tearDownClass(cls):
        cls.p.watched = False
        dash.settings.keep, dash.settings.signed_in, dash.settings.background, core.secret = cls.old
        dash.settings.confirm = cls.real
        cls.c.lock.forget()
        Live.tearDownClass.__func__(cls)

    def setUp(self):
        self.c.turn(True)

    def order(self, area, what, body=None, code=200, **more):
        got, text, _ = self.ask("POST", "/api/order", {"area": area, "what": what, "body": body or {}, **more}, Cookie=self.cookie, Origin=self.at)
        d = json.loads(text)
        self.assertEqual(got, code, d)
        return d.get("answer", d)

    def test_off_until_allowed_on_the_mac(self):
        self.c.turn(False)
        self.assertIn("control on", self.order("settings", "view", code=403)["error"])
        self.p.step(time.time(), at_once=True)
        self.assertEqual((self.part("threads"), self.part("chat")), (b"null", b"null"))      # turning it off wipes the conversations there
        self.asked.clear()
        self.c.turn(True)
        self.assertEqual(self.asked, ["Allow control from the live site?"])  # the window on this Mac

    def test_only_a_signed_in_page_orders(self):
        good = {"area": "settings", "what": "view", "body": {}}
        self.assertEqual(self.ask("POST", "/api/order", good, Origin=self.at)[0], 401)
        for origin in ("https://evil.example", "null", ""):
            self.assertEqual(self.ask("POST", "/api/order", good, Cookie=self.cookie, Origin=origin)[0], 403)
        for bad in ({"area": "shell"}, {"what": "../x"}, {"body": None}):
            self.assertEqual(self.ask("POST", "/api/order", {**good, **bad}, Cookie=self.cookie, Origin=self.at)[0], 400)
        for path, m in (("/api/orders", "GET"), ("/api/orders?peek=1", "GET"), ("/api/say", "POST")):
            self.assertEqual(self.ask(m, path, {} if m == "POST" else None, Cookie=self.cookie)[0], 401)

    def test_forged_old_and_repeated_orders(self):
        def made(key=b"mac", at=0.0, name="one"):
            o = json.dumps({"id": name, "at": time.time() + at, "area": "chat", "what": "send", "body": {}})
            return {"o": o, "sig": hmac.new(key, o.encode(), hashlib.sha256).hexdigest()}
        good = made()
        self.assertTrue(self.c.check(good))
        self.assertIsNone(self.c.check(good))                               # the same one again
        for bad in (made(key=b"other", name="two"), made(at=-200, name="three"), made(at=200, name="four"), {"o": good["o"] + " ", "sig": good["sig"]}, {"o": good["o"]}, {}):
            self.assertIsNone(self.c.check(bad))

    def test_risky_changes_need_the_password(self):
        paused = core.ROOT / "PAUSED"
        self.assertTrue(self.order("settings", "turn", {"what": "paused", "on": True})["paused"])      # being careful is instant
        body = {"what": "paused", "on": False}
        ask = self.order("settings", "turn", body, 428)["confirm"]
        self.assertEqual(ask["what"], "Turn Clipper on?")
        self.assertTrue(paused.exists())
        self.order("settings", "turn", body, 403, yes=ask["mark"], password="guess")
        self.order("settings", "turn", body, 403, yes=ask["mark"])
        self.order("settings", "turn", body, 428, yes="0" * 64, password="a long test password")       # a yes to other words
        self.assertTrue(paused.exists())
        self.assertFalse(self.order("settings", "turn", body, yes=ask["mark"], password="a long test password")["paused"])
        self.assertFalse(paused.exists())

    def test_a_key_only_this_mac_can_read(self):
        door, f = self.order("settings", "view")["lock"], TMP / "door"
        f.write_bytes(base64.b64decode(door))
        key = "bf-" + "secretvalue" * 40                                    # longer than one piece
        seal = lambda part: base64.b64encode(subprocess.run(["/usr/bin/openssl", "pkeyutl", "-encrypt", "-pubin", "-keyform", "DER", "-inkey", str(f), "-pkeyopt", "rsa_padding_mode:oaep",
                                                             "-pkeyopt", "rsa_oaep_md:sha256"], input=part.encode(), capture_output=True, check=True).stdout).decode()
        body = {"name": "buffer", "value": [seal(key[i:i + 300]) for i in range(0, len(key), 300)]}
        ask = self.order("settings", "key", body, 428)["confirm"]
        self.assertNotIn("buffer", self.kept)
        self.order("settings", "key", body, yes=ask["mark"], password="a long test password")
        self.assertEqual(self.kept["buffer"], key)
        log = self.ask("GET", "/test/log")[1]
        self.assertNotIn(b"secretvalue", log)                               # what went through the store
        self.assertNotIn(b"a long test password", log)
        self.order("settings", "key", {"name": "buffer", "value": "in the open"}, 409)
        self.order("settings", "key", {"name": "buffer", "value": ["AAAA"]}, 409)

    def test_chat(self):
        engine = dash.engine

        def answer(t, turn, text, *_):
            for words in ("Two ", "Two videos"):
                time.sleep(0.3)
                turn.changed(state="working", text=words)
            time.sleep(0.7)
            t["messages"].append({"role": "assistant", "at": core.stamp(), "text": "Two videos wait."})
            t["busy"] = 0
            engine.save(t)
            engine.LIVE.pop(t["id"])
            turn.changed(state="done")
        was, engine.answer = engine.answer, answer
        c = http.client.HTTPConnection(self.at.removeprefix("http://"), timeout=15)
        try:
            c.request("GET", "/api/stream", headers={"Cookie": self.cookie})
            r, seen = c.getresponse(), []
            began = time.time()
            tid = self.order("chat", "send", {"id": "", "text": "What waits?", "model": "smart", "effort": "smart"})["id"]
            took = time.time() - began
            while not seen or seen[-1]["state"] != "done":
                line = r.readline()
                self.assertTrue(line)
                d = json.loads(line[6:]) if line.startswith(b"data: ") else {}
                if "live" in d:
                    self.assertEqual(d["live"]["id"], tid)
                    seen.append(d["live"]["turn"])
        finally:
            engine.answer = was
            c.close()
        self.assertIn("Two videos", [x.get("text") for x in seen])
        self.assertEqual([m["text"] for m in json.loads(self.part("threads"))[tid]["messages"]], ["What waits?", "Two videos wait."])
        self.assertIn(tid, [t["id"] for t in json.loads(self.part("chat"))["threads"]])
        self.order("chat", "send", {"id": "telegram", "text": "x"}, 409)    # that one is written in Telegram
        self.order("chat", "delete", {"id": tid})
        self.assertNotIn(tid, json.loads(self.part("threads")))
        print(f"a chat message was taken by the Mac in {took * 1000:.0f} ms (without the internet in between)")

    def test_studio(self):
        self.order("studio", "goal", {"views": 5000})
        self.assertEqual(json.loads(self.part("analytics"))["goal"], 5000)  # the page reads the new number right away
        self.order("studio", "nothing", code=404)


if __name__ == "__main__":
    try:
        unittest.main()
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
