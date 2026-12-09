# 后端 RAG 开发计划

> 版本：v1.3（2026-12-09：#132 后端部分追加 §9 回复决策三路径——决策入口取代步骤 3 的查询改写、三路径生成、决策失败降级矩阵；v1.2：P4-02 / #102 追加 §8 兴趣画像接入。v1.1 为 2026-10-30 第二阶段执行基线；v1.0 为 2026-10-28 历史基线）
> 定位：对 `docs/spec/backend_architecture.md` 第 3 节「RAG 流程」的**细化与修改**。
> 阅读对象：开发组人类成员 + AI 协作工具（写作上兼顾可读性与可执行性）。
> 状态：本版作为 2026-10-30 第二阶段执行基线；`docs/spec/api.md` v1.2 已按本版收口多轮、`reason`、会话 TTL 与 Top-K。§7 保留实现期决策入口。改动须经组会确认并升版本号。

## 0. 本文档说明

### 0.1 与既有文档的关系

| 文档 | 关系 |
|---|---|
| `docs/spec/backend_architecture.md` §3 | 被本文档**细化并修改**（见 1.2 差异对照） |
| `docs/spec/api.md` §3 | 接口契约以 v1.2 为准；本文档的多轮、`reason`、TTL、Top-K 已随 v1.2 收口 |
| `docs/spec/requirements.md` F1、N1、N3 | 功能与非功能约束来源（回答须附出处、多轮上下文价值、对话历史存储策略） |
| `docs/spec/phase1/chat.md` | 第一阶段切片；本文档覆盖的是**迭代一/二的完整 RAG**，第一阶段 mock 链路仍按此演进 |

### 0.2 目标

把当前「关键词 / 问题向量化 → Top-K → 生成」的线性流程，升级为：

1. **多轮对话能力**：基于会话上下文理解用户意图（而非每条消息孤立处理）；
2. **查询改写 / 上下文压缩**：用 LLM 把多轮噪声压缩为高信噪比的检索意图，再做向量化；
3. **LLM 重排序**：在向量召回候选之上，用 LLM 精筛出最贴合者，并**输出导师编号与客观选择理由**；
4. **结构化格式输出**：对齐 `docs/spec/api.md` 信封与出处引用，新增「选择原因」可供前端展示。

### 0.3 阅读约定

- 每个步骤统一给出：**输入 → 处理 → 输出 → 模块归属 → 降级策略**，便于开发逐条落地与 AI 检索；
- 标注【暂定】处为待标定参数（见 §4、§7），实现期由责任同学标定后回写；
- 示例数据统一使用 `backend/app/data/seed_data.py` 的虚构导师（温予 / 叶衡 / 宋研等），不再使用“张示例/李演示/王样例”。

---

## 1. 总体流程

### 1.1 新的 RAG 管线（端到端）

```
用户消息 + session_id
        │
        ▼
┌─────────────────────────────┐
│ ① 会话上下文管理            │  读取 / 追加本轮消息，形成历史上下文
└─────────────────────────────┘
        │ 上下文（多轮 messages + 历史引用）
        ▼
┌─────────────────────────────┐
│ ② LLM 上下文总结            │  压缩多轮为“检索意图 + 约束”
└─────────────────────────────┘
        │ 总结结果（含 search_query）
        ▼
┌─────────────────────────────┐
│ ③ 总结结果 embedding        │
└─────────────────────────────┘
        │ 查询向量
        ▼
┌─────────────────────────────┐
│ ④ pgvector 相似度检索       │  召回 K=10 候选；重排后展示 3 条
└─────────────────────────────┘
        │ 候选 mentor 列表
        ▼
┌─────────────────────────────┐
│ ⑤ LLM 重排序 / 筛选         │  选出最贴合项，输出 mentor_id + 客观理由
└─────────────────────────────┘
        │ 精筛结果
        ▼
┌─────────────────────────────┐
│ ⑥ 结果格式化输出            │  按 api.md 组装 reply + references
└─────────────────────────────┘
        │
        ▼
POST /api/chat 响应
```

