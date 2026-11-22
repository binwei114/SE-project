# 对话服务（`conversation.py`）与 chat 路由编排约定

> 版本：v1.2（2026-11-01 草案；2026-11-02 追加 §12「实现落地记录」；2026-11-22 追加 §13「会话历史读取（P4-10）」）
> 定位：规定 `backend/app/services/conversation.py` 与 `backend/app/routers/chat.py` 的**接口与调用方式**——会话创建/续期/读取、消息追加、上下文截断，以及 `POST /api/chat` 的编排顺序、事务提交点、错误码与降级口径。
> 边界：**HTTP 契约以 `docs/spec/api.md`（v1.2 冻结）§3 为准**，本文只把契约落成实现约定，不新增对外字段、不改错误码；数据层用法见 `docs/spec/db_usage.md`；表结构见 `docs/spec/phase2/database_schema.md`。
> 本文只写约定，不含实现改动。

## 1. 范围与不做的事

**本文明确**：会话生命周期 API、上下文截断算法、`POST /api/chat` 的 11 步编排、5 个事务提交点、错误码映射、降级矩阵、并发与日志口径、依赖的配置项。

**本文不做**：会话删除/重命名/搜索/导出接口、旧匿名会话认领（不做）、SSE 流式（不做）、收藏对比（迭代二）、`query_rewriter`/`reranker` 的算法细节（见 `backend_RAG开发计划.md`）。

> 2026-11-22 增补（P4-10）：会话**列表与读取**已实现，见 §13；§1 原“列表/读取不提供”的表述不再适用。

## 2. 现状与差距

| 项 | 现状（`backend/app/routers/chat.py`） | 本约定要求 |
|---|---|---|
| 处理函数 | 同步 `def chat(...)` | `async def chat(...)`（要 await 会话与检索） |
| 数据来源 | `SEED_MENTORS`（内存） | 数据库（`mentors` + `mentor_embeddings`） |
| `session_id` | 原样回显，不建会话、不落库 | 后端签发、TTL 7 天、过期 410 |
| 多轮上下文 | 无 | `load_context()` + 截断后参与意图总结 |
| `references[].reason` | 缺失 | 必填（LLM 重排或模板理由） |
| 频控 / 400 / 410 / 429 | 仅 400 | 按 §7.5 错误码表 |
| 编排位置 | 路由内直接调检索+生成 | 路由只编排；SQL 归 `conversation.py`，检索/生成归 services |

## 3. 模块划分与调用关系

```text
POST /api/chat
  └─ app/routers/chat.py            仅编排：校验 → 会话 → 上下文 → 检索 → 重排 → 生成 → 落库 → 组装信封
       ├─ app/services/conversation.py   会话与消息（唯一写 sessions/messages 的模块）
       │     ├─ app/db/session.py        AsyncSession（不自行开引擎）
       │     └─ app/db/models.py         ChatSession / Message
       ├─ app/services/query_rewriter.py 多轮上下文 → 意图/约束/search_query（降级=原始 message）
       ├─ app/services/embedding.py      embed_query → 1024 维（不可用则降级）
       ├─ app/data/vector_store.py       PgVectorStore.search(K=10)
       ├─ app/services/retriever.py      关键词检索（向量不可用时的降级路径）
       ├─ app/services/reranker.py       候选 → mentor_id + reason（降级=距离/匹配度排序+模板理由）
       └─ app/services/generator.py      reply（降级=MockGenerator）
```

职责硬约束：

- **只有 `conversation.py` 读写 `sessions` / `messages`**，其他模块不得直接建/改会话；
- 路由**不写 SQL**：需要数据就调 service；需要会话对象就 `Depends(get_db_session)` 传入；
- `conversation.py` 的方法**一律接收外部传入的 `AsyncSession`，不自己 commit**（提交点由路由控制，见 §7.4）。

## 4. 数据依据

