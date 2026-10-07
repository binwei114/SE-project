# 第一阶段验收记录

> 依据 `docs/phase1_acceptance.md` 第 5 节"验收方式"：验收记录（通过/不通过 + 证据）存档至 `docs/`，
> 未通过项开 GitHub Issue 跟踪。本文件登记判定结论、组内决定与证据位置。
>
> 执行：审查测试负责人（温昊麟）；本文件随各项修复合并逐项更新。

## 1. 组内决定（2026-10-07）

| 事项 | 决定 | 落点 |
|---|---|---|
| 分支策略 | **不设 `dev` 分支**，以 `main` 为开发主分支：功能开 `feature/*`，经 Pull Request 合入 `main` | `docs/phase1_acceptance.md` A7、`AGENTS.md` Git 规范（Issue #9） |
| `master` / `main` 口径 | `AGENTS.md` 原写"`master` 保持可部署"，但仓库默认分支为 `main`，且从未存在 `master` / `dev` 引用 → 文档笔误，已更正为 `main` | `AGENTS.md`（Issue #9） |
| A6 课堂报告 PPT | 不纳入 Issue 跟踪 | — |
| A7 Collaborators / GitHub Projects Kanban | 已确认 Collaborators 全员加入、Kanban 可用 | 本记录第 2 节 |
| A5 系统 UI 设计稿 | 仓库内无任何交付证据，组内确认未产出 → 按缺陷跟踪 | Issue #21 |

## 2. A7「仓库协作就绪」判定

- **修订前**：通过标准含"`dev` 分支建立"；`git ls-remote --heads` 显示仓库只有
  `main` / `backend_demo` / `frontend/base` / `frontend/chat` / `frontend/mentors`，无 `dev` → **不通过**。
- **修订后**通过标准：*Collaborators 全员加入；分支策略书面化（`main` 保持可部署，功能分支经 PR 合入 `main`）；Kanban（GitHub Projects）可用*。
- 证据：
  1. `docs/phase1_acceptance.md` 的 A7 行（已修订）
  2. `AGENTS.md` Git 规范：`main` 保持可部署；每个功能开 `feature/*` 分支，经 PR 合并
  3. `docs/development_plan.md` 第 4 节"GitHub 仓库：Collaborators 全员加入、分支策略、Kanban"已勾选
  4. Collaborators 与 Kanban 由组长确认可用
- 结论：**通过**。

## 3. 其余验收项状态（概览）

缺陷的复现步骤、证据与修复建议见 GitHub Issue **#4–#21**；本地草案与总览见 `docs/issues/phase1/00-index.md`。

| 类别 | 状态 |
|---|---|
| A 类（课程交付物） | A3 / A4 / A7 通过；A6 不纳入跟踪；A1（#10）、A2（#12）、A5（#21）、A8（#11）待修复 |
| B 类（项目框架） | B1 部分通过（#16）、B2 部分通过（#7）、B3 部分通过（#4 / #5 / #6 / #19）、B4 未通过（#7 / #8） |
| 跨项 | #13（尾斜杠 307）、#14（未知 id 500）、#15（默认 mock）、#17（server.log）、#18（无测试/CI）、#20（session_id 语义） |

> 待各项修复合并后，本节由审查测试负责人逐项更新为"通过 / 不通过 + 证据"，并作为阶段总结与 AI 使用报告的素材。
