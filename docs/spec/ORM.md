# ORM 模型说明（SQLAlchemy 2.0）

> 版本：v1.1（2026-12-14，P4-12-B / #128：追加 §10 `messages.interaction` 对话引导附加数据，文件职责补 `app/models/chat_interaction.py`；v1.0 为 2026-11-01 P2-02 数据库模块交付文档）
> 权威来源：表结构、约束、索引与关键事务以 `docs/spec/database_schema.md`（v1.5，§1–§6 为 v1.0 冻结基线，§7 为认证表，§8 为账号兴趣表，§9 为收藏表，§11 为对话引导附加数据）为准；本文件只说明**这些 DDL 如何落到 ORM 层**，两者冲突以 `database_schema.md` 为准并提 Issue 修正。
> 配套文档：**方法调用与查询写法见 `docs/spec/db_usage.md`**。
> 代码位置：`backend/app/db/models.py`（模型）、`backend/app/db/base.py`（声明基类）、`backend/app/db/session.py`（连接与会话）、`backend/migrations/`（Alembic 迁移）。

## 1. 分层与文件职责

| 文件 | 职责 | 说明 |
|---|---|---|
| `app/db/base.py` | `Base`（`DeclarativeBase`）+ 约束命名规则 | Alembic 的 `target_metadata = Base.metadata` |
| `app/db/models.py` | 11 张表的 ORM 映射 | 5 张基线业务表、5 张认证表及账号兴趣表，见 `database_schema.md` §2、§7 与 §8 |
| `app/db/session.py` | 引擎、`async_sessionmaker`、事务边界 | **全后端唯一连接入口** |
| `app/db/health.py` | 连接/pgvector/表/索引/维度/迁移版本探测 | 供预检与后续探活复用 |
| `app/db/seed.py` | 13 位虚构导师导入（幂等） | 固定 id 1–13 + `setval` 同步序列 |
| `app/db/preflight.py` | 目标机预检 CLI | `python -m app.db.preflight` |
| `app/db/selfcheck.py` | 数据层自检 CLI（简易验收） | `python -m app.db.selfcheck` |
| `migrations/versions/20261101_0001_init.py` | 初始迁移 | 建表、CHECK、GIN/HNSW 索引、`updated_at` 触发器 |
| `app/models/chat_interaction.py` | 对话引导附加数据公共校验（#128 追加） | `normalize_reply_options` / `normalize_interaction` / `default_guidance_state`；服务层与测试共用 |

技术栈：SQLAlchemy 2.0（`Mapped` / `mapped_column` 声明式）、驱动 `asyncpg`（异步）、`pgvector.sqlalchemy.Vector`。

## 2. 命名规则

- 约束命名统一走 `NAMING_CONVENTION`（`backend/app/db/base.py`）：
  `pk_<表>`、`fk_<表>_<列>`、`ck_<表>_<约束名>`、`ix_...`；
- 索引沿用 `database_schema.md` 里的**显式名字**（`idx_mentors_status` 等），不套 `ix_` 前缀，便于与文档、证据逐条对照；
- 迁移文件里同样显式写出这些名字，`alembic check`/证据里的 `\di` 输出可直接核对。

## 3. 表 ↔ ORM 类映射

| 表 | ORM 类 | 主键 | 关键关系 |
|---|---|---|---|
| `mentors` | `Mentor` | `id BIGSERIAL` | 1–N `review_records`、1–1 `mentor_embeddings` |
| `review_records` | `ReviewRecord` | `id BIGSERIAL` | `mentor_id → mentors.id ON DELETE CASCADE` |
| `mentor_embeddings` | `MentorEmbedding` | `mentor_id`（同时是 FK） | 一对一，`ON DELETE CASCADE` |
| `sessions` | `ChatSession` | `session_id UUID DEFAULT gen_random_uuid()` | 1–N `messages` |
| `messages` | `Message` | `id BIGSERIAL` | `session_id → sessions.session_id ON DELETE CASCADE` |
| `users` | `User` | `id UUID` | 邮箱登录账号 |
| `user_interests` | `UserInterest` | `user_id UUID` | `fk_user_interests_user_id` 指向 `users.id`，删除账号时级联清理 |
| `auth_sessions` | `AuthSession` | `id UUID` | 登录会话关联账号 |
| `auth_email_codes` | `AuthEmailCode` | `id UUID` | 邮箱验证码 |
| `auth_email_states` | `AuthEmailState` | `email TEXT` | 邮箱验证码状态 |
| `auth_rate_counters` | `AuthRateCounter` | `scope, subject_key, window_start` | 登录限流计数 |

