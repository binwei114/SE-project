# RAG services 接口交接（后端③）

> 版本：v1.0（2026-11-04；后端③提交至统一交接记录，对应任务条目"后端③定义 RAG 入口、query_rewriter/retriever/reranker/generator 的输入输出；给出可用于独立调试的样例"）
> 定位：P2-01 内部调用与职责交接记录的后端③部分——RAG 入口与各服务模块的**真实函数签名**（已实现代码，非建议稿）、输入输出、异常分支与降级行为、数据库事务边界、配置项归属、独立调试样例。
> 边界：公开 HTTP 契约以 `api.md` v1.2 §3 为准；本文只覆盖内部接口。所有签名取自 `feature/backend_rag` 分支已实现代码，改动须后端③知会并记 §10。
> 依据：`docs/spec/phase2/backend_RAG开发计划.md` §2–5、`docs/spec/backend_architecture.md` §2–3、`docs/spec/api.md` §3、D15/D21–D23。

## 1. 范围与责任

| 项 | 归属 |
|---|---|
| RAG services（`query_rewriter.py`、`reranker.py`、`retriever.py`、`generator.py`、`embedding.py`、`indexer.py`、`data/vector_store.py`）与向量状态写回 | **后端③ 主改** |
| chat 路由编排（`routers/chat.py`：频控/会话/提交点/信封） | 后端① 主改；其中 `_run_rag` 函数（RAG 编排）由后端③主改 |
| 会话持久化（`sessions`/`messages`） | 后端①（RAG 不读写） |
| 审核事务（`mentors.status`、`review_records`） | 后端②（RAG 不写；仅 approve/withdraw 后被后端②/路由侧调用索引衔接） |

**本文不做**：审核路由实现（后端②）、会话持久化实现（后端①）、公开契约变更。

## 2. 模块清单与文件归属

| 文件 | 内容 | 主改 | 状态 |
|---|---|---|---|
| `app/routers/chat.py::_run_rag` | RAG 编排入口（§3） | 后端③（文件主改后端①） | 已实现 |
| `app/services/query_rewriter.py` | LLM 上下文总结 / 查询改写（§4.1） | 后端③ | 已实现 |
| `app/services/embedding.py` | embedding provider 抽象与实现（§4.2） | 后端③（随 P2-02 交付） | 已实现 |
| `app/services/retriever.py` | 关键词检索（降级路径，§4.3） | 后端③ | 已实现 |
| `app/services/reranker.py` | LLM 重排 / 筛选（§4.4） | 后端③ | 已实现 |
| `app/services/generator.py` | 生成层 LLM / Mock（§4.5） | 后端③ | 已实现（第一阶段遗留，本期未改） |
| `app/services/indexer.py` | approve 时向量构建 / 修复 CLI（§4.6） | 后端③ | 已实现 |
| `app/data/vector_store.py` | pgvector 读写 + 内存回退（§4.3） | 后端③（随 P2-02 交付） | 已实现 |
| `scripts/verify_embedding.py`、`scripts/verify_llm.py` | 真实链路验证脚本（§8） | 后端③ | 已实现 |

## 3. RAG 入口（编排层，供后端①对接）

### 3.1 函数签名（`app/routers/chat.py::_run_rag`，私有）

```python
async def _run_rag(
    session: AsyncSession,                       # 路由传入的 DB 会话（只读使用）
    context: Sequence[ContextMessage],           # 截断后的会话上下文（conversation.truncate_context 产物）
    message: str,                                # 当前用户消息（已去空白校验）
) -> Tuple[str, List[Reference], bool, List[str]]
# 返回 (reply, references, no_relevant_info, degraded)
```

| 输出项 | 类型 | 语义 |
|---|---|---|
| `reply` | `str` | 最终回答；无结果时为 `"知识库中暂无相关信息"` |
| `references` | `List[Reference]` | 出处列表，`Reference(mentor_id, mentor_name, field, snippet, url, reason)`，≤ `RAG_RETURN_K=3` 条，全部 `approved` |
| `no_relevant_info` | `bool` | `references` 为空时 True |
| `degraded` | `List[str]` | 降级标记集合，取值 `vector` / `rewrite` / `rerank` / `generate`（§5） |

