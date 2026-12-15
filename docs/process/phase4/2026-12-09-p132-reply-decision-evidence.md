# #132 后端 · 回复决策三路径 变更与验证证据

> 日期：2026-12-09　分支：`feature/issue-132-reply-decision`（基于 main `1c01ef0`）　对应 Issue：#132（父 #125）
> 契约：`docs/spec/api.md` v1.13；架构：`backend_architecture.md` §12；前端协议对齐 `feature/issue-132-reply-strategy-frontend`。

## 1. 变更范围

| 文件 | 变更 |
|---|---|
| `backend/app/services/reply_decision.py` | 新增：共享决策入口 `decide`（三模式严格 JSON + 建议问题归一）；LLM 未配置降级 mentor_search；失败抛 `ReplyDecisionError` |
| `backend/app/services/query_rewriter.py` | 收敛为 `render_history`；旧 `summarize()` 的「失败→原始 message 检索」降级废止（#125 根因之一） |
| `backend/app/services/generator.py` | 新增通用/澄清 prompt 与降级固定文案；导师 prompt 升级为「当前原话+近期上下文+候选」；`（以下为通用建议，非知识库内容）` 分节标记 → `answer_basis=mixed` |
| `backend/app/routers/chat.py` | JSON/SSE 共用决策编排；`ReplyOutcome`；`answer_basis`/`suggested_replies` 字段；决策失败 503 信封（SSE 开流前）；`no_relevant_info` 新语义 |
| `backend/tests/test_chat_reply_paths.py` | 新增 10 例（三路径、协议、失败、短输入、mixed、字段一致） |
| `backend/tests/test_rag_services.py` 等 | 决策单测改写 5 例；既有用例适配新语义与决策桩 |

不改动：`conversation.py`（历史持久化无新列，按正文/引用降级兼容）、数据库 schema、前端（并行分支）。

## 2. 关键设计决策

1. **决策失败不回退原始 RAG**（#132 §5）：LLM 已配置但决策失败 → 503 信封「暂时无法理解你的问题，请换个说法或重试」；此时无法验证检索相关性，盲目回退会复现 #125 的机械重复推荐。
2. **LLM 未配置降级 mentor_search**：保留冻结降级矩阵（关键词/Mock），本地/演示/测试环境全链路可跑；`degraded: ["decision"]`。
3. **相关性验证落在检索层**：关键词路径命中即匹配证据；LLM 路径由重排器承担（候选不相关输出空）。决策 prompt 的「当前输入优先」规则在源头降低检索串漂移。
4. **`no_relevant_info` 与 `answer_basis` 解耦**：是否执行检索、是否有相关资料、用什么依据回答三者独立表达，`references=[]` 不再推导出无结果标志。

## 3. 测试与运行结果（2026-12-09，本机 + 本地临时 PG 16.2 + pgvector）

| 命令 | 结果 |
|---|---|
| `python -m pytest tests/test_chat_reply_paths.py -q` | **10 passed** |
| `python -m pytest tests -q` | **248 passed, 0 failed** |

## 4. 真实 LLM 决策冒烟（deepseek-flash，本机 .env）

| 输入（上下文） | mode | search_query / 建议 |
|---|---|---|
| 「。」（上一轮=人工智能推荐） | **clarify** | 建议问题带上下文：「继续看人工智能方向其他导师吗」「按方向进一步筛选」「了解沈悦老师」——不再复述推荐 |
| 「你是谁」 | general_reply | 能力类建议问题 |
| 「还有呢」（同上上下文） | mentor_search | `人工智能方向 导师 课题组`（正确续问） |
| 「人工智能方向有哪些导师」 | mentor_search | `人工智能 导师` |

## 5. 与 #125 两条原反馈的对应

- 「无结果只有固定一句话」→ 检索无相关资料时改为资料不足说明 + 通用建议/澄清（LLM 路径），或固定澄清引导 + 建议问题（无 LLM 降级）；
- 「无意义输入触发重复推荐」→ 决策层把零信息输入判为 clarify/general（真实模型 4/4 实证），且旧降级路径已删除。

## 6. 已知限制 / 待办

- 历史恢复不携带 `answer_basis`/`suggested_replies`（未新增数据库列，#128 落地后写入 `messages.interaction`）；前端按正文/引用降级，正文不清空；
- 未单独增加「候选相关性复核」调用：LLM 路径由重排器承担、无 LLM 路径由关键词匹配证据承担（§12.3）；若评审要求独立复核，再按 #132 §2.A 增加；
- 真实模型各场景调用次数与耗时记录：决策 ≈1 次/轮（与旧意图总结等量）；部署环境复跑补耗时数据。