| 表 | 本约定用到的字段 | 语义 |
|---|---|---|
| `sessions` | `session_id`(UUID) / `created_at` / `last_active_at` / `expires_at` | `expires_at = now() + SESSION_TTL_DAYS`；每次有效请求续期 |
| `messages` | `id`(递增) / `session_id` / `role` / `content` / `citations`(JSONB) / `created_at` | `role ∈ user/assistant`；`citations` 存本次 `references` 数组（见 §7.3-⑫） |

- 上下文顺序**以 `messages.id` 升序**为准（不依赖 `created_at`，同毫秒写入时不可靠）；
- 会话过期判定只用 `expires_at > now()`，不做软删除；惰性清理即可（§5.5）。

## 5. `app/services/conversation.py` 接口定义

### 5.1 数据结构与异常

```python
@dataclass(frozen=True)
class ContextMessage:          # 截断后的上下文（不绑定 ORM 对象，便于单测）
    role: str                  # "user" | "assistant"
    content: str
    citations: list[dict] = field(default_factory=list)


class SessionExpired(Exception):
    """会话不存在或已过期 → 路由映射为 410（api.md §3）。"""
    def __init__(self, session_id: str | None) -> None: ...
```

### 5.2 方法清单（全部 `async`，全部接收 `session: AsyncSession`）

| 方法 | 签名 | 行为 | 是否提交 |
|---|---|---|---|
| 创建会话 | `create_session(session) -> UUID` | `INSERT sessions(expires_at = now()+TTL) RETURNING session_id`；`last_active_at` 走默认值 | 否 |
| 续期/校验 | `touch_session(session, session_id) -> None` | `UPDATE sessions SET last_active_at=now(), expires_at=now()+TTL WHERE session_id=:sid AND expires_at>now() RETURNING session_id`；**无返回行 → raise `SessionExpired`** | 否 |
| 追加消息 | `append_message(session, session_id, role, content, citations=None) -> int` | `INSERT messages`；返回新 `id`；`citations` 为空写 `[]` | 否 |
| 读取历史 | `load_context(session, session_id, limit=50) -> list[ContextMessage]` | 按 `id` 升序取**完整**历史（默认最多 50 条，防爆内存）；**不续期、不截断** | 否 |
| 过期清理 | `prune_expired(session) -> int` | `DELETE sessions WHERE expires_at<now()`（`messages` 级联删除）；返回删除条数 | 否 |

附加**纯函数**（无 IO，可直接单测）：

```python
def truncate_context(messages: list[ContextMessage],
                     max_turns: int | None = None,
                     max_tokens: int | None = None) -> list[ContextMessage]: ...
def estimate_tokens(text: str) -> int: ...
```

> 默认值取 `settings.CONTEXT_MAX_TURNS` / `settings.CONTEXT_MAX_TOKENS`；显式传参优先（便于测试）。

### 5.3 调用方式（在路由中）

```python
from app.services.conversation import (ContextMessage, SessionExpired, append_message,
                                       create_session, load_context, touch_session,
                                       truncate_context)

# 新建：拿到 UUID（此时未提交）
sid = await create_session(session)

# 续期/校验：过期即抛 SessionExpired
try:
    await touch_session(session, sid)
except SessionExpired:
    raise HTTPException(status_code=410, detail="会话已失效，请开启新会话")

# 读历史 + 截断（截断只影响送入 LLM 的上下文，不删库）
history = await load_context(session, sid)
context = truncate_context(history)

# 追加消息
await append_message(session, sid, "user", message)
await append_message(session, sid, "assistant", reply, citations=references)
```

## 6. 上下文截断规则（必须可测试）

| 规则 | 取值 |
|---|---|
| 输入 | `load_context()` 返回的完整历史（`id` 升序） |
| 限额来源 | `CONTEXT_MAX_TURNS=10`（按**轮**=user+assistant 对）与 `CONTEXT_MAX_TOKENS=4000`（按估算 token），**先到者为准** |
| 选取方向 | 从**最新**消息向前取，直到任一限额用尽 |
| token 估算 | `estimate_tokens(text) = len(text)`（中文 1 字≈1 token；英文按字符数属**保守高估**，宁可少放） |
| 成对约束 | 结果**不得以 `assistant` 开头**：若截断后首条为 `assistant`，丢弃该条（连带其后的 user 失去配对也一并丢弃） |
| 截断粒度 | **整条丢弃**，不切半条消息；`citations` 不计入 token |
| 输出顺序 | 保持 `id` 升序（旧→新） |
| 失败处理 | 历史为空 → 返回 `[]`，编排按"无上下文"继续进行（不影响首轮问答） |

