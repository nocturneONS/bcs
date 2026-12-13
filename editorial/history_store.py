"""Persistent editorial topic history and decision audit using PostgreSQL/asyncpg."""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime
from typing import Any
from urllib.parse import urlsplit
from uuid import UUID, uuid4

import asyncpg

from app.settings import settings


_pool: asyncpg.Pool | None = None


def _dsn() -> str:
    value = settings.database_url.strip()
    if value.startswith("postgresql+asyncpg://"):
        return value.replace("postgresql+asyncpg://", "postgresql://", 1)
    return value


async def _get_pool() -> asyncpg.Pool:
    global _pool
    if _pool is None:
        _pool = await asyncpg.create_pool(_dsn(), min_size=1, max_size=5, timeout=60, command_timeout=60)
    return _pool


async def close_history_pool() -> None:
    global _pool
    if _pool is not None:
        await _pool.close()
        _pool = None


def canonical_url(value: str | None) -> str | None:
    if not value:
        return None
    parsed = urlsplit(value.strip())
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        return None
    host = parsed.hostname.lower().removeprefix("www.")
    path = re.sub(r"/+$", "", parsed.path.lower())
    return f"https://{host}{path}"


def topic_key(title: str, source_url: str | None) -> str:
    canonical = canonical_url(source_url)
    identity = canonical or " ".join(re.findall(r"[a-z0-9]+", title.casefold()))
    return hashlib.sha256(identity.encode("utf-8")).hexdigest()


