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


def test_serialize_row_decodes_research_json():
    from editorial.history_store import _serialize_row

    row = _serialize_row({
        "id": "topic-id",
        "research": '{"research_summary":"A useful summary","candidate_claims":[]}',
    })

    assert row["research"]["research_summary"] == "A useful summary"
    assert row["research"]["candidate_claims"] == []


def test_approval_is_blocked_until_fact_check_and_rights_are_cleared(monkeypatch):
    import asyncio
    from uuid import uuid4

    import pytest

    from editorial import history_store

    class Transaction:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

    class Connection:
        def __init__(self):
            self.updated = False
            self.audit_written = False

        def transaction(self):
            return Transaction()

        async def fetchrow(self, query, *args):
            if "SELECT id, fact_check_status" in query:
                return {
                    "id": args[0],
                    "fact_check_status": "pending_human_fact_check",
                    "rights_status": "not_assessed",
                    "approval_status": "not_approved",
                }
            self.updated = True
            return None

        async def execute(self, query, *args):
            self.audit_written = True

    class Acquire:
        def __init__(self, connection):
            self.connection = connection

        async def __aenter__(self):
            return self.connection

        async def __aexit__(self, *args):
            return False

    class Pool:
        def __init__(self):
            self.connection = Connection()

        def acquire(self):
            return Acquire(self.connection)

    pool = Pool()

    async def fake_pool():
        return pool

    monkeypatch.setattr(history_store, "_get_pool", fake_pool)

    with pytest.raises(ValueError, match="verified facts and cleared media rights"):
        asyncio.run(
            history_store.record_decision(
                uuid4(),
                action="approve",
                notes="Cannot approve yet",
            )
        )

    assert pool.connection.updated is False
    assert pool.connection.audit_written is False


def test_select_decision_updates_editorial_status_only_once(monkeypatch):
    import asyncio
    from uuid import uuid4

    from editorial import history_store

    topic_id = uuid4()

    class Transaction:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

    class Connection:
        update_query = None

        def transaction(self):
            return Transaction()

        async def fetchrow(self, query, *args):
            if "SELECT id, fact_check_status" in query:
                return {
                    "id": topic_id,
                    "fact_check_status": "pending_human_fact_check",
                    "rights_status": "not_assessed",
                    "approval_status": "not_approved",
                }
            self.update_query = query
            return {"id": topic_id, "editorial_status": "selected"}

        async def execute(self, query, *args):
            return "INSERT 0 1"

    class Acquire:
        def __init__(self, connection):
            self.connection = connection

        async def __aenter__(self):
            return self.connection

        async def __aexit__(self, *args):
            return False

    class Pool:
        def __init__(self):
            self.connection = Connection()

        def acquire(self):
            return Acquire(self.connection)

    pool = Pool()

    async def fake_pool():
        return pool

    monkeypatch.setattr(history_store, "_get_pool", fake_pool)

    result = asyncio.run(
        history_store.record_decision(topic_id, action="select")
    )

    assert result["editorial_status"] == "selected"
    assert pool.connection.update_query.count("editorial_status") == 1
