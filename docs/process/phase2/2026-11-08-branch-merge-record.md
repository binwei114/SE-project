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

## §2 及以后：后续 PR（#47 前端导师库与提交页、#52 前端公共层与对话页、部署 PR）合并时按本节格式追加，编号顺延。
