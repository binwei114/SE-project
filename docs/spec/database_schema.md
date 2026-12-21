# 数据库设计（PostgreSQL 16 + pgvector）

> 当前版本：v1.5（2026-12-14，P4-12-B / #128），新增 §11 `messages.interaction` 对话引导附加数据与迁移 `20261214_0006`；§1–§10 保持不变。
> 版本：v1.4（2026-12-01，P4-07 / #117），新增 §10 本人补正事务；无新增表、列或迁移，§9 收藏保持不变。v1.3（2026-12-01，P4-05 / #116），新增 §9 个人导师收藏；§8 兴趣画像保持不变。
> 版本：v1.2（2026-11-23，P4-01 / #96），新增 §8 账号兴趣画像。
> 版本：v1.1（2026-11-16：路径自 `docs/spec/phase2/` 上移至 `docs/spec/`（当前阶段活跃规范），并追加 §7 第三阶段认证表；v1.0 为 2026-10-30 第二阶段执行基线，其冻结的 §1–§6 内容逐字未动）
> 依据（v1.0 基线）：`docs/spec/api.md` v1.2、`docs/process/phase2/2026-10-30-decisions.md`；（v1.1 追加）：`docs/spec/phase3/auth_contract.md` 附录 A.4、迁移 `backend/migrations/versions/20261114_0002_auth.py`、迁移/解冻记录 `docs/process/phase3/2026-11-16-schema-uplift-and-unfreeze.md`；（v1.4 追加）：`docs/spec/api.md` §1.6、`docs/process/phase4/2026-12-01-api-md-v1.10-p4-07-resubmit.md`。
> 定位：本文件是 OOD“数据管理”部分的施工图；表结构、约束、索引与关键事务以本文件为准。概念模型见 `docs/spec/整体模块与数据关系模型.md`。
> 范围：§1–§6 为 `mentors`、`review_records`、`mentor_embeddings`、`sessions`、`messages`；§7 追加 `users`、`auth_sessions`、`auth_email_codes`、`auth_email_states`、`auth_rate_counters` 与 `sessions.user_id`。§8 追加 `user_interests`；§9 追加 `mentor_favorites`（个人导师收藏，F6）；§10 记录本人补正事务（沿用现有表，无结构变更）；§11 追加 `messages.interaction`（对话引导附加数据，迁移 `20261214_0006`）。

> 建表入口：以 Alembic 迁移（`backend/migrations/`）为唯一入口；`backend/sql/001_phase2.sql` 仅为对照文本，不保证与迁移同步，禁止用于实际建库。

## 1. 设计原则

- 单表 `mentors`：提交即落库，`status="pending"`；审核只改状态，不换对象；`/api/review/{id}` 的 id 就是 `mentors.id`。
- 公开可见性：公开查询、公开详情、RAG 只认 `status="approved"`；其余状态对公众返回 404。
- 审核记录追加式：`review_records` 只 insert，不 update/delete；历次提交、通过、驳回、下架、恢复都可追溯。
- 向量与条目分离：`mentor_embeddings` 只存 `approved` 条目的向量；下架/驳回/重提时删除或失效；RAG 检索后仍要复核 `mentors.status`。
- 会话落库：`sessions`/`messages` 存对话历史；TTL 7 天；本期不提供读取接口，刷新即新会话。
- 时间统一 `TIMESTAMPTZ`，服务端存 UTC；展示层转 Asia/Shanghai。

## 2. DDL

```sql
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
```

> `vector(1024)` 已定（2026-10-29：1024 维 + OpenAI 兼容接口，provider/key 后填）。如实际 provider 维度不同，在首次建库前改这一处并同步 `EMBEDDING_DIM`，不要等有数据后再迁。

## 3. 关键查询

公开列表：

