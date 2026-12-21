# SE-project 后端

面向本科生的科研方向与导师规划选择平台 - 后端服务（FastAPI）。

## 技术栈

- **框架**：FastAPI
- **数据模型**：Pydantic v2（请求/响应）、SQLAlchemy 2.0 ORM（落库）
- **数据库**：PostgreSQL 16 + pgvector（驱动 `asyncpg`，迁移 `Alembic`）
- **配置**：python-dotenv（进程环境变量 > `backend/.env`）
- **检索（当前阶段）**：`KeywordRetriever`（内存示例数据）
- **检索（数据层已就绪，待接线）**：`app/data/vector_store.py`（pgvector 余弦检索）
- **生成**：LLMGenerator（默认 DeepSeek V4.1 Flash；无 key 时降级 MockGenerator）

## 项目结构

```text
backend/
├── app/
│   ├── main.py               # FastAPI 入口
│   ├── dependencies.py       # 依赖注入
│   ├── core/
│   │   ├── config.py         # 环境变量配置（含 .env 加载、DB/embedding 配置）
│   │   └── errors.py         # 统一信封与异常处理
│   ├── routers/              # health / mentors / chat / review / auth
│   ├── models/               # Pydantic 模型（mentor / submission / chat_interaction 公共校验）
│   ├── services/
│   │   ├── retriever.py      # 检索层（pgvector + 关键词降级）
│   │   ├── indexer.py        # 单条 / 批量向量索引构建 CLI
│   │   ├── generator.py      # 生成层
│   │   └── embedding.py      # embedding provider（配置驱动，可降级）
│   ├── data/
│   │   ├── directions.py     # 14 个标准研究方向枚举
│   │   ├── mentor_repository.py # 导师与审核共享异步仓储
│   │   ├── seed_data.py      # 13 位虚构导师（种子源）
│   │   └── vector_store.py   # pgvector 向量存取（含内存回退）
│   └── db/                   # 数据层：唯一连接入口
│       ├── base.py           # 声明基类 + 约束命名规则
│       ├── models.py         # 业务五表 + 认证五表 ORM 模型（含 messages.interaction）
│       ├── session.py        # 引擎 / 会话 / 事务边界
│       ├── health.py         # 连接与结构探测
│       ├── seed.py           # 种子导入（幂等）
│       ├── import_batch.py   # 受控真实导师批次导入 / 状态核对 / 回滚 CLI
│       ├── preflight.py      # 目标机预检 CLI
│       └── selfcheck.py      # 数据层自检 CLI
├── data/
│   └── batches/              # 已定稿受控导师批次清单（如 p4-l1-20261125/manifest.json）
├── migrations/               # Alembic（env.py + versions/，当前 head 20261214_0006）
├── alembic.ini               # 纯 ASCII；连接串由 migrations/env.py 注入
├── requirements.txt
├── .env.example
└── .env                      # 本机配置，不入库
```

## 数据库模块（`app/db`）简介

- 职责：用 SQLAlchemy 2.0 + asyncpg 访问 PostgreSQL 16 + pgvector，落地 `mentors`、`review_records`、`mentor_embeddings`、`sessions`、`messages` 五张表（DDL 来源 `docs/spec/database_schema.md`；第三阶段认证五表见该文件 §7）；
- **只有一个连接入口**：其他模块一律从 `app/db/session.py` 取会话，不得自行 `create_engine`；
- 表结构/约束/索引/事务约定见 `docs/spec/ORM.md`；**方法与用法见 `docs/spec/db_usage.md`**；架构位置见 `docs/spec/backend_architecture.md` §7；
- 数据层**已接入路由**：`routers/` 默认走数据库（`USE_SEED_DATA=false`）；显式设 `USE_SEED_DATA=true` 时，浏览接口回退内存示例数据（仅无库演示）。

### 会话获取方式与最小查询示例

