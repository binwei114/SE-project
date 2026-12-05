# P4-02 / #102 兴趣画像接入对话 · 变更与验证证据

> 日期：2026-12-02　分支：`feature/P4-02-chat-interests`（基于 main `62ee99b`）　对应 Issue：#102
> 任务：使宽泛的导师推荐利用学生跨会话保存的兴趣（#96 画像）；抽取用户明确表达的候选兴趣，候选只走确认流程。
> 契约：`docs/spec/api.md` v1.11（§3/§3.2/§4.4）；架构：`backend_architecture.md` §11；RAG 计划 v1.2 §8。

## 1. 与 #96 / #98 的对齐（无冲突，按对方建议实现）

采用 #96 在 issue 中给出的接口形态，字段与时序无冲突，无需回复冲突说明：

- 对话 JSON 回包与流式 `done` 事件**共用可选字段** `interest_suggestions: string[]`；
- 标签值复用 `backend/app/data/directions.py` 的 `DIRECTIONS`（14 个方向）；
- 读取已确认兴趣直接复用 `app.services.interests.read_interests(db, user_id)`；
- 候选只建议不写库：保存仍走 `PUT /api/me/interests`（勾选 + 预览 + 确认由 #96 前端承担）；
- 流式入口在最终完成事件返回该字段（#98 已定义 `done` 事件，本任务追加同名字段）。

## 2. 变更范围

| 文件 | 变更 |
|---|---|
| `backend/app/services/interest_hints.py` | 新增：纯函数 `directions_in_text` / `suggest_interests` / `fuse_interests`（词表命中、候选=命中−已确认、问题优先融合） |
| `backend/app/services/query_rewriter.py` | `summarize(context, message, interests=None)`：兴趣进意图总结 prompt；系统提示约束"问题优先" |
| `backend/app/routers/chat.py` | `_load_interest_profile`（读取+抽取，失败只降级）；`_retrieve/_run_rag` 传 `interests` 并做融合兜底；JSON 响应与流式 `done` 新增 `interest_suggestions` |
| `backend/tests/test_chat_interests.py` | 新增 12 例（4 纯函数/prompt 打桩 + 8 集成） |
| `docs/spec/api.md` | v1.10 → v1.11：§3 响应字段与行为约定、§3.2 `done` 字段、§4.4 预告转正、§6/§7 记录 |
| `docs/spec/backend_architecture.md` | 新增 §11：模块落位、读取时机与事务、融合规则、候选语义 |
| `docs/spec/phase2/backend_RAG开发计划.md` | v1.1 → v1.2：§5 降级总表补 `interests` 行，新增 §8 兴趣画像接入 |

不改动：`app/services/interests.py`、`user_interests` 表结构、`PUT /api/me/interests`、前端。

## 3. 固定对照样例（Q1 独立验收用，keyword 检索环境可复现）

种子导师：id 5–8 研究方向含「人工智能」，id 11 为「计算机图形学」。复现条件：未配置
LLM/embedding（`tests/test_chat_interests.py` 的 `keyword_rag` 夹具即为此强制）。

| # | 前置（PUT /api/me/interests） | 问题 | 期望 |
|---|---|---|---|
| A | `["人工智能"]` | 帮我推荐一些导师 | `references` 命中 5–8（不含 11）；`interest_suggestions=[]` |
| B | `["计算机图形学"]` | 帮我推荐一些导师（同一问题） | `references` 仅 11；`interest_suggestions=[]` |
| C | `["人工智能"]` | 计算机图形学方向有哪些导师 | `references` 仅 11（**问题优先**）；`interest_suggestions=["计算机图形学"]`；GET 画像仍为 `["人工智能"]`（不自动写库） |
| D | 空（未保存） | 我对人工智能感兴趣，有推荐的导师吗 | `references` 命中 5–8；`interest_suggestions=["人工智能"]` |
| E | 空（未保存） | 帮我推荐一些导师 | `no_relevant_info=true`（基线不变） |
| F | 任意（读取失败注入） | 人工智能方向有哪些导师 | 200 正常回复、引用正常；`interest_suggestions=[]`；流式 `done.degraded` 含 `interests` |
| G | `["人工智能"]` | 我想了解人工智能和理论方向 | JSON 与流式 `done` 的 `interest_suggestions` 相同，均为 `["理论"]`（已确认不重复出现） |

## 4. 测试与运行结果（2026-12-02，本机 Windows + 本地临时 PG）

本地临时库沿用 P4-03 的 pgserver PG16.2+pgvector（ASCII 路径 `D:\pg16tmp`，`127.0.0.1:55432`），
`mentor_db_test` 已随 main 新迁移升级并含 13 位种子导师。

