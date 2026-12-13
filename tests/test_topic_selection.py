from editorial.topic_selection import build_editorial_shortlist


def topic(title, *, url=None, score=82, priority="high", action="review_first", pillar_angle="A comeback story"):
    return {
        "lead": {
            "id": title.lower().replace(" ", "-"),
            "publisher": "ATP Tour",
            "title": title,
            "url": url or f"https://www.atptour.com/en/news/{title.lower().replace(' ', '-')}",
            "published_at": "2026-12-13T10:00:00Z",
        },
        "research": {
            "suggested_angle": pillar_angle,
            "concise_summary": "An editorial research summary requiring independent fact checking.",
        },
        "triage": {
            "score": score,
            "priority": priority,
            "recommended_action": action,
        },
        "duplicate_group": "story-001",
        "duplicate_count": 1,
    }


def test_shortlist_suggests_pillar_hook_and_direction_without_approving():
    shortlist = build_editorial_shortlist(
        [
            topic(
                "Historic comeback creates a new tennis milestone",
                pillar_angle="A historic comeback and milestone in the player's career",
            )
        ],
        limit=3,
    )

    assert shortlist["selected_count"] == 1
    selected = shortlist["selected_topics"][0]
    assert selected["suggested_pillar"] == "the_stories"
    assert selected["suggested_hook_prompt"].startswith("What should tennis fans know")
    assert selected["story_direction"]
    assert selected["editorial_status"] == "pending_editor_selection"
    assert selected["fact_check_status"] == "pending_human_fact_check"
    assert selected["rights_status"] == "not_assessed"
    assert selected["approval_status"] == "not_approved"
    assert selected["publish_status"] == "not_queued"
    assert shortlist["automatic_approval"] is False
    assert shortlist["scripts_generated"] is False


def test_history_excludes_previously_used_url_and_similar_title():
    already_used = topic(
        "Alcaraz historic comeback in final",
        url="https://www.atptour.com/en/news/alcaraz-comeback",
    )
    similar = topic(
        "Alcaraz historic comeback in the final",
        url="https://www.wtatennis.com/news/alcaraz-comeback-followup",
    )
    fresh = topic(
        "Sinner tactical changes during championship run",
        url="https://www.atptour.com/en/news/sinner-tactics",
        pillar_angle="Tactical adjustments and coaching strategy",
    )

    shortlist = build_editorial_shortlist(
        [already_used, similar, fresh],
        limit=5,
        history=[{"url": "https://atptour.com/en/news/alcaraz-comeback?utm_source=x", "title": already_used["lead"]["title"]}],
    )

    assert shortlist["history_check"] == "checked_supplied_history"
    assert shortlist["previously_used_excluded"] == 2
    assert shortlist["selected_count"] == 1
    assert shortlist["selected_topics"][0]["title"] == fresh["lead"]["title"]


def test_low_priority_topics_are_not_promoted_into_shortlist():
    low = topic(
        "Old tennis match story",
        score=20,
        priority="low",
        action="hold_for_later",
    )
    shortlist = build_editorial_shortlist([low], limit=5)

    assert shortlist["selected_count"] == 0


def test_history_unavailable_is_explicit_not_assumed_unused():
    shortlist = build_editorial_shortlist([topic("Tennis comeback story")])

    assert shortlist["history_check"] == "not_available_no_history_supplied"
    assert shortlist["selected_topics"][0]["requires_editor_override_or_approval"] is True


def test_shortlist_preserves_curated_pillar_and_wikipedia_license_obligations():
    candidate = topic("Why does tennis scoring go 15 30 and 40?")
    candidate["preferred_pillar"] = "the_stories"
    candidate["research_source"] = {
        "license": "CC BY-SA 4.0",
        "license_url": "https://creativecommons.org/licenses/by-sa/4.0/",
        "attribution_required": True,
        "secondary_sources_required": True,
        "media_rights_note": "Article text license does not grant photo or video rights.",
    }

    shortlist = build_editorial_shortlist([candidate])
    selected = shortlist["selected_topics"][0]

    assert selected["suggested_pillar"] == "the_stories"
    assert selected["source_license"] == "CC BY-SA 4.0"
    assert selected["attribution_required"] is True
    assert selected["secondary_sources_required"] is True
    assert "does not grant rights to embedded photos or video" in selected["story_direction"]