```python
import asyncio

from sqlalchemy import select

from app.db.models import Mentor
from app.db.session import dispose_engine, session_scope


async def main() -> None:
    # session_scope：脚本/服务层事务边界（正常提交、异常回滚）
    async with session_scope() as session:
        stmt = select(Mentor).where(Mentor.status == "approved").limit(3)
        for mentor in (await session.execute(stmt)).scalars():
            print(mentor.id, mentor.name, mentor.college)
    await dispose_engine()


asyncio.run(main())
```

FastAPI 路由用依赖注入（**不自动提交**，写操作请显式 `await session.commit()`）：

```python
from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db_session


async def handler(session: AsyncSession = Depends(get_db_session)):
    ...
```

> 依赖里的 `yield` 清理发生在响应生成之后；若在依赖退出时统一提交，会出现“响应已发出、事务才提交”的竞态，因此提交点放在业务层。

## 快速启动

### A. 只跑接口（不接数据库）

```bash
cd backend
pip install -r requirements.txt
copy .env.example .env          # Linux/macOS：cp .env.example .env
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

接口用 `app/data/seed_data.py` 的内存示例数据，便于第一阶段演示。

### B. 接入 PostgreSQL + pgvector（数据层）

前置：已有 PostgreSQL 16 + pgvector（目标机用 `scripts/bootstrap_pg.sh`；本地也可用 Docker `pgvector/pgvector:pg16`）。

```bash
cd backend

# 0) 依赖
pip install -r requirements.txt

# 1) 配置：复制示例后只改本机值（.env 不入库）
cp .env.example .env
#   DATABASE_URL=postgresql+asyncpg://<用户>@127.0.0.1:<端口>/mentor_db

# 2) 空库 -> 建表（迁移链至 20261214_0006）
python -m alembic upgrade head
python -m alembic current            # 期望：20261214_0006 (head)

# 3) 导入 13 位虚构导师（幂等，可重复执行）
python -m app.db.seed

# 4) 预检 + 自检（见“简易验收”）
python -m app.db.preflight
python -m app.db.selfcheck

# 5) 启动
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

回滚（清空表结构，保留 `vector` 扩展）：`python -m alembic downgrade base`。

> 迁移与运行时共用 `app/db/session.py` 的引擎，连接超时等参数取 `DB_CONNECT_TIMEOUT_SECONDS`；连不上时 `alembic` 会直接给出排查提示（端口占用 / 未启动 / 连接串不符），而不是裸栈。

> **建表入口唯一**：以 Alembic 迁移为准；`sql/001_phase2.sql` 仅作人工核对表结构的对照文本，不保证与迁移同步，禁止用于实际建库。

### 种子导入的重复执行

`python -m app.db.seed` 按**固定主键 `id = 1..13`** 做 `INSERT ... ON CONFLICT (id) DO UPDATE`：

- 可反复执行：只刷新字段，不产生重复条目，不改动既有审核记录；
- 导入后自动 `setval` 同步 `mentors_id_seq`（否则后续 `POST /api/mentors` 会主键冲突）；
- 只导数据不生成向量：`python -m app.db.seed --skip-embedding`。

### 受控真实导师批次导入、隔离与回滚（P4-L1）

定稿批次清单已随仓库归档在 `backend/data/batches/p4-l1-20261125/manifest.json`（无需重跑爬虫即可直接校验、导入和测试；全链路文件格式、展示说明与从零重建步骤见 `docs/spec/phase4/mentor_batch_guide.md`）。该入口通过 `python -m app.db.import_batch` 入库，遵循零 DDL 变更约定（详见 `docs/spec/adr/0001-zero-ddl-controlled-batch-import.md`），使用 `mentors.created_by = 'batch:<batch_id>'` 与虚构种子（`seed`）及用户提交（`user:<UUID>`）严格隔离，并同步维护 `review_records` 审计链与 `mentor_embeddings` 向量索引：