```sql
SELECT *
FROM mentors
WHERE status = 'approved'
  AND ($1::text IS NULL OR college ILIKE '%' || $1 || '%')
  AND ($2::text[] IS NULL OR research_directions && $2)
  AND ($3::text[] IS NULL OR tags && $3)
ORDER BY id
LIMIT $4 OFFSET $5;
```

- `research_direction` / `tag` 重复参数在应用层收成数组，用 `&&`（数组重叠）实现“同维并集”；
- 不同维度用 `AND` 实现交集；
- `college` 用 `ILIKE '%...%'` 实现包含匹配；
- 公开查询永远带 `status='approved'`，不接受客户端传 status。

公开详情：

```sql
SELECT * FROM mentors WHERE id = $1 AND status = 'approved';
```

待审列表：

```sql
SELECT * FROM mentors WHERE status = 'pending' ORDER BY created_at LIMIT $1 OFFSET $2;
```

审核视角详情：

```sql
SELECT * FROM mentors WHERE id = $1;
SELECT * FROM review_records WHERE mentor_id = $1 ORDER BY created_at;
```

RAG 候选：

```sql
SELECT m.*, e.embedding <=> $1 AS distance
FROM mentor_embeddings e
JOIN mentors m ON m.id = e.mentor_id
WHERE m.status = 'approved'
ORDER BY e.embedding <=> $1
LIMIT 10;
```

重排后只返回 `status='approved'` 的 3 条；返回引用前再次校验 `m.status`。

## 4. 关键事务

### 4.1 提交

```text
BEGIN
  INSERT INTO mentors (...) VALUES (...) RETURNING id;
  INSERT INTO review_records (mentor_id, decision, previous_status, new_status)
    VALUES (id, 'submit', NULL, 'pending');
COMMIT
```

### 4.2 通过

```text
BEGIN
  UPDATE mentors
     SET status = 'approved', embedding_status = 'pending'
   WHERE id = $1 AND status = 'pending'
   RETURNING *;
  -- 没有返回行：读当前 status，按 200/409 规则返回
  INSERT INTO review_records (mentor_id, decision, previous_status, new_status)
    VALUES ($1, 'approve', 'pending', 'approved');
COMMIT
-- 事务外/异步：embedding + upsert mentor_embeddings；成功 ready，失败 failed
```

- 同一结论重复调用：`status='approved'` 直接返回 200，不写新记录、不重复写向量；
- 并发：`UPDATE ... WHERE status='pending'` 只有一个事务能成功，另一个读当前状态返回 409；
- embedding 失败不回滚审核结论；`embedding_status='failed'`，后台重试；RAG 可降级关键词。

### 4.3 驳回

```text
BEGIN
  UPDATE mentors SET status='rejected', embedding_status='not_applicable'
   WHERE id=$1 AND status='pending' RETURNING *;
  INSERT INTO review_records (mentor_id, decision, reason, previous_status, new_status)
    VALUES ($1, 'reject', $2, 'pending', 'rejected');
COMMIT
```

- 已 `rejected` 重复调用返回 200，不覆盖原理由；
- 如果曾经有向量，删除 `mentor_embeddings` 行。

### 4.4 下架 / 恢复

```text
-- withdraw: approved -> withdrawn
UPDATE mentors SET status='withdrawn', embedding_status='not_applicable'
 WHERE id=$1 AND status='approved';
DELETE FROM mentor_embeddings WHERE mentor_id=$1;
INSERT INTO review_records (... 'withdraw', reason, 'approved', 'withdrawn');

-- restore: withdrawn -> pending
UPDATE mentors SET status='pending', embedding_status='not_applicable'
 WHERE id=$1 AND status='withdrawn';
INSERT INTO review_records (... 'restore', '', 'withdrawn', 'pending');
```

### 4.5 会话

```text
-- 新会话
INSERT INTO sessions (expires_at) VALUES (now() + interval '7 days') RETURNING session_id;

-- 读取/续期
UPDATE sessions
   SET last_active_at = now(), expires_at = now() + interval '7 days'
 WHERE session_id = $1 AND expires_at > now()
 RETURNING session_id;

-- 追加消息
INSERT INTO messages (session_id, role, content, citations) VALUES (...);
```

