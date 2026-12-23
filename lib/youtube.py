"""YouTube without Buffer: the saved sign-in, one upload with a publish time, and how posted videos do. Standard library only.

Used by mcp/youtube and lib/posting.py (Clipper) and scripts/youtube_signin.py (a person). Google has no permission for only the
publish time: the one it needs also covers editing and deleting. Clipper changes nothing but the publish time, and only of a
video that is still private. There is no code here that deletes.
API: https://developers.google.com/youtube/v3
"""
import datetime, json, os, urllib.error, urllib.parse, urllib.request
import core
from core import Problem

API = os.environ.get("CLIPPER_YOUTUBE_API", "https://www.googleapis.com")
TOKEN = os.environ.get("CLIPPER_YOUTUBE_TOKEN", "https://oauth2.googleapis.com/token")
CHANGE = "https://www.googleapis.com/auth/youtube.force-ssl"
SCOPES = ("https://www.googleapis.com/auth/youtube.upload", "https://www.googleapis.com/auth/youtube.readonly", CHANGE)
KEY = "youtube-upload"          # in the Keychain, as clipper-youtube-upload; written only by scripts/youtube_signin.py
SIGN_IN = ".venv/bin/python scripts/youtube_signin.py"
ASK = f"YouTube lets Clipper only upload until you sign in once more and allow changes. On the Mac run: {SIGN_IN}"
KEEP = ("embeddable", "license", "publicStatsViewable", "selfDeclaredMadeForKids", "containsSyntheticMedia")     # sent back as they are
HINTS = {"uploadLimitExceeded": "the channel reached YouTube's own upload limit for now; try again tomorrow",
         "quotaExceeded": "today's YouTube API requests are used up; try again tomorrow",
         "rateLimitExceeded": "too many YouTube uploads at once; try again later",
         "insufficientPermissions": f"the sign-in may not change videos; sign in once more: {SIGN_IN}",
         "youtubeSignupRequired": "this Google account has no YouTube channel",
         "accessNotConfigured": "turn on the YouTube Data API v3 in your Google Cloud project"}


class Refused(Problem):
    """YouTube gave a clear no. `code` is the HTTP answer."""
    def __init__(self, text: str, code: int = 0):
        super().__init__(text)
        self.code = code


class Lost(Problem):
    """No clear answer: what was asked may or may not have happened."""


def ask(req, timeout: int = 60) -> tuple:
    """(answer, its headers). Addresses and keys are never part of an error."""
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read() or b"{}"), r.headers
    except urllib.error.HTTPError as e:
        if e.code >= 500:
            raise Lost(f"YouTube answered HTTP {e.code}") from None
        try:
            err = json.load(e).get("error")
        except Exception:
            err = None
        if err == "invalid_grant":
            raise Refused(f"the YouTube sign-in no longer works; sign in again: {SIGN_IN}", e.code) from None
        err = err if isinstance(err, dict) else {"message": str(err or "")}
        reason = str(((err.get("errors") or [{}])[0] or {}).get("reason") or "")
        why = HINTS.get(reason) or " ".join(x for x in (str(err.get("message") or "")[:200], f"({reason})" if reason else "") if x)
        raise Refused(f"YouTube answered HTTP {e.code}{': ' + why if why else ''}", e.code) from None
    except Exception as e:
        raise Lost(f"cannot reach YouTube ({type(e).__name__})") from None


# ---------------------------------------------------------------- the sign-in
def saved() -> dict:
    """What the sign-in left in the Keychain: {id, secret, refresh, channel, name}, or {}."""
    try:
        d = json.loads(core.secret(KEY) or "{}")
    except ValueError:
        return {}
    return d if isinstance(d, dict) and d.get("id") and d.get("refresh") else {}


def form(url: str, **fields) -> dict:
    return ask(urllib.request.Request(url, data=urllib.parse.urlencode(fields).encode()))[0]


def token(s: dict = None) -> str:
    """A key that works for an hour, from the saved sign-in."""
    s = s or saved()
    if not s:
        raise Problem(f"YouTube is not connected; a person signs in with: {SIGN_IN}")
    got = form(TOKEN, client_id=s["id"], client_secret=s.get("secret", ""), refresh_token=s["refresh"], grant_type="refresh_token").get("access_token")
    if not got:
        raise Problem(f"Google gave no key for YouTube; sign in again: {SIGN_IN}")
    return got


def get(path: str, bearer: str, **query) -> dict:
    return ask(urllib.request.Request(f"{API}/youtube/v3/{path}?{urllib.parse.urlencode(query)}", headers={"Authorization": f"Bearer {bearer}"}))[0]


# ---------------------------------------------------------------- uploading
def problems(title: str, text: str) -> list:
    """What YouTube would refuse, in plain words."""
    bad, size = [], len(text.encode())
    if not 1 <= len(title) <= 100:
        bad.append("YouTube takes a title of 1 to 100 characters")
    if size > 5000:
        bad.append(f"the YouTube description is {size} bytes and 5,000 is the most (a Bangla letter is 3)")
    if set("<>") & set(title + text):
        bad.append("YouTube does not take < or > in a title or description")
    return bad


