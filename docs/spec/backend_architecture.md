# 后端架构说明

> 版本：v0.6（2026-10-30：部署环境改为 PAI-DSW x86_64 非特权容器，确定用户态源码编译 PostgreSQL 16 + pgvector；补审核/会话/embedding 模块；Top-K 改为召回 10/展示 3；2026-10-29 组内确认 embedding 1024 维 + OpenAI 兼容、频控用内存计数）；2026-11-01 追加 §7、2026-11-14 追加 §8、2026-11-22 追加 §9（会话历史读取，P4-10），均未改版本号，待评审
> 历史：v0.5（2026-10-29 更新遗留项）；v0.4（2026-10-28 数据库选型结论）；v0.3（第二阶段 RAG 细化）；v0.2（第一阶段选型结论）。
> 2026-11-01 追加：§2 目录树按落地文件补齐 `app/db/` 与 `migrations/`，新增 §7「数据层实现」。**仅记录实现，不改动 §1–§6 的既有结论**；待组内评审后再决定是否升版本号。

## 1. 技术选型

**结论（已确定）：Python + FastAPI。** 第一阶段接口与 demo 均按此实现（`backend/`，依赖见 `backend/requirements.txt`）。

选型理由：

- 上手快、开发速度快，与课程阶段节奏匹配；
- 自动生成 Swagger 交互文档（`/docs`），便于验收与前后端联调；
- LLM / embedding / 向量检索（pgvector）生态为一等公民，RAG 是核心功能；
- 代码已按 FastAPI 落地，并通过第一阶段 demo（`GET /test/hello`、`GET /api/mentors`、`POST /api/chat`）验证；
- 最终服务器无 Java，Spring Boot 备选不再适用。

数据库（已确定）：PostgreSQL 16 + pgvector——结构化存储与向量检索合一。

LLM 方案（已确定）：调用现有大模型 API + RAG，不做微调。第一阶段接入 **DeepSeek V4.1 Flash**（模型名 `deepseek-flash`，OpenAI 兼容接口，`https://api.deepseek.com`）；未配置 key 或调用失败时自动降级为 mock 生成。

Embedding（已定，2026-10-29）：**1024 维 + OpenAI 兼容接口**；provider 与 key 由后端在 `.env` 配置；如实际维度不同，首次建库前同步修改 `database_schema.md` 与 `EMBEDDING_DIM`。

## 2. 模块划分

```text
backend/
├── app/
│   ├── main.py              # FastAPI 入口、CORS、异常处理注册
│   ├── dependencies.py      # 依赖注入
│   ├── core/
│   │   ├── config.py        # 环境变量（LLM/EMBEDDING/DATABASE/开关）
│   │   └── errors.py        # 统一信封与异常处理
│   ├── routers/
│   │   ├── health.py        # /test/hello
│   │   ├── auth.py       	 # /api/auth
│   │   ├── mentors.py       # GET/POST /api/mentors
│   │   ├── review.py        # /api/review/**（本期只做 API）
│   │   └── chat.py          # POST /api/chat
│   ├── models/              # Pydantic 请求/响应模型
│   ├── services/
│   │   ├── conversation.py  # 会话/消息、TTL
│   │   ├── query_rewriter.py# 多轮上下文总结
│   │   ├── retriever.py     # 关键词/向量检索
│   │   ├── reranker.py      # LLM 重排 + 模板理由降级
│   │   ├── embedding.py     # embedding API 封装
│   │   └── generator.py     # LLM/mock 生成
│   ├── data/
│   │   ├── seed_data.py     # 13 位虚构导师
│   │   └── vector_store.py  # pgvector 封装（含内存回退）
│   └── db/                  # 数据层（唯一连接入口）
│       ├── base.py          # 声明基类 + 约束命名规则
│       ├── models.py        # 5 张表 ORM 模型
│       ├── session.py       # 引擎 / 会话 / 事务边界
│       ├── health.py        # 连接与结构探测
│       ├── seed.py          # 种子导入（幂等）
│       ├── preflight.py     # 目标机预检 CLI
│       └── selfcheck.py     # 数据层自检 CLI
├── migrations/              # Alembic（env.py + versions/20261101_0001_init.py）
├── alembic.ini              # 纯 ASCII，连接串由 env.py 注入
├── tests/                   # pytest（chat 会话/编排；2026-11-02 新增，见 §5）
├── requirements.txt
└── .env.example
```

