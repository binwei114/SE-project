# 数据层使用手册（`backend/app/db`）

> 版本：v1.0（2026-11-01，P2-02 交付文档）
> 定位：**怎么用**当前数据层的方法——连接与事务、健康检查、ORM 模型、业务查询写法、向量存取、embedding、CLI。
> 权威来源：表结构/约束/索引/事务以 `docs/spec/database_schema.md`（v1.1；§1–§6 为 v1.0 冻结基线，§7 为 2026-11-16 追加的认证表）为准；ORM 映射细节见 `docs/spec/ORM.md`；接口契约见 `docs/spec/api.md`（v1.3，数据层对照见其附录 A）。
> 适用范围：`backend/app/db/**`、`backend/app/services/embedding.py`、`backend/app/data/vector_store.py`、`backend/migrations/**`。

## 0. 现状：已实现 vs 未实现（先看这一节）

| 类别 | 状态 |
|---|---|
| 连接与事务（`session.py`） | ✅ 已实现 |
| ORM 模型与迁移（`models.py`、`migrations/`） | ✅ 已实现（5 表 + CHECK + 索引 + 触发器） |
| 健康检查 / 预检 / 自检（`health.py`、`preflight.py`、`selfcheck.py`） | ✅ 已实现 |
| 种子导入（`seed.py`） | ✅ 已实现（幂等 + `setval`） |
| 向量存取（`vector_store.py`） | ✅ 已实现（pgvector + 内存回退） |
| Embedding provider（`embedding.py`） | ✅ 已实现（openai / mock / none，配置驱动） |
| **业务查询封装**（按 id 查、列表筛选、待审列表、审核流转、会话读写） | ❌ **未实现**——现阶段按 §5 的写法直接用 SQLAlchemy，下一任务再包成 repository |
| **路由接线**（`routers/*` 用数据库而非内存示例数据） | ❌ 未接线 |

> 因此本文分两类：**§1–§4、§6–§8 是可直接调用的现成方法**；**§5 是"今天就该这么写"的查询范式**，也是后续 repository 要封装的内容（清单见 §10）。

## 1. 方法速查

| 模块 | 方法 / 对象 | 用途 |
|---|---|---|
| `app.db.session` | `session_scope()` | 脚本/服务层事务边界：正常提交、异常回滚 |
| | `get_db_session()` | FastAPI 依赖，只开关会话，**不自动提交** |
| | `get_engine()` / `get_session_factory()` | 进程唯一引擎 / 会话工厂（惰性创建） |
| | `dispose_engine()` | 释放连接池（应用关闭、脚本收尾） |
| `app.db.health` | `check_database(with_tables=True)` | 探测连接、版本、pgvector、表、索引、向量维度、Alembic 版本 |
| | `ping()` | 极简连通性探测（`True`/`False`） |
| | `summarize(info)` / `mask_dsn(dsn)` | 结果转人读行 / 连接串打码 |
| | `REQUIRED_TABLES` / `REQUIRED_INDEXES` | 期望的 5 张表 / 8 个索引 |
| `app.db.models` | `Mentor`、`ReviewRecord`、`MentorEmbedding`、`ChatSession`、`Message` | ORM 模型（§4） |
| | `MENTOR_STATUSES`、`EMBEDDING_STATUSES`、`REVIEW_DECISIONS`、`MESSAGE_ROLES` | 状态常量（与 CHECK 约束同源） |
| `app.db.seed` | `seed(skip_embedding=False)` / `seed_row(mentor)` | 幂等导入 13 位虚构导师 |
| `app.db.preflight` | `run_preflight(...)` / `format_report(report)` | 目标机预检（CLI 见 §8） |
| `app.db.selfcheck` | `run_selfcheck(query)` | 数据层自检 |
| `app.services.embedding` | `get_embedding_provider()` / `build_mentor_text(mentor)` | 取 provider / 拼检索文本 |
| | `provider.embed_documents(texts)` / `provider.embed_query(text)` | 批量 / 单条向量化 |
| | `reset_embedding_provider()` | 改配置后重建 provider 单例 |
| `app.data.vector_store` | `get_vector_store(session=None, force_memory=False)` | 取向量存储（pgvector 或内存回退） |
| | `store.upsert(...)` / `delete(id)` / `search(vec, top_k)` / `count()` / `aclose()` | 向量写、删、检索、计数、释放 |

