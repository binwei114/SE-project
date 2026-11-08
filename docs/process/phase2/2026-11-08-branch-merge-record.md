# 第二阶段分支合并记录

> 性质：过程记录，**只增不改**；按 PR 分节追加，每节记录该 PR 合并时的审查结论、
> 测试证据、合并前更新、遗留事项与未覆盖声明。本节（§1）随 PR #51 合并建立。
> 判定与署名：审查测试负责人（温昊麟），日期以签字为准。
> 依据的验收口径：`docs/process/phase2/acceptance.md`（A1–A10）；本文不复制其内容，只记录合并事实。

## §1 PR #51 后端集成（feature/local-backend-integration → main）

### 1.1 基本信息

- 范围：数据库与迁移（P2-02）、三方调用约定文档（P2-03）、导师库查询与提交审核（P2-04/P2-05）、会话持久化（P2-06）、检索与生成六步管线（P2-07）。
- 被审版本：补入两份约定文档后的 `3b46c1c`；合并前又在该分支追加 §1.3 所列更新（提交号以合并时实际为准）。
- 审查方式：代码按契约（`docs/spec/api.md` v1.2、`docs/spec/phase2/database_schema.md` v1.0）逐方向对照 + 本机真实环境（Docker 内 PostgreSQL 16.15 + pgvector 0.8.7，端口 55433；Python 3.13）实测。

### 1.2 审查结论（建议 APPROVE_WITH_COMMENTS，判定以负责人签字为准）

八个方向均无 HIGH/CRITICAL：契约一致（状态机、409 幂等、410/429 文案逐字、公开只返 approved、引用返回前持锁复核可见性）；单一 asyncpg 引擎与唯一建表入口待落字（见 U1）；会话签发/过期/截断/频控/503 语义正确；检索六步逐层降级且结构不变；审核与索引衔接有行锁与版本校验，向量未配置记 `failed` 口径正确；测试为真库 + 模拟模型/向量（能证明事务、约束、可见性、状态机，不能证明真实向量召回——此边界见 §1.5 遗留 L5）；仓库与示例文件无密钥。

### 1.3 合并前更新（定案于 2026-11-08，随本 PR 在 feature 分支上落实后合并；逐项附验收口径）

| 编号 | 内容 | 位置与要点 |
|---|---|---|
| U1 | 建表入口落字 | `backend/README.md` 建库节与 `docs/spec/phase2/database_schema.md` 各加一句：建表以 Alembic 迁移为唯一入口，`backend/sql/001_phase2.sql` 仅作对照、禁止用于实际建库 |
| U2 | 删死配置 `RAG_TOP_K` | `backend/app/core/config.py`；全历史无读取点，其单阶段 Top-K 语义已被 2026-10-30 D8/D11 决策（`RAG_RECALL_K`/`RAG_RETURN_K`）替代 |
| U4 | 删 AI 指令原文 | 删除 `docs/[P2-02].skill`、`docs/[P2-06].skill`；`docs/README.md` 未索引，无需同步 |
| U5 | 提交频控补"0 为关闭" | `backend/app/core/submission_limit.py:23` 加 `limit <= 0` 直接返回（对齐对话频控口径）；`.env.example` 加注释 |
| U6 | 生成层超时读配置 | `backend/app/services/generator.py:107` 硬编码 15s 改为 `settings.LLM_TIMEOUT_SECONDS`，与 `app/services/llm.py` 口径一致 |
| U7 | PR 描述补测试前提 | 描述"测试"节注明：需配置向量服务（`EMBEDDING_PROVIDER=mock` 即可）方能 90 项全过；不配则 89 过 1 败（`tests/test_mentor_integration.py:52` 向量状态断言），属环境前提非代码缺陷 |
| U9 | 约定文档补变更记录 | `docs/spec/phase2/会话、RAG、审核索引的内部调用约定.md` §10 加 v1.1 一行：C1/C2/C3/C4/C6/C7/C8 已解决及依据，C5 悬着（规避：频控键口径一致、抽公共件留迭代二）；不改原文 §8 冲突表 |
| U10 | `USE_SEED_DATA` 默认改 false | `backend/app/core/config.py:88`；同步改 `docs/spec/phase2/mentor_library_api.md:13`、`backend/.env.example:62`，并修正两处过期表述（`backend/README.md:54`、`docs/spec/backend_architecture.md:178` 中"路由未接入数据层"的说法）。行为变化：无库环境浏览接口返回 503 信封而非种子数据——"clone 即浏览"场景不再支持，已定（第二阶段基线为数据库模式）。解决 C4 数据源错位 |