```bash
cd backend

# 1) 离线预校验清单（不连数据库、不调模型，检查必填项、14 个标准方向枚举、链接格式与批次内去重）
python -m app.db.import_batch import \
  --manifest data/batches/p4-l1-20261125/manifest.json \
  --dry-run --offline

# 2) 在线预演（检查与库内既有记录冲突，回滚不落库）
python -m app.db.import_batch import \
  --manifest data/batches/p4-l1-20261125/manifest.json \
  --withdraw-seed --dry-run

# 3) 正式导入首批真实导师（默认 --mode approved 直导发布态 + 隔离 13 条虚构种子 + 生成向量索引）
#    - 本地联调若未配置外部 Embedding Key，可在命令前加 EMBEDDING_PROVIDER=mock（或 none）
#    - 使用阿里云百炼 text-embedding-v3（1024 维）时建议设置 EMBEDDING_BATCH_SIZE=10
python -m app.db.import_batch import \
  --manifest data/batches/p4-l1-20261125/manifest.json \
  --batch-id p4-l1-20261125 \
  --withdraw-seed \
  --ledger-out /tmp/p4-l1-import-ledger.json

#    可选：以待审模式（--mode pending）导入候选供 /api/review 管理后台联调
#    python -m app.db.import_batch import --manifest <path> --batch-id <id> --mode pending

# 4) 按来源分组核对 mentors 状态与 mentor_embeddings 向量计数
python -m app.db.import_batch status
python -m app.db.import_batch status --batch-id p4-l1-20261125 --json

# 5) 按批次回滚（级联清理该批次的 mentors / review_records / mentor_embeddings，可选恢复虚构种子）
python -m app.db.import_batch rollback \
  --batch-id p4-l1-20261125 \
  --restore-seed \
  --ledger-out /tmp/p4-l1-rollback-ledger.json
```

特点：
- **幂等重跑**：同一 `batch_id` 重复执行 `import` 按 `source_url` / `(name, college)` 原地更新，不重复插入条目或审核记录，且仅对文本发生变更或索引未就绪的条目重算向量；
- **行级容错与对账**：清单中若含格式异常行或跨批次重复行，单行记入对账账本 `failures`，其余合法条目正常入库；
- **事务分离**：业务入库与外部 embedding 调用分属独立事务，向量接口异常只置 `embedding_status='failed'`，绝不回滚已导入的导师数据，可通过重跑 `import` 或 `python -m app.services.indexer` 补建。

### embedding 已配置 / 未配置时的初始化步骤

| 场景 | 配置 | 初始化步骤 | 结果 |
|---|---|---|---|
| **已配置** | `EMBEDDING_PROVIDER=openai` + `EMBEDDING_API_BASE`/`MODEL`/`API_KEY`/`EMBEDDING_DIM=1024` | 迁移 → `python -m app.db.seed`（批量生成向量）→ `preflight --check-embedding` | 13 条 `mentor_embeddings`，`embedding_status='ready'` |
| **未配置** | `EMBEDDING_PROVIDER=none`（或 key 留空） | 迁移 → `python -m app.db.seed`（打印 INFO，跳过向量） | 无向量，`embedding_status='not_applicable'`，RAG 走关键词降级 |
| **离线冒烟** | `EMBEDDING_PROVIDER=mock` | 同上 | 写入确定性向量，仅验证链路，不代表语义质量 |
| **调用失败** | 已配置但接口报错 | 同上 | `embedding_status='failed'`，不回滚数据，重跑 seed 可重试 |

## 配置项速查

### 数据库

| 变量 | 默认 | 说明 |
|---|---|---|
| `DATABASE_URL` | `postgresql+asyncpg://user:password@localhost:5432/mentor_db` | 唯一连接串；驱动固定 `asyncpg` |
| `DB_ECHO` | `false` | 打印 SQL（排错用） |
| `DB_POOL_SIZE` / `DB_MAX_OVERFLOW` | `5` / `5` | 连接池 |
| `DB_POOL_RECYCLE_SECONDS` | `1800` | 连接回收 |
| `DB_CONNECT_TIMEOUT_SECONDS` | `10` | 建连超时 |
| `SESSION_TTL_DAYS` | `7` | `sessions.expires_at` 的 TTL |

