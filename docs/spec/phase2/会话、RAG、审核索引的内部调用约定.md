# 会话、RAG、审核索引的内部调用约定

> 版本：v1.0（2026-11-04，汇总稿）
> 定位：把 `conversation_and_chat_backend_1.md`（后端①）、`导师库接口文档_backend_2.md`（后端②）、`rag_services_backend_3.md`（后端③）三份文档**合并成一张内部调用图**：谁调谁、传什么、谁提交事务、异常怎么传、降级怎么标。
> 边界：**公开 HTTP 契约以 `docs/spec/api.md` v1.2 为准**（含 §0 信封、§3 对话）；表结构以 `docs/spec/phase2/database_schema.md` 为准；本文只写内部约定，不改契约、不改表。
> 维护：三方任一改动函数签名或事务边界须同步本文并记 §9（只增不改）。

## 1. 三方职责与"唯一写方"矩阵

| 表 | 唯一写方 | 只读方 | 备注 |
|---|---|---|---|
| `sessions` / `messages` | **会话层（后端①）** `app/services/conversation.py` | 无 | RAG 明确不读写（RAG 文档 §6） |
| `mentors`（业务字段、`status`） | **审核层（后端②）** 审核事务内 `UPDATE ... RETURNING` | 查询接口、RAG 检索（只 `status='approved'`） | RAG 不写业务字段 |
| `mentors.embedding_status` | **索引层（后端③）** `indexer` | 审核详情只读展示 | 审核事务内只写初值（`pending`），最终值由 indexer 回写 |
| `review_records` | **审核层（后端②）** 只追加 | 审核详情只读 | RAG / 会话都不碰 |
| `mentor_embeddings` | **索引层（后端③）** `indexer`（upsert/delete） | RAG 检索只读 JOIN | 写在审核事务**之外** |

一句话记住三块边界：**会话只管对话历史；RAG 只读检索、不写库；索引只写向量、不碰状态机。**

## 2. 共享数据结构（三份文档出现的值对象）

| 类型 | 定义处 | 字段 | 谁生产 → 谁消费 |
|---|---|---|---|
| `ContextMessage` | `services/conversation.py` | `role`、`content`、`citations[]` | 会话 → RAG（`_run_rag` 的 `context` 入参） |
| `RewriteResult` | `services/query_rewriter.py` | `search_query`、`intent_summary`、`constraints`、`degraded`、`degrade_reason` | query_rewriter → `_run_rag` |
| `VectorHit` | `data/vector_store.py` | `mentor_id`、`distance`、`mentor` | 向量检索 → `_run_rag` → `Candidate` |
| `Candidate` | `services/reranker.py` | `mentor_id`、`mentor`、`distance`、`keyword_score` | `_run_rag` → reranker |
| `RerankedPick` | `services/reranker.py` | `mentor_id`、`reason`、`matched_fields` | reranker → `_run_rag` → `Reference` |
| `Reference`（对外） | `routers/chat.py` | `mentor_id`、`mentor_name`、`field`、`snippet`、`url`、`reason` | `_run_rag` → 路由 → 响应 + `messages.citations` |

统一写进 `messages.citations` 的是 `Reference` 的字典形式（会话层负责落库，RAG 不落库）。

## 3. 链路一：对话（`POST /api/chat`）

### 3.1 时序与提交点

```text
路由 chat()                                     会话层 conversation            RAG 层 _run_rag
  ① 频控（chat_rate_limit 依赖，429）
  ② 校验（空白/超长 → 400）
  ③ 会话   ── create_session / touch_session ──▶（410 = SessionExpired）
  ④ 提交点 A ── session.commit()               （sessions 落库）
  ⑤ 上下文 ── load_context + truncate_context ─▶ 返回 list[ContextMessage]
  ⑥ 提交点 B ── append_message(user) + commit  （用户提问先落库）
  ⑦–⑩ ───────────────────────────────────────▶ _run_rag(session, context, message)
                                                  → (reply, references, no_relevant_info, degraded)
  ⑪ 提交点 C ── append_message(assistant, citations=references) + commit
  ⑫ 组装信封 {code:0, message:"ok", data:{session_id, reply, references, no_relevant_info}}
```

- `_run_rag` 位于 `app/routers/chat.py`，私有函数，签名 `(session, context, message) -> (reply, references, no_relevant_info, degraded)`；
- RAG 只读 `session`（检索用），**不 commit、不写 `sessions`/`messages`**；
- 提交点 A/B/C 全部由路由持有：A 避免长耗时期间持事务，B 保证提问可追溯，C 保证库与响应一致。