## 2. 连接与事务

```python
from app.db import session_scope            # 脚本 / 服务层
from app.db.session import get_db_session   # FastAPI 依赖

# 1) 脚本、批处理、服务层：自带事务边界
async with session_scope() as session:
    ...          # 正常退出 commit；抛异常 rollback

# 2) FastAPI 路由：显式提交
from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

async def handler(session: AsyncSession = Depends(get_db_session)):
    ...
    await session.commit()      # 写操作必须自己提交
```

约定与坑：

- 后端各模块**不得自行 `create_engine`**，只从这里取会话；
- `session_scope()` 内抛出的任何异常都会**整体回滚**——因此"审核结论"与"写向量"必须分两次事务（§5.5）；
- 不要在 FastAPI 的 yield 依赖清理里统一 commit：清理发生在响应生成之后，会造成"响应已发出、事务未提交"的竞态；
- 应用关闭或脚本收尾调用 `await dispose_engine()`（各 CLI 已内置）。

## 3. 健康检查

```python
from app.db.health import check_database, ping, summarize, mask_dsn

info = await check_database(with_tables=True)   # 预检/探活必须 True，否则不会报缺表
info["available"]          # bool：是否连通
info["server_version"]     # PostgreSQL 版本串
info["pgvector_version"]   # 扩展版本，None=未安装
info["tables"]             # {"mentors": 13, "mentor_embeddings": 13, ...}
info["missing_tables"]     # 缺失的表名列表
info["indexes"] / info["missing_indexes"]        # 已建 / 缺失的索引
info["embedding_type"]     # "vector(1024)"
info["embedding_dim"]      # 1024
info["alembic_version"]    # 当前迁移版本
info["error"]              # 失败原因（不抛异常）

await ping()               # True / False
print("\n".join(summarize(info)))
log.info("dsn=%s", mask_dsn(settings.DATABASE_URL))   # 口令打码
```

> `check_database` 失败不抛异常，返回 `available=False` + `error`；只有"表存在性"相关字段需要 `with_tables=True` 才有值。

## 4. ORM 模型速查

| 模型 | 表 | 关键字段 / 约束 |
|---|---|---|
| `Mentor` | `mentors` | `id` 自增；`status ∈ pending/approved/rejected/withdrawn`；`embedding_status ∈ not_applicable/pending/ready/failed`；`research_directions` 至少 1 项；`papers` 为 JSONB；`updated_at` 由触发器维护 |
| `ReviewRecord` | `review_records` | `decision ∈ submit/approve/reject/withdraw/restore`；只追加，不 update/delete；`mentor_id` 级联删除 |
| `MentorEmbedding` | `mentor_embeddings` | 主键 `mentor_id`；`embedding vector(1024)`；`ON DELETE CASCADE`；HNSW 余弦索引 |
| `ChatSession` | `sessions` | `session_id UUID` 由 `gen_random_uuid()` 生成；`expires_at` 由 `SESSION_TTL_DAYS` 决定 |
| `Message` | `messages` | `role ∈ user/assistant`；`citations` JSONB；`session_id` 级联删除 |

关系：`Mentor.review_records`（1–N）、`Mentor.embedding`（1–1）、`ChatSession.messages`（1–N）。

## 5. 业务查询写法（现阶段的正确姿势）

> 本节所有写法都已在 `python -m app.db.selfcheck` 或验收脚本中跑通；下一任务把它们包成 §10 的 repository 方法。

### 5.1 按 id 查询（公开口径）

```python
from sqlalchemy import select
from app.db.models import Mentor

stmt = select(Mentor).where(Mentor.id == 12, Mentor.status == "approved")
mentor = (await session.execute(stmt)).scalar_one_or_none()   # None → 返回 404
```

必须是 `id` + `status` 双条件：`pending/rejected/withdrawn` 对公众一律 404，不泄露存在性（`api.md` §1.3）。

