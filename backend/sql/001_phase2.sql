CREATE EXTENSION IF NOT EXISTS vector;

-- 导师条目：提交即写入，status=pending
CREATE TABLE mentors (
    id                  BIGSERIAL PRIMARY KEY,
    name                TEXT        NOT NULL CHECK (btrim(name) <> ''),
    title               TEXT        NOT NULL CHECK (btrim(title) <> ''),
    college             TEXT        NOT NULL CHECK (btrim(college) <> ''),
    major               TEXT        NOT NULL DEFAULT '',
    research_directions TEXT[]      NOT NULL DEFAULT '{}',
    topics              TEXT[]      NOT NULL DEFAULT '{}',
    description         TEXT        NOT NULL DEFAULT '',
    homepage_url        TEXT,
    papers              JSONB       NOT NULL DEFAULT '[]'::jsonb,
    tags                TEXT[]      NOT NULL DEFAULT '{}',
    status              TEXT        NOT NULL DEFAULT 'pending'
                        CHECK (status IN ('pending', 'approved', 'rejected', 'withdrawn')),
    embedding_status    TEXT        NOT NULL DEFAULT 'not_applicable'
                        CHECK (embedding_status IN ('not_applicable', 'pending', 'ready', 'failed')),
    created_by          TEXT        NOT NULL DEFAULT 'anonymous',
    source_url          TEXT,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (cardinality(research_directions) >= 1)
);

-- 审核记录：只追加
CREATE TABLE review_records (
    id              BIGSERIAL PRIMARY KEY,
    mentor_id       BIGINT      NOT NULL REFERENCES mentors(id) ON DELETE CASCADE,
    decision        TEXT        NOT NULL
                    CHECK (decision IN ('submit', 'approve', 'reject', 'withdraw', 'restore')),
    reason          TEXT        NOT NULL DEFAULT '',
    reviewer        TEXT        NOT NULL DEFAULT 'anonymous',
    previous_status TEXT,
    new_status      TEXT        NOT NULL
                    CHECK (new_status IN ('pending', 'approved', 'rejected', 'withdrawn')),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 向量：只对 approved 条目存在
CREATE TABLE mentor_embeddings (
    mentor_id       BIGINT      PRIMARY KEY REFERENCES mentors(id) ON DELETE CASCADE,
    embedding       vector(1024) NOT NULL,
    model           TEXT        NOT NULL,
    source_fields   TEXT[]      NOT NULL DEFAULT '{}',
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 会话：后端签发，TTL 7 天
CREATE TABLE sessions (
    session_id      UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_active_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at      TIMESTAMPTZ NOT NULL
);

-- 消息：多轮上下文
CREATE TABLE messages (
    id          BIGSERIAL PRIMARY KEY,
    session_id  UUID        NOT NULL REFERENCES sessions(session_id) ON DELETE CASCADE,
    role        TEXT        NOT NULL CHECK (role IN ('user', 'assistant')),
    content     TEXT        NOT NULL,
    citations   JSONB       NOT NULL DEFAULT '[]'::jsonb,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 索引
CREATE INDEX idx_mentors_status           ON mentors (status);
CREATE INDEX idx_mentors_college          ON mentors (college);
CREATE INDEX idx_mentors_directions_gin   ON mentors USING GIN (research_directions);
CREATE INDEX idx_mentors_tags_gin         ON mentors USING GIN (tags);
CREATE INDEX idx_review_records_mentor    ON review_records (mentor_id, created_at DESC);
CREATE INDEX idx_sessions_expires         ON sessions (expires_at);
CREATE INDEX idx_messages_session         ON messages (session_id, created_at);

-- 向量索引：数据量小，HNSW 够用；距离函数与 embedding 归一化方式保持一致
CREATE INDEX idx_mentor_embeddings_hnsw
    ON mentor_embeddings USING hnsw (embedding vector_cosine_ops);

-- updated_at 自动维护
CREATE OR REPLACE FUNCTION set_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = now();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_mentors_updated_at
BEFORE UPDATE ON mentors
FOR EACH ROW EXECUTE FUNCTION set_updated_at();