> 实际实现按上表逐步落位：`db/`、`migrations/`、`services/embedding.py`、`data/vector_store.py` 已落地（P2-02）；`services/conversation.py` 与 `routers/chat.py` 的会话/频控/信封/持久化已落地（P2-06）；`query_rewriter.py`、`reranker.py`、`review.py` 待接入。旧 `services/retriever.py` 的 `VectorRetriever` 占位由 pgvector 实现替换。

## 3. RAG 流程

> 完整分步设计见 `docs/spec/phase2/backend_RAG开发计划.md` v1.1；本节省略细节。

### 3.1 管线总览

```text
① 会话上下文管理         按后端签发的 session_id 读取/追加多轮消息
② LLM 上下文总结         压缩多轮为 intent_summary / constraints / search_query
③ 查询向量化             对 search_query（降级时为原始 message）生成 embedding
④ 向量检索                pgvector 召回 K=10 候选
⑤ LLM 重排序              只从候选内精筛，输出 mentor_id + reason；最终展示 3 条
⑥ 格式化输出              组装 reply + references，按统一信封返回
```

配套：条目 approve 时，将检索文本（研究方向 + 课题 + 标签 + 简介 + 论文标题）生成 embedding 写入 pgvector；失败记 `embedding_status=failed`，不改变审核结论，后台重试。

### 3.2 相对 v0.2 的变更点

| 变更 | 内容 | 类型 |
|---|---|---|
| 1 | 用户问题先经“多轮上下文 → LLM 总结”得到检索意图 | 修改 |
| 2 | 向量 Top-K 作为候选，再经 LLM 重排序精筛 | 修改 |
| 3 | `session_id` 改为后端签发，会话/消息落 PostgreSQL | 修改 |
| 4 | `references` 增加 `reason` | 新增 |
| 5 | Top-K 固定为召回 10 / 展示 3 | 修改 |

### 3.3 降级原则

各层 LLM / embedding 不可用或未配置 key 时逐层降级（总结退化为原始 message、向量检索退化为关键词匹配、重排序退化为距离排序 + 模板理由、生成退化为 mock 拼装），**响应结构均不变**；检索不到时 `no_relevant_info: true`，不允许编造。降级总表见 RAG 计划第 5 节。
- 频控：进程内内存计数（单实例课程演示够用），阈值走配置；本期不引入 Redis/DB 计数。

## 4. 部署

- **目标环境（已确认，2026-10-29）**：阿里云 PAI-DSW 非特权容器；Ubuntu 24.04.2 LTS；`x86_64`；内核 5.10；无 Docker / docker-in-docker；无 `sudo`；无系统 PostgreSQL；有 Python 3.12、gcc 13.3、make 4.3、cmake 3.26、git、curl/wget。
- **结论**：不使用 `docker compose`，也不存在 pgvector 多架构镜像问题；采用**用户态源码编译 PostgreSQL 16 + pgvector**，或外部托管 PostgreSQL。
- **安装位置**：`$HOME/pgsql`（安装目录）、`$HOME/pgdata`（数据目录）、端口 `55432`；本地 `trust` 认证，仅监听 `127.0.0.1`。
- **启动**：`pg_ctl` + `uvicorn` 后台运行；容器无 systemd，需用 `nohup`/`tmux` 或启动脚本。数据目录不要默认放 `/mnt/data`（OSS 挂载未必支持 PostgreSQL 的锁/fsync）。
- **脚本**：`scripts/bootstrap_pg.sh`（下载/编译/初始化/启动/建库/`CREATE EXTENSION vector`）。
- **验收证据**：`SELECT version();`、`CREATE EXTENSION vector;`、`SELECT '[1,2,3]'::vector;`、后端连接成功、`GET /api/mentors` 与 `POST /api/chat` 日志/截图。详见阶段二验收 A6。
- **风险**：PAI-DSW 端口/公网访问方式待确认；如只能 SSH 隧道，课堂演示前定好访问方式。容器重启后 `$HOME/pgdata` 可能丢失，需接受“重灌种子”或使用持久盘。
- 密钥与配置通过环境变量注入，仓库只保留示例文件（`.env.example`）。