### 3.2 `_run_rag` 内部六步与降级标记

| 步 | 调用 | 降级条件 | 标记 |
|---|---|---|---|
| ⑦ 意图总结 | `await query_rewriter.summarize(context, message)` | LLM 未配置/失败/JSON 非法/`search_query` 空 → 用原始 `message` | `rewrite` |
| ⑧ 检索（主） | `provider.embed_query(q)` → `PgVectorStore(session).search(vec, top_k=RAG_RECALL_K)` | provider 不可用 / `EmbeddingError` / 索引为空 → 关键词路径 | `vector` |
| ⑧ 检索（降级） | `KeywordRetriever(mentors).retrieve_scored(q, top_k=RAG_RECALL_K)` | 候选为空 → 直接返回"暂无相关信息" | — |
| ⑨ 重排 | `await reranker.rerank(q, candidates, top_k=RAG_RETURN_K)` | LLM 未配置/输出非法 → 距离升序/匹配分降序 + 模板 `reason` | `rerank` |
| ⑨' 复核 | 逐条复核 `mentors.status == "approved"` | 不通过则丢弃该条 | — |
| ⑩ 生成 | `await asyncio.to_thread(generator.generate, q, refs)` | 无候选→跳过；LLM 失败→`MockGenerator` | `generate` |

三条硬约定：

1. **检索候选一律先过滤 `approved`**：向量路径由 SQL 保证（`JOIN mentors ... WHERE status='approved'`），关键词路径与重排后都要复核；
2. **`degraded` 只用于日志与观测**，不改变响应结构（`api.md` §3 的"逐层降级、结构不变"）；
3. 无结果时 `reply="知识库中暂无相关信息"`、`references=[]`、`no_relevant_info=true`，不允许编造。

### 3.3 数据来源必须同源（约定）

`_run_rag` 的 `mentors`（关键词路径）与向量路径**必须取自同一份已发布数据**（`mentors` 表 `status='approved'`），
**不得**回退到 `app/data/seed_data.py` 的内存对象——否则同一问题在两条路径下会命中不同条目（见 §8 冲突 C4）。

## 4. 链路二：审核（`/api/review/**`，后端②）

### 4.1 状态机与事务

```text
POST /api/review/{id}/{approve|reject|withdraw|restore}
  ① 鉴权（REVIEW_AUTH_ENABLED=true 时校验 X-Admin-Token，缺/错 → 401）
  ② BEGIN    SELECT ... FOR UPDATE（行锁）
  ③ 校验迁移合法性（非法 → 409，data.status 回带当前状态）
  ④ UPDATE mentors（status / embedding_status）+ INSERT review_records
  ⑤ COMMIT   ← 审核提交点
  ⑥ approve 专属：索引衔接（见 §4.2）
```

- 幂等：同一目标态重复调用 → 200，**不追加记录、不覆盖理由、不重建索引**；
- 迁移集合（唯一合法）：`pending→approved`、`pending→rejected`、`approved→withdrawn`、`withdrawn→pending`；
- `reviewer`：鉴权开启记管理员标识（后端②文档写作 `admin`），关闭记 `anonymous`；令牌不入库；
- 下架在**审核事务内**删除 `mentor_embeddings` 行；驳回不防御性删（pending 无向量由状态机保证，检索层再过滤）。

### 4.2 approve 与索引的衔接（跨后端②③）

```text
审核事务（④⑤）提交后
  路由 ── session_scope() ──▶ await indexer.build_for_mentor(session, mentor_id)
                              → "ready" | "failed"    （内部 embed + PgVectorStore.upsert，不 commit）
  session_scope 退出即提交 ← 索引提交点
  响应 {id, status:"approved", embedding_status:"ready"|"failed"}
```

| 情形 | 行为 |
|---|---|
| 向量化成功 | `embedding_status="ready"` |
| provider 未配置 / `EmbeddingError` | `embedding_status="failed"`，**审核结论不变**，不抛给调用方（indexer 内部吸收） |
| 索引阶段数据库异常 | 上抛 → 审核接口返回 **503**；客户端重试命中幂等 200 后再索引 |
| 迟到向量保护 | 回写前复核 `status` 与版本，避免迟到结果恢复旧索引 |
| 重试入口 | `indexer.retry_failed(session)` / CLI `python -m app.services.indexer --retry-failed`（无后台调度器） |

