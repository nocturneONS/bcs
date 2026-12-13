import asyncio

import httpx

from app import main


def test_editorial_dashboard_is_served_and_has_no_publish_action():
    async def request_page():
        transport = httpx.ASGITransport(app=main.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            return await client.get("/admin/editorial")

    response = asyncio.run(request_page())
    page = response.text

    assert response.status_code == 200
    assert "Editorial review" in page
    assert "/api/v1/editorial/topics" in page
    assert "Approve for production" in page
    assert "Candidate claims — verify independently" in page
    assert "Research summary (AI suggestion, not verified)" in page
    assert "mark_published" not in page
    assert "localStorage" not in page