## 5. 测试

**约定使用 pytest 编写后端接口测试**（随 FastAPI 方案确定）。接口调试可使用 `httpx` / FastAPI `TestClient`。

本期至少覆盖：

- `GET /api/mentors` 公开过滤、筛选、分页；
- `POST /api/mentors` 成功/必填/受控词表/URL 校验；
- review 状态机：pending→approved/rejected、approved→withdrawn、withdrawn→pending、409/幂等；
- `POST /api/chat`：单轮/多轮、410、无结果、`reason`、降级；
- 统一信封与错误码。

> 已落地：`backend/tests/`（pytest）覆盖 `POST /api/chat` 的会话创建/续用、410、输入错误、429 与 503；其余接口随接线补。2026-11-02 起 `python -m pytest tests` 可在 `backend/` 下直接运行（数据库不可用时自动 skip）。2026-11-22 新增 `test_chat_history.py` 覆盖会话历史读取（排序/分页/归属/TTL/只读/续聊）。

## 6. 与前端/契约的对应

- 接口契约：`docs/spec/api.md` v1.3；
- 数据表：`docs/spec/database_schema.md`；
- 模型与顺序：`docs/spec/phase2/analysis_models.md`；
- 页面/状态：`docs/spec/frontend_architecture.md` v0.4。

## 7. 数据层实现（2026-11-01 追加，P2-02）

> 本节记录实现落地，**不改动 §1–§6 的结论**；表结构权威来源仍是 `database_schema.md`，ORM 细节见 `docs/spec/ORM.md`。

### 7.1 进程拓扑

数据层在**后端进程内**：`app/db/` 直接持有 `asyncpg` 连接池并访问 PostgreSQL 16 + pgvector，不引入独立数据库服务进程，也不存在第二个连接体系。

```text
FastAPI 进程
├── app/routers/**            HTTP 入口（本任务未接线，见 7.5）
├── app/services/embedding.py embedding provider（配置驱动，可降级）
├── app/data/vector_store.py  pgvector 读写（含内存回退）
└── app/db/                   唯一连接入口
    ├── session.py            create_async_engine + async_sessionmaker
    └── models.py             ORM（Base.metadata 供 Alembic 使用）
        ↕ asyncpg
  PostgreSQL 16 + pgvector（目标机：用户态 $HOME/pgsql，端口 55432）
```

### 7.2 会话与事务

- 获取方式：`session_scope()`（脚本/服务层，自动提交/回滚）与 `get_db_session()`（FastAPI 依赖，不自动提交）；
- 其余模块**不得**自行 `create_engine`；
- `commit` 由业务层掌握：FastAPI 的 yield 依赖清理在响应之后，依赖里提交会产生“提交晚于响应”的竞态；
- 连接池参数走配置（`DB_POOL_SIZE`、`DB_MAX_OVERFLOW`、`pool_pre_ping`、`pool_recycle`）。

### 7.3 迁移与种子

| 项 | 约定 |
|---|---|
| 迁移工具 | Alembic，初始迁移 `20261101_0001_init`（扩展、5 表、CHECK、GIN/HNSW 索引、`updated_at` 触发器） |
| 引擎复用 | `migrations/env.py` 直接使用 `app/db/session.py::get_engine()`，连接池与 `DB_CONNECT_TIMEOUT_SECONDS` 与运行时一致（避免迁移另建一套连接配置） |
| 连接串来源 | `migrations/env.py` 从 `app.core.config` 注入，`alembic.ini` 保持纯 ASCII 且不含 URL |
| 向量维度 | 迁移写死 `vector(1024)`；ORM 读 `EMBEDDING_DIM`；预检比对两者 |
| 种子 | `python -m app.db.seed`，固定 id 1–13 的 upsert（可重复执行）+ `setval` 同步序列 |
| 种子与 embedding | 已配置 provider：导入后批量生成向量并置 `embedding_status='ready'`；未配置：保持 `not_applicable`，RAG 走关键词降级；调用失败：置 `failed`，不回滚审核结论 |

### 7.4 Embedding provider 配置