> 并发：状态迁移持行锁，两个 approve 只有一个能成功，另一个读当前状态返回 409（或同态幂等 200）。

## 5. 链路三：索引维护（`app/services/indexer.py`，后端③）

| 函数 | 签名 | 谁调用 | 事务 |
|---|---|---|---|
| `build_for_mentor` | `(session, mentor_id) -> "ready"\|"failed"\|"not_applicable"` | 审核 approve 之后 | 不 commit（调用方 `session_scope` 提交） |
| `drop_for_mentor` | `(session, mentor_id) -> "not_applicable"` | 下架、修复 | 同上 |
| `rebuild_all` | `(session) -> dict[str,int]` | 运维 CLI `--all` | CLI 自行 commit |
| `retry_failed` | `(session) -> dict[str,int]` | 运维 CLI `--retry-failed`、后台重试 | 同上 |

- 前置条件：`mentor.status == "approved"`，否则删残留向量并返回 `not_applicable`；
- 只写 `mentor_embeddings` 与 `mentors.embedding_status`，不碰 `status`/`review_records`。

## 6. 事务边界总表（最容易出错的地方）

| 提交点 | 归属 | 位置 | 提交内容 | 失败后果 |
|---|---|---|---|---|
| 对话 A | 会话层 | 会话创建/续期后 | `sessions` | 长事务占连接池 |
| 对话 B | 会话层 | user 消息写入后 | `messages(user)` | 提问丢失，无法追溯 |
| 对话 C | 会话层 | assistant 消息写入后 | `messages(assistant)` + `citations` | 库与响应不一致、下轮上下文缺一条 |
| 审核 | 审核层 | 状态 + 审核记录更新后 | `mentors.status` + `review_records` | 状态与审计不一致 |
| 索引 | 索引层 | `session_scope()` 退出 | `mentor_embeddings` + `embedding_status` | 索引缺失（`failed`），审核结论不受影响 |

规则：

1. **同一事务内不混写两张不同归属的表**（如审核事务里不写 `mentor_embeddings`）；
2. `conversation.py` / `indexer` 的函数**一律不 commit**，提交点只在路由或 `session_scope()` 的调用方；
3. 数据库不可用**不降级**：对话与提交/审核一律 503，不静默用内存存储。

## 7. 错误码与降级总表

| 场景 | 层 | HTTP | `message` 口径 | 是否降级 |
|---|---|---|---|---|
| 输入空白 / 超长 | 会话 | 400 | `message 不能为空` / `message 超过 N 字上限` | 否 |
| 会话不存在/过期/非法 id | 会话 | 410 | `会话已失效，请开启新会话` | 否 |
| 提交频控 / 对话频控 | 会话、审核 | 429 | `请求过于频繁，请稍后再试` / `提交过于频繁，请稍后再试` | 否 |
| 会话失败（DB 异常） | 会话 | 503 | `知识库暂时不可用，请稍后再试` | 否 |
| 总结 LLM 失败 | RAG | 200 | 结构不变 | 是（`rewrite`） |
| embedding 不可用/失败/无索引 | RAG | 200 | 结构不变 | 是（`vector`） |
| 重排 LLM 失败 | RAG | 200 | `reason` 变模板 | 是（`rerank`） |
| 生成 LLM 失败 | RAG | 200 | Mock 拼装 | 是（`generate`） |
| 检索候选为空 | RAG | 200 | `知识库中暂无相关信息` + `no_relevant_info=true` | 非降级 |
| 字段类型错误 | 全部 | 422 | `字段类型不正确` | 否 |
| 非 approved 条目对公众 | 查询/审核 | 404 | `导师条目不存在` | 否 |
| 非法状态迁移 | 审核 | 409 | `当前状态不允许此操作` + `data.status` | 否 |

## 8. 三份文档之间的口径冲突与待确认（重要）