```python
# 期望行为（测试用例口径）
# 12 轮、每轮 200 字：max_turns=10 → 返回最后 10 轮（20 条），首条为 user
# 2 轮、每轮 3000 字：max_tokens=4000 → 仅返回最后 1 轮（user+assistant）
# 历史首条是 assistant（异常数据）：丢弃该条，结果首条为 user 或为空
```

## 7. `POST /api/chat` 编排约定（`app/routers/chat.py`）

### 7.1 函数签名与依赖

```python
@router.post("", response_model=ChatEnvelope)
async def chat(
    request: ChatRequest,
    session: AsyncSession = Depends(get_db_session),   # 只开/关会话，不自动提交
) -> ChatEnvelope: ...
```

- 路由函数**只做编排**：不写 SQL、不实例化 engine；
- 所有异常最终由 `app/core/errors.py` 统一转成 `{code, message, data}` 信封（`code == HTTP 状态码`）。

### 7.2 请求 / 响应模型

```python
class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1)        # 去空白后再判空，见 7.3-②
    session_id: str | None = None                  # 空字符串按"未传"处理

class Reference(BaseModel):                        # 注意：现有实现缺少 reason，需补齐
    mentor_id: int
    mentor_name: str
    field: Literal["research_directions", "topics", "description", "tags", "papers"]
    snippet: str                                   # ≤ 200 字，条目内客观文本
    url: str                                       # 固定 /mentors/{id}
    reason: str                                    # 客观理由；重排降级时为模板理由

class ChatData(BaseModel):
    session_id: str
    reply: str
    references: list[Reference]
    no_relevant_info: bool

class ChatEnvelope(BaseModel):
    code: int = 0
    message: str = "ok"
    data: ChatData
```

### 7.3 编排顺序（11 步，顺序即约定）

| # | 步骤 | 实现要点 | 失败 → |
|---|---|---|---|
| ① | 频控 | 按客户端 IP 进程内计数，`CHAT_RATE_LIMIT_PER_MINUTE=60` | `429 请求过于频繁，请稍后再试` |
| ② | 校验输入 | `message.strip()` 为空 → 400；`len(message) > CHAT_MAX_INPUT_CHARS(2000)` → 400；类型错由 FastAPI → 422 | 400 / 422 |
| ③ | 会话解析 | `session_id` 为空/未传 → `create_session()`；非空 → `touch_session()` | `410 会话已失效，请开启新会话` |
| ④ | **提交点 A** | `await session.commit()`：会话创建/续期先落库，避免 LLM 长耗时期间持有未提交事务 | 503（库不可用） |
| ⑤ | 读上下文 | `history = load_context()` → `context = truncate_context(history)`（§6） | — |
| ⑥ | **提交点 B** | `append_message(user)` 后 `commit()`：先落库，LLM 失败也可追溯 | 503 |
| ⑦ | 意图总结 | `query_rewriter.summarize(context, message)` → `search_query`；失败/未配置 → 用原始 `message` | 降级 |
| ⑧ | 检索 | embedding 可用 → `embed_query` + `PgVectorStore.search(K=RAG_RECALL_K=10)`；不可用 → `KeywordRetriever`（内部标记 `degraded=vector`） | 降级 |
| ⑨ | 重排 | `reranker.rerank(query=search_query, candidates=10)` → 取前 `RAG_RETURN_K=3`，**逐条复核 `status="approved"`**；重排失败 → 距离/匹配度排序 + 模板 `reason` | 降级 |
| ⑩ | 生成 | 候选为空 → 跳过生成，`reply="知识库中暂无相关信息"`；否则 `generator.generate(search_query, refs)`，失败 → `MockGenerator` | 降级 |
| ⑪ | **提交点 C** | 无结果时仍写 assistant 消息（`content=reply`, `citations=[]`） | 503 |
| ⑫ | 组装 | `no_relevant_info = len(references) == 0`；`references[].url = f"/mentors/{id}"`；`session_id` 回传当前会话 | — |
| ⑬ | 返回 | `{code:0, message:"ok", data:{...}}` | — |