`EMBEDDING_PROVIDER` 统一决定实现：`openai`（OpenAI 兼容 `/embeddings`，维度取 `EMBEDDING_DIM`，需 `EMBEDDING_API_BASE/MODEL/KEY`）、`mock`（本地确定性向量，仅离线冒烟/验收）、`none`（关闭）。provider 不可用时 `available=False`，上层降级，**响应结构不变**。返回维度与 `EMBEDDING_DIM` 不符直接抛错，避免写入错误维度。

### 7.5 本任务边界与后续接线

- 已完成：`app/db/**`、`app/services/embedding.py`、`app/data/vector_store.py`、`migrations/**`；
- 已完成（P2-06）：`app/services/conversation.py`（会话/消息/截断）、`routers/chat.py`（会话签发与续期、按 IP 频控、上下文、持久化、信封）；**RAG ⑦–⑩ 步空出**，`routers/chat.py::_rag_placeholder` 固定返回“知识库中暂无相关信息”；
- **已接线（PR #51 集成）**：`app/routers/mentors.py`、`review.py` 走共享数据库会话；`services/query_rewriter.py`、`reranker.py` 已实现并接入对话编排；向量检索经 `app/data/vector_store.py`；`USE_SEED_DATA=true` 仅保留浏览接口的内存示例回退（默认 false）；
- 接线时约定：公开列表/详情只查 `status='approved'`；检索先 JOIN `mentors` 过滤状态再返回引用；DB 不可用返回 503（`api.md` §1.4 降级约定）。

### 7.6 验证入口

| 命令（backend/ 下） | 用途 |
|---|---|
| `python -m app.db.preflight` | 目标机 PostgreSQL/pgvector/表/索引/维度/迁移版本/序列预检，`--out` 写证据 |
| `python -m app.db.selfcheck` | 数据层自检：表行数、序列、向量检索 TOP-3、会话链路、提交事务 |
| `alembic upgrade head` / `downgrade base` | 建表与回滚 |
| `python -m app.db.seed` | 导入 13 位虚构导师（幂等） |

复跑证据：`docs/process/phase2/evidence/database/`；复跑步骤：`docs/process/phase2/2026-11-01-p2-02-db-acceptance.md`；方法与查询写法：`docs/spec/db_usage.md`。

## 8. 认证模块（2026-11-14 追加，P3-B1）

> 契约权威来源：`docs/spec/phase3/auth_contract.md`；交付与回退说明：`docs/spec/phase3/backend_auth_b1.md`。本节记录实现落位，**不改动 §1–§7 的结论**。

### 8.1 模块落位

```text
app/
├── routers/auth.py          # 四个认证接口 + SMTP 客户端 + 限流 + 清理 + B2 身份入口
├── core/config.py           # AUTH_*/SMTP_* 配置（附录 A.1.1 默认值）
├── core/errors.py           # ApiError（429/503 需携带 data.retry_after_seconds）
├── db/models.py             # users / auth_sessions / auth_email_codes /
│                            # auth_email_states / auth_rate_counters；sessions.user_id
└── db/maintenance.py        # 维护周期内追加认证数据清理（prune_auth_records）
migrations/versions/20261114_0002_auth.py
```

为控制文件数量，认证相关实现集中在一个路由模块内：接口、SMTP 发送、限流与验证码事务、身份解析、清理函数与配置就绪检查都在 `app/routers/auth.py`。

### 8.2 数据模型

| 表 | 作用 | 关键约束 |
|---|---|---|
| `users` | 登录用户，邮箱为唯一身份键 | `email` 唯一 + `CHECK email = lower(btrim(email))` |
| `auth_sessions` | 登录记录（只存 SHA-256 摘要） | `token_hash` 唯一；`expires_at`/`user_id` 索引；`revoked_at` 支持服务端撤销 |
| `auth_email_codes` | 验证码（只存 HMAC-SHA256 摘要） | `status ∈ {sending, active, consumed, invalidated, failed}`；`failed_attempts >= 0` |
| `auth_email_states` | 同邮箱发送/消费的串行协调点 | `email` 主键；`latest_code_id` 指向最新码（`ON DELETE SET NULL`） |
| `auth_rate_counters` | 固定整点小时窗口计数 | 复合主键 `(scope, subject_key, window_start)`；`scope ∈ {email_send, ip_send}` |
| `sessions.user_id` | AI 对话归属 | 可空（历史匿名对话保持 NULL，不可认领）；`ON DELETE RESTRICT` |

