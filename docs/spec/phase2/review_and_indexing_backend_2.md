# 审核流与向量索引衔接约定（P2-03）

> 版本：v0.3（2026-11-04：§9 口径决议——三项已定、架构按后端②方案实施、重试入口保留待确认；后端③起草，**待后端②签收后进入实现**，差异按 §12 追加）
> 定位：把冻结契约 `api.md` v1.2 §0/§2、事务语义 `database_schema.md` §4.1–4.4、决策 D23 落成**实现约定**——模块划分、逐接口的事务边界与错误码映射、审核动作与向量索引（`backend/app/services/indexer.py`，后端③已实现）的衔接点、失败修复方式。
> 边界：HTTP 契约以 `api.md` v1.2 §2 为准，本文**不新增、不修改任何对外字段**；表结构以 `database_schema.md` 为准；状态机图见 `analysis_models.md`（F2/F4 侧）。
> 读者：后端②（实现者）、审查测试（A8-F4 验收）、前端（409/状态口径）。

## 1. 范围与不做的事

**本文明确**：`GET /api/review/pending`、`GET /api/review/{id}`、approve / reject / withdraw / restore 六个接口的实现约定；鉴权开关（`REVIEW_AUTH_ENABLED` / `X-Admin-Token`）落地口径；approve 的"先发布、索引尽力而为"衔接与 `embedding_status` 修复路径；幂等（同结论 200）与并发（409 带当前状态）的判定流程。

**本文不做**：审核页面（本期无）；用户体系与"禁止审核本人"（`created_by` 均为 `anonymous`，无法判定本人，api.md §2 已声明）；异步索引（api.md §2.3 声明本期同步）；`POST /api/mentors` 提交接口的完整实现约定（属知识库模块接线范围，本文只涉及其写入的 `submit` 审核记录与状态机起点）。

## 2. 现状与差距

| 项 | 现状 | 要求 |
|---|---|---|
| `routers/review.py` | **不存在** | 新建，六接口编排（后端②，psycopg 仓储，见 §9-4） |
| `app/db/**`（ORM/迁移/连接） | 已就绪（P2-02） | 服务 RAG/会话/种子（asyncpg 体系） |
| `services/indexer.py` | **已就绪**（后端③）：`build_for_mentor` / `drop_for_mentor` / `rebuild_all` / `retry_failed` + CLI（`--mentor-id` / `--retry-failed` / `--all`） | 按 §7 衔接调用（经 `session_scope()` 桥接，见 §9-4） |
| `config.py` | 未读取 `REVIEW_AUTH_ENABLED` / `ADMIN_TOKEN` | 新增两个字段（`.env.example` 已有声明） |
| `POST /api/mentors` | 仍内存示例数据 | 接 DB（知识库模块范围，本文 §5.0 的 `submit` 记录为其契约依赖） |

## 3. 模块划分与调用关系

```text
routers/review.py            仅编排：鉴权开关 → 校验 → 审核事务（后端② psycopg 仓储）→ 索引衔接（后端③ indexer，asyncpg）→ 信封
  ├─ 仓储（后端②，psycopg）       状态机判定、mentors 状态更新、review_records 写入
  ├─ services/indexer.py          向量索引构建/删除（后端③，已建；只做向量读写，不 commit）
  ├─ db/session.py                session_scope()：索引衔接的桥（§9-4）
  └─ db/models.py                 Mentor / ReviewRecord / MentorEmbedding（ORM 侧）
```

职责约束：

- **审核状态与 `review_records` 只由后端②的仓储写**；`indexer` 只做向量读写、不改审核状态、**不 commit**（事务边界由调用方控制）；
- approve 的向量写入发生在**审核事务提交之后**（"先发布、索引尽力而为"，D23）；withdraw 的向量删除发生在**审核事务之内**（§5.5，不对称是有意的，见该节理由）。

## 4. 鉴权开关（api.md §0 落地）