> 步骤 ⑩ 与 ⑪ 的顺序：**先定稿 reply 再落库**，保证库里的 `content` 与响应一致。

### 7.4 事务与提交点

| 提交点 | 时机 | 提交内容 | 不提交的后果 |
|---|---|---|---|
| A | 会话创建/续期后 | `sessions` | 长耗时 LLM 调用期间持有事务，连接池被占 |
| B | user 消息写入后 | `messages(user)` | LLM 失败时用户提问丢失，无法回溯 |
| C | assistant 消息写入后 | `messages(assistant)` + `citations` | 响应与库不一致，下一轮上下文缺一条 |

- 三个提交点之间**不得**再插入写操作；
- 任一 4xx/5xx 前若已开启事务需 `rollback`（`get_db_session` 已在异常时 rollback）；
- 数据库不可用 → 统一 `503`，不静默返回空答案。

### 7.5 错误码表

| HTTP | `message` | 触发 |
|---|---|---|
| 400 | `message 不能为空` / `message 超过 2000 字上限` | ① 校验 |
| 410 | `会话已失效，请开启新会话` | `SessionExpired`（不存在或超过 TTL） |
| 422 | `字段类型不正确` | 请求体类型不符（FastAPI 默认，需转信封） |
| 429 | `请求过于频繁，请稍后再试` | 频控 |
| 500 | `服务内部错误` | 未被降级吸收的异常 |
| 503 | `知识库暂时不可用，请稍后再试` | 数据库/连接不可用 |

### 7.6 降级矩阵（响应结构均不变）

| 依赖 | 不可用时 | 影响 |
|---|---|---|
| embedding provider（`available=False`） | 关键词检索（`KeywordRetriever`） | `references` 仍为 3 条以内；`reason` 用模板 |
| 向量索引为空（`mentor_embeddings` 0 行） | 同上 | — |
| query_rewriter（LLM 不可用） | 用原始 `message` 检索 | — |
| reranker（LLM 不可用） | 距离/匹配度排序 + 模板 `reason` | `reason` 引用命中字段名 |
| generator（LLM 不可用/无 key） | `MockGenerator` 拼装 | `reply` 为模板文本 |
| 数据库不可用 | **不降级**，返回 503 | 会话与消息必须有落库 |

### 7.7 并发与非幂等

- 同一 `session_id` 的并发请求**不保证顺序**（本期不引入 advisory lock / 队列）；前端应串行发送；
- `POST /api/chat` 非幂等：同一条 `message` 重复提交会产生多条消息；
- 不同 `session_id` 之间互不影响。

### 7.8 日志（便于复跑取证）

每请求至少记录：`session_id`、`message_len`、`context_msgs`、`degraded`（`vector|rewrite|rerank|generate` 标记集合）、`candidates`、`refs`、分段耗时（`session/retrieve/rerank/generate/persist`）。不记录 `EMBEDDING_API_KEY`、`ADMIN_TOKEN` 等密钥。

## 8. 依赖的配置项

| 变量 | 默认 | 用途 | 所属 |
|---|---|---|---|
| `SESSION_TTL_DAYS` | `7` | 会话 TTL | `config.py` 已有 |
| `CONTEXT_MAX_TURNS` | `10` | 上下文轮数上限 | **`config.py` 需新增**（`.env.example` 已有） |
| `CONTEXT_MAX_TOKENS` | `4000` | 上下文 token 上限（估算） | **需新增** |
| `CHAT_MAX_INPUT_CHARS` | `2000` | 单条输入上限 | **需新增** |
| `CHAT_RATE_LIMIT_PER_MINUTE` | `60` | 频控阈值（进程内） | **需新增** |
| `RAG_RECALL_K` | `10` | 向量召回候选数 | **需新增**（现有 `RAG_TOP_K` 仅作兼容别名） |
| `RAG_RETURN_K` | `3` | 重排后展示条数 | **需新增** |
| `EMBEDDING_*` | — | provider/维度/批大小 | 已有 |

