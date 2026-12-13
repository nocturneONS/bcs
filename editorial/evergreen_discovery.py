"""Bounded tennis article discovery from six approved editorial publishers."""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse

import httpx

USER_AGENT = "BetterCourtSide/0.1 (editorial research; https://github.com/nocturneONS/bcs)"
MAX_BODY_BYTES = 1_000_000
MAX_EXCERPT_CHARS = 2400


@dataclass(frozen=True)
class PublisherSource:
    id: str
    name: str
    allowed_hosts: tuple[str, ...]
    feed_url: str | None = None
    news_url: str | None = None


@dataclass(frozen=True)
class SourceEvidence:
    id: str
    publisher: str
    title: str
    url: str
    excerpt: str
    published_at: str | None = None


PUBLISHER_SOURCES = (
    PublisherSource("bbc-sport", "BBC Sport", ("bbc.co.uk", "bbc.com", "bbci.co.uk"),
                    feed_url="https://feeds.bbci.co.uk/sport/tennis/rss.xml"),
    PublisherSource("espn-tennis", "ESPN Tennis", ("espn.com",),
                    feed_url="https://www.espn.com/espn/rss/tennis/news",
                    news_url="https://www.espn.com/tennis/"),
    PublisherSource("the-guardian", "The Guardian", ("theguardian.com",),
                    feed_url="https://www.theguardian.com/sport/tennis/rss"),
    PublisherSource("us-open", "US Open", ("usopen.org",),
                    news_url="https://www.usopen.org/en_US/news/index.html"),
    PublisherSource("wimbledon", "Wimbledon", ("wimbledon.com",),
                    news_url="https://www.wimbledon.com/en_GB/news/index.html"),
    PublisherSource("roland-garros", "Roland-Garros", ("rolandgarros.com",),
                    news_url="https://www.rolandgarros.com/en-us/news"),
)


def _clean(value: str) -> str:
    return re.sub(r"\s+", " ", value or "").strip()


def _host_allowed(url: str, source: PublisherSource) -> bool:
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    return parsed.scheme == "https" and any(
        host == allowed or host.endswith("." + allowed)
        for allowed in source.allowed_hosts
    )


def _body(response: httpx.Response) -> str:
    return response.content[:MAX_BODY_BYTES].decode(
        response.encoding or "utf-8", errors="replace"
    )


