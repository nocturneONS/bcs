from editorial.evergreen_discovery import (
    PUBLISHER_SOURCES,
    SourceEvidence,
    _host_allowed,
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
