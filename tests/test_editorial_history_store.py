from editorial.history_store import canonical_url, topic_key


def test_canonical_url_ignores_tracking_query_fragment_and_www():
    assert canonical_url(
        "https://www.atptour.com/en/news/example/?utm_source=home#top"
    ) == "https://atptour.com/en/news/example"


def test_topic_key_uses_canonical_url_when_available():
    first = topic_key(
        "Original headline",
        "https://www.atptour.com/en/news/example?utm_source=homepage",
    )
    second = topic_key(
        "A changed headline",
        "https://atptour.com/en/news/example#top",
    )

    assert first == second


def test_topic_key_falls_back_to_normalized_title():
    assert topic_key("Historic Tennis Comeback!", None) == topic_key(
        "historic tennis comeback", None
    )