- 过期或不存在：`/api/chat` 返回 410；前端开新会话；
- 清理任务（可选，演示期惰性清理即可）：

```sql
DELETE FROM sessions WHERE expires_at < now();  -- messages 级联删除
```

## 5. 迁移与种子数据

- 迁移工具：Alembic；初始迁移 `001_init` 即上述 DDL。
- 种子数据：`backend/app/data/seed_data.py` 的 13 位虚构导师，全部 `status="approved"`、`created_by="seed"`。
- 若 embedding 尚未配置：种子条目不写 `mentor_embeddings`，`embedding_status="not_applicable"`；RAG 走关键词降级，接口结构不变。
- 若 embedding 已配置：种子导入后跑一次全量 embedding；`mentor_embeddings` 与 `mentors` 通过 `mentor_id` 一一对应。

## 6. 与接口的对应

| 接口 | 表/操作 |
|---|---|
| `GET /api/mentors` | `mentors WHERE status='approved'` + 分页/筛选 |
| `GET /api/mentors/{id}` | `mentors WHERE id=$1 AND status='approved'` |
| `POST /api/mentors` | `mentors` insert + `review_records` submit |
| `GET /api/review/pending` | `mentors WHERE status='pending'` |
| `GET /api/review/{id}` | `mentors` + `review_records` |
| approve/reject/withdraw/restore | `mentors.status` + `review_records` + `mentor_embeddings` |
| `POST /api/chat` | `sessions` / `messages` + `mentor_embeddings` 检索 |

## 7. 第三阶段认证表（2026-11-16 追加，v1.1）

> 权威契约：`docs/spec/phase3/auth_contract.md` 附录 A.4；实现：`backend/migrations/versions/20261114_0002_auth.py`。
> 本节为追加章节，不影响 §1–§6 的冻结内容；认证相关表结构、约束、索引与事务以契约附录 A 为准。

### 7.1 新增表

```sql
CREATE TABLE users (
    id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email             TEXT NOT NULL UNIQUE CHECK (email = lower(btrim(email))),
    display_name      TEXT NOT NULL CHECK (btrim(display_name) <> ''),
    email_verified_at TIMESTAMPTZ,
    created_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at        TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE auth_email_codes (
    id               UUID PRIMARY KEY,
    email            TEXT NOT NULL,
    code_hash        TEXT NOT NULL,
    purpose          TEXT NOT NULL DEFAULT 'login',
    status           TEXT NOT NULL DEFAULT 'sending'
                     CHECK (status IN ('sending','active','consumed','invalidated','failed')),
    failed_attempts  INTEGER NOT NULL DEFAULT 0 CHECK (failed_attempts >= 0),
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at       TIMESTAMPTZ NOT NULL,
    send_deadline_at TIMESTAMPTZ NOT NULL
);
CREATE INDEX idx_auth_email_codes_email_created   ON auth_email_codes (email, created_at);
CREATE INDEX idx_auth_email_codes_expires         ON auth_email_codes (expires_at);
CREATE INDEX idx_auth_email_codes_status_deadline ON auth_email_codes (status, send_deadline_at);

CREATE TABLE auth_email_states (
    email            TEXT PRIMARY KEY,
    last_accepted_at TIMESTAMPTZ,
    latest_code_id   UUID REFERENCES auth_email_codes(id) ON DELETE SET NULL
);
CREATE INDEX idx_auth_email_states_accepted ON auth_email_states (last_accepted_at);

CREATE TABLE auth_sessions (
    id         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id    UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    token_hash TEXT NOT NULL UNIQUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at TIMESTAMPTZ NOT NULL,
    revoked_at TIMESTAMPTZ
);
CREATE INDEX idx_auth_sessions_expires ON auth_sessions (expires_at);
CREATE INDEX idx_auth_sessions_user    ON auth_sessions (user_id);

CREATE TABLE auth_rate_counters (
    scope        TEXT NOT NULL CHECK (scope IN ('email_send','ip_send')),
    subject_key  TEXT NOT NULL,
    window_start TIMESTAMPTZ NOT NULL,
    count        INTEGER NOT NULL DEFAULT 0 CHECK (count >= 0),
    PRIMARY KEY (scope, subject_key, window_start)
);
CREATE INDEX idx_auth_rate_counters_window ON auth_rate_counters (window_start);
```

