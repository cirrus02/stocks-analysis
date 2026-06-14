from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from datetime import datetime, timezone
from html.parser import HTMLParser
from typing import Any, Dict, List, Optional
from urllib.error import URLError
from urllib.parse import urlencode, quote_plus
from urllib.request import Request, urlopen


# ---------------------------------------------------------------------------
# HTML helpers
# ---------------------------------------------------------------------------

class _HTMLStripper(HTMLParser):
    """Minimal HTML-to-text stripper using stdlib only."""

    def __init__(self) -> None:
        super().__init__()
        self._parts: List[str] = []

    def handle_data(self, data: str) -> None:
        self._parts.append(data)

    def get_text(self) -> str:
        return re.sub(r"\s+", " ", " ".join(self._parts)).strip()


def _strip_html(raw: str) -> str:
    if not raw:
        return ""
    parser = _HTMLStripper()
    try:
        parser.feed(raw)
        return parser.get_text()
    except Exception:
        return re.sub(r"<[^>]+>", " ", raw).strip()


# ---------------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------------

@dataclass
class NewsItem:
    title: str
    url: str
    summary: str
    published: str          # ISO-8601 string
    source_name: str        # e.g. "yahoo_rss", "google_rss"
    symbol: str             # Symbol this item was fetched for
    extra: Dict[str, Any] = field(default_factory=dict)

    def unique_key(self) -> str:
        """Deduplication key: normalised title + url."""
        return re.sub(r"\s+", " ", self.title.lower().strip()) + "|" + self.url.strip()


# ---------------------------------------------------------------------------
# Base source (subclassable)
# ---------------------------------------------------------------------------

class NewsSource:
    """
    Base news source. Subclass and override fetch() to add new providers.

    fetch() must return a list of NewsItem objects.
    """

    name: str = "base"
    timeout_seconds: int = 15

    def build_headers(self) -> Dict[str, str]:
        return {
            "User-Agent": (
                "Mozilla/5.0 (compatible; stocks-news-aggregator/1.0)"
            ),
            "Accept": "application/rss+xml, application/xml, text/xml, */*",
        }

    def fetch(self, symbol: str) -> List[NewsItem]:
        raise NotImplementedError

    def _get(self, url: str) -> bytes:
        req = Request(url, headers=self.build_headers(), method="GET")
        with urlopen(req, timeout=self.timeout_seconds) as resp:
            return resp.read()

    def _fetch_article_body(self, url: str) -> str:
        """
        Fetch the linked article page and extract visible text.
        Returns empty string on any error.
        Override to use a proper HTML parser or readability library.
        """
        try:
            raw = self._get(url).decode("utf-8", errors="replace")
            # Remove script/style blocks first.
            raw = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", raw)
            # Strip all remaining tags.
            return _strip_html(raw)[:4000]   # cap at 4000 chars
        except Exception:
            return ""

    def _parse_rss(
        self,
        raw: bytes,
        symbol: str,
        fetch_bodies: bool = False,
    ) -> List[NewsItem]:
        """Parse a standard RSS 2.0 feed into NewsItem objects."""
        try:
            root = ET.fromstring(raw)
        except ET.ParseError:
            return []

        CONTENT_NS = "http://purl.org/rss/1.0/modules/content/"
        items: List[NewsItem] = []

        for item in root.iter("item"):
            title = (item.findtext("title") or "").strip()
            link = (item.findtext("link") or "").strip()
            pub_date = (item.findtext("pubDate") or "").strip()

            if not title or not link:
                continue

            # Prefer content:encoded (richer text) over description.
            content_encoded = item.findtext(f"{{{CONTENT_NS}}}encoded") or ""
            description = item.findtext("description") or ""

            if content_encoded.strip():
                summary = _strip_html(content_encoded)
            else:
                summary = _strip_html(description)

            body = ""
            if fetch_bodies:
                body = self._fetch_article_body(link)

            items.append(
                NewsItem(
                    title=title,
                    url=link,
                    summary=summary,
                    published=pub_date,
                    source_name=self.name,
                    symbol=symbol,
                    extra={"body": body} if body else {},
                )
            )
        return items


# ---------------------------------------------------------------------------
# Concrete sources
# ---------------------------------------------------------------------------

class YahooFinanceRssSource(NewsSource):
    """
    Fetches headlines from Yahoo Finance RSS per symbol.
    URL pattern: https://finance.yahoo.com/rss/headline?s=<SYMBOL>
    """

    name: str = "yahoo_rss"

    def __init__(self, fetch_bodies: bool = False) -> None:
        self.fetch_bodies = fetch_bodies

    def fetch(self, symbol: str) -> List[NewsItem]:
        url = f"https://finance.yahoo.com/rss/headline?s={quote_plus(symbol)}"
        try:
            raw = self._get(url)
            return self._parse_rss(raw, symbol, fetch_bodies=self.fetch_bodies)
        except (URLError, Exception):
            return []


class GoogleNewsRssSource(NewsSource):
    """
    Fetches Google News RSS search results for a symbol.
    URL pattern: https://news.google.com/rss/search?q=<QUERY>&hl=en&gl=US&ceid=US:en
    """

    name: str = "google_rss"

    def __init__(self, query_suffix: str = "stock", fetch_bodies: bool = False) -> None:
        self.query_suffix = query_suffix
        self.fetch_bodies = fetch_bodies

    def fetch(self, symbol: str) -> List[NewsItem]:
        query = f"{symbol} {self.query_suffix}".strip()
        params = urlencode({"q": query, "hl": "en", "gl": "US", "ceid": "US:en"})
        url = f"https://news.google.com/rss/search?{params}"
        try:
            raw = self._get(url)
            return self._parse_rss(raw, symbol, fetch_bodies=self.fetch_bodies)
        except (URLError, Exception):
            return []


class FinvizRssSource(NewsSource):
    """
    Fetches Finviz news RSS for a symbol.
    URL pattern: https://finviz.com/rss.ashx?t=<SYMBOL>
    """

    name: str = "finviz_rss"

    def __init__(self, fetch_bodies: bool = False) -> None:
        self.fetch_bodies = fetch_bodies

    def fetch(self, symbol: str) -> List[NewsItem]:
        url = f"https://finviz.com/rss.ashx?t={quote_plus(symbol)}"
        try:
            raw = self._get(url)
            return self._parse_rss(raw, symbol, fetch_bodies=self.fetch_bodies)
        except (URLError, Exception):
            return []


# ---------------------------------------------------------------------------
# Source registry
# ---------------------------------------------------------------------------

BUILTIN_SOURCES: Dict[str, type] = {
    "yahoo_rss": YahooFinanceRssSource,
    "google_rss": GoogleNewsRssSource,
    "finviz_rss": FinvizRssSource,
}
