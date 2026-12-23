"""Connect Clipper to your YouTube channel. A person runs this in a terminal; docs/SETUP.md, step 5d, says what to make first.

    .venv/bin/python scripts/youtube_signin.py          sign in: asks for the client ID and secret, then opens your browser
    .venv/bin/python scripts/youtube_signin.py status   which channel is connected, and does it still work
    .venv/bin/python scripts/youtube_signin.py test     upload a 5 second private test video with a publish time
    .venv/bin/python scripts/youtube_signin.py out      sign out, at Google and on this Mac

The sign-in is kept in this Mac's Keychain. Google asks for three permissions: upload, read, and manage. Clipper needs the last one
to change when a waiting video goes out; Google has no smaller one for that. Clipper never deletes or edits anything else.
"""
import base64, datetime, getpass, hashlib, http.server, json, pathlib, secrets, subprocess, sys, tempfile, time, urllib.parse, webbrowser

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "lib"))
import core, film, youtube  # noqa: E402

AGREE = "https://accounts.google.com/o/oauth2/v2/auth"
REVOKE = "https://oauth2.googleapis.com/revoke"
KEYCHAIN = "/usr/bin/security"


def yes(what: str) -> bool:
    return input(f"{what} Type yes: ").strip().lower() == "yes"


def keep(data: dict) -> None:
    """Into the Keychain, as hexadecimal through a pipe, so it is never part of a command other programs can see."""
    text = json.dumps(data, separators=(",", ":"))
    subprocess.run([KEYCHAIN, "-i"], input=f"add-generic-password -U -s clipper-{youtube.KEY} -a clipper -X {text.encode().hex()}\n", capture_output=True, text=True, timeout=30)
    if youtube.saved() != data:
        raise core.Problem("the Keychain did not save it; unlock this Mac's login Keychain and try again")


def agree(client: str, seconds: int = 300) -> tuple:
    """Open Google's page and wait for the browser to come back to this Mac: (code, verifier, address it came back to)."""
    got, state, verifier = {}, secrets.token_urlsafe(24), secrets.token_urlsafe(64)

    class Back(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            q = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(self.path).query))
            good = secrets.compare_digest(q.get("state", "").encode(), state.encode())
            if good:
                got.update(q)
            text = "Done. You can close this page and go back to the terminal." if good and "code" in q else "This did not work. Go back to the terminal."
            self.send_response(200 if good else 400)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write(text.encode())

        def log_message(self, *a):
            pass

    with http.server.HTTPServer(("127.0.0.1", 0), Back) as srv:
        srv.timeout, back, until = 2, f"http://127.0.0.1:{srv.server_port}", time.time() + seconds
        proof = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        url = AGREE + "?" + urllib.parse.urlencode({"client_id": client, "redirect_uri": back, "response_type": "code", "scope": " ".join(youtube.SCOPES), "state": state,
                                                    "code_challenge": proof, "code_challenge_method": "S256", "access_type": "offline", "prompt": "consent"})
        print("\nYour browser opens now. Choose the Google account that owns the channel, then the channel, and allow all requests.\n"
              "If Google says it has not verified the app: it is your own app, so choose Advanced, then continue.\n"
              f"If no page opens, open this address yourself:\n{url}\n", flush=True)
        webbrowser.open(url)
        while not got and time.time() < until:
            srv.handle_request()
    if "code" not in got:
        raise core.Problem(f"not connected: {'Google said ' + got['error'][:60] if got.get('error') else 'nobody finished the sign-in in 5 minutes'}")
    return got["code"], verifier, back