### 7.2 业务归属变更

- `sessions` 增加可空列 `user_id UUID REFERENCES users(id) ON DELETE RESTRICT` 与索引 `idx_sessions_user`；历史匿名对话保持 `NULL` 且不可认领，新登录对话写当前用户（由 B2 接线写入）。
- `mentors.created_by` 与 `review_records.reviewer` 沿用 TEXT 不变；新记录统一写内部标识 `user:<UUID>`，旧 `anonymous` / `seed` 原样保留（写入责任 B2）。

### 7.3 迁移与回退

- 迁移链：`20261101_0001 → 20261114_0002`（只增表与可空列，不删除任何既有数据）。
- 回退：`alembic downgrade 20261101_0001` 删除认证五表与 `sessions.user_id`；回退后旧版应用失去强制认证，公开写入不得因此启用。详见 `docs/spec/phase3/backend_auth_b1.md` §3.2。

### 7.4 清理与事务

- 清理规则（24 小时宽限、计数窗口 +2 小时、过期 `sending` 置 `failed`、`latest_code_id` 置空顺序）见契约附录 A.4.5；验证码消费、建号/取号、签发登录记录为同一事务，发送受理的固定锁序见契约附录 A.3.2 与 A.4.4。

## 8. 账号兴趣画像（P4-01 / #96）

`user_interests` 每个账号至多一行，Alembic `20261123_0003` 建表，`20261123_0004` 将外键重命名为 ORM 约定的名称。

```sql
CREATE TABLE user_interests (
    user_id UUID CONSTRAINT pk_user_interests PRIMARY KEY
        CONSTRAINT fk_user_interests_user_id REFERENCES users (id) ON DELETE CASCADE,
    tags TEXT[] NOT NULL DEFAULT '{}'::text[]
);
```

- 词表沿用接口契约 §1.5，由应用写入前校验。当前账号由现有登录身份解析。
- 迁移只建表，既有账号保持原记录。画像缺行和已保存空数组均读取为 `[]`。
- 保存先锁定对应 `users` 行，再校验可选的 `If-Match` 并通过主键 upsert 整体替换。事务提交成功后返回保存值。部署先迁移再启动新应用，旧应用可继续使用已迁移库。
- 回退 `20261123_0004` 恢复外键的原名。继续回退 `20261123_0003` 会删除兴趣表及其中的数据。正式环境回退应用时可保留该表。

## 9. 个人导师收藏（F6）

| 表与字段 | 类型和约束 | 用途 |
|---|---|---|
| `mentor_favorites.user_id` | UUID，非空，外键指向 `users.id` | 收藏所属账号 |
| `mentor_favorites.mentor_id` | BIGINT，非空，外键指向 `mentors.id` | 被收藏的导师 |

复合主键 `(user_id, mentor_id)` 同时保证唯一性和按账号、导师 ID 顺序分页。两条外键均使用 ON DELETE CASCADE。审核下架只改变导师状态，查询时与已公开导师连接；物理删除账号或导师才会级联清除收藏。

Alembic 修订 `20261125_0005` 创建空关联表，既有用户和导师无需回填。回退此修订会删除收藏关系，保留用户和导师。

## 10. 本人补正事务（P4-07）