> 新增项一律 `get_env(..., 默认值)` 读取，仓库只提交 `.env.example`。

## 9. 与前端约定

1. 前端**不生成** `session_id`：首次请求不带，之后原样回传响应里的值（存内存即可）；刷新后可通过 §13 历史接口找回有效会话；
2. 收到 `410`：清掉本地 `session_id`，提示"会话已失效"，下次提问自动新建；
3. 收到 `429`：按 `message` 文案提示，客户端退避重试；
4. **不得**发送 `history` 等字段（服务端忽略且不报错），多轮完全由服务端维护。

## 10. 验收要点（对应 `acceptance.md` A8-F1）

| 用例 | 期望 |
|---|---|
| 单轮提问（命中） | `references` 1–3 条，每条含 `mentor_id/field/snippet/url/reason`，且条目均为 `approved` |
| 多轮指代（"那他的课题是什么？"） | 第二轮能结合上一轮上下文命中同一导师 |
| 无结果 | `reply="知识库中暂无相关信息"`、`references=[]`、`no_relevant_info=true`，不编造 |
| 会话过期 | 传过期/伪造 `session_id` → 410，信封结构正确 |
| 参数非法 | 空白 `message` → 400；超 2000 字 → 400；类型错 → 422 |
| 频控 | 超过阈值 → 429 |
| 降级 | 关闭 embedding 后同一问题仍返回结构相同的响应（`reason` 为模板） |

## 11. 待组内确认

1. `RAG_RECALL_K`/`RAG_RETURN_K` 与现有 `RAG_TOP_K` 的命名收口（本文按 `.env.example` 口径）；
2. user 消息是否**先落库再调 LLM**（本文约定是，理由是失败可追溯）；
3. `citations` 是否存完整 `references`（本文约定完整存，便于后续会话读取）；
4. 同 `session_id` 并发是否引入串行化（本文约定不引入，靠前端串行）。

## 12. 实现落地记录（2026-11-02，[P2-06]）

### 12.1 落地文件

| 文件 | 内容 | 状态 |
|---|---|---|
| `backend/app/services/conversation.py` | `ContextMessage`、`SessionExpired`、`create_session`、`touch_session`、`append_message`、`load_context`、`prune_expired`、`estimate_tokens`、`truncate_context`、`to_llm_messages` | 新建，按 §5/§6 实现 |
| `backend/app/routers/chat.py` | `ChatRequest`/`Reference`、`_normalize_message`、`_rag_placeholder`、`async def chat(...)` 编排 | 重写（原为同步 + 内存示例数据） |
| `backend/app/dependencies.py` | `chat_rate_limit`（按 IP 单进程滑动窗口）、`reset_rate_limit`（测试用） | 新增依赖 |
| `backend/app/core/config.py` | `CONTEXT_MAX_TURNS`/`CONTEXT_MAX_TOKENS`/`CHAT_MAX_INPUT_CHARS`/`CHAT_RATE_LIMIT_PER_MINUTE`/`RAG_RECALL_K`/`RAG_RETURN_K` | 新增（默认 10/4000/2000/60/10/3） |
| `backend/tests/conftest.py`、`test_conversation_context.py`、`test_chat_api.py` | 见 §12.5 | 新建 |

职责约束已落实：**只有 `conversation.py` 读写 `sessions`/`messages`**；路由不写 SQL；`conversation.py` 的方法全部接收外部 `AsyncSession` 且**不 commit**（提交点 A/B/C 在路由内）。

### 12.2 RAG 空位（组内决定：完全空出）

`app/routers/chat.py::_rag_placeholder(context, message)` 当前**固定返回**：

```python
return "知识库中暂无相关信息", [], True     # reply, references, no_relevant_info
```