### Embedding

| 变量 | 默认 | 说明 |
|---|---|---|
| `EMBEDDING_PROVIDER` | `openai` | `openai` / `mock` / `none`（none 视为未配置） |
| `EMBEDDING_DIM` | `1024` | 必须与库中 `vector(1024)` 一致，预检会比对 |
| `EMBEDDING_API_BASE` / `EMBEDDING_MODEL` / `EMBEDDING_API_KEY` | 空 | OpenAI 兼容 `/embeddings`；key 只在本机 `.env` |
| `EMBEDDING_BATCH_SIZE` / `EMBEDDING_TIMEOUT_SECONDS` / `EMBEDDING_MAX_RETRIES` | `16` / `30` / `2` | 批大小、超时与重试 |

## 目标机 PostgreSQL / pgvector 预检与 bootstrap 核验

目标环境：阿里云 PAI-DSW 非特权容器（Ubuntu 24.04 x86_64，无 Docker、无 sudo）。首次部署执行：

```bash
bash scripts/bootstrap_pg.sh      # 用户态编译 PostgreSQL 16 + pgvector，端口 55432，建库 mentor_db
# 默认从阿里云镜像下载源码；可覆盖：
# PG_SOURCE_URL='https://.../postgresql-16.4.tar.bz2' bash scripts/bootstrap_pg.sh
```

脚本会打印 `SELECT version();`、`CREATE EXTENSION vector`、`SELECT '[1,2,3]'::vector;` 的结果，并给出
`DATABASE_URL=postgresql+asyncpg://<登录用户>@127.0.0.1:55432/mentor_db`。

### 用预检脚本核验（推荐，一条命令）

```bash
cd backend
python -m app.db.preflight \
  --pg-prefix "$HOME/pgsql" --pgdata "$HOME/pgdata" --pgport 55432 \
  --check-embedding \
  --out ../docs/process/phase2/evidence/database/preflight-$(date +%F).txt
```

检查项与判定：

| 检查项 | 通过标准 |
|---|---|
| 数据库连接 | 打印 `PostgreSQL 16.x ...` |
| pgvector 扩展 | `extversion=0.8.x` |
| vector 类型 | `SELECT '[1,2,3]'::vector` 返回 `[1,2,3]` |
| 5 张表 | 均存在（含行数） |
| 8 个索引 | 含 `idx_mentor_embeddings_hnsw` |
| 向量维度 | `vector(1024)` = `EMBEDDING_DIM` |
| Alembic 版本 | `current == head` |
| mentors.id 序列 | `last_value >= max(id)` |
| bootstrap 产物 | 找到 `$HOME/pgsql/bin/postgres`、`$HOME/pgdata/PG_VERSION`、`vector*.so` |
| embedding provider | `--check-embedding` 时真调一次，返回 1024 维 |

退出码：`0` 无 FAIL；`1` 有 FAIL。`WARN`/`SKIP` 不影响退出码（例如非目标机上 bootstrap 项会 SKIP）。

## 简易验收（数据层）

```bash
cd backend
python -m app.db.preflight --check-embedding              # 结构 / 配置 / 连通性
python -m app.db.selfcheck --query "机器人操作与强化学习"   # 链路自检
```

`selfcheck` 覆盖：5 表行数 → 主键序列 → 向量检索 TOP-3（只含 `approved`）→ 会话写入/TTL/清理 → 提交事务（`mentors` + `review_records` 同事务、级联删除还原）；临时数据执行后自动清理，不改动种子数据。

