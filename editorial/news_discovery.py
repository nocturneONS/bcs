"""Metadata-only discovery of tennis news from official tour websites.

This module stores only headline, canonical URL, publisher and an optional
publication timestamp. It does not fetch article bodies or media.
"""
from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from html import unescape
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse

import httpx


OFFICIAL_NEWS_SOURCES = {
    "ATP": "https://www.atptour.com/en/news",
    "WTA": "https://www.wtatennis.com/news",
}
_ALLOWED_HOSTS = {
    "ATP": {"www.atptour.com", "atptour.com"},
    "WTA": {"www.wtatennis.com", "wtatennis.com"},
}
_USER_AGENT = "BetterCourtSide-NewsDiscovery/0.1 (+metadata-only; contact: repository owner)"


@dataclass(frozen=True)
class NewsLead:
    id: str
    publisher: str
    title: str
    url: str
    published_at: str | None
    discovered_at: str
    source_type: str = "official"
    usage: str = "topic_discovery_and_independent_fact_check_only"


class _MetadataParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.meta: dict[str, str] = {}
        self.json_ld: list[str] = []
        self._in_json_ld = False
        self._json_ld_parts: list[str] = []
        self._anchor_depth = 0
        self._anchor_href: str | None = None
        self._anchor_text: list[str] = []
        self.links: list[tuple[str, str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = {key.lower(): value for key, value in attrs if value is not None}
        if tag.lower() == "meta":
            key = values.get("property") or values.get("name") or values.get("itemprop")
            content = values.get("content")
            if key and content:
                self.meta[key.lower()] = content.strip()
        elif tag.lower() == "script" and values.get("type", "").lower() == "application/ld+json":
            self._in_json_ld = True
            self._json_ld_parts = []
        elif tag.lower() == "a":
            if self._anchor_depth == 0:
                self._anchor_href = values.get("href")
                self._anchor_text = []
            self._anchor_depth += 1

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "script" and self._in_json_ld:
            self.json_ld.append("".join(self._json_ld_parts))
            self._in_json_ld = False
            self._json_ld_parts = []
        elif tag.lower() == "a" and self._anchor_depth:
            self._anchor_depth -= 1
            if self._anchor_depth == 0 and self._anchor_href:
                title = " ".join("".join(self._anchor_text).split())
                if title:
                    self.links.append((self._anchor_href, title))
                self._anchor_href = None
                self._anchor_text = []

    def handle_data(self, data: str) -> None:
        if self._in_json_ld:
            self._json_ld_parts.append(data)
        if self._anchor_depth:
            self._anchor_text.append(data)


def _article_objects(value: object) -> list[dict]:
    found: list[dict] = []
    if isinstance(value, dict):
        kind = value.get("@type", [])
        kinds = [kind] if isinstance(kind, str) else kind
        if any(item in {"NewsArticle", "Article", "ReportageNewsArticle"} for item in kinds):
            found.append(value)
        for child in value.values():
            found.extend(_article_objects(child))
    elif isinstance(value, list):
        for child in value:
            found.extend(_article_objects(child))
    return found


def _safe_url(provider: str, base_url: str, candidate: str) -> str | None:
    absolute = urljoin(base_url, candidate)
    parsed = urlparse(absolute)
    if parsed.scheme != "https" or parsed.hostname not in _ALLOWED_HOSTS[provider]:
        return None
    return parsed._replace(fragment="").geturl()


def _is_news_path(provider: str, url: str) -> bool:
    path = urlparse(url).path.lower()
    if provider == "ATP":
        return "/en/news/" in path
    return "/news/" in path


def discover_provider_news(
    provider: str,
    *,
    client: httpx.Client | None = None,
    limit: int = 30,
) -> list[NewsLead]:
    """Fetch one official listing page and extract headline/link metadata only."""
    provider = provider.upper()
    if provider not in OFFICIAL_NEWS_SOURCES:
        raise ValueError(f"Unsupported official news provider: {provider}")
    if not 1 <= limit <= 100:
        raise ValueError("limit must be between 1 and 100")

    owns_client = client is None
    http = client or httpx.Client(
        timeout=20.0,
        follow_redirects=True,
        headers={"User-Agent": _USER_AGENT, "Accept": "text/html,application/xhtml+xml"},
    )
    try:
        response = http.get(OFFICIAL_NEWS_SOURCES[provider])
        response.raise_for_status()
        final_url = str(response.url)
        if urlparse(final_url).hostname not in _ALLOWED_HOSTS[provider]:
            raise ValueError("Official news page redirected outside its allowed host.")
        parser = _MetadataParser()
        parser.feed(response.text)
    finally:
        if owns_client:
            http.close()

    now = datetime.now(UTC).isoformat()
    candidates: list[tuple[str, str, str | None]] = []
    for raw in parser.json_ld:
        try:
            objects = _article_objects(json.loads(raw))
        except (json.JSONDecodeError, TypeError):
            continue
        for article in objects:
            raw_url = article.get("url") or article.get("@id")
            headline = article.get("headline") or article.get("name")
            if isinstance(raw_url, str) and isinstance(headline, str):
                candidates.append((raw_url, headline, article.get("datePublished")))

    if not candidates:
        published = (
            parser.meta.get("article:published_time")
            or parser.meta.get("datepublished")
            or parser.meta.get("date")
        )
        for href, title in parser.links:
            candidates.append((href, title, published))

    leads: list[NewsLead] = []
    seen: set[str] = set()
    for raw_url, raw_title, published_at in candidates:
        safe_url = _safe_url(provider, final_url, raw_url)
        title = re.sub(r"\\s+", " ", unescape(raw_title)).strip()
        if not safe_url or not _is_news_path(provider, safe_url) or len(title) < 8:
            continue
        if safe_url in seen:
            continue
        seen.add(safe_url)
        leads.append(
            NewsLead(
                id=f"{provider.lower()}-{len(leads) + 1:03d}",
                publisher="ATP Tour" if provider == "ATP" else "WTA",
                title=title[:240],
                url=safe_url,
                published_at=published_at if isinstance(published_at, str) else None,
                discovered_at=now,
            )
        )
        if len(leads) >= limit:
            break
    return leads


def discover_official_tennis_news(limit_per_provider: int = 30) -> list[NewsLead]:
    """Discover ATP and WTA leads; no article bodies or media are downloaded."""
    return [
        *discover_provider_news("ATP", limit=limit_per_provider),
        *discover_provider_news("WTA", limit=limit_per_provider),
    ]


def leads_as_json(leads: list[NewsLead]) -> str:
    return json.dumps([asdict(lead) for lead in leads], indent=2, ensure_ascii=False)