> `ChatSession` 不叫 `Session`：避免与 `sqlalchemy.orm.Session` 同名；表名仍是 `sessions`。

## 4. 字段级对照（`mentors`）

| 列 | ORM 类型 | 约束/默认（ORM 与迁移一致） |
|---|---|---|
| `id` | `BigInteger, autoincrement` | `BIGSERIAL` 主键 |
| `name` / `title` / `college` | `Text, nullable=False` | `CHECK btrim(...) <> ''` |
| `major` | `Text NOT NULL DEFAULT ''` | — |
| `research_directions` | `ARRAY(Text)` | `NOT NULL DEFAULT '{}'::text[]`；`CHECK cardinality(...) >= 1`；GIN 索引 |
| `topics` | `ARRAY(Text)` | `NOT NULL DEFAULT '{}'::text[]` |
| `description` | `Text NOT NULL DEFAULT ''` | 自由文本，只放客观信息 |
| `homepage_url` / `source_url` | `Text NULL` | URL 合法性在 API 层校验 |
| `papers` | `JSONB NOT NULL DEFAULT '[]'` | `[{"title","url"}]`，URL 由 API 层校验 |
| `tags` | `ARRAY(Text)` | GIN 索引；筛选走数组重叠 |
| `status` | `Text NOT NULL DEFAULT 'pending'` | `CHECK status IN (pending/approved/rejected/withdrawn)` |
| `embedding_status` | `Text NOT NULL DEFAULT 'not_applicable'` | `CHECK IN (not_applicable/pending/ready/failed)` |
| `created_by` | `Text NOT NULL DEFAULT 'anonymous'` | 种子为 `'seed'` |
| `created_at` / `updated_at` | `TIMESTAMPTZ NOT NULL DEFAULT now()` | `updated_at` 由触发器 `trg_mentors_updated_at` 维护 |

其余四张表的列与 `database_schema.md` §2 完全一致，差异点只有两处需要注意：

1. **`mentor_embeddings.embedding`**：`pgvector.sqlalchemy.Vector(settings.EMBEDDING_DIM)`。ORM 侧读配置（默认 1024），**迁移写死 `vector(1024)`**——迁移必须可重放，不随环境变量漂移；换维度要新增迁移并同步 `database_schema.md`、`EMBEDDING_DIM`。预检会比对库中实际类型与配置值，不一致直接 FAIL。
2. **`sessions.session_id`**：`UUID` + `server_default=gen_random_uuid()`（PostgreSQL 13+ 内置函数，无需 `pgcrypto`）。

状态取值以常量形式集中在 `app/db/models.py`（`MENTOR_STATUSES`、`EMBEDDING_STATUSES`、`REVIEW_DECISIONS`、`MESSAGE_ROLES`），CHECK 约束由这些常量生成，新增取值须同时改数据库迁移。

## 5. 与 Pydantic 模型的关系

| 场景 | 用哪套模型 | 说明 |
|---|---|---|
| 请求/响应体 | `app/models/mentor.py`（Pydantic `Mentor`/`Paper`） | 契约形状见 `docs/spec/api.md` §1.1 |
| 落库/查询 | `app/db/models.py`（ORM） | 时区、数组、JSONB 由 ORM 处理 |
| 种子数据 | `app/data/seed_data.py`（Pydantic）→ `app/db/seed.py::seed_row()` 转行 | 种子文件保持第一阶段格式，转换集中在一处 |

转换注意点（`seed_row`）：`HttpUrl` 转 `str`；`papers` 拍平成 `{title, url}`；种子时间是 naive UTC，写入 `timestamptz` 前补 `tzinfo=UTC`。

## 6. 会话与事务约定

```python
from app.db import session_scope          # 脚本/服务层：自动 commit / rollback
from app.db import get_db_session         # FastAPI 依赖：不自动提交
```

- **`session_scope()`**：`async with` 包裹业务单元，正常退出 `commit`，异常 `rollback`；
- **`get_db_session()`**：只开/关会话，写操作必须由路由或服务层显式 `await session.commit()`。
  原因：FastAPI 的 `yield` 依赖清理发生在响应生成之后，若把 `commit` 放在依赖清理里，会出现「事务尚未提交、响应已发出」的竞态；
- **连接**：`get_engine()` 惰性创建连接池（`pool_pre_ping=True`，`pool_recycle` 走配置），跨请求复用；
- **退出**：应用关闭或脚本结束时调用 `dispose_engine()`。

