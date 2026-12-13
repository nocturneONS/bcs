from math import ceil
from uuid import uuid4

from editorial.models import (
    EditorialDraft,
    EditorialDraftRequest,
    PlatformVariant,
    ScriptBeat,
)
from editorial.scoring import score_idea


_BRAND_CTA = "Follow BetterCourtSide for more tennis stories told through the numbers."


def build_editorial_draft(request: EditorialDraftRequest) -> EditorialDraft:
    """Build a traceable script scaffold using only facts supplied in the request.

    This is deliberately deterministic: it does not invent match statistics, results,
    quotes, context or player details. Every evidence beat carries its source IDs.
    """
    hook = f"{request.topic}. Here is what the available evidence shows."
    beats = [
        ScriptBeat(
            order=1,
            role="hook",
            voiceover=hook,
            on_screen_text=request.topic,
        )
    ]

    for index, fact in enumerate(request.facts, start=2):
        beats.append(
            ScriptBeat(
                order=index,
                role="evidence",
                voiceover=fact.statement,
                on_screen_text=fact.statement,
                fact_ids=[fact.id],
                source_ids=fact.source_ids,
            )
        )

    beats.append(
        ScriptBeat(
            order=len(beats) + 1,
            role="close",
            voiceover=_BRAND_CTA,
            on_screen_text="Follow @bettercourtside",
        )
    )

    voiceover = " ".join(beat.voiceover for beat in beats)
    word_count = len(voiceover.split())
    duration = max(8, ceil(word_count / 2.5) + 2)
    hashtags = ["#Tennis", "#BetterCourtSide"]
    hashtags.append("#TennisStats" if request.pillar == "the_numbers" else "#TennisStories")
    caption_angle = request.angle or "A closer look at the evidence behind this tennis story."
    caption = f"{request.topic}\n\n{caption_angle}\n\nFollow @bettercourtside."

    variants = [
        PlatformVariant(platform=platform, caption=caption, hashtags=hashtags)
        for platform in request.target_platforms
    ]

    return EditorialDraft(
        id=str(uuid4()),
        topic=request.topic,
        pillar=request.pillar,
        angle=request.angle,
        title=request.topic[:100],
        hook=hook,
        voiceover=voiceover,
        beats=beats,
        sources=request.sources,
        facts=request.facts,
        platform_variants=variants,
        estimated_duration_seconds=duration,
        idea_score=score_idea(request.scores) if request.scores else None,
    )
