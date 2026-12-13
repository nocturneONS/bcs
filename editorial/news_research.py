"""Fetch bounded excerpts from official tennis articles for editorial research.

Only official ATP/WTA HTTPS hosts are allowed. The module extracts a short
text excerpt and metadata; it does not download media or publish content.
"""
from __future__ import annotations

import re
from html import unescape
from html.parser import HTMLParser
from urllib.parse import urlparse

import httpx

from editorial.news_discovery import NewsLead, _ALLOWED_HOSTS


MAX_ARTICLE_BYTES = 1_000_000
MAX_EXCERPT_CHARS = 4_000


class _ArticleTextParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.meta_description = ""
        self.paragraphs: list[str] = []
        self._paragraph_depth = 0
        self._paragraph_parts: list[str] = []
        self._ignored_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = {key.lower(): value for key, value in attrs if value is not None}
        tag = tag.lower()
        if tag == "meta":
            key = (values.get("name") or values.get("property") or "").lower()
            if key in {"description", "og:description"} and values.get("content"):
                if not self.meta_description:
                    self.meta_description = values["content"].strip()
        if tag in {"script", "style", "noscript", "svg"}:
            self._ignored_depth += 1
        elif tag == "p" and not self._ignored_depth:
            self._paragraph_depth += 1
            if self._paragraph_depth == 1:
                self._paragraph_parts = []

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag in {"script", "style", "noscript", "svg"} and self._ignored_depth:
            self._ignored_depth -= 1
        elif tag == "p" and self._paragraph_depth:
            self._paragraph_depth -= 1
            if self._paragraph_depth == 0:
                paragraph = " ".join("".join(self._paragraph_parts).split())
                if len(paragraph) >= 40:
                    self.paragraphs.append(paragraph)
                self._paragraph_parts = []

    def handle_data(self, data: str) -> None:
        if self._paragraph_depth and not self._ignored_depth:
            self._paragraph_parts.append(data)


def fetch_official_article_excerpt(
    lead: NewsLead,
    *,
    client: httpx.Client | None = None,
    max_chars: int = MAX_EXCERPT_CHARS,
) -> str:
    """Fetch one lead and return a bounded excerpt from its official article page."""
    if not 200 <= max_chars <= MAX_EXCERPT_CHARS:
        raise ValueError(f"max_chars must be between 200 and {MAX_EXCERPT_CHARS}")

    provider = "ATP" if lead.publisher == "ATP Tour" else "WTA"
    if lead.publisher not in {"ATP Tour", "WTA"}:
        raise ValueError("Only ATP Tour and WTA publisher leads are accepted.")
    parsed = urlparse(lead.url)
    if parsed.scheme != "https" or parsed.hostname not in _ALLOWED_HOSTS[provider]:
        raise ValueError("Article URL is not on the official publisher host.")

    owns_client = client is None
    http = client or httpx.Client(
        timeout=20.0,
        follow_redirects=True,
        headers={
            "User-Agent": "BetterCourtSide-NewsResearch/0.1 (+metadata-only)",
            "Accept": "text/html,application/xhtml+xml",
        },
    )
    try:
        with http.stream("GET", lead.url) as response:
            response.raise_for_status()
            final = urlparse(str(response.url))
            if final.scheme != "https" or final.hostname not in _ALLOWED_HOSTS[provider]:
                raise ValueError("Article page redirected outside its official publisher host.")
            content_type = response.headers.get("content-type", "").lower()
            if "html" not in content_type:
                raise ValueError("Official article response is not HTML.")
            chunks: list[bytes] = []
            size = 0
            for chunk in response.iter_bytes():
                size += len(chunk)
                if size > MAX_ARTICLE_BYTES:
                    raise ValueError("Official article page exceeded the 1 MB safety limit.")
                chunks.append(chunk)
            html = b"".join(chunks).decode(response.encoding or "utf-8", errors="replace")
    finally:
        if owns_client:
            http.close()

    parser = _ArticleTextParser()
    parser.feed(html)
    description = unescape(parser.meta_description).strip()
    paragraphs = parser.paragraphs
    parts = ([description] if len(description) >= 40 else []) + paragraphs
    excerpt = re.sub(r"\s+", " ", " ".join(parts)).strip()
    if not excerpt:
        raise ValueError("No usable article excerpt found on the official page.")
    return excerpt[:max_chars]