> ① 为核心新增的多轮能力；② 为「查询改写层」；⑤ 为「重排序层」。①②⑤ 是相对原架构增量最大的部分。

### 1.2 与原架构（`backend_architecture.md` §3）的差异对照

| # | 原流程 | 新流程 | 变更类型 |
|---|---|---|---|
| 1 | 条目审核通过时 embedding 写入 pgvector | 同左，并补充字段拼接与元数据规范 | 细化 |
| 2 | 用户问题直接向量化 | 先「多轮上下文 → LLM 总结 → 总结结果」再向量化 | **修改** |
| 3 | 向量检索 Top-K 即作为生成上下文 | 向量检索 Top-K 作为**候选**，再由 LLM 重排序 | **修改** |
| 4 | 检索结果作为上下文提交 LLM 生成 | 重排序结果（含客观理由）作为上下文生成 / 组装 | 细化 |
| 5 | 无相关条目返回明确提示 | 同左，并在重排序层增加「候选均不相关」判定 | 细化 |
| — | 无多轮上下文 | 增加会话上下文管理与历史引用 | **新增** |
| — | references 无理由字段 | 增加 `reason`（选择原因，客观可核实） | **新增** |

---

## 2. 分步详细设计

### 步骤 1：导师库数据 embedding 向量化

- **时机**：条目审核通过入库时（`POST /api/review/{id}/approve`），离线批量或实时重建。
- **输入**：经审核批准的导师条目（`docs/spec/api.md` §1.1 字段）。
- **处理**：
  1. 将条目中适合检索的字段拼接为**检索文本**：`research_directions` + `topics` + `tags` + `description` + 论文标题；
  2. 生成 embedding 向量，写入 pgvector；
  3. 结构化字段仍存 PostgreSQL 关系表，向量与 `mentor_id` 一一对应（或按字段拆分为多条向量，逐步评估）。
- **输出**：可相似度检索的向量库 + 结构化条目完整信息。
- **模块归属**：`services/` 新增向量存储封装（`vector_store.py`），数据层保持 `data/seed_data.py` 为结构化来源。
- **降级**：embedding 不可用时退化为关键词/标签匹配（现状 `KeywordRetriever`），结构与接口形状一致。

> 保持第一阶段「假数据、真管线」原则：数据内容虚构，向量化 / 检索 / 重排序链路必须真实。

### 步骤 2：多轮对话上下文管理

- **输入**：当前 `message` + 后端签发的 `session_id`（见 `docs/spec/api.md` §3）。
- **处理**：
  1. 按 `session_id` 定位会话，追加本轮用户消息；
  2. 记录历史消息与历史引用（每轮 assistant 回答引用的 `mentor_id` 列表），为「兴趣偏好的累积追踪」提供输入；
  3. 截断策略：保留最近 **10 轮或 4000 token**，先到者为准；配置项 `CONTEXT_MAX_TURNS=10`、`CONTEXT_MAX_TOKENS=4000`。
- **输出**：会话上下文结构（见 §3.2 示例）。
- **存储策略（已定，2026-10-30）**：PostgreSQL `sessions`/`messages`；TTL 7 天；本期不提供会话读取接口，刷新即新会话；**校园账号等敏感凭据不得进入上下文存储**。
- **模块归属**：`services/conversation.py`（新增）。

### 步骤 3：LLM 总结上下文

- **输入**：步骤 2 的多轮上下文 + 当前消息。
- **处理**：
  1. 将上下文打包为 prompt，要求 LLM **压缩**出可用于检索的高信噪比内容，而非逐字复述历史；
  2. 要求输出**严格 JSON**（见 §3.3）：`intent_summary`（用户需求/兴趣描述）、`constraints`（显式偏好与排除项）、`search_query`（供 embedding 的紧凑检索串）；
  3. 相比直接用原始问题向量化，总结层能把多轮中分散的、隐式的偏好聚合为一条检索意图。