提交组织建议：`chore:`（U4+U2）、`fix:` ×3（U5、U6、U10 代码）、`docs:`（U1+U10 文档部分、U9）。

### 1.4 测试证据摘要（本机，2026-11-08）

- 自动化两轮：不配向量服务 89 过 / 1 败 / 0 跳过；`EMBEDDING_PROVIDER=mock` 90 过 / 0 跳过。PR 自述"九十项通过"复现条件即"需向量服务（可模拟）"。
- 真实服务 API 级 12 项：根路径、`/test/hello`、`/health` 确认为 404、分页越界 400 信封、空白/超长（2001）message 400、2000 字边界 200、非法 `session_id` 410（文案与契约逐字一致）、70 连发触发 429；服务日志无异常堆栈。
- 契约示例复跑："体系结构方向"提问返回 2 条引用含秦朗；"季远"返回 1 条引用；均未命中"知识库中暂无相关信息"。
- 边界说明：大模型与向量服务均未配真实密钥；对话回答为模板拼装、向量路径为本地模拟，故"检索可召回正确导师"仅有降级路径证据。

### 1.5 遗留事项（2026-11-08 定：记录在此，暂不开 issue，后续再议）

| # | 事项 | 位置 | 后续方向 |
|---|---|---|---|
| L1 | 两套频控实现未收敛 | `backend/app/dependencies.py:41` 与 `backend/app/core/submission_limit.py:12` | 键口径一致、行为正确，属重复非缺陷；迭代二抽公共滑动窗口 |
| L2 | 无 `/health` 探活路径 | `backend/app/routers/health.py:5` 仅 `/test/hello`；`backend/app/db/health.py::check_database()` 已实现未挂 HTTP | 与部署 PR 一并处理；加端点涉及 `api.md` 升版口径（可走附录） |
| L3 | 同一故障两套 503 措辞；降级状态对外不可见 | `backend/app/routers/chat.py:45` vs `backend/app/data/mentor_repository.py:102`；`degraded` 只进日志（`chat.py:343-353`） | 契约各有依据，改任一条碰冻结件；留待下次契约升版一并提 |
| L4 | 引用复核后再生回答用原始 message 而非检索串 | `backend/app/routers/chat.py:325` | 仅影响"生成期间恰好被下架"瞬态；可搭后续小修 |
| L5 | 真实向量链路未验、选型待定 | 候选：硅基流动 1024 维免费档 | 选型后重灌种子向量、补真实召回证据；为 A7 标定前置 |
| L6 | 目标机五项证据未验；迁移回滚本轮未复验 | 部署线（PAI-DSW 非特权容器）；`migrations/versions/20261101_0001_init.py:251` downgrade | 部署线在目标机跑后补证；回滚沿用 2026-11-01 旧证据 |
| L7 | 部署/前端合并衔接 | #51 → #47 → #52 需连着合（"新后端配旧前端"窗口期旧对话页收 410）；部署 PR 与 #51 在 `main.py`/`.env.example`/`docs/README.md` 三处预期冲突 | 文档取并集、代码取后合方完整版；部署说明版本整合表需补一句"合并后过期" |

### 1.6 合并后事项

- 开一个 issue（两项合并）：`prune_expired` 无调用点（`backend/app/services/conversation.py:123`）+ 测试在共享库留数据（当日实测 87 行导师 / 212 条审核记录 vs 种子 13 行）；优先方案为测试连独立库，顺手将 `prune_expired` 挂入自检或 lifespan。责任人后端，期限演示数据定稿前。

### 1.7 未覆盖声明

前端页面与多轮对话页不在本 PR 范围，由前端线（#47/#52）负责；检索标定与性能测量方法未成文，本轮未做；目标机实机证据待部署线。以上均非本 PR 的合并阻断项。

---

## §2 PR #47 前端导师库与提交页（feature/issues-37-38 → main）

### 2.1 基本信息

- 范围：导师库浏览/服务端筛选分页与详情（#37）、资料提交页与待审回执（#38）。3 提交、23 文件、+752/−209；前端公共请求层明确交 #52 整合，聊天逻辑未动。
- 被审版本：审查与测试针对远端 `e70b3d2`；合并前将 main 合入分支（含 #51 全部更新），解决后 `60fa2c9`。
- 合并提交：`a533abb`（2026-11-08，merge commit）；合并后主干树与 `eb37d10` 逐字节一致（`git diff` 为空），对齐后的 type-check + Playwright 14/14 冒烟即主干回归证据。
- 合并后动作：#52 的 base 未如预期自动转向 main（仍为 `feature/issues-37-38`），已手动改为 main，改后为 CONFLICTING——冲突解决属 #52 轮工作；#52 轮前置（追加多轮对话提交并补测试/说明、补 #6 交互材料）按推进清单执行。
- 审查方式：`docs/spec/api.md` v1.2 逐字对照（代码级）+ 本机自动化（npm ci / type-check / build / Playwright）+ 真实前后端联调（主干后端 + Docker 真库 55433，零拦截）。

