"""Deterministic editorial triage and conservative duplicate grouping.

Scores prioritize review order only. They are not factual verification,
audience-performance predictions, or rights clearance.
"""
from __future__ import annotations

import re
from datetime import UTC, datetime
from difflib import SequenceMatcher
from typing import Any
from urllib.parse import urlsplit, urlunsplit


_STOPWORDS = {
    "a", "an", "and", "as", "at", "by", "for", "from", "in", "into",
    "of", "on", "or", "the", "to", "with", "after", "before", "over",
}
_EMOTION = {
    "comeback", "upset", "shock", "stuns", "thriller", "dramatic",
    "rivalry", "revenge", "heartbreak", "dream", "emotional", "battle",
    "fight", "survives", "saves", "miracle", "controversy",
}
_VISUAL = {
    "final", "champion", "title", "trophy", "match", "court", "celebrates",
    "wins", "defeats", "serve", "rally", "point", "crowd", "comeback",
}
_NOVELTY = {
    "first", "record", "historic", "history", "milestone", "oldest",
    "youngest", "streak", "debut", "returns", "return", "never", "only",
}
_TENNIS_TERMS = {
    "tennis", "atp", "wta", "grand", "slam", "open", "tour", "singles",
    "doubles", "serve", "set", "match", "court", "ranking", "rankings",
    "player", "champion", "title", "final", "quarterfinal", "semifinal",
    "qualifying", "draw", "injury", "retirement",
}


def _text(item: dict[str, Any]) -> str:
    lead = item.get("lead") or {}
    research = item.get("research") or {}
    return " ".join(
        str(value or "")
        for value in (
            lead.get("title"),
            research.get("suggested_angle"),
            research.get("concise_summary"),
            item.get("evidence_excerpt"),
        )
    ).lower()


def _tokens(value: str) -> set[str]:
    return {
        token
        for token in re.findall(r"[a-z0-9]+", value.lower())
        if len(token) > 1 and token not in _STOPWORDS
    }


def _published_age_days(item: dict[str, Any], now: datetime) -> float | None:
    raw = (item.get("lead") or {}).get("published_at")
    if not raw:
        return None
    try:
        published = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
        if published.tzinfo is None:
            published = published.replace(tzinfo=UTC)
        return max(0.0, (now - published.astimezone(UTC)).total_seconds() / 86400)
    except (TypeError, ValueError):
        return None


def _recency_score(age_days: float | None) -> int:
    if age_days is None:
        return 8
    if age_days <= 1:
        return 25
    if age_days <= 3:
        return 21
    if age_days <= 7:
        return 16
    if age_days <= 30:
        return 9
    return 3


def score_research_item(item: dict[str, Any], *, now: datetime | None = None) -> dict[str, Any]:
    """Return transparent 0-100 triage dimensions for one research item."""
    now = now or datetime.now(UTC)
    text = _text(item)
    tokens = _tokens(text)
    research = item.get("research") or {}
    age_days = _published_age_days(item, now)

    recency = _recency_score(age_days)
    relevance = min(20, 8 + len(tokens & _TENNIS_TERMS) * 2)
    novelty = min(15, 5 + len(tokens & _NOVELTY) * 5)
    emotion = min(15, 5 + len(tokens & _EMOTION) * 5)
    visual = min(15, 5 + len(tokens & _VISUAL) * 2)

    claims = research.get("candidate_claims") or []
    missing = research.get("missing_information") or []
    has_excerpt = len(str(item.get("evidence_excerpt") or "").strip()) >= 80
    evidence = 10 + (10 if has_excerpt else 0) + min(5, len(claims) * 2)
    evidence = max(0, min(25, evidence - min(8, len(missing) * 2)))

    total = min(100, recency + relevance + novelty + emotion + visual + evidence)
    if item.get("status") != "needs_human_review":
        total = min(total, 35)

    if total >= 75:
        priority, action = "high", "review_first"
    elif total >= 55:
        priority, action = "medium", "editor_review"
    else:
        priority, action = "low", "hold_for_later"

    return {
        "score": total,
        "priority": priority,
        "recommended_action": action,
        "score_breakdown": {
            "recency": recency,
            "tennis_relevance": relevance,
            "novelty_signals": novelty,
            "emotional_hook": emotion,
            "visual_potential": visual,
            "evidence_readiness": evidence,
        },
        "published_age_days": round(age_days, 1) if age_days is not None else None,
        "score_is_heuristic": True,
        "fact_check_status": item.get("fact_check_status", "pending_human_fact_check"),
        "rights_status": "not_assessed",
    }


def _canonical_url(raw_url: str) -> str:
    parts = urlsplit(raw_url)
    host = (parts.hostname or "").lower().removeprefix("www.")
    path = re.sub(r"/+$", "", parts.path.lower())
    return urlunsplit(("https", host, path, "", ""))


def _duplicate(left: dict[str, Any], right: dict[str, Any]) -> bool:
    left_lead = left.get("lead") or {}
    right_lead = right.get("lead") or {}
    left_url = str(left_lead.get("url") or "")
    right_url = str(right_lead.get("url") or "")
    if left_url and right_url and _canonical_url(left_url) == _canonical_url(right_url):
        return True

    left_tokens = _tokens(str(left_lead.get("title") or ""))
    right_tokens = _tokens(str(right_lead.get("title") or ""))
    if not left_tokens or not right_tokens:
        return False
    jaccard = len(left_tokens & right_tokens) / len(left_tokens | right_tokens)
    sequence = SequenceMatcher(
        None, " ".join(sorted(left_tokens)), " ".join(sorted(right_tokens))
    ).ratio()
    return jaccard >= 0.78 or sequence >= 0.88


def rank_and_deduplicate(
    items: list[dict[str, Any]], *, now: datetime | None = None
) -> list[dict[str, Any]]:
    """Score items, group likely duplicate headlines, and return best-first order."""
    scored: list[dict[str, Any]] = []
    for original in items:
        item = dict(original)
        item["triage"] = score_research_item(item, now=now)
        item["duplicate_group"] = None
        item["duplicate_count"] = 1
        scored.append(item)
    scored.sort(key=lambda item: item["triage"]["score"], reverse=True)

    groups: list[list[dict[str, Any]]] = []
    for item in scored:
        matching = next(
            (group for group in groups if any(_duplicate(item, member) for member in group)),
            None,
        )
        if matching is None:
            groups.append([item])
        else:
            matching.append(item)

    deduplicated: list[dict[str, Any]] = []
    for group_index, group in enumerate(groups, start=1):
        primary = group[0]
        primary["duplicate_group"] = f"story-{group_index:03d}"
        primary["duplicate_count"] = len(group)
        if len(group) > 1:
            primary["related_leads"] = [
                {
                    "publisher": (member.get("lead") or {}).get("publisher"),
                    "title": (member.get("lead") or {}).get("title"),
                    "url": (member.get("lead") or {}).get("url"),
                }
                for member in group[1:]
            ]
            primary["triage"]["recommended_action"] = (
                "review_duplicate_cluster"
                if primary["triage"]["priority"] != "low"
                else "hold_duplicate_cluster"
            )
        deduplicated.append(primary)

    return sorted(deduplicated, key=lambda item: item["triage"]["score"], reverse=True)
