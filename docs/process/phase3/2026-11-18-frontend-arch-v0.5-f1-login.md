# 2026-11-18 frontend_architecture.md 升版记录：v0.4（冻结）→ v0.5（P3-F1 登录页补登）

> 性质：过程记录，只增不改。记录人：温昊麟（Q1），AI 协助；2026-11-18。
> 关联：PR #90（feature/p3-f1-login）合并前更新；审查/测试证据见临时文档
> `docs/tmp/phase3/pr90-review-report.md`、`pr90-test-report-draft.md`、`pr90-update-and-merge-plan.md`。

## 1. 冻结基线与变更范围

- 冻结基线：`docs/spec/frontend_architecture.md` v0.4，2026-10-30 随第二阶段执行基线冻结
  （依据 `docs/process/phase2/2026-10-30-freeze.md`；`docs/README.md` 状态列原标注"v0.4 冻结"）。
- 升版原因：PR #90 实现 P3-F1 登录页（`/login`、`src/auth` 入口、样例模式补认证接口），
  v0.4 中"登录/注册 迭代三""登录不实现，`/login` 不注册"等表述与实际实现矛盾，
  违反"冻结件改动须评审并升版本号"。
- 先例：`docs/spec/api.md` v1.3/v1.4 升版（PR #89/#91，均配升版/解冻记录）；
  `2026-11-16-schema-uplift-and-unfreeze.md`（路径上移 + 升版先例）。
- **变更范围（本次只动登录页相关内容）**：版本头升 v0.5；§2 页面表登录行；
  新增 §2.4 登录页行为；§2.1 页面—接口—状态表加 `/login` 行；§3 目录结构增 `src/auth/`；
  §4 接口与状态约定（删"登录不实现"行，增同源 credentials / ApiError.data / request.ts 边界）；
  §5 测试命令补 vitest/playwright 基线。
  **冻结内容未动**：§2.2 对话页、§2.3 提交页、§3 其余目录、§4 既有约定、§6 UI 视觉约定。

## 2. 未随本次补登的内容（留待后续）

- 登录态存储/初始化、路由守卫、401 协调、退出、多标签协调——属 P3-F2（issue #82），
  随 F2 交付在本文档补"登录态与守卫"一节；
- 收藏对比（原"迭代二"行）不在第三阶段范围，维持不变。

## 3. 评审与合并安排

- 本文档与 `frontend_architecture.md` v0.5、`docs/README.md` 状态列同步，作为 `docs:` 提交
  随 PR #90 合并（Q1 起草推送，作者知情；不重写作者原提交）；
- 评审方式：Q1 审查（code-review 五车道）已覆盖该文档与实际实现的对应性
  （review 报告 D2 项）；合并门槛测试全绿后合并。
