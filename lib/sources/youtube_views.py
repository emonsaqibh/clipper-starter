"""Short videos from the last 30 days with the most views, and how many views a day they get. The best sign of what
gets watched. Needs a free YouTube Data API key: bash scripts/secret.sh youtube. One look uses 101 of 10,000 daily units."""
import datetime, json
import core, web

NAME = "YouTube views"
API = "https://www.googleapis.com/youtube/v3/"


def problem() -> str:
    return "" if core.secret("youtube") else "the YouTube key is not saved; run: bash scripts/secret.sh youtube"


def look(query: str, country: str, limit: int) -> list:
    key, now = {"X-Goog-Api-Key": core.secret("youtube")}, datetime.datetime.now(datetime.timezone.utc)
    since = (now - datetime.timedelta(days=30)).strftime("%Y-%m-%dT%H:%M:%SZ")
    found = json.loads(web.get(API + "search", {"part": "id", "type": "video", "videoDuration": "short", "order": "viewCount", "q": query,
                                                "regionCode": country, "publishedAfter": since, "maxResults": limit}, key))
    ids = ",".join(i["id"]["videoId"] for i in found.get("items") or [])
    if not ids:
        return []
    out = []
    for v in json.loads(web.get(API + "videos", {"part": "snippet,statistics", "id": ids}, key)).get("items") or []:
        when = v["snippet"]["publishedAt"]
        days = max(1, (now - datetime.datetime.fromisoformat(when.replace("Z", "+00:00"))).days)
        views = int(v["statistics"].get("viewCount") or 0)
        out.append((views // days, {"title": v["snippet"]["title"], "heat": f"{views:,} views, {views // days:,} a day",
                                    "url": f"https://www.youtube.com/watch?v={v['id']}", "when": when}))
    return [x for _, x in sorted(out, key=lambda x: x[0], reverse=True)]