### 8.3 事务边界

- 身份读取（`/me`、业务鉴权）用**独立短会话/短事务**，不把 ORM 对象或未结束事务交给业务仓储；业务仍走 `get_db_session()`，`MentorRepository.list()/detail()` 的 `REPEATABLE READ` 不受影响；
- 发送受理（计数 + 旧码作废 + 新码登记）在一个短事务内提交，SMTP 在事务之外执行，随后条件激活同一枚 `sending` 码；
- 登录把“消费验证码 + 建号/取号 + 撤销本浏览器旧凭证 + 签发新登录记录”合并为一次成功事务；验证码错误分支先提交错误次数再返回 400；
- 退出撤销有明确提交点，失败返回 503 不假称成功。

### 8.4 并发、限流与幂等

- 加锁顺序固定：`IP 小时计数行 → 邮箱协调行 → 邮箱小时计数行 → 最新验证码行`（登录只锁后两者），并发同码至多成功一次；等待锁期间跨越小时边界时按新华窗重取计数（最多 3 次）；
- 计数与锁全部在 PostgreSQL（重启不丢、多进程共享），不复用 `app/dependencies.py` 的进程内频控；
- 来源 IP 直接取连接对端，**部署需 `uvicorn --no-proxy-headers`**，不信任客户端自报转发头；
- 登出幂等：无 Cookie、凭证无效/过期/已撤销一律 200 并清 Cookie；只有数据库不可用才 503。

### 8.5 B2 复用入口

```python
from app.routers.auth import (
    Identity,            # 不可变身份值：user_id / email / display_name / expires_at
    require_identity,    # 受保护接口依赖：无有效登录 → 401
    optional_identity,   # 公开接口依赖：游客为 None
    actor_key,           # 内部操作者标识 "user:<UUID>"（写 created_by / reviewer）
)
```

`resolve_identity(request)` 保留原始三态（无/无效 → `None`；配置或数据库故障 → 503），供需要区分“游客”和“无法确认身份”的场景使用。

### 8.6 清理与配置就绪

- 清理接入既有维护周期（`start_cleanup_task`，任务创建后立即执行一次）：过期 `sending` → `failed`；验证码/登录记录过期 24 小时后删除（先清 `latest_code_id` 引用）；计数窗口结束后 1 小时以上删除；邮箱协调行 24 小时无受理且无可用码删除；不删除用户；
- 启动时 `log_auth_readiness()` 只记录不含秘密的配置问题，并按能力关闭（SMTP / 验证码 key / 限流 key / 来源白名单 / 管理员凭证）；
- 手工清理：`python -m app.db.maintenance`。

## 9. 会话历史读取（2026-11-22 追加，P4-10）

> 对外契约：`docs/spec/api.md` §3.1（v1.6 冻结）；设计与证据：`docs/spec/phase4/P4-10-会话历史读取.md`、`docs/process/phase4/2026-11-22-p4-10-evidence.md`。本节只记录实现落位，**不改动 §1–§8 的结论**。

### 9.1 模块落位

```text
app/
├── routers/chat.py           # GET /api/chat/sessions、GET /api/chat/sessions/{session_id}
│                            # 分页校验（page/page_size）、ISO 时间、403/410 映射、503 信封
└── services/conversation.py # SessionInfo / SessionSummary / HistoryMessage
                             # list_sessions() / get_session_messages()
                             # _require_active_owner()：归属 → TTL（只读）
```

- 路由仍**不写 SQL**，`sessions` / `messages` 的读写只经 `conversation.py`；
- 历史读取独立于 `load_context()`：后者只取送入模型的上下文（有 `limit` 与后续截断），前者按 `id` 升序分页返回完整消息与 `citations`。

### 9.2 行为约定