### 5.2 公开列表 + 筛选 + 分页

不同维度取交集、同维度多值取并集（对齐 `api.md` §1.2）：

```python
from sqlalchemy import func, select

stmt = select(Mentor).where(Mentor.status == "approved")
if college:                                            # 包含匹配
    stmt = stmt.where(Mentor.college.ilike(f"%{college}%"))
if directions:                                         # 同维度并集：数组重叠 &&
    stmt = stmt.where(Mentor.research_directions.overlap(directions))
if tags:
    stmt = stmt.where(Mentor.tags.overlap(tags))

total = (await session.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
rows = (await session.execute(
    stmt.order_by(Mentor.id).limit(page_size).offset((page - 1) * page_size)
)).scalars().all()
```

### 5.3 未审核条目（待审列表 / 审核视角详情）

```python
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from app.db.models import Mentor

# 待审列表：只返回 pending，按 created_at 升序
pendings = (await session.execute(
    select(Mentor).where(Mentor.status == "pending")
    .order_by(Mentor.created_at).limit(page_size).offset((page - 1) * page_size)
)).scalars().all()

# 审核视角详情：任意状态 + 历次审核记录（异步下必须 selectinload）
mentor = (await session.execute(
    select(Mentor).where(Mentor.id == mid).options(selectinload(Mentor.review_records))
)).scalar_one_or_none()
records = mentor.review_records        # 已按 id 升序
```

> 异步会话**不能懒加载关系**，直接访问 `mentor.review_records` 会抛 `MissingGreenlet`，必须 `selectinload`。

### 5.4 提交新条目（`mentors` + `review_records` 同事务）

```python
from app.db.models import Mentor, ReviewRecord

async with session_scope() as session:
    mentor = Mentor(                    # status 默认 pending、created_by 默认 anonymous
        name="示例导师", title="副教授", college="信息科学技术学院",
        research_directions=["人工智能"], topics=["检索增强生成"],
        description="客观信息", papers=[], tags=["NLP"],
    )
    session.add(mentor)
    await session.flush()               # 取回自增 id
    session.add(ReviewRecord(mentor_id=mentor.id, decision="submit",
                             previous_status=None, new_status="pending"))
    # 退出即 commit：两表要么都成功，要么都回滚
```

### 5.5 审核流转（幂等 + 并发 + 向量联动）

```python
from sqlalchemy import update
from app.db.models import Mentor

res = await session.execute(
    update(Mentor).where(Mentor.id == mid, Mentor.status == "pending")
    .values(status="approved", embedding_status="pending")
    .returning(Mentor.id)
)
if res.scalar_one_or_none() is None:
    current = await session.get(Mentor, mid)
    # current.status == "approved" → 200（幂等：不写记录、不重复写向量）
    # 其他状态 → 409，并在 data.status 回带当前状态
```

状态机与副作用：

| 动作 | 状态迁移 | 额外副作用 |
|---|---|---|
| `submit` | — → `pending` | 追加 `review_records(decision='submit')` |
| `approve` | `pending` → `approved` | 置 `embedding_status='pending'`，随后写向量 → `ready` / `failed` |
| `reject` | `pending` → `rejected` | 必须带 `reason`；若曾有向量则删除 |
| `withdraw` | `approved` → `withdrawn` | `embedding_status='not_applicable'`，删 `mentor_embeddings` 行 |
| `restore` | `withdrawn` → `pending` | 不自动发布，需重新 approve |

**审核结论与向量写入分两次事务**（embedding 失败不回滚审核结论）：

```python
from app.data.vector_store import get_vector_store
from app.services.embedding import (MENTOR_EMBEDDING_FIELDS, EmbeddingError,
                                    build_mentor_text, get_embedding_provider)

# 事务 A：状态 + 审核记录（已提交）
async with session_scope() as session:
    ...  # 见上面的 update / insert

# 事务 B：尽力而为写向量
try:
    async with session_scope() as session:
        mentor = await session.get(Mentor, mid)
        provider = get_embedding_provider()
        if not provider.available:                      # 未配置 → 保持 not_applicable
            mentor.embedding_status = "not_applicable"
        else:
            vec = await provider.embed_query(build_mentor_text(mentor))
            store = await get_vector_store(session)      # 复用同一事务
            await store.upsert(mid, vec, provider.model, MENTOR_EMBEDDING_FIELDS)
            mentor.embedding_status = "ready"
except EmbeddingError:
    async with session_scope() as session:              # 单独事务记失败
        (await session.get(Mentor, mid)).embedding_status = "failed"
```