async def upsert_shortlist(topics: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Persist shortlist proposals without overwriting prior editorial decisions."""
    pool = await _get_pool()
    saved: list[dict[str, Any]] = []
    async with pool.acquire() as connection:
        async with connection.transaction():
            for item in topics:
                title = str(item.get("title") or "").strip()
                if not title:
                    continue
                source_url = str(item.get("source_url") or "")
                key = topic_key(title, source_url)
                row = await connection.fetchrow(
                    """
                    INSERT INTO editorial_topic_records (
                        id, topic_key, title, publisher, source_url, source_published_at,
                        suggested_pillar, suggested_angle, hook_prompt, story_direction,
                        triage_score, priority, duplicate_group, duplicate_count,
                        research, editorial_status, fact_check_status, rights_status,
                        approval_status, publish_status
                    ) VALUES (
                        $1, $2, $3, $4, $5, $6, $7, $8, $9, $10,
                        $11, $12, $13, $14, $15::jsonb, 'pending_editor_selection',
                        'pending_human_fact_check', 'not_assessed', 'not_approved', 'not_queued'
                    )
                    ON CONFLICT (topic_key) DO UPDATE SET
                        title = EXCLUDED.title,
                        publisher = EXCLUDED.publisher,
                        source_url = EXCLUDED.source_url,
                        source_published_at = COALESCE(EXCLUDED.source_published_at, editorial_topic_records.source_published_at),
                        suggested_pillar = EXCLUDED.suggested_pillar,
                        suggested_angle = EXCLUDED.suggested_angle,
                        hook_prompt = EXCLUDED.hook_prompt,
                        story_direction = EXCLUDED.story_direction,
                        triage_score = EXCLUDED.triage_score,
                        priority = EXCLUDED.priority,
                        duplicate_group = EXCLUDED.duplicate_group,
                        duplicate_count = EXCLUDED.duplicate_count,
                        research = EXCLUDED.research,
                        last_seen_at = NOW(),
                        updated_at = NOW()
                    RETURNING id, topic_key, title, source_url, editorial_status,
                              fact_check_status, rights_status, approval_status,
                              publish_status, triage_score, priority, created_at, updated_at
                    """,
                    uuid4(), key, title, item.get("publisher"), source_url or None,
                    _parse_datetime(item.get("published_at")), item.get("suggested_pillar"),
                    item.get("suggested_angle"), item.get("suggested_hook_prompt"),
                    item.get("story_direction"), item.get("triage_score", 0),
                    item.get("priority", "low"), item.get("duplicate_group"),
                    item.get("duplicate_count", 1),
                    json.dumps(item, ensure_ascii=False, default=str),
                )
                saved.append(dict(row))
    return [_serialize_row(row) for row in saved]


def _parse_datetime(value: Any) -> datetime | None:
    if not value:
        return None
    if isinstance(value, datetime):
        return value
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None


def _serialize_row(row: dict[str, Any]) -> dict[str, Any]:
    result = dict(row)
    result["id"] = str(result["id"])
    for key, value in list(result.items()):
        if key == "research" and isinstance(value, str):
            try:
                result[key] = json.loads(value)
            except json.JSONDecodeError:
                result[key] = {}
        elif isinstance(value, datetime):
            result[key] = value.isoformat()
        elif hasattr(value, "as_tuple"):
            result[key] = float(value)
    return result


async def list_topics(*, status: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
    pool = await _get_pool()
    async with pool.acquire() as connection:
        rows = await connection.fetch(
            """
            SELECT id, topic_key, title, publisher, source_url, source_published_at,
                   suggested_pillar, suggested_angle, hook_prompt, story_direction,
                   triage_score, priority, duplicate_group, duplicate_count, research,
                   editorial_status, fact_check_status, rights_status,
                   approval_status, publish_status, decision_notes,
                   first_seen_at, last_seen_at, selected_at, published_at,
                   created_at, updated_at
            FROM editorial_topic_records
            WHERE ($1::text IS NULL OR editorial_status = $1)
            ORDER BY triage_score DESC, last_seen_at DESC
            LIMIT $2
            """,
            status, limit,
        )
    return [_serialize_row(row) for row in rows]


async def record_decision(
    topic_id: UUID,
    *,
    action: str,
    actor: str = "admin",
    notes: str | None = None,
) -> dict[str, Any] | None:
    transitions = {
        "select": ("editorial_status", "selected"),
        "reject": ("editorial_status", "rejected"),
        "defer": ("editorial_status", "deferred"),
        "approve": ("approval_status", "approved"),
        "mark_fact_checked": ("fact_check_status", "verified"),
        "clear_rights": ("rights_status", "cleared"),
        "mark_published": ("publish_status", "published"),
    }
    if action not in transitions:
        raise ValueError(f"Unsupported editorial decision: {action}")
    field, value = transitions[action]
    allowed_fields = {
        "editorial_status", "approval_status", "fact_check_status",
        "rights_status", "publish_status",
    }
    if field not in allowed_fields:
        raise ValueError("Invalid editorial decision field.")

    pool = await _get_pool()
    async with pool.acquire() as connection:
        async with connection.transaction():
            current = await connection.fetchrow(
                """
                SELECT id, fact_check_status, rights_status, approval_status
                FROM editorial_topic_records WHERE id = $1
                """,
                topic_id,
            )
            if current is None:
                return None
            if action == "approve" and (
                current["fact_check_status"] != "verified"
                or current["rights_status"] != "cleared"
            ):
                raise ValueError("Approval requires verified facts and cleared media rights.")
            if action == "mark_published" and (
                current["fact_check_status"] != "verified"
                or current["rights_status"] != "cleared"
                or current["approval_status"] != "approved"
            ):
                raise ValueError(
                    "Publication can only be recorded after fact-check, rights clearance and human approval."
                )
            publication_status_assignment = (
                ", editorial_status = 'published'" if action == "mark_published" else ""
            )
            row = await connection.fetchrow(
                f"""
                UPDATE editorial_topic_records
                SET {field} = $2{publication_status_assignment},
                    decision_notes = CASE WHEN $3::text IS NULL THEN decision_notes ELSE $3 END,
                    selected_at = CASE WHEN $4::text = 'select' THEN COALESCE(selected_at, NOW()) ELSE selected_at END,
                    published_at = CASE WHEN $4::text = 'mark_published' THEN NOW() ELSE published_at END,
                    updated_at = NOW()
                WHERE id = $1
                RETURNING *
                """,
                topic_id, value, notes, action,
            )
            if row is None:
                return None
            await connection.execute(
                """
                INSERT INTO editorial_topic_decisions (id, topic_id, action, actor, notes, snapshot)
                VALUES ($1, $2, $3, $4, $5, $6::jsonb)
                """,
                uuid4(), topic_id, action, actor[:120], notes,
                json.dumps(_serialize_row(dict(row)), ensure_ascii=False, default=str),
            )
    return _serialize_row(row)


async def list_decisions(topic_id: UUID, *, limit: int = 50) -> list[dict[str, Any]]:
    pool = await _get_pool()
    async with pool.acquire() as connection:
        rows = await connection.fetch(
            """
            SELECT id, topic_id, action, actor, notes, created_at
            FROM editorial_topic_decisions
            WHERE topic_id = $1
            ORDER BY created_at DESC
            LIMIT $2
            """,
            topic_id, limit,
        )
    return [_serialize_row(row) for row in rows]


async def list_topic_history(*, limit: int = 10000) -> list[dict[str, str]]:
    """Return selected/published topics in the compact format used by deduplication."""
    pool = await _get_pool()
    async with pool.acquire() as connection:
        rows = await connection.fetch(
            """
            SELECT title, source_url AS url
            FROM editorial_topic_records
            WHERE editorial_status IN ('selected', 'published')
               OR publish_status = 'published'
            ORDER BY COALESCE(published_at, selected_at, updated_at) DESC
            LIMIT $1
            """,
            limit,
        )
    return [
        {"title": row["title"], "url": row["url"] or ""}
        for row in rows
    ]
