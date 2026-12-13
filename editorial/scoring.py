from editorial.models import IdeaScores


_WEIGHTS = {
    "novelty": 0.20,
    "relevance": 0.25,
    "emotion": 0.20,
    "visual_potential": 0.25,
    "production_effort": 0.10,
}


def score_idea(scores: IdeaScores) -> int:
    """Return a 0-100 editorial-priority score; higher effort lowers the score."""
    weighted = (
        scores.novelty * _WEIGHTS["novelty"]
        + scores.relevance * _WEIGHTS["relevance"]
        + scores.emotion * _WEIGHTS["emotion"]
        + scores.visual_potential * _WEIGHTS["visual_potential"]
        + (6 - scores.production_effort) * _WEIGHTS["production_effort"]
    )
    return round((weighted - 1) / 4 * 100)
