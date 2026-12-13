"""Editorial shortlist generation from ranked tennis research topics.

This module proposes review packages only. It does not create factual scripts,
claim that a topic is unused without a supplied history file, or approve content.
"""
from __future__ import annotations

import re
from difflib import SequenceMatcher
from typing import Any
from urllib.parse import urlsplit


_PILLARS = {
    "the_numbers": {"record", "ranking", "rankings", "statistics", "stats", "numbers", "streak", "percentage", "elo"},
    "the_stories": {"comeback", "journey", "debut", "returns", "return", "dream", "career", "milestone", "historic", "history"},
    "the_rivalries": {"rival", "rivalry", "versus", "vs", "battle", "head", "h2h", "clash"},
    "the_court": {"final", "champion", "title", "trophy", "match", "serve", "rally", "court", "tournament", "defeats", "wins"},
    "the_inside_game": {"tactical", "strategy", "coach", "coaching", "training", "fitness", "injury", "technique", "serve"},
}
_PILLAR_LABELS = {
    "the_numbers": "The Numbers",
    "the_stories": "The Stories",
    "the_rivalries": "The Rivalries",
    "the_court": "The Court",
    "the_inside_game": "The Inside Game",
}
_STOPWORDS = {"a", "an", "and", "as", "at", "by", "for", "from", "in", "into", "of", "on", "or", "the", "to", "with"}


def _tokens(text: str) -> set[str]:
    return {
        token for token in re.findall(r"[a-z0-9]+", text.lower())
        if len(token) > 1 and token not in _STOPWORDS
    }


def _canonical_url(raw_url: str) -> str:
    parsed = urlsplit(raw_url)
    return f"{(parsed.hostname or '').lower().removeprefix('www.')}{parsed.path.rstrip('/').lower()}"


def _title(item: dict[str, Any]) -> str:
    return str((item.get("lead") or {}).get("title") or "").strip()


def _is_previously_used(topic: dict[str, Any], history: list[dict[str, Any]]) -> bool:
    lead = topic.get("lead") or {}
    url = str(lead.get("url") or "")
    title_tokens = _tokens(_title(topic))
    for old in history:
        old_url = str(old.get("url") or "")
        if url and old_url and _canonical_url(url) == _canonical_url(old_url):
            return True
        old_title = str(old.get("title") or "")
        old_tokens = _tokens(old_title)
        if title_tokens and old_tokens:
            overlap = len(title_tokens & old_tokens) / len(title_tokens | old_tokens)
            similarity = SequenceMatcher(None, " ".join(sorted(title_tokens)), " ".join(sorted(old_tokens))).ratio()
            if overlap >= 0.84 or similarity >= 0.90:
                return True
    return False


def _assign_pillar(topic: dict[str, Any]) -> tuple[str, str, dict[str, int]]:
    lead = topic.get("lead") or {}
    research = topic.get("research") or {}
    corpus = " ".join(
        str(value or "")
        for value in (lead.get("title"), research.get("suggested_angle"), research.get("concise_summary"))
    ).lower()
    tokens = _tokens(corpus)
    counts = {
        pillar: len(tokens & keywords)
        for pillar, keywords in _PILLARS.items()
    }
    preferred = topic.get("preferred_pillar")
    selected = preferred if preferred in _PILLARS else max(_PILLARS, key=lambda pillar: counts[pillar])
    return selected, _PILLAR_LABELS[selected], counts


def _hook(title: str, angle: str) -> str:
    seed = angle.strip() or title.strip()
    seed = re.sub(r"\s+", " ", seed).rstrip(" .!?")
    if not seed:
        return "What is the real story behind this tennis topic?"
    return f"What should tennis fans know about: {seed}?"[:220]


