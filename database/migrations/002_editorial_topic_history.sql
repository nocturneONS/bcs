-- Persistent editorial shortlist, content-history and decision audit.
-- Apply after database/schema.sql.
CREATE TABLE IF NOT EXISTS editorial_topic_records (
    id UUID PRIMARY KEY,
    topic_key TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    publisher TEXT,
    source_url TEXT,
    source_published_at TIMESTAMPTZ,
    suggested_pillar TEXT CHECK (suggested_pillar IS NULL OR suggested_pillar IN (
        'the_numbers', 'the_stories', 'the_rivalries', 'the_court', 'the_inside_game'
    )),
    suggested_angle TEXT,
    hook_prompt TEXT,
    story_direction TEXT,
    triage_score NUMERIC(5,2) NOT NULL DEFAULT 0 CHECK (triage_score BETWEEN 0 AND 100),
    priority TEXT NOT NULL DEFAULT 'low' CHECK (priority IN ('low', 'medium', 'high')),
    duplicate_group TEXT,
    duplicate_count INTEGER NOT NULL DEFAULT 1 CHECK (duplicate_count >= 1),
    research JSONB NOT NULL DEFAULT '{}'::jsonb,
    editorial_status TEXT NOT NULL DEFAULT 'pending_editor_selection' CHECK (
        editorial_status IN ('pending_editor_selection', 'selected', 'rejected', 'deferred', 'published')
    ),
    fact_check_status TEXT NOT NULL DEFAULT 'pending_human_fact_check' CHECK (
        fact_check_status IN ('pending_human_fact_check', 'verified', 'rejected')
    ),
    rights_status TEXT NOT NULL DEFAULT 'not_assessed' CHECK (
        rights_status IN ('not_assessed', 'cleared', 'rejected')
    ),
    approval_status TEXT NOT NULL DEFAULT 'not_approved' CHECK (
        approval_status IN ('not_approved', 'approved', 'revoked')
    ),
    publish_status TEXT NOT NULL DEFAULT 'not_queued' CHECK (
        publish_status IN ('not_queued', 'published', 'failed')
    ),
    decision_notes TEXT,
    first_seen_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_seen_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    selected_at TIMESTAMPTZ,
    published_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_editorial_topic_records_status_score
    ON editorial_topic_records (editorial_status, triage_score DESC);
CREATE INDEX IF NOT EXISTS idx_editorial_topic_records_published
    ON editorial_topic_records (published_at DESC)
    WHERE published_at IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_editorial_topic_records_url
    ON editorial_topic_records (source_url);

CREATE TABLE IF NOT EXISTS editorial_topic_decisions (
    id UUID PRIMARY KEY,
    topic_id UUID NOT NULL REFERENCES editorial_topic_records(id) ON DELETE CASCADE,
    action TEXT NOT NULL CHECK (action IN (
        'select', 'reject', 'defer', 'approve', 'mark_fact_checked', 'clear_rights', 'mark_published'
    )),
    actor TEXT NOT NULL DEFAULT 'admin',
    notes TEXT,
    snapshot JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_editorial_topic_decisions_topic_time
    ON editorial_topic_decisions (topic_id, created_at DESC);