| 配置 | 行为 |
|---|---|
| `REVIEW_AUTH_ENABLED=false`（默认） | 六接口不校验身份；`reviewer` 固定 `"anonymous"`（课程演示口径） |
| `REVIEW_AUTH_ENABLED=true` | 请求头 `X-Admin-Token` 必须等于 `ADMIN_TOKEN`；缺失/不符 → 401 信封 `{"code":401,"message":"需要管理员令牌","data":{}}`；`reviewer` 记 `"admin"` |

- 读取时机：每请求读 `settings`（便于测试 monkeypatch 与改 `.env` 重启）；
- `ADMIN_TOKEN` 只存本机 `.env`，不入库、不进日志与截图；
- 审核接口**不做频控**（api.md §0 的频控只约束提交与对话）。

## 5. 逐接口实现约定

> 每接口先引契约节号，再给事务步骤与判定流程。请求/响应 JSON 形状一律以 api.md 为准，本文不重复示例。

### 5.0 通用：幂等与 409 判定流程（状态机原子判定，T09）

所有状态迁移接口用同一模式（并发下只有一个迁移生效）：

```text
1. UPDATE mentors SET status=:new_status, embedding_status=:emb
    WHERE id=:id AND status=:expected          -- 原子条件更新
2. rowcount == 1 → INSERT review_records(...)  -- 与上一步同一事务
3. rowcount == 0 → SELECT status FROM mentors WHERE id=:id
     status == new_status → 幂等：200（不写记录、不重复索引动作）   [api.md §2]
     status == 其他状态    → 409，data.status=当前状态                 [api.md §2]
     记录不存在           → 404
```

- `previous_status` 取迁移前状态；`reason` 仅 reject / withdraw 有；
- 审核事务由后端②仓储管理（psycopg），提交完成后才进入索引衔接（§5.3）。

### 5.1 `GET /api/review/pending`（api.md §2.1）

- 查询：`status='pending'`，按 `created_at` 升序，分页参数校验同 §1.2（越界 400）；
- 返回全部条目字段（§1.1），**不含** `review_records`；空列表 200。

### 5.2 `GET /api/review/{id}`（api.md §2.2）

- 任意状态可见（审核视角）；返回 `item`（含 `embedding_status`）+ `review_records`（按 `id` 升序）；
- 条目不存在 → 404；非数字 `id` → 422（FastAPI 类型路由自然行为，后端②同口径）。

### 5.3 `POST /api/review/{id}/approve`（api.md §2.3 + schema §4.2 + D23）

- 判定：`expected='pending'`，`new='approved'`，事务内先置 `embedding_status='pending'`；
- **提交点 A**：审核事务 commit（状态 + `review_records`，后端②仓储）；
- **索引衔接（事务外、同步）**：`async with session_scope() as s: emb = await indexer.build_for_mentor(s, id)`——内部为"检索文本拼接 → provider.embed → `PgVectorStore.upsert` → 置 `ready`"；任何失败（`EmbeddingError` / provider 未配置 / 数据库异常）→ 置 `failed`（口径见 §9-1/9-3）；
- **提交点 B**：`session_scope` 退出时自动提交（向量与 `embedding_status` 落库）；
- 成功响应 200：`{id, status:"approved", embedding_status:"ready"|"failed"}`；
- **索引阶段数据库异常**（提交点 B 失败）→ 响应 503。审核结论已在提交点 A 落库；客户端重试命中幂等 200 → 重新尝试索引，形成闭环（§9-1）；
- 幂等 200 时**不重复调用 indexer**（省一次 embedding 调用；`upsert` 本身幂等）。

### 5.4 `POST /api/review/{id}/reject`（api.md §2.4 + schema §4.3）

- `reason` 必填、去空白非空、≤500，否则 400（`message` 报出具体原因）；
- 判定：`expected='pending'`，`new='rejected'`，`embedding_status='not_applicable'`；
- 无索引动作（pending 条目无向量，§9-2）；幂等：已 rejected → 200，不覆盖原理由。

### 5.5 `POST /api/review/{id}/withdraw`（api.md §2.5 + schema §4.4）