- 完整复跑步骤与期望输出：`docs/process/phase2/2026-11-01-p2-02-db-acceptance.md`
- 复跑证据（只增不改）：`docs/process/phase2/evidence/database/`

## 交接启动方法（目标机）

```bash
# 1) 数据库（容器重启后 pgdata 可能丢失，需重跑 bootstrap + 迁移 + 种子）
bash scripts/bootstrap_pg.sh
$HOME/pgsql/bin/pg_ctl -D $HOME/pgdata -l $HOME/pgdata/postgres.log -o "-p 55432 -k $HOME/pgsql-run" start

# 2) 后端（容器无 systemd，用 nohup 或 tmux 常驻）
cd backend
python -m alembic upgrade head
python -m app.db.seed
python -m app.db.preflight --out ../docs/process/phase2/evidence/database/preflight-$(date +%F).txt
nohup python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 > ../server.log 2>&1 &

# 3) 冒烟
curl -s http://127.0.0.1:8000/test/hello
```

### 连接参数名（交接清单）

| 参数 | 值 | 来源 |
|---|---|---|
| 主机 | `127.0.0.1` | `bootstrap_pg.sh` 仅监听回环 |
| 端口 | `55432` | `PGPORT`（脚本默认） |
| 数据库 | `mentor_db` | `DB_NAME`（脚本默认） |
| 用户 | 容器登录用户（`id -un`） | 脚本按登录用户建库，本地 `trust` 认证 |
| 密码 | 无（`initdb --auth=trust`） | 仅本地课程演示 |
| 驱动 / DSN | `asyncpg` / `postgresql+asyncpg://<用户>@127.0.0.1:55432/mentor_db` | `DATABASE_URL` |
| 向量维度 | `1024`（`vector(1024)`） | `EMBEDDING_DIM` |
| 迁移版本 | `20261101_0001` | `alembic current` |
| 安装目录 / 数据目录 | `$HOME/pgsql` / `$HOME/pgdata` | `PG_PREFIX` / `PGDATA` |

> 密钥类配置（`EMBEDDING_API_KEY`、`ADMIN_TOKEN`）只在目标机 `backend/.env` 配置，仓库只保留 `.env.example`。

## 前端静态产物挂载（部署）

设置 `FRONTEND_DIST_DIR` 指向 `frontend/dist`，FastAPI 会在同一进程内伺服页面与 `/api`：

```bash
cd frontend && npm ci && npm run build
cd ../backend
export FRONTEND_DIST_DIR=/path/to/SE-project/frontend/dist
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

- 未设置 `FRONTEND_DIST_DIR`：保持纯 API 模式，`/` 返回 JSON。
- 设置且目录存在：`/`、`/mentors/:id`、`/submit` 回退 `index.html`；`/api`、`/docs`、`/test` 仍走原路由，不被静态回退截获。
- 产物目录只读；不要把 `.env`、密钥或数据库文件放进 `dist/`。

## API 端点（当前）

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/health` | 运维探活：数据库可用返回 200 信封；不可用返回 503 |
| GET | `/test/hello` | 课程 demo 心跳（唯一不套信封的接口） |
| GET | `/api/mentors` | 列出 approved 导师（数据库模式） |
| GET | `/api/mentors/{id}` | 导师详情 |
| POST | `/api/chat` | AI 对话（会话 + RAG 管线已接入，见下文） |
| GET | `/docs` | Swagger 交互文档 |

```bash
curl http://localhost:8000/test/hello
curl -X POST http://127.0.0.1:8000/api/chat -H "Content-Type: application/json" \
     -d '{"message":"帮我推荐一位 NLP 方向的导师"}'
```

## `POST /api/chat` 联调（当前状态）

