"""What a country is searching for today (Google Trends' public feed). Free, no key. It ignores the query."""
import xml.etree.ElementTree as ET
import web

NAME = "Google Trends"
HT = "{https://trends.google.com/trending/rss}"


def problem() -> str:
    return ""


def look(query: str, country: str, limit: int) -> list:
    data = web.get("https://trends.google.com/trending/rss", {"geo": country})
    if b"<!DOCTYPE" in data or b"<!ENTITY" in data:
        raise web.Problem("Google Trends sent something unexpected")
    return [{"title": i.findtext("title"), "heat": f"{i.findtext(HT + 'approx_traffic') or '?'} searches today in {country}",
             "url": i.findtext(f"{HT}news_item/{HT}news_item_url") or "", "when": i.findtext("pubDate") or ""}
            for i in ET.fromstring(data).iter("item")][:limit]