### 3.2 编排顺序（六步，失败即降级，响应结构不变）

```text
⑦ 意图总结  query_rewriter.summarize(context, message)   失败→用原始 message
⑧ 检索      embedding 可用 → embed_query + PgVectorStore.search(K=10)
            不可用/失败/索引为空 → KeywordRetriever（degraded += "vector"）
⑨ 重排      reranker.rerank(search_query, candidates) 取前 3
            逐条复核 status="approved"；失败→距离/匹配度排序+模板 reason（degraded += "rerank"）
⑩ 生成      无候选→固定文案不调 LLM；否则 generator.generate（失败→Mock，degraded += "generate"）
```

- 路由调用点：`chat.py` 提交点 B（user 消息落库）之后、提交点 C（assistant 消息落库）之前；
- **RAG 只读不写**：不触碰 `sessions` / `messages`，提交点仍由路由控制（后端①约定，见 `conversation_and_chat_backend_1.md` §7.4）；
- 日志：`chat.rag rewrite_ms/retrieve_ms/rerank_ms/generate_ms/candidates/degraded`（§7.8 口径，不含密钥）。

## 4. 服务函数签名与输入输出

### 4.1 上下文总结——`app/services/query_rewriter.py`

```python
async def summarize(context: Sequence[Any], message: str) -> RewriteResult

@dataclass(frozen=True)
class RewriteResult:
    search_query: str            # 供向量/关键词检索的查询串
    intent_summary: str          # 用户需求一句话概括（LLM 输出）
    constraints: Tuple[str, ...] # 显式偏好/排除项
    degraded: bool               # True = LLM 不可用/失败，已回退原始 message
    degrade_reason: str = ""
```

- 输入：`context` 为截断后的上下文（元素具有 `role`/`content`/`citations` 属性，assistant 轮的 `citations` 含历史引用导师名，参与兴趣累积）；`message` 为当前问题；
- LLM 调用：OpenAI 兼容 `/chat/completions`（`LLM_*` 配置），要求严格 JSON；
- **异常分支**：LLM 未配置 → `degraded=True`（不发起请求）；调用失败/JSON 解析失败/`search_query` 为空 → 内部捕获，返回原始 `message` 作 `search_query`（`degraded=True`）。**永不外抛**。

### 4.2 embedding provider——`app/services/embedding.py`

```python
def get_embedding_provider() -> BaseEmbeddingProvider   # 进程内单例；reset_embedding_provider() 清空
def build_mentor_text(mentor) -> str                    # 检索文本拼接：研究方向→课题→标签→简介→论文标题
MENTOR_EMBEDDING_FIELDS = ("research_directions", "topics", "tags", "description", "papers")

class EmbeddingError(RuntimeError)                      # 唯一异常类型
```

| provider（`EMBEDDING_PROVIDER`） | 行为 | `available` |
|---|---|---|
| `openai`（默认） | OpenAI 兼容 `/embeddings`，批处理（`EMBEDDING_BATCH_SIZE`）、指数退避重试（`EMBEDDING_MAX_RETRIES`）、维度校验（返回维度 ≠ `EMBEDDING_DIM` 即抛 `EmbeddingError`） | 配齐 key/base/model 时 True |
| `mock` | 本地确定性向量（词袋哈希 + L2 归一化），仅供离线冒烟 | True |
| `none` / 未配齐 | `DisabledEmbedding`：调用即抛 `EmbeddingError` | False |

- 核心方法：`await provider.embed_query(text) -> list[float]`、`await provider.embed_documents(texts) -> list[list[float]]`、`await provider.aclose()`；
- **异常分支**：`EmbeddingError` 由**调用方**捕获（`_run_rag` → 降级关键词；`indexer` → 置 `failed`）；provider 层内部已做网络重试，4xx 不重试。