| 项 | 实现口径 |
|---|---|
| 列表过滤 | `sessions.user_id = 当前用户 AND expires_at > now()`；他人、历史匿名（`user_id IS NULL`）、本人过期均不返回 |
| 列表排序 | `last_active_at DESC, session_id DESC`（最近活动优先，ID 兜底保证分页稳定） |
| 列表分页 | `page`（默认 1，<1 → 400）、`page_size`（默认 20，1–100，越界 → 400）；`total` 为有效会话总数 |
| 列表附属字段 | `message_count`（聚合计数）与 `last_message`（按 `id` 取最后一条，去空白后截断 100 字） |
| 详情校验顺序 | 身份 401 → 分页 400 → 归属 403（先于 TTL）→ 本人过期/不存在/非法 ID 410 |
| 详情消息 | `ORDER BY id ASC` 分页；`citations` 为落库 `references` 原样；`total` 为消息总数，翻页可取全量 |
| 只读语义 | 不 `commit`、不改 `last_active_at` / `expires_at`；不触发 RAG；读取后 `POST /api/chat` 仍可续聊 |
| 失败降级 | 数据库不可用 → 503 信封（`知识库暂时不可用，请稍后再试`），不返回部分数据 |

### 9.3 测试

`backend/tests/test_chat_history.py`（12 例）：排序与稳定兜底、分页不重不漏、列表字段与 100 字预览、他人/匿名 403、不存在/非法/过期 410、TTL 边界、消息顺序与 `citations`、长会话翻页取全量、分页参数 400、读取不续期、读取后既有 `POST /api/chat` 续聊。

## 10. 流式最终生成（2026-11-30 追加，P4-03）

`POST /api/chat/stream`（契约见 `api.md` §3.2）把最终答案正文按 SSE 逐段发给浏览器。
检索、重排、鉴权、会话写入全部复用既有实现；本节补充流式路径的事务与部署链路约定。

### 10.1 模块落位

| 模块 | 职责 |
|---|---|
| `app/routers/chat.py::chat_stream` | 端点：鉴权/频控/参数/会话校验（开流前，JSON 错误）→ 返回 `StreamingResponse` |
| `app/routers/chat.py::_prepare_stream` | 三段短事务：提交点 A（会话）→ 提交点 B（user 消息）→ 检索（只读，结束即 rollback 释放） |
| `app/routers/chat.py::_event_stream` | SSE 生成器：`meta → delta* → 提交点 C → done`；失败发 `error` 终止 |
| `app/services/llm.py::stream_chat_completion` | OpenAI 兼容流式调用：解析 `data:`/`[DONE]`，只透传 `delta.content`，首 token 后不重试 |
| `app/services/generator.py::build_generation_messages` | 生成 prompt 组装（阻塞/流式共用，两条路径上下文一致） |
| `app/routers/chat.py::_retrieve` / `_generate` | 由 `_run_rag` 拆出：⑦–⑨ 检索与 ⑩ 阻塞生成，`POST /api/chat` 行为不变 |

### 10.2 事务流程（与 `POST /api/chat` 的对照）

```text
JSON 路径：  A(会话) → B(user) → 检索 → 生成 → C(assistant+引用, 持读锁终检) → 信封
流式路径：  A(会话) → B(user) → 检索+开流前可见性复核(短事务, rollback 释放)
             → 生成(不持有任何数据库会话) → 断连检查
             → 终检可见性 → C(assistant+引用) → done
```

- **生成期间不持有任何数据库会话/事务**：检索短事务在开流前结束；提交点 C 在生成结束后的新短会话内
  执行。FastAPI 的 yield 依赖在返回 `StreamingResponse` 时即清理，因此 `chat_stream` 不注入
  `get_db_session`，会话由 `_prepare_stream` / `_event_stream` 经 `get_session_factory()` 自开；
- JSON 路径的终检用 `with_for_update(read=True)` 共享锁挡住生成期间的审核变更；流式路径不能在生成期间
  持锁（会拖住审核且占用连接），改为「开流前复核 + 生成结束后复核」两次无锁检查，终检不一致即
  `error(visibility_changed)` 终止、不落库；
- user 消息照常先落库（提交点 B）；生成中断/失败/客户端断开时不写 assistant 行，历史中该轮只有
  user 消息（未完成正文不写成助手回复）；
- `done` 严格在提交点 C 之后发送；客户端收到 `done` 即可从历史读取完整正文与引用。

### 10.3 降级与失败语义（与冻结降级矩阵的关系）

- 未配置 LLM、或**首 token 前**生成失败：沿用矩阵降级为 Mock 拼装并按 40 字分片流式输出，
  `done.degraded` 含 `generate`；
- **已输出正文后**失败：`error(generation_failed)` 终止且不落库——已发出的内容无法回放，静默换内容
  会拼出混杂的半截回复；
