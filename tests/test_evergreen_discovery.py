from editorial.evergreen_discovery import (
    PUBLISHER_SOURCES,
    SourceEvidence,
    _host_allowed,
    _Excerpt,
)


def test_configured_publishers_are_the_six_requested_sources():
    assert [source.name for source in PUBLISHER_SOURCES] == [
        "BBC Sport",
        "ESPN Tennis",
        "The Guardian",
        "US Open",
        "Wimbledon",
        "Roland-Garros",
    ]


def test_publisher_url_validation_requires_https_and_exact_host():
    bbc = PUBLISHER_SOURCES[0]
    assert _host_allowed("https://www.bbc.co.uk/sport/tennis", bbc)
    assert not _host_allowed("http://www.bbc.co.uk/sport/tennis", bbc)
    assert not _host_allowed("https://bbc.co.uk.example.net/sport/tennis", bbc)


def test_source_evidence_preserves_publisher_provenance():
    item = SourceEvidence(
        id="bbc-sport",
        publisher="BBC Sport",
        title="Example tennis feature",
        url="https://www.bbc.co.uk/sport/tennis/example",
        excerpt="A short excerpt for internal research.",
    )
    assert item.publisher == "BBC Sport"
    assert item.url.startswith("https://www.bbc.co.uk/")



def test_round_robin_keeps_all_publishers_in_small_shortlist():
    from editorial.evergreen_discovery import _round_robin

    buckets = [
        [SourceEvidence("bbc", "BBC", "BBC one", "https://bbc.co.uk/1", "x"),
         SourceEvidence("bbc", "BBC", "BBC two", "https://bbc.co.uk/2", "x")],
        [SourceEvidence("espn", "ESPN", "ESPN one", "https://espn.com/1", "x"),
         SourceEvidence("espn", "ESPN", "ESPN two", "https://espn.com/2", "x")],
        [SourceEvidence("rg", "Roland-Garros", "RG one", "https://rolandgarros.com/1", "x")],
    ]

    selected = _round_robin(buckets, 3)
    assert [item.publisher for item in selected] == ["BBC", "ESPN", "Roland-Garros"]



def test_excerpt_parser_handles_meta_without_property_or_name():
    parser = _Excerpt()
    parser.feed("<html><head><meta><meta content='A description'></head><body></body></html>")
    assert parser.description == ""