| 命令 | 结果 |
|---|---|
| `python -m pytest tests/test_chat_interests.py -q` | **12 passed**（含「兴趣进入意图总结 prompt」的 LLM 路径打桩用例） |
| `python -m pytest tests -q` | **233 passed, 0 failed**（含流式 20 例、chat/history/interests/mentors/favorites 等全量回归） |

## 5. 验收标准对照（Issue 口径）

| 验收点 | 状态 |
|---|---|
| 候选可确认 | 候选只建议不写库，保存走 #96 的 `PUT /api/me/interests`（样例 C 验证画像未被对话改动） |
| 新会话宽泛推荐可观察到画像影响 | 样例 A/B：同一宽泛问题，两份画像给出不同引用集合 |
| 明确询问另一方向时按当前问题回答 | 样例 C：画像=人工智能、问图形学 → 仅图形学导师 |
| 引用可核实 | 复用既有 RAG 管线与 `references` 复核逻辑，未改动 |
| 提取失败不影响问答 | 样例 F：读取失败仍 200、问答正常，`degraded` 标记 `interests` |

## 6. 已知限制 / 待办

- 候选抽取为**词表确定性命中**（消息中出现的 `DIRECTIONS` 标签），不做否定语义消歧
  （如"我不想做人工智能"也会命中）；LLM 语义抽取、收藏推断、课程信息留后续；
  §7 实测：意图改写层（LLM）对否定语义理解正确，检索不会把被否定的方向带入结果，
  误报候选由用户勾选确认兜底；
- embedding 未配置：向量检索路径的画像融合效果待部署环境观察（本地为关键词检索 +
  真实 LLM 意图总结，见 §7）；
- #96 前端候选展示联调待前端侧进行。

## 7. 真实 LLM 冒烟（2026-12-02 追加，本机 .env 配 deepseek-flash）

目的：补齐确定性测试覆盖不到的两条路径——意图总结 prompt 的模型行为、
`stream_chat_completion` 对真实 API SSE 帧的解析。冒烟脚本为本地临时文件（未入库），
核心命令即 `query_rewriter.summarize([], message, interests=[...])` 与 TestClient 全链路
（登录 → `PUT /api/me/interests` → `POST /api/chat` / `/api/chat/stream`）。

**意图总结层（4/4 通过）**

| 输入 | 模型返回 `search_query` | 判定 |
|---|---|---|
| 宽泛 + 画像AI | `人工智能 导师 推荐 研究生导师 人工智能方向` | 画像被聚合进检索意图 ✓ |
| 宽泛 + 无画像 | `高校导师推荐 研究生导师 导师选择` | 基线不带方向 ✓ |
| 问图形学 + 画像AI | `计算机图形学 导师 研究方向和招生方向` | 问题优先被模型遵守，画像方向未混入 ✓ |
| "我不想做人工智能" | `非人工智能 研究方向 导师 排除AI` | 否定语义在改写层被正确理解 ✓ |

**全链路（真实重排 + 真实生成 + 真实流式，对照样例 A/B/C）**

- A（画像AI + 宽泛）：`references` = 7/5/8（沈悦/陆行/周景，全为人工智能导师），
  `interest_suggestions=[]`（已确认不重复出现）；
- C（画像AI + 问图形学）：`references` 仅 11（江宁）；`interest_suggestions=["计算机图形学"]`；
  事后 `GET /api/me/interests` 仍为 `["人工智能"]`（对话不改画像）；
- B（换账号画像图形学 + 同一宽泛问题）：`references` 仅 11——与 A 构成画像对照；
- 流式：`meta → 255 段 delta → done`，done 含引用 5/6/7、`suggestions=[]`、`degraded=[]`，
  delta 拼接正文 466 字——真实 API 的 SSE 帧解析实测可用。

**真实批次数据词表核查**：`backend/data/batches/p4-l1-20261125/manifest.json` 的 476 位 ready
导师 `research_directions` 仅 14 个取值、**100% 落在 `DIRECTIONS` 词表内**（批次管线已将
`unmapped_direction` 的 79 条记录排除在 ready 之外）——画像标签与真实导师数据的匹配关系成立，
不只在 13 位种子数据上成立。

**真实环境观察（评审参考）**

- 一次重排输出畸形 JSON（日志「reranker 降级为距离/匹配度排序：LLM 输出 JSON 未闭合」）：
  冻结降级矩阵正确接住，该轮响应仍准确——重排层偶发解析失败属预期场景；
- 流式"首段 delta 早于 done"在本地 TestClient 下无法证明（传输缓冲），逐段到达判据
  以部署环境 `scripts/verify_chat_stream.py` 复跑为准；
- 冒烟数据已清理（2 账号 / 4 会话 / 8 消息 / 2 兴趣行）。