- 落库失败（503 类）：`error(storage_failed)`，不假称成功；
- 客户端断开（每段 delta 前探测 `request.is_disconnected()`）：停止生成、不落库。

### 10.4 部署链路与代理配置

- 响应头固定 `Cache-Control: no-store`、`Connection: keep-alive`、`X-Accel-Buffering: no`；
- 经 nginx 反代时需对该路由**关闭响应缓冲**，否则 delta 会被攒成一整段发出（等于没做流式）：

```nginx
location /api/chat/stream {
    proxy_pass http://127.0.0.1:8000;
    proxy_buffering off;            # 关键：禁用响应缓冲
    proxy_cache off;
    proxy_read_timeout 120s;        # 覆盖默认 60s，覆盖整次生成时长
    proxy_http_version 1.1;
    proxy_set_header Connection "";
    chunked_transfer_encoding on;
}
```

- 本项目部署形态（PAI-DSW 非特权容器，无 Docker/无 sudo）如未加反代层，则由 uvicorn 直接对外，
  自身不做响应缓冲；若后续加 nginx/网关，按上表配置；
- 验证方法与目标环境结论见 `docs/process/phase4/2026-11-25-p4-03-stream-evidence.md`
  （目标环境复跑命令：`python scripts/verify_chat_stream.py --base-url <部署地址>`）。

## 11. 兴趣画像接入对话（2026-12-02 追加，P4-02 / #102）

已确认兴趣（#96 的 `user_interests`）在 AI 对话中承担两件事：候选建议与检索融合。
词表统一用 `app/data/directions.py::DIRECTIONS`（14 个研究方向）。

### 11.1 模块落位

| 模块 | 职责 |
|---|---|
| `app/services/interest_hints.py` | 纯函数：词表命中、候选=命中−已确认、检索串融合（问题优先） |
| `app/routers/chat.py::_load_interest_profile` | 读取 `read_interests(db, user_id)` + 抽取候选；失败只降级不失败 |
| `app/services/query_rewriter.py::summarize(interests=...)` | 已确认兴趣进入意图总结 prompt（问题未指明方向时聚合） |
| `app/routers/chat.py::_retrieve(interests=...)` | 改写后的 `search_query` 做确定性融合兜底（LLM 路径已写入时不重复追加） |
| `app/services/interests.py` | 不改动：画像读写仍只经 #96 的 `GET/PUT /api/me/interests` |

### 11.2 读取时机与事务

- JSON 路径：提交点 B（user 消息）之后、RAG 之前，在同一请求会话内读取（只读短事务）；
- 流式路径：`_prepare_stream` 的 A/B 短会话内读取，结果随 `StreamPlan` 带入检索短会话；
  生成阶段仍不持有数据库会话；
- 读取失败：`_load_interest_profile` 内部捕获（`SQLAlchemyError`/`OSError`）→ 返回空画像 +
  `degraded` 标记 `interests`（JSON 路径只进日志，流式路径出现在 `done.degraded`），
  **问答主链路不受影响**；
- 画像**只读不写**：对话不修改 `user_interests`，保存只走 #96 的 PUT。

### 11.3 融合规则（问题优先）

1. 当前问题明确指明方向（消息命中词表）→ 检索只按问题走，画像不参与（即使与画像冲突）；
2. 问题未指明方向且画像非空 → 已确认兴趣进入意图总结 prompt，并在 `search_query` 上做确定性
   融合兜底：`<query>（用户已确认研究方向：<标签>）`；LLM 改写已写入的标签不重复追加；
3. 关键词降级路径（无 embedding）同样命中融合后的标签，因此宽泛推荐在无 LLM/无 embedding 的
   环境下也能观察到画像影响（测试即按此固定复现）。

### 11.4 候选建议（`interest_suggestions`）

- 计算：`消息中命中的词表方向 − 已确认标签`，按消息出现顺序去重；纯确定性，无 LLM；
- 出现位置：`POST /api/chat` 响应 `data.interest_suggestions` 与 `POST /api/chat/stream` 的
  `done.interest_suggestions`（同字段同语义）；
- 只建议不写库：前端展示候选、用户勾选确认后 `PUT /api/me/interests` 保存。

### 11.5 测试

