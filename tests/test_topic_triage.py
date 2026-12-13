from datetime import UTC, datetime

from editorial.topic_triage import rank_and_deduplicate, score_research_item


NOW = datetime(2026, 12, 13, 12, tzinfo=UTC)


def item(title, *, publisher="ATP Tour", url=None, published_at="2026-12-13T10:00:00Z", status="needs_human_review"):
    return {
        "lead": {
            "id": title.lower().replace(" ", "-"),
            "publisher": publisher,
            "title": title,
            "url": url or f"https://www.atptour.com/en/news/{title.lower().replace(' ', '-')}",
            "published_at": published_at,
        },
        "evidence_excerpt": (
            "A sufficiently detailed official article excerpt about a tennis match, "
            "including context for an editor to review and verify."
        ),
        "research": {
            "suggested_angle": "A historic comeback creates a compelling tennis story",
            "concise_summary": "The article discusses a tennis player and a dramatic match result.",
            "candidate_claims": [],
            "missing_information": ["Independent confirmation"],
        },
        "status": status,
        "fact_check_status": "pending_human_fact_check",
    }


def test_score_is_bounded_transparent_and_not_a_fact_check():
    scored = score_research_item(item("Historic comeback sets new record"), now=NOW)

    assert 0 <= scored["score"] <= 100
    assert set(scored["score_breakdown"]) == {
        "recency",
        "tennis_relevance",
        "novelty_signals",
        "emotional_hook",
        "visual_potential",
        "evidence_readiness",
    }
    assert scored["score_is_heuristic"] is True
    assert scored["fact_check_status"] == "pending_human_fact_check"
    assert scored["rights_status"] == "not_assessed"


def test_failed_research_cannot_rank_as_high_priority():
    failed = item("Historic tennis comeback wins final", status="research_unavailable")
    scored = score_research_item(failed, now=NOW)

    assert scored["score"] <= 35
    assert scored["priority"] == "low"
    assert scored["recommended_action"] == "hold_for_later"


def test_groups_duplicate_headlines_and_keeps_distinct_stories():
    first = item(
        "Alcaraz completes historic comeback to win final",
        url="https://www.atptour.com/en/news/alcaraz-comeback",
    )
    duplicate = item(
        "Alcaraz completes historic comeback to win final",
        publisher="WTA",
        url="https://www.wtatennis.com/news/alcaraz-comeback",
    )
    distinct = item(
        "Sinner defeats rival to claim season-ending championship",
        url="https://www.atptour.com/en/news/sinner-championship",
    )

    ranked = rank_and_deduplicate([first, duplicate, distinct], now=NOW)

    assert len(ranked) == 2
    cluster = next(entry for entry in ranked if entry["lead"]["title"].startswith("Alcaraz"))
    assert cluster["duplicate_count"] == 2
    assert cluster["triage"]["recommended_action"] == "review_duplicate_cluster"
    assert cluster["related_leads"][0]["publisher"] == "WTA"
    assert all(entry["triage"]["score"] >= 0 for entry in ranked)


def test_same_story_url_is_deduplicated_despite_tracking_parameters():
    first = item(
        "A tennis headline about a major match",
        url="https://www.atptour.com/en/news/story?utm_source=homepage",
    )
    second = item(
        "Different headline text from syndicated copy",
        url="https://atptour.com/en/news/story#top",
    )

    ranked = rank_and_deduplicate([first, second], now=NOW)

    assert len(ranked) == 1
    assert ranked[0]["duplicate_count"] == 2
