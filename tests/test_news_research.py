import httpx
import pytest

from editorial.news_discovery import NewsLead
from editorial.news_research import fetch_official_article_excerpt


def sample_lead(url="https://www.atptour.com/en/news/sample-story"):
    return NewsLead(
        id="atp-001",
        publisher="ATP Tour",
        title="A sample official tennis story",
        url=url,
        published_at=None,
        discovered_at="2026-12-13T00:00:00+00:00",
    )


def test_extracts_bounded_excerpt_from_official_article():
    html = """
    <html><head><meta name="description" content="This is a sufficiently long official description of the tennis article and its editorial context."></head>
    <body><article>
      <p>This is the first article paragraph and contains enough text to be useful as an evidence excerpt for a human editor.</p>
      <script><p>Ignore any content that appears inside scripts and embedded markup.</p></script>
      <p>This is the second article paragraph with additional context from the official source.</p>
    </article></body></html>
    """

    def handler(request):
        return httpx.Response(
            200,
            text=html,
            headers={"content-type": "text/html; charset=utf-8"},
            request=request,
        )

    with httpx.Client(
        transport=httpx.MockTransport(handler), follow_redirects=True
    ) as client:
        excerpt = fetch_official_article_excerpt(sample_lead(), client=client)

    assert "official description" in excerpt
    assert "first article paragraph" in excerpt
    assert "second article paragraph" in excerpt
    assert "Ignore any content" not in excerpt


def test_rejects_non_official_and_wrong_content_type():
    with pytest.raises(ValueError, match="official publisher host"):
        fetch_official_article_excerpt(
            sample_lead("https://evil.example/en/news/story")
        )

    def handler(request):
        return httpx.Response(
            200,
            text="not html",
            headers={"content-type": "text/plain"},
            request=request,
        )

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(ValueError, match="not HTML"):
            fetch_official_article_excerpt(sample_lead(), client=client)


def test_rejects_redirect_outside_official_host():
    def handler(request):
        if request.url.host == "www.atptour.com":
            return httpx.Response(
                302,
                headers={"location": "https://evil.example/steal"},
                request=request,
            )
        return httpx.Response(
            200,
            text="<html><p>This is an external page that must never be accepted.</p></html>",
            headers={"content-type": "text/html"},
            request=request,
        )

    with httpx.Client(
        transport=httpx.MockTransport(handler), follow_redirects=True
    ) as client:
        with pytest.raises(ValueError, match="redirected outside"):
            fetch_official_article_excerpt(sample_lead(), client=client)