- `reason` 必填 ≤500；判定：`expected='approved'`，`new='withdrawn'`，`embedding_status='not_applicable'`；
- **向量删除在审核事务内**（schema §4.4：`DELETE FROM mentor_embeddings WHERE mentor_id=:id`）——与 approve 的"事务外尽力而为"**不对称是有意的**：下架必须确定生效（公开立即消失），写入可以事后重试；
- 双兜底：删除失败时，RAG 返回引用前逐条复核 `status='approved'`（`chat._run_rag` 已实现），withdrawn 条目不会出现在引用中；
- 迟到写入保护（对应后端②文档"向量回写前复核状态与版本"）：`build_for_mentor` 的状态复核与向量 upsert 在**同一事务/同一 session** 内完成，approve 流程读到的 status 是提交点 A 之后的最新值；并发 withdraw 的极端竞态由 withdraw 事务内 `DELETE` 兜底清理，且检索层 `JOIN mentors ... status='approved'` 使任何残留向量不可见——三层保护（状态复核 / 事务内删除 / 检索过滤）覆盖"迟到结果恢复旧索引"场景；
- 幂等：已 withdrawn → 200。

### 5.6 `POST /api/review/{id}/restore`（api.md §2.6 + schema §4.4）

- 无请求体；判定：`expected='withdrawn'`，`new='pending'`，`embedding_status='not_applicable'`；
- 无索引动作；**不自动发布**（须重新 approve）；幂等：已 pending → 200。

### 5.7 `review_records`（api.md §2.7）

- 追加式，不更新不删除；`decision` ∈ submit/approve/reject/withdraw/restore；`previous_status` 对 submit 为 `null`；
- `reviewer`：开关关 `"anonymous"`；开关开 `"admin"`（后端②同口径）。

## 6. 错误码映射总表

| HTTP | message | 触发 |
|---|---|---|
| 200 | ok | 成功 / 同结论幂等 |
| 400 | `reason 不能为空` / `reason 超过 500 字上限` / 分页参数错误 | §2.4 / §2.5 / §2.1 |
| 401 | `需要管理员令牌` | 开关开且 `X-Admin-Token` 缺失/错误 |
| 404 | `导师条目不存在` | id 不存在 |
| 409 | `当前状态不允许此操作`（后端②口径） | 非法迁移；**`data.status` 回带当前状态** |
| 503 | `知识库暂时不可用，请稍后再试` | DB 不可用 / approve 索引阶段数据库异常 |
| 500 | `服务内部错误` | 未吸收异常 |

## 7. 向量索引衔接总表（与后端③ `indexer.py` 的接口）

| 审核动作 | indexer 入口 | 调用时机 | 失败处理 |
|---|---|---|---|
| approve | `build_for_mentor(session, id)` | 提交点 A 后、响应前（同步，经 `session_scope()` 桥接） | 一律置 `failed`（含 provider 未配置，§9-3），**审核结论不变**，`--retry-failed` 修复 |
| reject / restore | 无（`not_applicable`，pending 无向量，§9-2） | — | — |
| withdraw | 事务内直接 `DELETE mentor_embeddings` | 审核事务内 | 失败随事务回滚；RAG status 复核兜底 |
| 运维修复 | `python -m app.services.indexer --mentor-id N` / `--retry-failed` / `--all` | 任意时刻 | 幂等 |
| embedding 未配置 | provider `available=False` → `failed`（§9-3） | — | RAG 降级关键词检索，审核流程照常 |

## 8. 测试要点（对照 acceptance A8-F4 与 api.md 判据）

| 用例 | 期望 |
|---|---|
| 提交 → pending 列表可见 → approve | 200；公开详情/列表可见；`embedding_status=ready`（mock provider）；向量行存在 |
| approve 重复调用 | 200；记录与向量不重复 |
| reject → 公开视角 404；对其 approve | 404 / 409 且 `data.status="rejected"` |
| withdraw → 公开详情 404；RAG 引用不含它；向量行已删 | 404 / 无引用 / 行删除 |
| restore → 回 pending，不自动发布 | 审核列表重新可见 |
| `reason` 缺失 / 501 字 | 400（报出具体原因） |
| 开关开、无 token / 错 token | 401 信封 |
| provider 未配置时 approve | 200 + `embedding_status=failed`（§9-3）；RAG 关键词降级照常；`--retry-failed` 可补 |
| DB 断连（各写接口） | 503 信封 |
| 并发双 approve | 一个 200、一个 409（T09） |

