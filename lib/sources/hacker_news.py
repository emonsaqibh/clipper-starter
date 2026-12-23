"""Tech stories with the most points on Hacker News in the last 30 days. Free, no key."""
import json, time
import web

NAME = "Hacker News"


def problem() -> str:
    return ""


def look(query: str, country: str, limit: int) -> list:
    d = json.loads(web.get("https://hn.algolia.com/api/v1/search", {"query": query, "tags": "story", "hitsPerPage": limit,
                                                                  "numericFilters": f"created_at_i>{int(time.time()) - 30 * 86400}"}))
    hits = sorted(d.get("hits") or [], key=lambda h: h.get("points") or 0, reverse=True)
    return [{"title": h.get("title"), "heat": f"{h.get('points') or 0} points, {h.get('num_comments') or 0} comments",
             "url": h.get("url") or f"https://news.ycombinator.com/item?id={h['objectID']}", "when": h.get("created_at", "")} for h in hits]