### 5.6 会话与消息

```python
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, func, select, text, update

from app.core.config import settings
from app.db.models import ChatSession, Message

# 新建：session_id 由库端 gen_random_uuid() 生成，flush 后可读回
async with session_scope() as session:
    chat = ChatSession(expires_at=datetime.now(timezone.utc)
                       + timedelta(days=settings.SESSION_TTL_DAYS))
    session.add(chat)
    await session.flush()
    sid = chat.session_id

# 续期 + 有效期校验：无返回行 = 过期或不存在 → /api/chat 返回 410
ok = (await session.execute(
    update(ChatSession)
    .where(ChatSession.session_id == sid, ChatSession.expires_at > func.now())
    .values(last_active_at=func.now(),
            expires_at=func.now() + text("interval '7 days'"))
    .returning(ChatSession.session_id)
)).scalar_one_or_none()

# 追加消息（assistant 消息带 citations 出处）
session.add(Message(session_id=sid, role="user", content="问题", citations=[]))
session.add(Message(session_id=sid, role="assistant", content="回答",
                    citations=[{"mentor_id": 5, "reason": "研究机器人操作"}]))

# 读取多轮上下文
msgs = (await session.execute(
    select(Message).where(Message.session_id == sid).order_by(Message.id)
)).scalars().all()

# 惰性清理（messages 级联删除）
await session.execute(delete(ChatSession).where(ChatSession.expires_at < func.now()))
```

## 6. 向量存取

```python
from app.data.vector_store import get_vector_store
from app.services.embedding import build_mentor_text, get_embedding_provider

# 1) 写入 / 覆盖（ON CONFLICT (mentor_id) DO UPDATE）
async with session_scope() as session:
    store = await get_vector_store(session)     # 传 session → 复用调用方事务
    await store.upsert(mentor_id=5, vector=vec, model=provider.model,
                       source_fields=["research_directions", "topics"])

# 2) 相似检索：SQL 内已 JOIN mentors 且只取 approved，按余弦距离升序
async with session_scope() as session:
    store = await get_vector_store(session)
    hits = await store.search(query_vector, top_k=10)      # 召回 K=10，展示 3 由上层决定
    for h in hits:
        print(h.mentor_id, round(h.distance, 4), h.mentor.name)

# 3) 删除 / 计数（withdraw、reject 时用）
await store.delete(mentor_id=5)
print(await store.count())

# 4) 内存回退（数据库不可用时保证链路不断，接口一致）
store = await get_vector_store()                        # 自动探测 DB，不可用则内存
store = await get_vector_store(force_memory=True)       # 强制内存
hits = await store.search(vec, top_k=3, allowed_ids=[1, 5, 6])   # 内存版需传白名单
await store.aclose()                                    # 自建的 store 用完关闭
```

| 方法 | 关键点 |
|---|---|
| `get_vector_store(session=None, force_memory=False)` | 传 `session` 复用事务；不传则自建（用完 `aclose()`） |
| `PgVectorStore.upsert(mentor_id, vector, model, source_fields)` | 向量维度必须等于 `EMBEDDING_DIM`，否则 `ValueError` |
| `PgVectorStore.search(query_vector, top_k=10)` | 返回 `VectorHit(mentor_id, distance, mentor)`；`distance` 越小越相似 |
| `PgVectorStore.delete(mentor_id)` / `count()` | 删除幂等；计数用于证据与巡检 |
| `InMemoryVectorStore.search(..., allowed_ids=[...])` | 无 SQL 可 JOIN，需调用方传已发布条目 id |

## 7. Embedding