- **输出**：总结结果结构。
- **降级**：LLM 总结失败 / 无 key 时，用当前 `message` 直接作为 `search_query`，跳过总结。
- **模块归属**：`services/query_rewriter.py`（新增）。

### 步骤 4：总结结果 embedding + 向量检索

- **输入**：步骤 3 的 `search_query`（或降级后的原始 `message`）。
- **处理**：
  1. 对 `search_query` 做 embedding；
  2. 在 pgvector 中做相似度检索，召回 **K=10** 候选；重排后展示 3 条（配置 `RAG_RECALL_K=10`、`RAG_RETURN_K=3`）；
  3. 可选：结合 `constraints` 中的标签/方向做结构化过滤，形成混合检索。
- **输出**：候选 `mentor_id` 列表及相似度分数。
- **模块归属**：`services/retriever.py`（`VectorRetriever` 替换/并列 `KeywordRetriever`）。
- **降级**：无 embedding 时回退关键词匹配。

### 步骤 5：LLM 重排序 / 筛选

- **输入**：Top-K 候选条目全文 + 会话上下文（或当前问题）。
- **处理**：
  1. 将候选条目（方向、课题、标签、简介等客观信息）与用户上下文交给 LLM；
  2. 要求 LLM **只从候选内**挑选最贴合者，按贴合度排序；
  3. 输出每条的 `mentor_id` 与 `reason`（选择理由，**必须引用条目内的客观字段，不得编造**），可选附带 `matched_fields`（命中的字段）。
- **输出**：精筛结果（见 §3.4）。
- **红线**：
  - 不得编造候选之外的导师编号或理由；
  - 候选均不相关时返回空列表，触发「知识库中暂无相关信息」路径。
- **降级**：LLM 不可用时按相似度分数排序 + 模板化 `reason`（引用命中的字段名）。
- **模块归属**：`services/reranker.py`（新增）。

### 步骤 6：结果格式化输出

- **输入**：步骤 5 的精筛结果（或空结果）。
- **处理**：
  1. 将 `mentor_id` 映射回完整导师条目，组装 `references`；
  2. `reply` 由 LLM 基于候选 + 理由生成自然语言（推荐方向、差异比较等），或拼接模板；必须体现所引用条目内容；
  3. 按 `docs/spec/api.md` §0 统一信封与 §3 响应结构返回。
- **输出**：`/api/chat` 响应（见 §3.5，新增 `reason` 字段）。
- **模块归属**：`services/generator.py`（`LLMGenerator`）+ 路由层 `routers/chat.py` 编排。

---

## 3. 数据结构与接口契约

### 3.1 模块映射（挂靠现有 FastAPI 目录）

```
app/
├── services/
│   ├── retriever.py        # 检索层：VectorRetriever（替换 KeywordRetriever）
│   ├── conversation.py     # 新增：会话上下文管理
│   ├── query_rewriter.py   # 新增：LLM 上下文总结 / 查询改写
│   ├── reranker.py         # 新增：LLM 重排序
│   └── generator.py        # 生成层：LLMGenerator
├── routers/
│   └── chat.py             # 编排 pipe: conversation → rewrite → retrieve → rerank → generate
└── data/
    ├── seed_data.py        # 结构化条目（虚构示例）
    └── vector_store.py     # 新增：pgvector 封装（含内存回退）
```

### 3.2 会话上下文结构

```json
{
  "session_id": "backend-generated-uuid",
  "messages": [
    { "role": "user", "content": "我想做 NLP 方向的科研", "ts": "2026-10-12T10:00:00Z", "citations": [] },
    { "role": "assistant", "content": "知识库中 NLP 方向有叶衡老师……", "citations": [2] },
    { "role": "user", "content": "最好有面向本科生的项目", "ts": "2026-10-12T10:01:00Z", "citations": [] }
  ]
}
```

### 3.3 LLM 上下文总结输出（步骤 3）