### 2.2 审查结论（建议 APPROVE，判定以负责人签字为准）

契约三块全部吻合：端点与查询参数（含多选重复传参、同维并集跨维交集）、14 项受控词表三方逐字一致（api.md §1.5 = 前端 `mentorSubmission.ts` = 后端 `app/data/directions.py`）、11 字段约束、统一信封与五类错误处理、成功回执显示 id+pending 且不跳公开详情、链接仅 http/https、`returnTo` 白名单无开放重定向、AbortController 竞态守卫、无自动重试、mentors 链路零 mock 零静默回退、23 文件无越范围改动。三条 INFO（均不阻断）：①索引状态行已随本 PR 更新为结论；②前端 `MentorDto` 以 `Required<>` 假定后端总返回全部可选字段（现为真）；③交付 README 载明生产路由回退要求（/mentors/:id、/submit 回退 index.html，/api 转发后端），与部署 PR 静态挂载直接相关。

### 2.3 测试证据摘要（本机，2026-11-08）

- 自动化：`npm ci`（106 包）、`type-check`、`build`（含 type-check，5.68s）通过；Playwright **14/14 通过**（无头 Edge，14.6s，与 PR 自述条数一致；本机未装 Playwright 自带 chromium，Edge 通道，交付 README 已载明两条路径）。
- 真实联调（Playwright 驱动真实页面打真实后端，无拦截）：列表加载 19 条真实数据（种子秦朗可见）；方向多选/学院包含筛选写 URL 并生效；详情渲染后端字段、返回保留筛选；UI 提交拿到编号 236 的 pending 回执（停留 /submit）；**待审接口反查到同一条（真落库证明）**；审核通过→公开接口与前端列表均可见；**下架→恢复→驳回全链路公开不可见**（其间实证：approved 直接驳回被 409 状态机护栏拒绝，须走 下架→恢复→驳回 契约路径）；分页临时态 22 条时第 2 页有真实条目；429 真实触发（阈值 2 重启后 201/201/429/429，多余 pending 已驳回清理）。联调结束库状态与开始前一致（approved 19 / pending 2，零残留）。
- 证据位置：`docs/process/phase2/evidence/2026-11-08-pr47/`（截图 7 张 + integration/fixup/429 三份 JSON）；过程记录 `docs/tmp/2026-11-08-PR47测试记录（草稿）.md`。

### 2.4 合并前更新

| 内容 | 说明 |
|---|---|
| 对齐主干 | main 合入 `feature/issues-37-38`，唯一冲突 `docs/README.md`（索引）取并集（提交 `60fa2c9`，由审查方补入） |
| 索引状态 | `docs/README.md` 交付索引行由"草案待联调"改为"已评审并完成真实联调"（本 docs 提交） |
| 描述与互指 | PR 描述更新（联调已完成及证据位置）；#47 ↔ #52 互相指认；取消草稿（GitHub 侧操作） |

### 2.5 遗留事项（记录在此，暂不开 issue，后续再议）

| # | 事项 | 后续方向 |
|---|---|---|
| 1 | 旧对话页对主干后端收 410（自造会话号被判过期）——L7"新后端配旧前端"窗口期实证 | 随 #52 合并新对话页后消失；出处跳详情 UI 级验证 #52 轮补（本轮已验 API/路由级前提） |
| 2 | 后端 429 文案含动态阈值（"每分钟上限 N 次"），与 api.md 示例措辞有别 | api.md 该行为"示例"性质，不构成冲突；下次契约升版可统一 |
| 3 | 前端无单测/契约测，仅 Playwright e2e（mock 响应） | 负责人定：接受，mock 测不到的部分由本轮真实联调补偿；已在推进清单注记 |

### 2.6 未覆盖声明

聊天模块与多轮对话页（#52 范围）；检索标定与真实向量链路（方法未成文）；目标机部署（部署线）。以上均非本 PR 合并阻断项。

---

## §3 及以后：后续 PR（#52 前端公共层与对话页、部署 PR）合并时按本节格式追加，编号顺延。