### 4.3 检索——`app/services/retriever.py` + `app/data/vector_store.py`

**向量路径（主路径，embedding 可用时）**：

```python
from app.data.vector_store import PgVectorStore
store = PgVectorStore(session)                              # 复用调用方事务，只读
hits = await store.search(query_vector, top_k=10) -> list[VectorHit]
# VectorHit(mentor_id: int, distance: float, mentor: ORM)   余弦距离升序；JOIN mentors 过滤 status='approved'
```

**关键词路径（降级，embedding 不可用/失败/索引为空时）**：

```python
from app.services.retriever import KeywordRetriever
scored = KeywordRetriever(mentors).retrieve_scored(query, top_k=10) -> list[tuple[Mentor, int]]
# 双向子串匹配计分（命中字段数），按分数降序；mentors 为 ORM/Pydantic 均可（属性访问）
```

- 内存回退：`InMemoryVectorStore`（`get_vector_store(force_memory=True)`），接口同 `PgVectorStore`，供无库演示；
- **异常分支**：SQLAlchemyError（DB 断连）**上抛**给路由 → 503（数据库不可用不静默降级）；维度不符抛 `ValueError`（配置错误，防御性 500）。

### 4.4 重排——`app/services/reranker.py`

```python
async def rerank(query: str, candidates: Sequence[Candidate],
                 top_k: int | None = None) -> tuple[list[RerankedPick], bool]

@dataclass(frozen=True)
class Candidate:
    mentor_id: int
    mentor: Any                    # ORM/Pydantic 条目（属性访问）
    distance: float | None         # 向量路径：余弦距离（越小越相似）
    keyword_score: int | None      # 关键词路径：命中字段数

@dataclass(frozen=True)
class RerankedPick:
    mentor_id: int
    reason: str                    # 仅引用条目内客观字段，禁止主观评价/编造
    matched_fields: Tuple[str, ...]
```

- `top_k` 缺省取 `settings.RAG_RETURN_K=3`；LLM 输出中**不在候选内的 `mentor_id` 一律丢弃**，重复去重，按 LLM 顺序截断；
- **异常分支**：LLM 未配置 / 调用失败 / 输出不合法 / 全部条目无效 → 内部捕获，降级为"距离升序/匹配度降序 + 模板 reason"（`degraded=True`）；LLM 返回 `[]`（候选均不相关）→ 正常空结果，**非降级**。**永不外抛**；
- `matched_fields` 只允许 `research_directions` / `topics` / `description` / `tags` / `papers`（`REFERENCEABLE_FIELDS`），越界值被过滤。

### 4.5 生成——`app/services/generator.py`

```python
class LLMGenerator:
    def __init__(self, api_key: str, api_base: str, model: str)
    def generate(self, query: str, references: list) -> str    # 同步；内部失败自降级 MockGenerator

class MockGenerator:
    def generate(self, query: str, references: list) -> str    # 模板拼装，确定性
```

- `references` 接受 ORM / Pydantic 条目（属性访问 `name/title/college/major/research_directions/topics/description`）；
- 调用方式：`await asyncio.to_thread(generator.generate, ...)`（同步实现，避免阻塞事件循环）；
- **异常分支**：`LLMGenerator` 内部捕获网络/解析异常并返回 Mock 拼装文本；编排层通过"结果 == Mock 输出"判定并标记 `degraded += "generate"`；外层再兜底 `except Exception → Mock`。

### 4.6 approve 时索引构建——`app/services/indexer.py`（供后端②/审核路由调用）

```python
async def build_for_mentor(session: AsyncSession, mentor_id: int) -> str
#    → 返回新 embedding_status："ready" | "failed"（provider 未配置或调用失败，一律 failed）
#    前置：mentor.status == "approved"（否则删残留向量并返回 "not_applicable"）
#    内部：build_mentor_text → provider.embed_documents → PgVectorStore.upsert；不 commit
async def drop_for_mentor(session: AsyncSession, mentor_id: int) -> str   # 删向量 + "not_applicable"
async def rebuild_all(session: AsyncSession) -> dict[str, int]            # 全量重建 approved
async def retry_failed(session: AsyncSession) -> dict[str, int]           # 只补 failed/缺向量（后台重试即此）
```