```json
{
  "intent_summary": "学生想做自然语言处理方向的科研，偏好有面向本科生项目的课题组",
  "constraints": ["自然语言处理 或 大语言模型", "组内有本科生科研项目"],
  "search_query": "自然语言处理 大语言模型 本科生科研项目"
}
```

### 3.4 LLM 重排序输出（步骤 5）

```json
[
  {
    "mentor_id": 2,
    "reason": "研究方向为自然语言处理与大语言模型，组内设有本科生科研项目",
    "matched_fields": ["research_directions", "description"]
  }
]
```

### 3.5 `/api/chat` 响应影响（相对 `docs/spec/api.md` §3）

- `session_id`：后端签发、作为会话上下文键；过期 410；TTL 7 天；已随 api v1.2 收口。
- `references` 条目**新增 `reason` 字段**（选择原因），原有 `mentor_id` / `mentor_name` / `field` / `snippet` / `url` 保留。
- 其余信封约定、`no_relevant_info` 行为、错误格式保持一致。

---

## 4. 关键设计决策

| 决策点 | 建议 | 理由 |
|---|---|---|
| 总结层与重排序层是否复用同一 LLM | 复用（`deepseek-flash`） | 减少依赖与成本，两阶段 prompt 不同即可 |
| Top-K 取值 | 召回 K=10，最终展示 3 | 留冗余召回，重排序精筛 |
| 检索用 `search_query` 还是原 `message` | 优先 `search_query` | 多轮压缩后的意图更高信噪比 |
| 重排序输出约束 | 强制 JSON（`mentor_id` + `reason` + `matched_fields`） | 便于格式化与出处映射，也便于 AI 可执行 |
| 候选均不相关判定 | 重排序返回空数组即触发「暂无相关信息」 | 防止编造 |
| 相似度阈值 | 本期先不设；11/12 前补标定（A7） | 先按 Top-K + 重排跑通，阈值作为参数后调 |

---

## 5. 降级与容错总表

| 故障 | 降级行为 | 响应结构 |
|---|---|---|
| 总结 LLM 不可用 | 用原始 `message` 作 `search_query` | 结构不变 |
| embedding 不可用 | 关键词/标签匹配检索（`KeywordRetriever`） | 结构不变 |
| 重排序 LLM 不可用 | 按相似度分数排序 + 模板化 `reason` | 结构不变 |
| 检索候选为空 | 跳过重排序，返回"暂无相关信息" | `references:[]`，`no_relevant_info:true` |
| 生成 LLM 不可用 | mock 拼装 `reply`（沿用第一阶段约定） | 结构不变 |
| 兴趣画像读取失败（P4-02） | 返回空画像 + `degraded` 标记 `interests`，问答主链路不变 | 结构不变 |

---

## 6. 约束对齐与红线

- 回答必须附知识库出处，`reason` 只引用条目客观字段，**不生成针对真实教师的主观评价**（AGENTS.md 禁忌）。
- 对话上下文存储不得包含凭据类敏感信息，遵循「凭据不落库」（N1）。
- 第一阶段「假数据、真管线」原则继续适用（`docs/spec/phase1/chat.md` §4.1）。
- `docs/spec/api.md` §3 已随 v1.2 收口 `reason`、`session_id` 多轮语义、TTL 与 Top-K；后续再改须评审并升版本。

---

## 7. 开放问题（实现期决策入口，冻结不免除）