## 9. 口径决议与待确认（2026-11-04 后端③定）

**已定口径**：

1. **approve 索引阶段数据库异常 → 响应 503**，客户端重试命中幂等 200 后重新索引（闭环）。api.md §2.3 的 `embedding_status` 响应值只列 ready/failed，不引入 pending 中间态；
2. **reject 不防御性删向量** → 状态机保证 pending 无向量（有向量仅 approved；离开 approved 均已在事务内删除/置空），检索与引用层另有双重过滤，无需多余 DB 往返；
3. **provider 未配置（approve 时未尝试）→ `embedding_status="failed"`** → 与 api.md §2.3"失败 failed、后台重试"一致；`not_applicable` 仅用于非 approved 条目与种子导入场景（schema §5），避免管理员把"需要向量但没配"误读为"无需向量"；`indexer` 已按此对齐。

**架构决定（按后端②方案实施）**：

4. **审核仓储采用 psycopg** + `backend/sql/001_phase2.sql`（全新空库手工建表）+ `requirements-dev.txt`——与冻结架构（asyncpg/Alembic 唯一体系）的差异作为书面豁免**记录进 P2-14"分析到设计调整说明"**；`db/session.py` 的 asyncpg 体系继续服务 RAG/会话/种子，两者并存、互不改动。**并存下的衔接约定：仓储管状态、`indexer` 管向量、`session_scope()` 桥接**——approve 审核事务提交后，路由经 `session_scope()` 调 `indexer.build_for_mentor`（见 §5.3/§7）。

**待确认（保留）**：

- **重试入口归属**：`repository.index(...)`（后端②仓储内）vs `indexer` 函数/CLI（后端③，§7）——索引构建与失败修复属后端③职责边界，建议统一到 `indexer`、后端②只调用；涉及双方代码，待后端②签收本文时一并确认。

## 10. 与 RAG（P2-04）的既有衔接（后端③已实现，供后端②对接确认）

- `chat._run_rag` 检索与引用**逐条复核 `status='approved'`**：withdrawn/rejected 条目即使向量残留也不会被引用（§5.5 双兜底的第二层）；
- 关键词降级检索同样只查 `status='approved'`；
- `embedding_status` 的修复入口：`python -m app.services.indexer --retry-failed`（approve 后失败的后台重试即此命令，后端②无需自建）。

## 11. 与后端②《导师库接口文档》（v1.2，2026-11-04）的对齐

该文档面向接口使用者（前端/审查测试），本文面向实现者——同一冻结契约的两份落地读物，互补不合并。已对齐口径：非数字 id → 422、`reviewer=admin`、409 message"当前状态不允许此操作"、`USE_SEED_DATA` 语义（示例模式提交 503，避免静默内存存储）、提交频控按直连 IP 计数不信任转发头、迟到写入保护（§5.5）。

架构决定与衔接约定见 §9-4（psycopg 仓储按后端②方案实施，`session_scope()` 桥接索引）；重试入口归属待后端②签收本文时确认（§9）。

## 12. 落地记录（只增不改）

- 2026-11-04：后端③起草 v0.1。依据：`api.md` v1.2 §0/§2、`database_schema.md` §4.1–4.4、`2026-10-30-decisions.md` D23、`backend/app/services/indexer.py`（已实现）。
- 2026-11-04：v0.2——吸收后端②《导师库接口文档》v1.2 已收口口径（422 / `admin` / 409 措辞 / `USE_SEED_DATA`）。
- 2026-11-04：v0.3——§9 口径决议（三项已定、架构按后端②方案豁免并定 `session_scope()` 衔接约定、重试入口保留）；`indexer.build_for_mentor` 对齐"provider 未配置 → failed"。待后端②评审签收；实现与本文的偏差追加至本节，不改写历史。
