"""Evergreen tennis topic discovery from openly licensed Wikipedia text.

Wikipedia is a starting point for research, not an authority for final claims.
All candidate claims require independent corroboration and human review.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import quote

import httpx

WIKIPEDIA_API = "https://en.wikipedia.org/w/api.php"
WIKIPEDIA_LICENSE = "CC BY-SA 4.0"
WIKIPEDIA_LICENSE_URL = "https://creativecommons.org/licenses/by-sa/4.0/"
WIKIPEDIA_USER_AGENT = (
    "BetterCourtSide/0.1 (evergreen tennis editorial research; "
    "https://github.com/nocturneONS/bcs)"
)


@dataclass(frozen=True)
class EvergreenSeed:
    id: str
    topic: str
    search_query: str
    pillar: str
    angle_prompt: str


@dataclass(frozen=True)
class WikipediaEvidence:
    page_title: str
    url: str
    extract: str


EVERGREEN_SEEDS = (
    EvergreenSeed(
        "scoring-origins",
        "Why does tennis scoring go 15, 30 and 40?",
        "tennis scoring system history origin 15 30 40",
        "the_stories",
        "Trace the origins of tennis scoring and separate documented history from popular theories.",
    ),
    EvergreenSeed(
        "longest-match",
        "What makes a tennis match the longest in history?",
        "longest tennis match history Isner Mahut",
        "the_numbers",
        "Explain how tennis match length is measured and verify the best-documented record.",
    ),
    EvergreenSeed(
        "wimbledon-grass",
        "Why is Wimbledon still played on grass?",
        "Wimbledon tennis grass court history",
        "the_court",
        "Explore the history and playing characteristics of grass courts without oversimplifying the surface.",
    ),
    EvergreenSeed(
        "grand-slam-origins",
        "How did tennis get its four Grand Slam tournaments?",
        "Grand Slam tennis tournaments history origins",
        "the_stories",
        "Explain how the four majors developed and when the modern Grand Slam concept took shape.",
    ),
    EvergreenSeed(
        "tiebreak",
        "How did the tennis tie-break change the sport?",
        "tennis tie-break history invention",
        "the_inside_game",
        "Trace the introduction and evolution of the tie-break, checking dates and rule changes.",
    ),
    EvergreenSeed(
        "yellow-balls",
        "Why are modern tennis balls yellow?",
        "tennis ball colour yellow history",
        "the_stories",
        "Investigate the move to yellow balls and the broadcast and visibility reasons behind it.",
    ),
    EvergreenSeed(
        "racket-evolution",
        "How did tennis rackets transform the modern game?",
        "tennis racket technology history wood graphite",
        "the_inside_game",
        "Show the equipment timeline and verify what changed in materials, size and playing style.",
    ),
    EvergreenSeed(
        "davis-cup",
        "How did the Davis Cup become a global tennis competition?",
        "Davis Cup history origin tennis",
        "the_stories",
        "Tell the competition's origin story and verify key format changes over time.",
    ),
    EvergreenSeed(
        "olympic-tennis",
        "Why did tennis disappear from and return to the Olympics?",
        "tennis at the Olympic Games history",
        "the_stories",
        "Explain tennis's Olympic timeline and distinguish official events from demonstrations.",
    ),
    EvergreenSeed(
        "clay-courts",
        "Why does clay-court tennis look and play so differently?",
        "clay court tennis history characteristics",
        "the_court",
        "Explain surface construction, movement and tactics with sourced comparisons.",
    ),
    EvergreenSeed(
        "serve-evolution",
        "How has the tennis serve evolved?",
        "tennis serve history evolution technique",
        "the_inside_game",
        "Trace changes in serving technique and equipment; do not repeat speed records without primary evidence.",
    ),
    EvergreenSeed(
        "tennis-rivalries",
        "What turns a tennis rivalry into sporting history?",
        "famous tennis rivalries history",
        "the_rivalries",
        "Build a rivalry explainer around verified meetings, context and contrasting playing styles.",
    ),
)


def _slug(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", value.casefold()).strip("-")[:60]


def _get_json(client: httpx.Client, params: dict[str, str]) -> dict:
    response = client.get(WIKIPEDIA_API, params=params)
    response.raise_for_status()
    payload = response.json()
    if not isinstance(payload, dict):
        raise ValueError("Wikipedia API returned an unexpected response.")
    return payload


def search_wikipedia(
    client: httpx.Client, query: str, *, limit: int = 3
) -> list[WikipediaEvidence]:
    """Find relevant Wikipedia pages and return short plain-text introductions."""
    search_payload = _get_json(
        client,
        {
            "action": "query",
            "list": "search",
            "srsearch": query,
            "srlimit": str(limit),
            "format": "json",
            "utf8": "1",
        },
    )
    results = search_payload.get("query", {}).get("search", [])
    evidence: list[WikipediaEvidence] = []
    for result in results:
        title = str(result.get("title") or "").strip()
        if not title:
            continue
        page_payload = _get_json(
            client,
            {
                "action": "query",
                "prop": "extracts|info",
                "explaintext": "1",
                "exintro": "1",
                "inprop": "url",
                "redirects": "1",
                "titles": title,
                "format": "json",
                "utf8": "1",
            },
        )
        pages = page_payload.get("query", {}).get("pages", {})
        page = next(iter(pages.values()), {})
        extract = re.sub(r"\s+", " ", str(page.get("extract") or "")).strip()
        url = str(page.get("fullurl") or "")
        if not url:
            url = "https://en.wikipedia.org/wiki/" + quote(title.replace(" ", "_"), safe="()_")
        if not url.startswith("https://en.wikipedia.org/wiki/") or len(extract) < 80:
            continue
        evidence.append(
            WikipediaEvidence(
                page_title=str(page.get("title") or title),
                url=url,
                extract=extract[:5000],
            )
        )
    return evidence


def discover_evergreen_sources(
    client: httpx.Client, *, limit: int = 12
) -> list[tuple[EvergreenSeed, WikipediaEvidence]]:
    """Resolve the curated evergreen idea bank to Wikipedia research pages."""
    if not 1 <= limit <= len(EVERGREEN_SEEDS):
        raise ValueError(f"limit must be between 1 and {len(EVERGREEN_SEEDS)}")
    output: list[tuple[EvergreenSeed, WikipediaEvidence]] = []
    seen_urls: set[str] = set()
    for seed in EVERGREEN_SEEDS[:limit]:
        candidates = search_wikipedia(client, seed.search_query, limit=3)
        if not candidates:
            continue
        evidence = candidates[0]
        if evidence.url in seen_urls:
            # Try another result before dropping a seed that resolved to a duplicate.
            evidence = next(
                (candidate for candidate in candidates[1:] if candidate.url not in seen_urls),
                None,
            )
        if evidence is None:
            continue
        seen_urls.add(evidence.url)
        output.append((seed, evidence))
    return output