- **调用约定（与后端②）**：approve 审核事务提交（提交点 A）之后，路由经 `async with session_scope() as s:` 调用（`session_scope` 自动提交 = 提交点 B）；失败 → 响应 503，客户端重试命中幂等 200 后重试索引；
- **异常分支**：`EmbeddingError` / provider 不可用 → **内部吸收**置 `failed`（不抛出，审核结论不受影响）；仅 `ValueError`（mentor_id 不存在，防御）上抛；
- 运维修复：`python -m app.services.indexer --mentor-id N` / `--all` / `--retry-failed`（CLI 自行 commit）。

## 5. 异常传播与降级矩阵（总表，冻结于 RAG 计划 §5）

| 故障 | 检测层 | 降级行为 | degraded 标记 | 响应影响 |
|---|---|---|---|---|
| 总结 LLM 不可用/失败 | `query_rewriter` | 用原始 `message` 作 `search_query` | `rewrite` | 结构不变 |
| embedding provider 不可用/调用失败/索引为空 | `_run_rag` 检索段 | `KeywordRetriever` 关键词检索 | `vector` | 结构不变 |
| 重排 LLM 不可用/输出无效 | `reranker` | 距离/匹配度排序 + 模板 `reason` | `rerank` | 结构不变 |
| 检索候选为空 | `_run_rag` | 跳过重排，返回"暂无相关信息" | （无） | `references=[]`、`no_relevant_info=true` |
| 生成 LLM 不可用/失败 | `_run_rag` 生成段 | `MockGenerator` 拼装 | `generate` | 结构不变 |
| 数据库不可用 | 仓储/检索 SQL | **不降级** | — | 503 信封 |
| approve 时 embedding 失败 | `indexer` | `embedding_status="failed"`，审核结论不变 | — | 审核接口 200；后台 `--retry-failed` |

## 6. 数据库事务边界（RAG 视角）

| 表 | RAG 访问 | 说明 |
|---|---|---|
| `mentors` | **只读**（检索/引用，`status='approved'` 过滤）；`embedding_status` 写经 `indexer` | 事务内初值（pending/not_applicable）由后端②审核 SQL 写 |
| `mentor_embeddings` | **写**（仅 `indexer`：upsert/delete；检索只读 JOIN） | 写发生在审核事务**外**（`session_scope()` 桥接，见 §4.6） |
| `sessions` / `messages` | **不读写** | 唯一写方 = 后端① `conversation.py` |
| `review_records` | **不读写** | 唯一写方 = 后端② |

- RAG 自身无独立事务提交点：检索只读复用路由会话；`indexer` 写入由 `session_scope()` 自带提交（调用方无感）。

## 7. 配置项归属（RAG 相关，均在 `config.py` / `.env.example` 已落地）

| 配置项 | 用途 | 责任人 |
|---|---|---|
| `EMBEDDING_PROVIDER` / `EMBEDDING_DIM` / `EMBEDDING_API_BASE` / `EMBEDDING_API_KEY` / `EMBEDDING_MODEL` / `EMBEDDING_BATCH_SIZE` / `EMBEDDING_TIMEOUT_SECONDS` / `EMBEDDING_MAX_RETRIES` | embedding provider 行为 | 后端③ |
| `LLM_API_KEY` / `LLM_API_BASE` / `LLM_MODEL` / `LLM_TIMEOUT_SECONDS` / `LLM_MAX_RETRIES` | 总结/重排/生成 LLM | 后端③ |
| `RAG_RECALL_K=10` / `RAG_RETURN_K=3` | 召回/展示条数（冻结，勿改） | 后端③ |
| `FRONTEND_DIST_DIR` | 部署：FastAPI 同源伺服前端产物 | 后端③（backend_deploy 分支） |