| # | 冲突点 | 现状 | 建议 |
|---|---|---|---|
| C1 | **`_run_rag` 归属** | RAG 文档 §1/§3 说 `_run_rag` 由后端③主改、位于 `chat.py`；会话文档 §12 说 `chat.py` 由后端①把留白空出 | 合并顺序：先合后端①（路由与会话），再由后端③覆盖同名函数；合并时以 RAG 文档签名为准 |
| C2 | **数据库驱动两套** | P2-02 数据层固定 `asyncpg`；后端②文档写"仓储内部用 psycopg" | **必须统一**（建议统一 asyncpg + `app/db/session.py` 唯一连接入口），否则两个连接池、两套事务，`session_scope` 桥接失效 |
| C3 | **索引重试入口** | RAG 文档 §9-4 建议统一到 `indexer`；后端②文档 §5 写 `repository.index(repository.get(id))` | 待后端②签收；建议保留 `indexer.retry_failed()` 作为唯一入口，后端②只调用 |
| C4 | **数据同源性** | `USE_SEED_DATA=true` 时 `/api/mentors` 读内存种子，而会话/RAG 读数据库 | 联调与演示统一设 `USE_SEED_DATA=false`；或明确"示例模式只用于浏览，对话/提交/审核一律 503" |
| C5 | **频控实现重复** | 会话用 `dependencies.chat_rate_limit`；后端②另有 `SUBMIT_RATE_LIMIT_PER_MINUTE` 的 IP 计数 | 抽同一个限流工具（同键口径：直连 IP、不信任转发头），避免两套滑动窗口 |
| C6 | **`embedding_status` 中间态** | 数据库 CHECK 允许 `pending`；RAG 文档 §9-1 说响应不引入 `pending` | 保留枚举但**响应值只用** `ready`/`failed`/`not_applicable` |
| C7 | **测试层级不同** | 后端②用模拟数据库连接测接口与状态机；后端①/③用真实 PostgreSQL | 验收时注明：状态机与信封可用 mock 覆盖，事务/并发/向量必须在真实库复跑 |
| C8 | **`reviewer` 取值** | 后端②写"开启鉴权记 `admin`"；api.md §2.7 只写"管理员标识" | 统一为固定字符串 `admin`，令牌不入库；用户体系上线后另行升版 |

## 9. 端到端验收顺序（三块串起来跑一遍）

```text
1. POST /api/mentors                  → 201，status=pending（写入 submit 记录）
2. GET  /api/review/pending           → 可见该条目
3. GET  /api/review/{id}              → item.embedding_status = not_applicable
4. POST /api/review/{id}/approve      → 200，status=approved，embedding_status=ready|failed
5. GET  /api/mentors/{id}             → 200（公开可见）
6. POST /api/chat（不带 session_id）   → 200，签发 session_id；命中该条目时 references 含它的 id
7. POST /api/chat（回传 session_id）   → 200，上下文中出现上一轮问答
8. POST /api/review/{id}/withdraw     → 200，向量行被删除
9. GET  /api/mentors/{id}             → 404；再问同一问题 → references 不得出现该条目
10. POST /api/review/{id}/restore     → 200，status=pending（不自动发布）
```

判据：任一环节响应必须是统一信封；4 的 `embedding_status` 为 `failed` 时**不影响** 5 的可见性；9 是"引用前复核状态"的最终验证点。

## 10. 变更记录

| 版本 | 日期 | 变更 |
|---|---|---|
| v1.0 | 2026-11-04 | 汇总三份后端文档：唯一写方矩阵、共享值对象、三条链路时序、事务提交点总表、错误码与降级总表、8 条口径冲突（C1–C8）、端到端验收顺序 |
| v1.1 | 2026-11-08 | 审查核对 §8 冲突 C1–C8，不改原文，结论记此：C1 已解决（`_run_rag` 位于 `app/routers/chat.py`，签名同 §3.2）；C2 已解决（全仓库统一 asyncpg，唯一引擎 `app/db/session.py`，无 psycopg）；C3 已解决（重试入口唯一，`indexer.retry_failed` / CLI `--retry-failed`）；C4 已解决（`USE_SEED_DATA` 默认改 false，种子回退仅限浏览接口且需显式开启）；C6 已解决（`pending` 仅事务内中间态，对外响应只出 `ready`/`failed`/`not_applicable`）；C7 已解决（测试全部真库夹具 `conftest.db_ready`，连不上即 skip）；C8 已解决（`reviewer` 统一：鉴权开 `admin`、关 `anonymous`，令牌不入库）；C5 悬着（`dependencies.chat_rate_limit` 与 `core/submission_limit.py` 两套实现，键口径一致——直连 IP、不信任转发头——抽公共滑动窗口留迭代二）。依据见 `docs/process/phase2/2026-11-08-branch-merge-record.md` §1 |