def _story_direction(pillar: str, title: str, angle: str, source_info: dict[str, Any]) -> str:
    seed = angle.strip() or title.strip()
    directions = {
        "the_numbers": "Build a data-led explainer; verify every figure and compare it with a clearly defined baseline.",
        "the_stories": "Build a historical or player-journey narrative; establish the timeline and corroborate each turning point.",
        "the_rivalries": "Build a matchup context piece; verify head-to-head records, dates and surface context.",
        "the_court": "Explain the match, surface or tournament context; confirm the rules and historical timeline.",
        "the_inside_game": "Explore the tactical or equipment angle; require specific sourced evidence before making technical claims.",
    }
    direction = f"{directions[pillar]} Editorial starting point: {seed[:220]}"
    license_name = source_info.get("license")
    license_url = source_info.get("license_url")
    if license_name:
        direction += (
            f" Research source license: {license_name}"
            f"{f' ({license_url})' if license_url else ''}. "
            "Provide required attribution and independently corroborate claims. "
            "This license does not grant rights to embedded photos or video."
        )
    return direction


def build_editorial_shortlist(
    ranked_topics: list[dict[str, Any]],
    *,
    limit: int = 5,
    history: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Create a best-first editor shortlist, optionally excluding supplied prior topics."""
    if not 1 <= limit <= 20:
        raise ValueError("limit must be between 1 and 20")
    history = history or []
    candidates: list[dict[str, Any]] = []
    excluded_used: list[dict[str, str]] = []

    for topic in ranked_topics:
        lead = topic.get("lead") or {}
        title = _title(topic)
        if not title:
            continue
        if _is_previously_used(topic, history):
            excluded_used.append({
                "title": title,
                "url": str(lead.get("url") or ""),
                "reason": "matches_supplied_editorial_history",
            })
            continue
        triage = topic.get("triage") or {}
        if triage.get("recommended_action") in {"hold_for_later", "hold_duplicate_cluster"}:
            continue
        pillar, label, breakdown = _assign_pillar(topic)
        research = topic.get("research") or {}
        source_info = topic.get("research_source") or {}
        angle = str(research.get("suggested_angle") or "").strip()
        candidate = {
            "topic_id": str(lead.get("id") or lead.get("url") or title),
            "title": title,
            "publisher": lead.get("publisher"),
            "source_url": lead.get("url"),
            "published_at": lead.get("published_at"),
            "triage_score": triage.get("score", 0),
            "priority": triage.get("priority", "low"),
            "duplicate_group": topic.get("duplicate_group"),
            "duplicate_count": topic.get("duplicate_count", 1),
            "suggested_pillar": pillar,
            "suggested_pillar_label": label,
            "pillar_signal_counts": breakdown,
            "suggested_angle": angle or None,
            "suggested_hook_prompt": _hook(title, angle),
            "story_direction": _story_direction(pillar, title, angle, source_info),
            "source_page_title": source_info.get("page_title"),
            "source_license": source_info.get("license"),
            "source_license_url": source_info.get("license_url"),
            "attribution_required": bool(source_info.get("attribution_required", False)),
            "secondary_sources_required": bool(source_info.get("secondary_sources_required", True)),
            "media_rights_note": source_info.get("media_rights_note"),
            "research_summary": research.get("concise_summary"),
            "candidate_claims": research.get("candidate_claims", []),
            "missing_information": research.get("missing_information", []),
            "editorial_status": "pending_editor_selection",
            "fact_check_status": "pending_human_fact_check",
            "rights_status": "not_assessed",
            "approval_status": "not_approved",
            "publish_status": "not_queued",
            "requires_editor_override_or_approval": True,
        }
        candidates.append(candidate)
        if len(candidates) >= limit:
            break

    return {
        "selection_method": "heuristic_rank_then_editorial_rules",
        "selection_limit": limit,
        "history_check": "checked_supplied_history" if history else "not_available_no_history_supplied",
        "previously_used_excluded": len(excluded_used),
        "excluded_previously_used": excluded_used,
        "selected_count": len(candidates),
        "selected_topics": candidates,
        "automatic_approval": False,
        "scripts_generated": False,
        "publishing_enabled_by_selection": False,
        "note": (
            "Shortlist proposals only. Hooks and directions are editorial prompts, not verified claims. "
            "Confirm history coverage, facts and media rights; an editor must select and approve a topic."
        ),
    }
