from app import main


def test_editorial_dashboard_is_served_and_has_no_publish_action():
    response = main.editorial_dashboard()

    assert response.status_code == 200
    assert "Editorial review" in response.body.decode("utf-8")
    assert "/api/v1/editorial/topics" in response.body.decode("utf-8")
    assert "Approve for production" in response.body.decode("utf-8")
    assert "mark_published" not in response.body.decode("utf-8")
    assert "localStorage" not in response.body.decode("utf-8")