- 不构造检索、不调用 LLM，避免在 RAG 未实现时产生"看似可用"的半成品；
- 函数内已按 §7.3 ⑦–⑩ 写好接入清单（query_rewriter → embedding+vector_store → reranker → generator）与约束「RAG 服务不得写 `sessions`/`messages`」；
- **接入时只替换该函数内部**，路由的会话、频控、事务、信封、持久化均不变。

### 12.3 与 §7.3 的实际差异

| 步骤 | 实际行为 |
|---|---|
| ⑦ 意图总结 | 跳过（空位） |
| ⑧ 检索 | 跳过（空位）；因此在 RAG 接入前**不依赖** `mentor_embeddings`，也不读取 `mentors` |
| ⑨ 重排 | 跳过（空位） |
| ⑩ 生成 | 跳过：`reply` 固定 `知识库中暂无相关信息`，`references=[]`，`no_relevant_info=true` |
| ⑪ 提交点 C | **照常执行**：assistant 消息（含 `citations`，空位时为 `[]`）落库 |
| ⑫ 组装 | `references` 直接取 `citations`（空位时为空数组） |

其余步骤（①频控、②校验、③会话、④提交 A、⑤上下文截断、⑥提交 B、⑬信封）与 §7.3 完全一致。

### 12.4 配置项落地

| 变量 | 默认 | 读取处 |
|---|---|---|
| `SESSION_TTL_DAYS` | 7 | `conversation._ttl_interval()` |
| `CONTEXT_MAX_TURNS` / `CONTEXT_MAX_TOKENS` | 10 / 4000 | `conversation.truncate_context()` 默认值 |
| `CHAT_MAX_INPUT_CHARS` | 2000 | `chat._normalize_message()` |
| `CHAT_RATE_LIMIT_PER_MINUTE` | 60（`<=0` 关闭） | `dependencies.chat_rate_limit()` |
| `RAG_RECALL_K` / `RAG_RETURN_K` | 10 / 3 | 预留给 RAG 接入（当前未使用） |

### 12.5 测试

```bash
cd backend
python -m alembic upgrade head        # 首次或空库时
python -m pytest tests -q             # 数据库不可用 → 相关用例自动 skip
```

| 文件 | 用例数 | 覆盖 |
|---|---|---|
| `tests/test_conversation_context.py` | 8 | `estimate_tokens`、空历史、最近 10 轮、token 上限（含"至少保留最新 1 轮"）、孤立 assistant 丢弃、`to_llm_messages`、默认值取配置 |
| `tests/test_chat_api.py` | 17 | 首轮建会话并落库、多轮复用与消息成对追加、`session_id` 空白视为新建、未知字段忽略、未知/非法/过期会话 410、空白 400、超长 400、长度上限边界、类型不符 422、缺字段 422、429（含可关闭）、数据库异常 503 |

测试实现要点：`client` 为 session 级 `TestClient`，数据库断言通过 `client.portal.call(...)` 在同一事件循环执行（避免连接池跨 loop 复用）；`client` 主机名固定 `testclient`，频控键稳定。

### 12.6 前端联调方法（可稳定触发各类返回）

```bash
cd backend
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

```bash
# 1) 首次（不传 session_id）→ 200，签发 session_id
curl -s -X POST http://127.0.0.1:8000/api/chat -H "Content-Type: application/json" \
     -d '{"message":"我想做体系结构方向的研究"}'

# 2) 多轮（回传上一步的 session_id）→ 200，同一 session_id
curl -s -X POST http://127.0.0.1:8000/api/chat -H "Content-Type: application/json" \
     -d '{"message":"那他的课题是什么？","session_id":"<上一步返回值>"}'

# 3) 未知会话 → 410
curl -s -X POST http://127.0.0.1:8000/api/chat -H "Content-Type: application/json" \
     -d '{"message":"你好","session_id":"11111111-1111-1111-1111-111111111111"}'

# 4) 空白输入 → 400；5) 超长 → 400
curl -s -X POST http://127.0.0.1:8000/api/chat -H "Content-Type: application/json" -d '{"message":"   "}'