- **会话**：首次不传（或传空）`session_id`，后端签发；之后原样回传；未知/非法/过期 → **410**；
- **上下文**：服务端维护最近 `CONTEXT_MAX_TURNS=10` 轮且 ≤ `CONTEXT_MAX_TOKENS=4000`（先到者为准，至少保留最新 1 轮）；
- **回复编排**（`app/routers/chat.py`，JSON/SSE 共用）：频控 → 会话/上下文 → 回复决策（`reply_decision`：`mentor_search` / `general_reply` / `clarify`）→（仅导师检索）向量召回（`RAG_RECALL_K=10`）→ LLM 重排（展示 `RAG_RETURN_K=3`）→ 三路径生成 → 落库；`references` 含 `mentor_id/mentor_name/field/snippet/url/reason`，逐条复核 `status='approved'`，非 approved 条目不引用；
- **降级**（响应结构不变，见 RAG 计划 §5）：embedding 未配置/失败/索引为空 → 关键词检索；重排失败 → 距离/匹配度排序 + 模板 `reason`；通用/澄清生成失败 → 固定文案；导师生成失败 → Mock 拼装；检索无结果 → 资料不足说明 + 通用/澄清建议（`no_relevant_info=true`，不编造）；决策失败（LLM 已配置）→ 503 信封，不回退原始 RAG；
- **频控**：按 IP 单进程 `CHAT_RATE_LIMIT_PER_MINUTE=60`（`<=0` 关闭）→ 超限 **429**；
- **需要数据库**：`DATABASE_URL` 不可用 → **503**（不静默返回空答案）；
- **引导附加数据（#128 数据层）**：`messages.interaction` JSONB（默认 `{}`）与 `app/models/chat_interaction.py` 公共校验已落地；`conversation.append_message(..., *, interaction=None)`、`load_guidance_state()`、`get_session_messages()` 的 `HistoryMessage` 新字段已可用，HTTP 字段组装由 #129 接入；契约见 `docs/spec/api.md` §3.3，样例见 `docs/spec/phase4/chat_guidance_examples.json`；
- 方案与事务提交点：`docs/spec/phase2/conversation_and_chat_backend_1.md`。

```bash
curl -s -X POST http://127.0.0.1:8000/api/chat -H "Content-Type: application/json" \
     -d '{"message":"我想做体系结构方向的研究"}'
# 未配置 LLM/embedding（全降级）示例：
# → {"code":0,"message":"ok","data":{"session_id":"<uuid>","reply":"针对您的问题「我想做体系结构方向的研究」……",
#     "references":[{"mentor_id":12,"mentor_name":"秦朗","field":"tags","snippet":"标签：体系结构、硬件加速、存算一体",
#                    "url":"/mentors/12","reason":"检索词命中字段：tags"}],"no_relevant_info":false}}
# 无结果时：reply="知识库中暂无相关信息"、references=[]、no_relevant_info=true
```

## 测试（pytest）

测试默认连接**独立测试库**：优先 `TEST_DATABASE_URL`；未设置时把 `DATABASE_URL` 的库名加上 `_test`（如 `mentor_db` → `mentor_db_test`）。首次运行会自动创建测试库并执行 `alembic upgrade head`，不会使用开发/演示库。

```bash
cd backend
export DATABASE_URL='postgresql+asyncpg://group6@127.0.0.1:55432/mentor_db'
export EMBEDDING_PROVIDER=mock   # 向量相关用例不调用外部服务
python -m pytest tests -q        # 测试库不可用时相关用例自动 skip
```

如需显式指定测试库：

```bash
export TEST_DATABASE_URL='postgresql+asyncpg://group6@127.0.0.1:55432/mentor_db_test'
python -m pytest tests -q
```

> 不要把 `TEST_DATABASE_URL` 指向开发/演示库；测试会写入并保留部分联调数据。