`backend/tests/test_chat_interests.py`（12 例）：纯函数单测 + 固定种子导师（5–8 人工智能、
11 计算机图形学）下的两份画像对照、空画像基线、问题覆盖画像、无候选、读取失败隔离、
JSON/流式字段一致。验证与固定对照样例见 `docs/process/phase4/2026-12-02-p4-02-interest-evidence.md`。

## 12. 回复决策三路径（2026-12-09 追加，#132 后端部分）

AI 对话从「一律导师检索」升级为**决策驱动**：每条输入先经共享决策入口判断本轮意图，
再走对应生成路径。JSON 与 SSE 共用同一入口与同一套协议字段。

### 12.1 模块落位

| 模块 | 职责 |
|---|---|
| `app/services/reply_decision.py`（新增） | 共享决策入口 `decide(message, context, interests)`：LLM 输出严格 JSON（`mode`/`search_query`/`intent_summary`/`constraints`/`suggested_replies`）；含建议问题归一（过滤空白/去重/非数组归 `[]`） |
| `app/services/query_rewriter.py` | 收敛为 `render_history`（上下文渲染）；旧 `summarize()` 的「失败→原始 message 检索」降级被 #132 废止 |
| `app/services/generator.py` | 新增 `build_general_messages` / `build_clarify_messages`（通用/澄清 prompt）与降级固定文案；导师路径 prompt 升级为「当前原话 + 近期上下文 + 知识库候选」，混合回答以 `（以下为通用建议，非知识库内容）` 分节 |
| `app/routers/chat.py` | JSON 与 SSE 编排：决策 →（mentor_search 时）检索/重排 → 三路径生成 → 落库 → 信封/`done`；`ReplyOutcome` 统一承载正文/引用/`answer_basis`/`no_relevant_info`/建议问题 |

### 12.2 三条路径与事务

```text
决策（reply_decision，JSON/SSE 共用）
├─ mentor_search：检索短事务（同 §10/§11 的释放规则）→ 有相关候选 → 生成（原话+上下文+候选）
│                                              → 无相关候选 → 资料不足说明 + 通用/澄清续答
├─ general_reply：不检索、不附引用（no_relevant_info 恒 false）
└─ clarify：聚焦澄清问题 + suggested_replies，照常 A/B/C 提交点
```

- JSON 路径：提交点 B 后决策（请求会话内）；SSE 路径：`_prepare_stream` 内决策——**开流前**，
  失败可按信封返回；
- 生成期间不持有数据库会话的红线不变；`done` 仍在提交点 C 之后发送；
- 通用/澄清轮 `citations=[]`，只有 `knowledge_base`/`mixed` 附引用。

### 12.3 失败与降级（#132 §5 的落地）

- **决策失败（LLM 已配置但调用/解析失败）**：`ReplyDecisionError` → JSON 503 信封
  「暂时无法理解你的问题，请换个说法或重试」；SSE 开流前同信封。**不回退原始 message 走
  RAG**（无法验证相关性时盲目回退正是 #125「机械重复上一轮推荐」的根因）；user 消息已落库、
  不落 assistant；
- **LLM 未配置**：决策降级为 `mentor_search` + 原始 message（`degraded` 含 `decision`），
  沿用关键词/Mock 冻结降级矩阵——本地/演示/测试环境全链路可跑；
- **通用/澄清生成失败（首 token 前）**：回退固定文案（能力说明/澄清引导/无结果引导）并标记
  `degraded: ["general"]`；已输出后失败沿用流式终止规则（`error(generation_failed)`）；
- 服务失败与资料不足在文案上可区分：前者提供重试，后者提供通用建议/澄清。

### 12.4 调用次数

- 通用回答：1 次决策 + 1 次通用生成；澄清：1 次决策 + 1 次短生成（无检索）；
- 导师检索：1 次决策 + 检索/重排 + 1 次生成（与 v1.12 前相比，旧「意图总结」调用被决策调用
  取代，总数不变）。

### 12.5 测试

`backend/tests/test_chat_reply_paths.py`（10 例）+ `test_rag_services.py` 决策单测（5 例）：
三路径协议字段、检索跳过断言、短输入「。」不重复推荐、无结果续答、决策失败 503（JSON/SSE）、
mixed 标记、JSON/SSE 字段一致；真实 LLM 冒烟见证据文档。
