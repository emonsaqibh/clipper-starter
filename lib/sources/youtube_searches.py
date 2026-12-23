"""What people type into YouTube's search box, starting with the query. Free, no key, not an official API."""
import json
import web

NAME = "YouTube searches"


def problem() -> str:
    return ""


def look(query: str, country: str, limit: int) -> list:
    data = web.get("https://suggestqueries.google.com/complete/search", {"client": "firefox", "ds": "yt", "gl": country, "q": query})
    return [{"title": t, "heat": f"YouTube suggestion {n}", "url": "", "when": ""}
            for n, t in enumerate(json.loads(data.decode("utf-8", "replace"))[1][:limit], 1)]