```python
from app.services.embedding import (MENTOR_EMBEDDING_FIELDS, EmbeddingError,
                                    build_mentor_text, get_embedding_provider,
                                    reset_embedding_provider)

provider = get_embedding_provider()
provider.name        # openai / mock / none
provider.model       # 如 qwen3.7-text-embedding-flash
provider.dim         # 1024
provider.available   # False：未配置 → 上层降级关键词检索，不要调 embed_*

vectors = await provider.embed_documents(["文本1", "文本2"])   # 按 EMBEDDING_BATCH_SIZE 自动分批
vector = await provider.embed_query("检索问题")
await provider.aclose()                                        # 释放 httpx 连接

text = build_mentor_text(mentor)     # 研究方向→课题→标签→简介→论文标题
reset_embedding_provider()           # 运行期改配置后重建单例
```

- `EMBEDDING_PROVIDER=openai`：OpenAI 兼容 `/embeddings`，需 `EMBEDDING_API_BASE/MODEL/KEY`；
- `mock`：本地确定性向量，**仅供离线冒烟/验收**，不代表语义质量；
- `none`：显式关闭，等同未配置；
- 返回维度与 `EMBEDDING_DIM` 不一致直接抛 `EmbeddingError`，避免写坏 `vector(1024)`。

## 8. CLI（运维与验收）

| 命令（在 `backend/` 下执行） | 作用 |
|---|---|
| `python -m alembic upgrade head` / `downgrade base` / `current` | 建表 / 回滚 / 查版本 |
| `python -m app.db.seed [--skip-embedding]` | 幂等导入 13 位导师（+向量）+ `setval` |
| `python -m app.db.preflight [--check-embedding] [--pg-prefix …] [--pgdata …] [--pgport …] [--out f]` | 16 项预检，`--out` 写证据 |
| `python -m app.db.selfcheck [--query "…"] [--out f]` | 表行数/序列/检索 TOP-3/会话链路/提交事务 |

## 9. 踩坑清单

1. **异步不能懒加载**：访问 `mentor.review_records` / `chat.messages` 前必须 `selectinload`；
2. **写入必须显式 commit**（`get_db_session` 不提交）；批量用 `session_scope()`；
3. **公开查询永远带 `status='approved'`**；向量检索也必须在 SQL 里过滤（`PgVectorStore.search` 已内置）；
4. `updated_at` 由数据库触发器维护，ORM 不设 `onupdate`；
5. `mentor_embeddings.embedding` 与 `EMBEDDING_DIM` 强绑定，换维度必须新增迁移；
6. 自建 `PgVectorStore` 用完要 `aclose()`；`InMemoryVectorStore` 进程重启即失效；
7. 审核结论与向量写入分事务，`EmbeddingError` 只能影响 `embedding_status`；
8. `alembic.ini` 必须纯 ASCII（alembic 用系统 locale 读文件），迁移引擎复用 `app.db.session.get_engine()`。

## 10. 待补的 repository 接口（接线清单）

下一任务把 §5 的写法封装成 `backend/app/db/repository/*.py`，建议签名：

```text
list_mentors(page, page_size, college, directions, tags) -> (items, total)
get_public_mentor(mentor_id) -> Mentor | None          # approved 才返回，其余 None
list_pending(page, page_size) -> (items, total)
get_review_detail(mentor_id) -> (mentor, records)
submit_mentor(payload) -> mentor_id                    # mentors + submit 记录同事务
approve(mentor_id) / reject(id, reason) / withdraw(id, reason) / restore(id)
reindex_mentor(mentor_id) -> "ready" | "failed"        # 发布后写向量
search_similar(query_vector, top_k=10) -> list[VectorHit]
create_session() / touch_session(sid) / append_message(sid, role, content, citations)
load_context(sid, max_turns) -> list[Message]
prune_expired_sessions()
```

对应接口见 `docs/spec/api.md` §1–§3 与附录 A。

## 11. 变更记录

| 版本 | 日期 | 变更 |
|---|---|---|
| v1.0 | 2026-11-01 | 新建：整理 P2-02 数据层已实现方法的使用方式、业务查询范式、向量/embedding 用法与踩坑清单 |
