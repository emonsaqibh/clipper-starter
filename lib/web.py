"""One small GET for the trend sources. Keys go in headers, so an error never shows them."""
import urllib.error, urllib.parse, urllib.request
from core import Problem

AGENT = "Mozilla/5.0 (compatible; video-tool/1.0)"
MOST = 4 * 1024 * 1024


def get(url: str, params: dict, headers: dict = None) -> bytes:
    host = urllib.parse.urlparse(url).hostname
    try:
        req = urllib.request.Request(f"{url}?{urllib.parse.urlencode(params)}", headers={"User-Agent": AGENT, **(headers or {})})
        with urllib.request.urlopen(req, timeout=25) as r:
            return r.read(MOST)
    except urllib.error.HTTPError as e:
        raise Problem(f"{host} answered HTTP {e.code}") from None
    except Exception as e:
        raise Problem(f"cannot reach {host} ({type(e).__name__})") from None
