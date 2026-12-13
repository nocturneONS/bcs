import json

import httpx
import pytest

from editorial.news_discovery import discover_provider_news


def test_extracts_only_official_article_metadata():
    html = """
    <html><head>
      <script type="application/ld+json">
      {"@type":"NewsArticle","headline":"A compelling tennis headline",
       "url":"https://www.atptour.com/en/news/example-story",
       "datePublished":"2026-12-12T10:00:00Z"}
      </script>
    </head><body>
      <a href="https://evil.example/en/news/steal">External fake article</a>
    </body></html>
    """
    def handler(request):
        return httpx.Response(200, text=html, request=request)

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        leads = discover_provider_news("ATP", client=client)

    assert len(leads) == 1
    assert leads[0].title == "A compelling tennis headline"
    assert leads[0].publisher == "ATP Tour"
    assert leads[0].published_at == "2026-12-12T10:00:00Z"
    assert leads[0].url == "https://www.atptour.com/en/news/example-story"
    assert leads[0].usage == "topic_discovery_and_independent_fact_check_only"


def test_rejects_non_official_urls_and_unknown_provider():
    html = """
    <a href="https://evil.example/news/story">A headline from an external site</a>
    <a href="http://www.atptour.com/en/news/insecure">An insecure tennis headline</a>
    """
    def handler(request):
        return httpx.Response(200, text=html, request=request)

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        assert discover_provider_news("ATP", client=client) == []

    with pytest.raises(ValueError):
        discover_provider_news("OTHER")


def test_limit_is_validated():
    with pytest.raises(ValueError):
        discover_provider_news("WTA", limit=0)
