# 2026-11-16 数据模型文档上移与版本升级记录（迁移/解冻记录）

> 版本：v1.0（2026-11-16，R1 主笔、Q1（温昊麟）审）
> 性质：过程记录，**只增不改**。本记录只说明移动了哪些文件、版本如何变化、变更范围与未动内容；
> 文档当前状态以 `docs/README.md` 状态列为准。
> 依据：`docs/process/phase2/2026-10-30-freeze.md`（不回改；该记录规定后续解冻/改冻结范围另建按日期命名的记录）；
> PR #88（B1 后端认证，已合并 `851b8e1`）合并评审决策（Q1，2026-11-15/16）；
> `docs/spec/phase3/auth_contract.md`（T1 定稿）。

## 1. 变更清单

| 文件 | 旧位置 / 版本 | 新位置 / 版本 | 变更范围 | 未动内容 |
|---|---|---|---|---|
| `database_schema.md` | `docs/spec/phase2/` / v1.0 冻结 | `docs/spec/` / **v1.1** | 版本头更新；追加 §7 第三阶段认证表（users/auth_sessions/auth_email_codes/auth_email_states/auth_rate_counters 与 sessions.user_id 口径） | §1–§6（冻结五表 DDL/索引/事务）逐字未动 |
| `整体模块与数据关系模型.md` | `docs/spec/phase2/` / v1.1 冻结 | `docs/spec/` / **v1.2** | 版本头更新；§3 指引路径同步；追加 §5 第三阶段认证模块与数据关系、演进路线补充 | §1–§4 内容未动 |
| `docs/spec/api.md` | v1.2 冻结 | **v1.3** | 版本头更新；§0 补"失败 `data` 为空"的认证例外表述（429 / 已受理 SMTP 503 带 `retry_after_seconds`）；§0 权限矩阵追加认证四接口行并注明其余三行仍为二阶段口径；§4 状态说明随 v1.3 转入实现契约 | 第 1–3 节逐字未动；§4 正文未改（PR #88 已写入并经逐字核对） |

移动均用 `git mv` 保留版本历史（分支 `feature/p3-a1-doc-bump`）。

## 2. 引用同步清单

以下活文档与代码注释中的旧路径引用（`docs/spec/phase2/database_schema.md`、
`docs/spec/phase2/整体模块与数据关系模型.md`）随本记录一并更新为新路径：

| 文件 | 处理 |
|---|---|
| `AGENTS.md`、`docs/README.md` | 索引行更新为新路径与新版本号 |
| `docs/spec/ORM.md`、`docs/spec/db_usage.md`、`docs/spec/api.md`（附录 A 表头注）、`docs/spec/backend_architecture.md`、`docs/spec/phase3/auth_contract.md`（§6 影响表一行，纯编辑性路径修正） | 引用更新为新路径；schema 版本注记由 v1.0 更新为 v1.1（原五表仍为准） |
| `backend/README.md`、`backend/app/db/models.py`、`backend/app/db/base.py`、`backend/app/services/indexer.py`、`backend/migrations/versions/20261101_0001_init.py` | 注释/docstring 路径引用更新；不改任何代码逻辑，既有迁移文件 revision 不变 |

**刻意不回改**（只增不改 / 历史归档，旧路径引用保留为历史锚点，由本记录解释）：

- `docs/process/phase2/2026-10-30-freeze.md`、`2026-10-30-decisions.md`、`2026-11-08-branch-merge-record.md` 等 phase2 过程记录；
- `docs/spec/phase2/` 归档文档（analysis_models.md、conversation_and_chat_backend_1.md、
  会话、RAG、审核索引的内部调用约定.md、两份边界分析、backend_RAG开发计划.md、chat.md）。

## 3. 口径说明

- 本次升级为**评审升版**（Q1 组织，组内知悉）：api.md 冻结记录约定"后续改动须升 v1.3 并重新签字"，
  签字随课程材料后补（同 phase2 惯例，组内确认先行生效）。
- `database_schema.md` 冻结范围为枚举式（仅原五表的 DDL/索引/事务/迁移）；认证五表系
  PR #88 新迁移 `20261114_0002_auth.py` 落地，不触碰冻结内容，故按本记录追加章节、升 v1.1。
- 权威关系不变：表结构以 `docs/spec/database_schema.md` 为准（认证表细节以契约附录 A 为准）；
  接口以 `docs/spec/api.md`（v1.3）与 `docs/spec/phase3/auth_contract.md` 为准。

## 4. 组内确认与签字

- 组内确认：2026-11-16（确认后生效；签字仅作后补）
- 文档（R1 孙天宇）：__________
- 审查测试（温昊麟）：__________
- 统筹/后端代表：__________
- 日期：2026-11-16