以服务端 actor_key 与 mentors.created_by 相等判定归属。重提按 id 和创建者取得行锁，同时检查 rejected 与 updated_at 版本，然后在同一事务更新原行并追加 review_records。沿用 decision=submit；首次提交的 previous_status 为空，补正为 rejected → pending。管理员与提交者的历史操作均保留；展示最新驳回理由按该条目 reject 记录的 id 倒序取一条。

沿用现有 updated_at 更新触发器与 decision CHECK，无新增列或 Alembic 修订。审核与补正锁定同一导师行，过期版本不可批准；审计写入异常时补正内容与状态随事务回滚。

## 11. 对话引导附加数据（P4-12-B / #128）

`messages` 增加 `interaction JSONB NOT NULL DEFAULT '{}'::jsonb`，Alembic 修订 `20261214_0006`（父版本 `20261125_0005`）新增该列。升级前已存在的消息保持原正文和引用，升级后 `interaction` 取默认值 `{}`。

结构（`schema_version=1`）：

```json
{
  "schema_version": 1,
  "suggested_replies": ["编程实现一个功能", "分析数据或实验现象"],
  "reply_selection_mode": "multiple",
  "no_relevant_info": false,
  "guidance_state": {
    "phase": "explore",
    "summary": "用户正在探索兴趣，已表达的条件、排除项及已回答或跳过的问题记录在这里。"
  }
}
```

- `suggested_replies`：字符串数组，默认 `[]`；逐项去首尾空白并按首次出现顺序精确去重；1 个或 5 个有效选项均可用；非数组、任一元素非字符串或空白项时整组归一为 `[]`；不设文本长度与数量拒绝规则；
- `reply_selection_mode`：`single` 或 `multiple`，默认 `single`；缺失按 `single`；显式非法值（含 `null`）归一为空选项与 `single`；
- `no_relevant_info`：布尔值，默认 `false`；读取时提供非布尔值按 `false` 归一（A 的新写入必须提供实际布尔值）；
- `guidance_state`：`null` 或 `{phase, summary}`；`phase` 取 `explore` / `clarify` / `recommend`，`summary` 为字符串；缺失或非法时为 `null`；不设摘要长度拒绝规则；
- 非空对象缺失 `schema_version` 按 `1` 处理；其他版本、`{}` 与 `null` 均返回空附加数据（服务端规范化为 `{}`）；未知键忽略；选项与状态独立校验，合法部分保留；
- 校验实现集中在 `backend/app/models/chat_interaction.py`（`normalize_reply_options` / `normalize_interaction` / `default_guidance_state`）；返回容器、默认值与输入对象相互独立；`default_guidance_state()` 每次返回新的 `{"phase": "explore", "summary": ""}`，仅用于明确启动引导。

写入与读取约定：

- user 消息恒存 `{}`；assistant 保存规范化后的完整对象；既有省略 `interaction` 的 `append_message` 调用兼容 `{}`；正文、引用与 `interaction` 同事务提交（回滚时三者均不保存）；
- `load_guidance_state()` 先校验归属与有效期，按 `id` 倒序只读取最新一条 assistant；该消息数据为空、版本不支持、状态缺失/为 null/非法时返回 `None`，不向更早消息回溯；最新状态合法时返回独立副本；读取不续期、不修改、不提交；
- 历史服务 `get_session_messages()` 从规范化 `interaction` 填充每条 `HistoryMessage` 的 `suggested_replies` / `reply_selection_mode` / `no_relevant_info`（缺省 `[]` / `single` / `false`），不向 HTTP 历史回包公开 `guidance_state`。

升级与回退：

- 升级 `20261214_0006`：添加列，默认 `{}`，不重写既有消息；
- 回退 `20261214_0006`：删除 `interaction` 列，既有正文与引用保持不变（附加数据随列删除；再次升级后旧行恢复默认 `{}`）；
- 迁移链保持唯一 head：`20261214_0006`。与 `20261125_0005` 之间的迁移历史无删改。
