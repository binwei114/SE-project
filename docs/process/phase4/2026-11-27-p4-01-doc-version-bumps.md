# 2026-11-27 文档升版记录（P4-01 账号兴趣）

> 版本：v1.0（2026-11-27，随 PR #110 提交）
> 性质：过程记录，只增不改。文档当前状态以 `docs/README.md` 状态列为准。
> 依据：`docs/tmp/phase4/pr110-review-report.md`（2026-11-27 审查，APPROVE_WITH_COMMENTS）、issue #96、PR #110。

## 1. 变更清单

| 文件 | 旧版本 | 新版本 | 改动范围 | 未动内容 |
|---|---|---|---|---|
| `docs/spec/api.md` | v1.4 | **v1.5** | §0 权限矩阵新增“我的兴趣”一行；§4.3 来源校验覆盖 `PUT /api/me/interests`；新增 §4.4 账号兴趣；版本头与冻结记录追加 v1.5 | §1–§3 契约正文、§5、§6、附录 A 内容（仅数据层版本引用同步） |
| `docs/spec/database_schema.md` | v1.1 | **v1.2** | 新增 §8 `user_interests`（主键、外键级联、默认空数组、写入事务与回退说明）；标题与版本头 | §1–§6 冻结基线、§7 认证五表 |
| `docs/spec/frontend_architecture.md` | v0.6 | **v0.7** | §2 页面表与 §2.1 状态表新增 `/interests`；新增 §2.6 兴趣管理与对话候选；§2.4 回跳白名单加 `/interests`；依据行升 api v1.5 | §2.5 登录态/守卫/401 协调规则、§3 目录其余条目、§4/§5 |

同步更新：`docs/README.md` 三份文档状态列、`AGENTS.md` 文档索引中的 `database_schema.md` 版本引用。

## 2. 评审与口径

- 三份文档改动与 PR #110 实现逐条核对一致；`api.md` §0 属冻结范围，本次按“冻结件改动须评审并升版本号”执行评审升版。
- 评审输入：审查报告 `docs/tmp/phase4/pr110-review-report.md`；测试结果见 `docs/tmp/phase4/pr110-test-report-draft.md` 与本目录 `2026-11-23-issue-96-verification.md` 的合并前复验。
- 权威关系不变：接口以 `api.md` v1.5 为准，表结构以 `database_schema.md` v1.2 为准，前端约定以 `frontend_architecture.md` v0.7 为准。
- 组内确认与签字：随课程材料后补（沿用 phase2/phase3 惯例）。