| 文件 | 覆盖 |
|---|---|
| `tests/test_conversation_context.py` | 上下文截断：10 轮上限、token 上限、至少保留最新 1 轮、孤立 assistant 丢弃、默认值取配置 |
| `tests/test_chat_api.py` | 会话创建与多轮复用、410（未知/非法/过期）、400（空白/超长）、422、429（含可关闭）、503 |
| `tests/test_rag_services.py` | RAG 服务单元测试（不依赖 DB/外网）：LLM JSON 解析、总结/重排各层降级、编造 mentor_id 丢弃、无结果链路、references 形状、全降级链路 |
| `tests/test_session_cleanup.py` | 过期会话清理：过期会话与消息被删除、活跃会话保留 |
| `tests/test_chat_interaction.py` | #128 对话引导公共校验、公共样例、消息附加数据读写与最新引导状态读取 |
| `tests/test_chat_interaction_migration.py` | #128 `messages.interaction` 临时 schema 升级/回退/再升级与旧消息兼容、单 head |

> 测试需要真实 PostgreSQL（pgvector/JSONB 无法用 sqlite 替代）；断言通过 `client.portal.call(...)` 与请求共用同一个事件循环。

## F1/F4 验收复跑（#40）

在已迁移、已导入种子的测试库上运行：

```bash
cd backend
export DATABASE_URL='postgresql+asyncpg://group6@127.0.0.1:55432/mentor_db_test'
export EMBEDDING_PROVIDER=none
python -m app.db.seed --skip-embedding   # 仅在空库/首次运行时
python scripts/acceptance_phase2.py
```

覆盖 F4 提交→待审→通过→公开→下架→恢复→驳回，以及 F1 多轮、无结果、410。
未配置 LLM 时多轮指代消解会降级为原始问题，脚本会给出 warning；真实多轮语义需配置
`LLM_*` 后复跑。

## 常见问题

| 现象 | 原因与处理 |
|---|---|
| `alembic` 报 `UnicodeDecodeError: 'gbk' codec ...` | `alembic.ini` 必须纯 ASCII（alembic 用系统 locale 读该文件） |
| `python -m alembic upgrade head` 报 **TimeoutError / 长时间卡住后超时** | 端口被**非 PostgreSQL 程序**占用：那种进程会“接受 TCP 但不回握手”，连接一直挂到超时。排查：`Get-NetTCPConnection -State Listen -LocalPort <端口> \| Select-Object OwningProcess` → `Get-Process -Id <PID>`（Linux：`ss -ltnp \| grep <端口>`）。本机已遇到：安全客户端 `isecspdaemon` 占用 55432，应改用 55433/55434 等空闲端口并在 `.env` 同步 `DATABASE_URL` |
| preflight 报表缺失 | 未执行 `python -m alembic upgrade head` |
| preflight 报向量维度不一致 | `EMBEDDING_DIM` 与库中 `vector(...)` 不符；换维度需新增迁移 |
| 插入导师主键冲突 | 种子用固定 id，未重跑 `python -m app.db.seed`（其内置 `setval`） |
| 连接被拒（`WinError 1225` / `ConnectionRefused`） | 端口无人监听：PostgreSQL 未启动或端口不符，检查 `pg_ctl status`、`docker ps` 与 `DATABASE_URL` |
| seed 打印 `embedding 未配置` | 正常降级：条目 `not_applicable`，RAG 走关键词检索 |


## Local integration branch

Combines `feature/backend_rag` (including conversation and database migrations) with
`feature/mentor-library-api` for issue #30 HTTP/database integration tests.
Mentor, review and chat endpoints all use the existing asynchronous database-session
entry point and the same database. Apply Alembic migrations only; do not also execute
the standalone mentor SQL DDL. Approval uses the shared embedding provider and index
service; publication is committed first and stale index results are discarded after
checking the current row's status and publication version under a lock.

Run `python -m pytest tests` with an isolated, migrated PostgreSQL/pgvector database.
The mentor state matrix uses public HTTP APIs and real transactions; delayed external
embedding/model HTTP fixtures test concurrent withdrawal and republication. Real model
credentials are not required for the public-layer integration check; generated replies
and deterministic vectors must be identified as simulated.
