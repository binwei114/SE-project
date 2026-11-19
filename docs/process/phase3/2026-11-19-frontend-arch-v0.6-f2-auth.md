# 2026-11-19 frontend_architecture.md 升版记录：v0.5 → v0.6（P3-F2 登录态与守卫补登）

> 性质：过程记录，只增不改。记录人：温昊麟（Q1），AI 协助；2026-11-19。
> 关联：PR #92（`feat/p3-f2-auth-guard`）合并后补审，见 `docs/process/phase3/branch-merge-record.md` §4；
> 审查/测试证据为 Q1 工作区草稿 `docs/tmp/phase3/pr92-review-report.md`、
> `pr92-test-report-draft.md`、`pr92-review-test-plan.md`。
> 依据决策：`docs/tmp/phase3/pr92-review-test-plan.md` 第 6 节决策 2（照 v0.5 的 `d45f13a` 模式，
> 由 Q1 起草 v0.6 升版，独立 `docs:` PR 合入）。

## 1. 基线与变更范围

- 基线：v0.5（活文档；冻结基线仍为 v0.4，2026-10-30 随第二阶段执行基线冻结）。
- 升版原因：PR #92 交付 P3-F2（统一 auth 状态机、路由守卫、401 协调、退出与重试、跨标签页协调），
  v0.5 中“登录态/路由守卫/401 协调属 P3-F2，随其交付补登”的预留说明与实际实现的差距需消除；
  同时补记契约附录 B.2 要求的“目标浏览器兼容范围”（对应审查报告 F-3 缺口）。
- 先例：v0.5 升版（PR #90，`d45f13a`）；`docs/spec/api.md` v1.3/v1.4 升版（PR #89/#91）。
- 变更范围（本次只动 P3-F2 相关内容）：版本头升 v0.6；§2 页面表（登录行补守卫、新增
  `/auth-unavailable` 行）；§2.1 状态表（`/` 与 `/submit` 行补守卫与恢复页说明、新增
  `/auth-unavailable` 行）；§2.4 登录页行为补 F2 接入点（认证锁、跨标签通知、`logout_pending`
  拦截）；新增 §2.5 登录态、路由守卫与 401 协调（含跨标签页方案与浏览器兼容范围）；
  §3 目录注释更新（`src/auth` 子模块、`router/authGuard.ts`、`views`）；
  §4 接口与状态约定更新（守卫路由、`protectedRequest`、清理与错误语义）；
  §5 测试基线更新（auth 系列 spec，附 e2e 后端基座遗留说明）。
  **冻结内容未动**：§1 技术选型、§2.2 对话页行为、§2.3 提交页行为、§6 UI 视觉约定。

## 2. 未随本次补登的内容（留待后续）

- A9 既有 e2e 后端基座（分支合并记录 §4 L1）：2026-11-19 Q1 决策为暂不处理，
  由 Q1 在第三阶段整体测试与验收时统一补齐；补齐后 §5 测试基线描述同步更新。
- 收藏与对比仍不在第三阶段范围，维持不变。

## 3. 评审与合并安排

- 本文档与 `frontend_architecture.md` v0.6、`docs/README.md` 状态列同步，作为独立 `docs:` PR
  （分支 `docs/p3-f2-frontend-arch-v0.6`）评审后合并；Q1 起草推送。
- 评审方式：内容对应 PR #92 合并后补审的 R1–R11 结论（`useAuth` 状态机与轮次、
  `authGuard` 分流、`protectedRequest` 401 协调、跨标签页方案、清理责任）；
  浏览器兼容范围取 Web Locks API 与 BroadcastChannel API 的公开兼容性基线
  （Web Locks：Chrome 69+ / Edge 79+ / Safari 15.4+ / Firefox 96+；
  BroadcastChannel：Chrome 54+ / Edge 79+ / Safari 15.4+ / Firefox 38+），
  与实现中的降级路径（实例内队列 + focus/可见性兜底）一致。