- `config.py` 共享修改方式：**只加不改**，新增字段追加定义，PR @ 另两名后端评审；
- 密钥类（`LLM_API_KEY`、`EMBEDDING_API_KEY`）只存本机 `.env`（gitignored），不入库、不进日志与截图。

## 8. 独立调试样例（均不依赖其他模块未完成部分）

```bash
# 样例 1：LLM 真实链路（总结 + 重排；只需 DeepSeek key，不需要数据库）
cd backend && .venv\Scripts\python.exe scripts\verify_llm.py
# 期望：[OK] LLM 真实链路验证通过；输出 search_query 与每条 mentor_id/reason

# 样例 2：embedding provider 实测（维度/耗时一致性；11/3 检查点工具）
.venv\Scripts\python.exe scripts\verify_embedding.py
# 期望：[OK] provider/model/维度验证通过（1024 维一致性成立）

# 样例 3：索引链路全量重建（mock 向量，验证 build→upsert→ready；需数据库）
set EMBEDDING_PROVIDER=mock
.venv\Scripts\python.exe -m app.services.indexer --all
# 期望：[OK] {"mode": "all", "ready": 13, ...}（种子 13 条）

# 样例 4：单条修复（approve 后 failed 的修复最小复现）
.venv\Scripts\python.exe -m app.services.indexer --mentor-id 12
# 期望：[OK] {"mode": "mentor", "mentor_id": 12, "embedding_status": "ready"}

# 样例 5：provider 未配置口径（置 failed，§4.6）
set EMBEDDING_PROVIDER=none
.venv\Scripts\python.exe -m app.services.indexer --mentor-id 12
# 期望：[OK] {"mode": "mentor", "mentor_id": 12, "embedding_status": "failed"}

# 样例 6：关键词检索纯函数（无 DB、无外网）
.venv\Scripts\python.exe -c "from app.data.seed_data import SEED_MENTORS; from app.services.retriever import KeywordRetriever; print([(m.id, s) for m, s in KeywordRetriever(SEED_MENTORS).retrieve_scored('体系结构', 3)])"
# 期望：命中体系结构标签的导师（12/13）及命中分

# 样例 7：重排纯函数（LLM 未配置 → 降级路径）
.venv\Scripts\python.exe -c "import asyncio; from types import SimpleNamespace; from app.services.reranker import Candidate, rerank; cands=[Candidate(1, SimpleNamespace(id=1,name='甲',research_directions=['NLP'],topics=[],tags=[],description='',papers=[]),distance=0.1)]; print(asyncio.run(rerank('NLP', cands, 1)))"
# 期望：([RerankedPick(mentor_id=1, ...)], True)——模板理由 + 降级标记
```

## 9. 衔接口径决议（与后端②确认，2026-11-04 后端③定）

1. **approve 索引阶段数据库异常 → 响应 503**，客户端重试命中幂等 200 后重新索引（闭环）；`embedding_status` 响应值不引入 `pending` 中间态（api.md §2.3 只列 ready/failed）；
2. **provider 未配置（approve 时未尝试）→ `embedding_status="failed"`**（`indexer` 已按此实现）；`not_applicable` 仅用于非 approved 条目与种子导入场景；
3. **reject 不防御性删向量**（pending 无向量由状态机保证，检索/引用层双重过滤）；
4. **重试入口归属保留待确认**：后端②仓储内 `repository.index(...)` vs `indexer` 函数/CLI——索引构建与失败修复属后端③职责，建议统一到 `indexer`、后端②只调用；待后端②签收时确认。

## 10. 落地记录（只增不改）

- 2026-11-04：后端③提交 v1.0——RAG 入口与六个服务模块的函数签名、输入输出、异常分支与降级矩阵、事务边界、配置项归属、独立调试样例；全部签名取自已实现代码。供后端①汇总进统一交接记录，并提供给 P2-13/P2-14 的消息表与控制设计章节作者。
