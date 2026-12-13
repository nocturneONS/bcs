#!/usr/bin/env python3
"""Run a reversible end-to-end smoke test against the local editorial history API.

Creates one uniquely named synthetic topic, exercises persistence, duplicate
upsert, decision gates and audit history, then removes the synthetic row (and
its cascading decision events) directly from the configured PostgreSQL DB.
"""
from __future__ import annotations

import asyncio
import sys
from uuid import uuid4

import asyncpg
import httpx

from app.settings import settings


def database_dsn() -> str:
    value = settings.database_url.strip()
    if value.startswith("postgresql+asyncpg://"):
        return value.replace("postgresql+asyncpg://", "postgresql://", 1)
    return value


def require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def main() -> int:
    token = settings.ai_research_admin_token
    if not token:
        print("ERROR: AI_RESEARCH_ADMIN_TOKEN is not configured in .env.", file=sys.stderr)
        return 2

    base_url = settings.editorial_api_base_url.rstrip("/")
    marker = uuid4().hex
    source_url = f"https://example.com/bcs-editorial-history-smoke/{marker}"
    topic = {
        "title": f"BCS synthetic history smoke test {marker[:12]}",
        "publisher": "BCS automated smoke test",
        "source_url": source_url,
        "triage_score": 1,
        "priority": "low",
        "suggested_pillar": "the_stories",
        "suggested_angle": "Synthetic integration test only; not a real tennis story.",
    }
    headers = {"Authorization": f"Bearer {token}"}
    topic_id: str | None = None
    checks: list[str] = []

    try:
        with httpx.Client(base_url=base_url, timeout=20.0) as client:
            unauthenticated = client.get("/api/v1/editorial/topics")
            require(unauthenticated.status_code == 401, "Unauthenticated request was not rejected with 401.")
            checks.append("admin authentication gate")

            first = client.post(
                "/api/v1/editorial/topics/ingest",
                headers=headers,
                json={"selected_topics": [topic]},
            )
            first.raise_for_status()
            first_payload = first.json()
            require(first_payload.get("saved_count") == 1, "Initial ingest did not save exactly one topic.")
            record = first_payload["topics"][0]
            topic_id = record["id"]
            require(record["editorial_status"] == "pending_editor_selection", "New topic has unexpected editorial status.")
            require(record["fact_check_status"] == "pending_human_fact_check", "New topic was incorrectly fact-checked.")
            require(record["rights_status"] == "not_assessed", "New topic rights were not left pending.")
            require(record["approval_status"] == "not_approved", "New topic was incorrectly approved.")
            require(record["publish_status"] == "not_queued", "New topic was incorrectly queued.")
            checks.append("initial PostgreSQL persistence with safe default statuses")

            selected = client.post(
                f"/api/v1/editorial/topics/{topic_id}/decisions",
                headers=headers,
                json={"action": "select", "notes": "Synthetic smoke test selection."},
            )
            selected.raise_for_status()
            require(selected.json().get("publishing_triggered") is False, "Selection unexpectedly triggered publishing.")
            checks.append("selection decision recorded without publishing")

            blocked = client.post(
                f"/api/v1/editorial/topics/{topic_id}/decisions",
                headers=headers,
                json={"action": "approve", "notes": "This must be blocked before gates are cleared."},
            )
            require(blocked.status_code == 422, "Approval was not blocked before fact-check and rights clearance.")
            checks.append("approval gate blocks unchecked/unlicensed topic")

            for action, note in (
                ("mark_fact_checked", "Synthetic test: fact-check gate only."),
                ("clear_rights", "Synthetic test: rights gate only."),
            ):
                response = client.post(
                    f"/api/v1/editorial/topics/{topic_id}/decisions",
                    headers=headers,
                    json={"action": action, "notes": note},
                )
                response.raise_for_status()

            approved = client.post(
                f"/api/v1/editorial/topics/{topic_id}/decisions",
                headers=headers,
                json={"action": "approve", "notes": "Synthetic smoke test approval after both gates."},
            )
            approved.raise_for_status()
            approved_topic = approved.json()["topic"]
            require(approved_topic["approval_status"] == "approved", "Topic did not reach approved state.")
            require(approved_topic["publish_status"] == "not_queued", "Approval unexpectedly queued publication.")
            require(approved.json().get("publishing_triggered") is False, "Approval unexpectedly triggered publishing.")
            checks.append("approval succeeds only after both gates; publication remains disabled")

            second = client.post(
                "/api/v1/editorial/topics/ingest",
                headers=headers,
                json={"selected_topics": [topic]},
            )
            second.raise_for_status()
            require(second.json().get("saved_count") == 1, "Re-ingest did not resolve to one existing topic.")
            reingested = second.json()["topics"][0]
            require(reingested["id"] == topic_id, "Re-ingest created a duplicate topic record.")
            require(reingested["editorial_status"] == "selected", "Re-ingest reset editorial selection.")
            require(reingested["fact_check_status"] == "verified", "Re-ingest reset fact-check status.")
            require(reingested["rights_status"] == "cleared", "Re-ingest reset rights status.")
            require(reingested["approval_status"] == "approved", "Re-ingest reset approval status.")
            require(reingested["publish_status"] == "not_queued", "Re-ingest changed publication status.")
            checks.append("duplicate upsert is idempotent and preserves human decisions")

            audit = client.get(
                f"/api/v1/editorial/topics/{topic_id}/decisions",
                headers=headers,
                params={"limit": 20},
            )
            audit.raise_for_status()
            actions = [item["action"] for item in audit.json()["decisions"]]
            for expected in ("select", "mark_fact_checked", "clear_rights", "approve"):
                require(expected in actions, f"Decision audit is missing action: {expected}.")
            checks.append("append-only decision history")

        print("PASS — editorial history API end-to-end smoke test")
        for check in checks:
            print(f"  ✓ {check}")
        print("Synthetic test data will now be removed.")
        return 0
    except httpx.HTTPStatusError as exc:
        print(f"FAIL — HTTP {exc.response.status_code}: {exc.request.method} {exc.request.url}", file=sys.stderr)
        print(f"Response: {exc.response.text[:2000]}", file=sys.stderr)
        return 1
    except (httpx.HTTPError, asyncpg.PostgresError, RuntimeError, KeyError) as exc:
        print(f"FAIL — {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    finally:
        if topic_id is not None:
            async def cleanup() -> None:
                connection = await asyncpg.connect(database_dsn(), timeout=15)
                try:
                    await connection.execute(
                        "DELETE FROM editorial_topic_records WHERE source_url = $1",
                        source_url,
                    )
                finally:
                    await connection.close()

            try:
                asyncio.run(cleanup())
                print("Cleanup: synthetic topic and its decision events removed.")
            except Exception as exc:  # noqa: BLE001 - cleanup failure must be visible
                print(
                    f"WARNING: automatic cleanup failed ({type(exc).__name__}). "
                    f"Remove the synthetic topic with source_url {source_url!r}.",
                    file=sys.stderr,
                )


if __name__ == "__main__":
    raise SystemExit(main())
