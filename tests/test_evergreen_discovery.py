from editorial.evergreen_discovery import (
    EVERGREEN_SEEDS,
    WikipediaEvidence,
    discover_evergreen_sources,
    search_wikipedia,
)


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self.payload


class FakeClient:
    def __init__(self):
        self.calls = []

    def get(self, url, params):
        self.calls.append((url, params))
        if params.get("list") == "search":
            return FakeResponse({
                "query": {
                    "search": [
                        {"title": "Tennis scoring system"},
                        {"title": "Tennis"},
                    ]
                }
            })
        return FakeResponse({
            "query": {
                "pages": {
                    "123": {
                        "title": "Tennis scoring system",
                        "fullurl": "https://en.wikipedia.org/wiki/Tennis_scoring_system",
                        "extract": "Tennis scoring is a system used in tennis. " * 12,
                    }
                }
            }
        })


def test_search_wikipedia_returns_short_plain_text_source():
    client = FakeClient()
    results = search_wikipedia(client, "tennis scoring history")

    assert len(results) == 2
    assert results[0].page_title == "Tennis scoring system"
    assert results[0].url.startswith("https://en.wikipedia.org/wiki/")
    assert len(results[0].extract) >= 80
    assert all(call[1]["format"] == "json" for call in client.calls)


def test_discovery_uses_curated_evergreen_bank_and_deduplicates_urls():
    client = FakeClient()
    seeds = discover_evergreen_sources(client, limit=2)

    assert len(EVERGREEN_SEEDS) == 12
    assert len(seeds) == 1
    assert seeds[0][0].id == "scoring-origins"
    assert isinstance(seeds[0][1], WikipediaEvidence)


def test_evergreen_bank_covers_multiple_editorial_pillars():
    pillars = {seed.pillar for seed in EVERGREEN_SEEDS}

    assert {"the_numbers", "the_stories", "the_court", "the_inside_game", "the_rivalries"} <= pillars