# 6) 频控 → 429：把 CHAT_RATE_LIMIT_PER_MINUTE 临时设为 1 后连发两次（或改 .env 重启）
```

实测（2026-11-02，本机 8011 端口）：`200/200/410/400` 四种信封均符合 §7.5；RAG 空位下 `reply="知识库中暂无相关信息"`、`references=[]`、`no_relevant_info=true`。
前端处理约定见 §9（首次不传 `session_id`、410 清本地、429 退避）。

### 12.7 已知限制

1. 频控为**单进程内存计数**（多 worker 不共享），阈值走配置，`<=0` 关闭；
2. 同 `session_id` 并发不保证顺序（未引入 advisory lock），前端应串行；
3. token 估算按字符数（中文 1 字≈1 token，英文高估），且**至少保留最新 1 轮**，可能略超 `CONTEXT_MAX_TOKENS`；
4. RAG 未接入：不产生 `references`、不触发检索与生成（见 §12.2）；
5. P2-06 时点不提供会话读取/列表/删除接口，也不做 SSE 流式；P4-10（2026-11-22）已补列表与读取（见 §13），删除仍不提供；
6. `tests/` 依赖真实 PostgreSQL；CI 环境需先准备库或接受 skip。

## 13. 会话历史读取（2026-11-22 增补，P4-10）

> 对外契约：`docs/spec/api.md` §3.1（v1.5 草案）；架构落位：`docs/spec/backend_architecture.md` §9；测试证据：`docs/progress/phase4/2026-11-22-p4-10-evidence.md`。

### 13.1 新增服务方法（`conversation.py`）

| 方法 | 行为 | 校验/异常 |
|---|---|---|
| `list_sessions(session, user_id, page=1, page_size=20)` | 本人有效会话，`last_active_at DESC, session_id DESC` 分页；附 `message_count` 与 `last_message`（≤100 字） | 只读；不续期；返回 `(items, total)` |
| `get_session_messages(session, session_id, user_id, page=1, page_size=20)` | 消息按 `id ASC` 分页，含完整 `content` / `citations` | `_require_active_owner`：id 非法/不存在 → `SessionExpired`；他人/匿名 → `SessionForbidden`；本人过期 → `SessionExpired` |

- 历史读取**不复用** `load_context()`：后者按 `CONTEXT_MAX_TURNS * 2 * 5` 取最新消息再交给 `truncate_context()`，不含分页、不含完整历史；
- 只读语义：不 `commit`、不更新 `last_active_at` / `expires_at`；有效期用数据库时钟 `expires_at > now()` 判定；
- 新增数据结构：`SessionInfo` / `SessionSummary` / `HistoryMessage`（不绑定 ORM 对象，便于单测）。

### 13.2 路由与错误映射

`GET /api/chat/sessions`、`GET /api/chat/sessions/{session_id}` 位于 `routers/chat.py`：

- 依赖 `require_identity`（未登录 401）；GET 不执行 `require_trusted_origin`（来源校验只用于 POST）；
- 分页校验在服务调用前完成：`page < 1` 或 `page_size ∉ [1,100]` → 400；
- `SessionForbidden` → 403 `无权访问该对话`；`SessionExpired` → 410 `会话已失效，请开启新会话`；数据库异常 → 503 信封；
- 拒绝路径不读上下文、不写任何表；成功路径也不 `commit`（纯读取）。

### 13.3 前端约定补充

- 刷新后先 `GET /api/chat/sessions` 拉取本人有效会话；选中后 `GET /api/chat/sessions/{session_id}` 恢复消息（按 `id` 升序，翻页取全量）；
- 继续提问仍用 `POST /api/chat` 回传同一 `session_id`；历史接口不替前端续期，续期由 POST 触发；
- 收到详情 410：从列表移除该会话并提示已失效；收到 403：清空本地选择，不复用该 ID。

### 13.4 测试

`tests/test_chat_history.py`（12 例）：排序与稳定兜底、分页不重不漏、列表字段与 100 字预览、他人/匿名 403、不存在/非法/过期 410、TTL 边界、消息顺序与 `citations`、长会话翻页取全量、分页参数 400、读取不续期、读取后既有 `POST /api/chat` 续聊。命令与结果见证据文档。