def sign_in() -> None:
    have = youtube.saved()
    if have.get("secret") and yes(f"Sign in again to {have.get('name') or 'YouTube'}, with the client that is already saved?"):
        client, secret = have["id"], have["secret"]
    else:
        print("Paste what Google Cloud showed when you made the Desktop app client (docs/SETUP.md, step 5d).")
        client = input("Client ID: ").strip()
        if not client.endswith(".apps.googleusercontent.com"):
            raise core.Problem("a client ID ends with .apps.googleusercontent.com; copy all of it")
        secret = getpass.getpass("Client secret (nothing shows while you paste): ").strip()
    if not secret:
        raise core.Problem("the client secret is needed too")
    code, verifier, back = agree(client)
    got = youtube.form(youtube.TOKEN, client_id=client, client_secret=secret, code=code, code_verifier=verifier, grant_type="authorization_code", redirect_uri=back)
    if not got.get("refresh_token") or not set(youtube.SCOPES) <= set(str(got.get("scope")).split()):
        raise core.Problem("Google did not give all permissions; sign in again and leave every box ticked")
    mine = youtube.get("channels", got["access_token"], part="snippet", mine="true").get("items") or []
    if len(mine) != 1:
        raise core.Problem("this Google account has no YouTube channel; sign in again with the one that owns the channel")
    name = mine[0]["snippet"]["title"]
    if not yes(f"\nChannel: {name} (youtube.com/channel/{mine[0]['id']})\nMay Clipper upload approved videos there, and change when they go out?"):
        raise core.Problem("nothing was saved")
    keep({"id": client, "secret": secret, "refresh": got["refresh_token"], "channel": mine[0]["id"], "name": name, "scope": got["scope"]})
    print(f"Connected to {name}. Now try it once: {youtube.SIGN_IN} test\nThen choose it in Telegram: /studio, Youtube, YouTube direct.")


def status() -> None:
    s = youtube.saved()
    if not s:
        raise core.Problem(f"YouTube is not connected; sign in with: {youtube.SIGN_IN}")
    youtube.token(s)
    print(f"Connected to {s['name']} (youtube.com/channel/{s['channel']}), and the sign-in works.")
    print("Clipper can change when a waiting video goes out." if youtube.may_change(s) else youtube.ASK)


def test() -> None:
    """One real upload, so the publish time is proven before a real video depends on it."""
    status()
    due = core.now() + datetime.timedelta(days=28)
    if not yes(f"\nThis uploads a black 5 second video, private, set to go public on {core.nice(due)}. You delete it right afterwards. Upload it?"):
        raise core.Problem("nothing was uploaded")
    with tempfile.TemporaryDirectory(prefix="clipper-youtube-") as t:
        f = pathlib.Path(t) / "test.mp4"
        film.ffmpeg("-f", "lavfi", "-i", "color=c=black:s=1080x1920:r=30:d=5", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-shortest", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", f)
        got = youtube.upload(f.read_bytes(), "Clipper test, please delete", "A test of Clipper's upload.", "27", due, False)
    print("\nIt works: YouTube has the video and kept its publish time." if youtube.timed(got) else
          "\nYouTube took the video but did NOT keep the publish time. Leave YouTube on Buffer in /studio, and tell Claude.")
    print(f"Now delete it, or it goes public on {core.nice(due)}: https://studio.youtube.com/video/{got.get('id')}/edit (the three dots, Delete forever).")


def out() -> None:
    s = youtube.saved()
    if s and not yes(f"Sign out of {s['name']}? Clipper can then no longer upload to YouTube directly."):
        raise core.Problem("still connected")
    if s:
        try:
            youtube.form(REVOKE, token=s["refresh"])
        except core.Problem as e:
            print(f"Google did not confirm it ({e}). You can also remove it at https://myaccount.google.com/connections")
    subprocess.run([KEYCHAIN, "delete-generic-password", "-s", f"clipper-{youtube.KEY}", "-a", "clipper"], capture_output=True, timeout=20)
    print("Signed out. In Telegram, choose Buffer or Off for YouTube with /studio.")


def main() -> None:
    what = sys.argv[1] if len(sys.argv) > 1 else "in"
    do = {"in": sign_in, "status": status, "test": test, "out": out}.get(what)
    if not do:
        sys.exit(__doc__)
    if what != "status" and not sys.stdin.isatty():
        sys.exit("A person runs this in a terminal.")
    try:
        do()
    except core.Problem as e:
        sys.exit(str(e))
    except (KeyboardInterrupt, EOFError):
        sys.exit("\nStopped. Nothing more was done.")


if __name__ == "__main__":
    main()