class _Links(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links = []
        self.href = None
        self.text = []

    def handle_starttag(self, tag, attrs):
        if tag.lower() == "a":
            self.href = dict(attrs).get("href")
            self.text = []

    def handle_data(self, data):
        if self.href is not None:
            self.text.append(data)

    def handle_endtag(self, tag):
        if tag.lower() == "a" and self.href is not None:
            title = _clean(" ".join(self.text))
            if self.href and len(title) >= 18:
                self.links.append((self.href, title))
            self.href, self.text = None, []


class _Excerpt(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.description = ""
        self.paragraphs = []
        self.in_p = False
        self.current = []

    def handle_starttag(self, tag, attrs):
        attrs = {k.lower(): v or "" for k, v in attrs}
        if tag.lower() == "meta":
            key = (attrs.get("property") or attrs.get("name") or "").lower()
            if key in {"og:description", "description"} and not self.description:
                self.description = _clean(attrs.get("content", ""))
        elif tag.lower() == "p":
            self.in_p, self.current = True, []

    def handle_data(self, data):
        if self.in_p:
            self.current.append(data)

    def handle_endtag(self, tag):
        if tag.lower() == "p" and self.in_p:
            value = _clean(" ".join(self.current))
            if len(value) >= 70:
                self.paragraphs.append(value)
            self.in_p, self.current = False, []


def _rss(source: PublisherSource, body: str) -> list[SourceEvidence]:
    root = ET.fromstring(body)
    output = []
    for node in root.iter():
        if node.tag.rsplit("}", 1)[-1].lower() not in {"item", "entry"}:
            continue
        fields = {}
        for child in list(node):
            key = child.tag.rsplit("}", 1)[-1].lower()
            value = child.attrib.get("href", "") if key == "link" else "".join(child.itertext())
            if key not in fields and value:
                fields[key] = _clean(value)
        title, url = fields.get("title", ""), fields.get("link", "")
        excerpt = fields.get("description") or fields.get("summary") or fields.get("content", "")
        if title and url and _host_allowed(url, source):
            output.append(SourceEvidence(
                source.id, source.name, title[:240], url,
                excerpt[:MAX_EXCERPT_CHARS],
                fields.get("pubdate") or fields.get("published") or fields.get("updated"),
            ))
    return output


def _official_index(source: PublisherSource, body: str) -> list[SourceEvidence]:
    parser = _Links()
    parser.feed(body)
    output = []
    for href, title in parser.links:
        url = urljoin(source.news_url or "", href)
        path = urlparse(url).path.lower()
        if not _host_allowed(url, source):
            continue
        if not any(part in path for part in ("/news/", "/article/", "/articles/", "/story/")):
            continue
        output.append(SourceEvidence(source.id, source.name, title[:240], url, ""))
    return output


def _enrich(client: httpx.Client, source: PublisherSource, item: SourceEvidence) -> SourceEvidence:
    if len(item.excerpt) >= 100:
        return item
    response = client.get(item.url, headers={"Accept": "text/html"})
    response.raise_for_status()
    if "text/html" not in response.headers.get("content-type", "").lower():
        return item
    parser = _Excerpt()
    parser.feed(_body(response))
    excerpt = parser.description or " ".join(parser.paragraphs[:3])
    return SourceEvidence(item.id, item.publisher, item.title, item.url,
                          excerpt[:MAX_EXCERPT_CHARS], item.published_at)


def _fetch(client: httpx.Client, source: PublisherSource, per_source: int) -> list[SourceEvidence]:
    if source.feed_url:
        try:
            response = client.get(source.feed_url)
            response.raise_for_status()
            return _rss(source, _body(response))[:per_source]
        except ET.ParseError:
            if not source.news_url:
                raise
            print(f"{source.name} RSS was not valid XML; trying its news index.", flush=True)
    response = client.get(source.news_url or "", headers={"Accept": "text/html"})
    response.raise_for_status()
    if "text/html" not in response.headers.get("content-type", "").lower():
        return []
    links = _official_index(source, _body(response))[:per_source]
    result = []
    for item in links:
        try:
            result.append(_enrich(client, source, item))
        except Exception as exc:
            # Article markup is publisher-controlled. A parser edge case or
            # blocked article page must not discard the lead or stop discovery.
            print(
                f"Could not extract excerpt from {source.name}: "
                f"{type(exc).__name__}",
                flush=True,
            )
            result.append(item)
    return result


def _round_robin(buckets: list[list[SourceEvidence]], limit: int) -> list[SourceEvidence]:
    results, seen = [], set()
    max_items = max((len(bucket) for bucket in buckets), default=0)
    for index in range(max_items):
        for bucket in buckets:
            if index < len(bucket):
                item = bucket[index]
                if item.url not in seen:
                    seen.add(item.url)
                    results.append(item)
    return results[:limit]


def discover_evergreen_sources(
    client: httpx.Client, *, limit: int = 12, per_source: int = 3
) -> tuple[list[SourceEvidence], list[str]]:
    """Try each publisher independently; one failure never blocks the others."""
    if not 1 <= limit <= 30:
        raise ValueError("limit must be between 1 and 30")
    if not 1 <= per_source <= 5:
        raise ValueError("per_source must be between 1 and 5")
    buckets, errors = [], []
    for source in PUBLISHER_SOURCES:
        try:
            print(f"Checking {source.name}...", flush=True)
            buckets.append(_fetch(client, source, per_source))
        except Exception as exc:
            # Treat each publisher as an isolated, best-effort input.
            errors.append(f"{source.name}: {type(exc).__name__}: {str(exc)[:180]}")
            print(f"Skipped {source.name}: {type(exc).__name__}", flush=True)
            buckets.append([])

    # Round-robin prevents the first feeds crowding out Grand Slam sources.
    return _round_robin(buckets, limit), errors