事务边界的标准写法（`database_schema.md` §4.1 提交、§4.2 通过）与自检脚本 `app/db/selfcheck.py` 一致：同一 `session_scope` 内先写 `mentors` 再写 `review_records`，要么都成功、要么都回滚。

## 7. 索引与检索

| 索引 | 用途 |
|---|---|
| `idx_mentors_status` / `idx_mentors_college` | 公开列表过滤 |
| `idx_mentors_directions_gin` / `idx_mentors_tags_gin` | 数组重叠（`&&`）筛选 |
| `idx_review_records_mentor` | 审核历史按条目倒序 |
| `idx_sessions_expires` | 过期会话清理 |
| `idx_messages_session` | 多轮上下文按会话顺序读取 |
| `idx_mentor_embeddings_hnsw` | `vector_cosine_ops` HNSW，余弦距离检索 |

向量检索的 ORM 写法（`app/data/vector_store.py::PgVectorStore.search`）：

```python
distance = MentorEmbedding.embedding.cosine_distance(query_vector)
select(Mentor.id, distance, Mentor).join(MentorEmbedding, ...).where(Mentor.status == "approved").order_by(distance).limit(top_k)
```

即：**先 JOIN `mentors` 再过滤 `approved`**，保证已下架条目即使向量残留也不会被召回。

## 8. 迁移与种子

- 初始迁移：`backend/migrations/versions/20261101_0001_init.py`（`CREATE EXTENSION vector` → 5 张表 → 索引 → 触发器）；
- 回滚：`alembic downgrade base` 删表、删触发器与函数，**保留 `vector` 扩展**（同库可能仍有使用者）；
- 连接串：`alembic.ini` 里不写 URL，由 `migrations/env.py` 从 `app.core.config` 注入；
- 种子：固定 id 1–13 的 upsert，导入后 `setval` 推进序列（否则后续 `POST /api/mentors` 会主键冲突）。

## 9. 变更注意事项

1. 改表结构：先改 `docs/spec/database_schema.md`（升版本）→ 改 `models.py` → 新增迁移，不要只改 ORM；
2. `alembic.ini` 必须保持纯 ASCII（alembic 用系统 locale 读该文件，GBK 下中文注释会崩）；
3. 新增状态值须同时改常量、迁移里的 CHECK、`docs/spec/api.md` 的状态机说明；
4. `updated_at` 只由数据库触发器维护，ORM 不设 `onupdate`，避免双写与时钟不一致。

## 10. 对话引导附加数据（`messages.interaction`，2026-12-14，#128 追加）

| 列 | ORM 类型 | 约束/默认（ORM 与迁移一致） |
|---|---|---|
| `messages.interaction` | `JSONB`（`Mapped[Any]`） | `NOT NULL DEFAULT '{}'::jsonb`；迁移 `20261214_0006`（父版本 `20261125_0005`） |

- ORM 位置：`app/db/models.py::Message.interaction`，与 `citations` 同为 JSONB；默认值由数据库 `server_default` 提供，ORM 不设客户端 `onupdate`；
- 存储语义与字段规则以 `docs/spec/database_schema.md` §11 为准：`schema_version=1`、`suggested_replies`、`reply_selection_mode`、`no_relevant_info`、`guidance_state`；非空对象缺失 `schema_version` 按 `1`，其他版本、`{}` 与 `null` 规范化为 `{}`；
- 公共校验：`app/models/chat_interaction.py` 提供 `normalize_reply_options(options, mode="single")`、`normalize_interaction(value)`、`default_guidance_state()`；返回容器与输入相互独立；
- 会话服务（`app/services/conversation.py`）：`append_message(session, session_id, role, content, user_id, citations=None, *, interaction=None)` 中 user 恒存 `{}`、assistant 存规范化结果、省略参数兼容 `{}`；`load_guidance_state(session, session_id, user_id)` 只读最新一条 assistant 的 `guidance_state`（不续期、不修改、不提交，非法/缺失返回 `None`，不回溯）；`get_session_messages` 将规范化字段填入 `HistoryMessage.suggested_replies` / `reply_selection_mode` / `no_relevant_info`，保留原元组、排序、分页与引用；
- 迁移：`backend/migrations/versions/20261214_0006_chat_interaction.py`，`upgrade` 添加列（旧行默认 `{}`）；`downgrade` 删除列（保留旧正文与引用，再次升级后旧行恢复默认 `{}`）；
- 对外契约：`docs/spec/api.md` §3.3；公共样例：`docs/spec/phase4/chat_guidance_examples.json`；测试：`backend/tests/test_chat_interaction.py`、`backend/tests/test_chat_interaction_migration.py`。