1. ~~对话历史持久化方案与 TTL~~ **已定（2026-10-30）**：PostgreSQL，TTL 7 天，本期无读取接口。
2. ~~embedding 模型选型~~ **已定（2026-10-29）**：1024 维 + OpenAI 兼容接口；provider 与 key 由后端在 `.env` 配置；如实际维度不同，首次建库前改 schema 与 `EMBEDDING_DIM`。
3. ~~上下文截断轮数 N 与 token 预算~~ **已定（2026-10-29）**：最近 10 轮或 4000 token，先到者为准。
4. ~~总结层输出用严格 JSON 还是自由文本~~ **已定（2026-10-29）**：严格 JSON；解析失败降级为原始 `message` 检索。
5. 相似度阈值与召回率标定方法——**本期先不设阈值**，按 Top-K + 重排跑通；11/12 前补标定（A7）。Top-K 已定为召回 10/展示 3。
6. `references[].reason` 的前端展示已定：出处卡片展示 `reason` 与 `snippet`；视觉细节随提交页/对话页实现。
7. 召回率测试方法——11/12 前补（A7），不阻塞本期接口/K 值。
8. 数据库检索方法是否需要改良——先用 HNSW + 余弦距离，后续再评估。

---

## 8. 兴趣画像接入（2026-12-02 追加，P4-02 / #102）

> 本节为 v1.2 追加，不改 v1.1 基线的步骤 1–6 语义，只给步骤 3/4 增加一个可选输入。

学生跨会话保存的兴趣画像（#96 `user_interests`，词表 `DIRECTIONS`）进入 RAG 管线：

- **步骤 3（意图总结）**：`summarize(context, message, interests)` 把已确认兴趣作为
  【用户画像·已确认兴趣】写入 prompt；系统提示约束：仅在当前问题未指明研究方向时聚合，
  当前问题明确指明方向（含与画像冲突）时以问题为准；
- **步骤 4（检索）**：改写后的 `search_query` 做**确定性融合兜底**（`interest_hints.fuse_interests`）：
  问题未指明方向且画像非空时追加「（用户已确认研究方向：<标签>）」，LLM 已写入的标签不重复
  追加；关键词降级路径同样命中追加的标签，因此无 embedding 环境也能观察到画像影响；
- **输出**：`POST /api/chat` 响应与 `POST /api/chat/stream` 的 `done` 事件新增
  `interest_suggestions: string[]` = 消息命中的词表方向 − 已确认标签（按出现顺序去重，
  纯确定性抽取）。只建议不写库：保存仍走 #96 的 `PUT /api/me/interests`；
- **失败隔离**：画像读取失败按 §5 总表降级（空画像 + `interests` 标记），问答主链路不变。

实现落位与事务时机见 `docs/spec/backend_architecture.md` §11；固定对照样例与测试结果见
`docs/process/phase4/2026-12-02-p4-02-interest-evidence.md`。

---

## 9. 回复决策三路径（2026-12-09 追加，#132 后端部分）

> v1.3 追加。步骤 3 的「查询改写」职责由 `reply_decision.decide()` 取代：一次调用同时判断
> 本轮路径（`mentor_search` / `general_reply` / `clarify`）与产出检索意图；旧
> 「LLM 失败 → 原始 message 检索」降级废止（#125 根因）。

- **步骤 3（决策）**：输入当前原话 + 近期上下文（可选兴趣画像）；输出严格 JSON
  （`mode`/`search_query`/`intent_summary`/`constraints`/`suggested_replies`）。
  当前输入与本轮修正优先，历史只用于消解指代与省略；短输入（含纯标点）不特判；
- **步骤 4–6（分路径）**：`mentor_search` 走原检索/重排/生成（生成接收当前原话+上下文+候选，
  检索串只用于找资料）；`general_reply` / `clarify` 不检索、不附引用；检索无相关资料时
  转为资料不足说明 + 通用建议/澄清；
- **降级矩阵追加**（§5 总表同行）：LLM 未配置 → 决策降级 `mentor_search` + 原始 message
  （`degraded: decision`）；LLM 已配置但决策失败 → 503 信封，**不回退原始 RAG**；
  通用/澄清生成失败（首 token 前）→ 固定文案 + `degraded: general`；
- 协议字段（`answer_basis`/`suggested_replies`/`no_relevant_info` 新语义）见 `api.md` v1.13 §3。

实现落位见 `backend_architecture.md` §12；验证与真实 LLM 决策冒烟见
`docs/process/phase4/2026-12-09-p132-reply-decision-evidence.md`。