def _ours(place: str) -> bool:
    """Is this Google's address? The key goes there, so anything else is refused."""
    to, home = urllib.parse.urlparse(place), urllib.parse.urlparse(API)
    return to.scheme == home.scheme and (to.netloc == home.netloc or (to.hostname or "").endswith(".googleapis.com"))


def upload(film: bytes, title: str, text: str, category: str, due: datetime.datetime, ai: bool, sending=lambda: None) -> dict:
    """Upload one video as private, with the time YouTube makes it public by itself. Returns the video as YouTube has it.
    `sending` runs just before the film goes out: from there on a lost answer can mean that the video is there."""
    bad = problems(title, text)
    if bad:
        raise Problem("; ".join(bad))
    key = {"Authorization": f"Bearer {token()}"}
    about = {"snippet": {"title": title, "description": text, "categoryId": category},
             "status": {"privacyStatus": "private", "publishAt": due.astimezone(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                        "selfDeclaredMadeForKids": False, "containsSyntheticMedia": ai}}
    _, head = ask(urllib.request.Request(f"{API}/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status", data=json.dumps(about).encode(),
                                         headers={**key, "Content-Type": "application/json; charset=UTF-8", "X-Upload-Content-Type": "video/mp4",
                                                  "X-Upload-Content-Length": str(len(film))}))
    place = head.get("Location") or ""
    if not _ours(place):
        raise Problem("YouTube did not start the upload; try again")
    sending()
    try:
        return ask(urllib.request.Request(place, data=film, headers={**key, "Content-Type": "video/mp4"}, method="PUT"), 900)[0]
    except Lost as lost:
        return _after_all(place, key, len(film), lost)


def _after_all(place: str, key: dict, size: int, lost: Lost) -> dict:
    """The answer got lost. YouTube says it again when the upload was finished, and 308 when it was not."""
    try:
        return ask(urllib.request.Request(place, data=b"", headers={**key, "Content-Range": f"bytes */{size}"}, method="PUT"))[0]
    except Refused as e:
        if e.code == 308:
            raise Refused("the upload broke off before YouTube had the whole video; try again", 308) from None
        raise lost from None
    except Lost:
        raise lost from None


def timed(video: dict) -> bool:
    """Did YouTube keep the publish time?"""
    s = video.get("status") or {}
    return s.get("privacyStatus") == "private" and bool(s.get("publishAt"))


# ---------------------------------------------------------------- the publish time of a waiting video
def may_change(s: dict = None) -> bool:
    return CHANGE in str((s or saved()).get("scope") or "").split()


def _status(bearer: str, youtube_id: str) -> dict:
    got = (get("videos", bearer, part="status", id=youtube_id).get("items") or [None])[0]
    if not got:
        raise Problem("the video is no longer on the channel; a person must look in YouTube Studio")
    return got.get("status") or {}


def _is(status: dict, due) -> bool:
    """Is it private, with exactly this publish time (or with none)?"""
    at = status.get("publishAt")
    if status.get("privacyStatus") != "private" or bool(at) != bool(due):
        return False
    return not due or abs((datetime.datetime.fromisoformat(at.replace("Z", "+00:00")) - due).total_seconds()) < 60


def retime(youtube_id: str, due) -> None:
    """Give a waiting video another publish time, or none (it then stays private). Title, text and film are not touched."""
    s = saved()
    if s and not may_change(s):
        raise Problem(ASK)
    bearer = token(s)
    now = _status(bearer, youtube_id)
    if now.get("privacyStatus") != "private":
        raise Problem(f"too late: the video is already {now.get('privacyStatus') or 'out'} on YouTube")
    new = {"privacyStatus": "private", **{k: now[k] for k in KEEP if k in now}}
    if due:
        new["publishAt"] = due.astimezone(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    try:
        got = ask(urllib.request.Request(f"{API}/youtube/v3/videos?part=status", data=json.dumps({"id": youtube_id, "status": new}).encode(), method="PUT",
                                         headers={"Authorization": f"Bearer {bearer}", "Content-Type": "application/json; charset=UTF-8"}))[0].get("status") or {}
    except Lost:
        got = {}
    if not _is(got, due) and not _is(_status(bearer, youtube_id), due):      # looked at again: only what YouTube has counts
        raise Problem("YouTube did not take the change; look in YouTube Studio, Content")


# ---------------------------------------------------------------- afterwards
def look(youtube_id: str) -> dict:
    """Where one video stands, and its numbers: {status, numbers}."""
    got = (get("videos", token(), part="status,statistics", id=youtube_id).get("items") or [None])[0]
    if not got:
        return {"status": "not on the channel", "numbers": []}
    s, n = got.get("status") or {}, got.get("statistics") or {}
    up, why = s.get("uploadStatus"), s.get("failureReason") or s.get("rejectionReason") or "no reason given"
    if up in ("failed", "rejected", "deleted"):
        status = f"{up}: {why}"
    elif s.get("privacyStatus") == "private":
        status = "scheduled" if s.get("publishAt") else "private, without a publish time"
    else:
        status = "sent" if s.get("privacyStatus") == "public" else str(s.get("privacyStatus") or "unknown")
    names = (("views", "viewCount"), ("reactions", "likeCount"), ("comments", "commentCount"))
    return {"status": status, "numbers": [{"type": k, "name": k.capitalize(), "value": int(n[v]), "unit": "count"} for k, v in names if str(n.get(v, "")).isdigit()]}
