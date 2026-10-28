# 第一阶段验收记录

> 依据 `docs/process/phase1/acceptance.md` 第 5 节"验收方式"：验收记录（通过/不通过 + 证据）存档至 `docs/`，
> 未通过项开 GitHub Issue 跟踪。本文件登记判定结论、组内决定与证据位置。
>
> 执行：审查测试负责人（温昊麟）；本文件随各项修复合并逐项更新。
> 版本：v1.0（阶段一结项，2026-10-28）

## 1. 组内决定（2026-10-07）

| 事项 | 决定 | 落点 |
|---|---|---|
| 分支策略 | **不设 `dev` 分支**，以 `main` 为开发主分支：功能开 `feature/*`，经 Pull Request 合入 `main` | `docs/process/phase1/acceptance.md` A7、`AGENTS.md` Git 规范（Issue #9） |
| `master` / `main` 口径 | `AGENTS.md` 原写"`master` 保持可部署"，但仓库默认分支为 `main`，且从未存在 `master` / `dev` 引用 → 文档笔误，已更正为 `main` | `AGENTS.md`（Issue #9） |
| A6 课堂报告 PPT | 不纳入 Issue 跟踪 | — |
| A7 Collaborators / GitHub Projects Kanban | 已确认 Collaborators 全员加入、Kanban 可用 | 本记录第 2 节 |
| A5 系统 UI 设计稿 | 仓库内无任何交付证据，组内确认未产出 → 按缺陷跟踪 | Issue #21 |

## 2. A7「仓库协作就绪」判定

- **修订前**：通过标准含"`dev` 分支建立"；`git ls-remote --heads` 显示仓库只有
  `main` / `backend_demo` / `frontend/base` / `frontend/chat` / `frontend/mentors`，无 `dev` → **不通过**。
- **修订后**通过标准：*Collaborators 全员加入；分支策略书面化（`main` 保持可部署，功能分支经 PR 合入 `main`）；Kanban（GitHub Projects）可用*。
- 证据：
  1. `docs/process/phase1/acceptance.md` 的 A7 行（已修订）
  2. `AGENTS.md` Git 规范：`main` 保持可部署；每个功能开 `feature/*` 分支，经 PR 合并
  3. `docs/plans/development_plan.md` 第 4 节"GitHub 仓库：Collaborators 全员加入、分支策略、Kanban"已勾选
  4. Collaborators 与 Kanban 由组长确认可用
- 结论：**通过**。

## 3. 其余验收项状态（概览）

缺陷的复现步骤、证据与修复建议见 GitHub Issue **#4–#21**；本地 Issue 索引不再入库维护。

| 类别 | 状态 |
|---|---|
| A 类（课程交付物） | A1 / A2 / A3 / A4 / A6 / A7 通过；A5（#21）、A8（#11）未产出，组内接受为遗留项（见第 4 节） |
| B 类（项目框架） | B1 / B2 / B3 / B4 通过（口径见 `docs/process/phase1/acceptance.md` v0.2、`docs/spec/features/chat.md` v0.2） |
| 跨项 | #13（尾斜杠 307）保留但规范路径直连 200；#14、#15、#17、#20 已闭环；#18（无测试/CI）仍开放，记为遗留 |

> 本节状态于 2026-10-28 第三轮复跑后更新，逐项证据见第 4 节；仍作为阶段总结与 AI 使用报告的素材。

## 4. 第三轮复跑与最终判定（2026-10-28）

> 触发：前后端代码全部合入 `main` 后的全量复跑。组内同时决定放宽两条口径并落到标准文档：
> B4 展示口径（`docs/process/phase1/acceptance.md` v0.2）、对话历史存储口径（`docs/spec/features/chat.md` v0.2）。

### 4.1 方法与证据

- 后端：`uvicorn app.main:app` @ `127.0.0.1:8000`，无 `.env`（LLM/embedding 未配置，mock 降级）；
- 前端：`npm run dev` @ `localhost:5173`，`npm run build`（`vue-tsc --noEmit` + vite build）通过；
- 接口层：`GET /test/hello`、`GET /api/mentors`（默认分页、`college` / `research_direction` / `tag` 筛选、`page=0`、`page_size=1000`、空页）、`GET /api/mentors/{1,999,abc}`、未知路径、`POST /api/chat` C1–C7、CORS 预检、`/api/chat/` 尾斜杠；
- 渲染层：Edge headless `--dump-dom` 抓取 `/`、`/mentors`、`/mentors/12`、`/mentors/999`、`/test/hello` 的实际 DOM 并逐项断言；
- 密钥：工作区与全历史扫描 `sk-` / `api_key`，仅命中 `backend/app/core/config.py` 的环境变量读取与文档描述，无真实密钥。

### 4.2 逐项结论

| 项 | 结论 | 关键证据 |
|---|---|---|
| A1 | 通过 | `docs/spec/backend_architecture.md` v0.2 第 1 节选型结论（FastAPI） |
| A2 | 通过 | `docs/spec/api.md` v1.0 已冻结，后端负责人与审查测试已签字；**前端负责人签字未补**，组内决定不阻塞本阶段 |
| A3 / A4 | 通过 | `/test/hello` 返回 `{"message":"hello world"}`；前端同名页面渲染 "hello world" |
| A5 | 未产出 | 仓库无 UI 设计稿；组内接受为遗留项 |
| A6 | 通过 | `docs/baseline/软件需求说明书.md`、`docs/baseline/软件项目开发计划.md`、`docs/plans/ai_development_plan.md` v0.2、`docs/deliverables/phase1/assets/课堂报告PPT.pptx` 均在库 |
| A7 | 通过 | `AGENTS.md` Git 规范 + `docs/plans/development_plan.md` 第 4 节；Collaborators / Kanban 由组长确认 |
| A8 | 未产出 | `docs/spec/backend_architecture.md` 第 4 节无兼容性结论；组内接受为遗留项 |
| B1 | 通过 | `backend/app/{core,routers,services,models,data}` 分层；`.env.example` 占位；无真实密钥 |
| B2 | 通过 | 4 条路由（`/`、`/mentors`、`/mentors/:id`、`/test/hello`）均可渲染；`vue-tsc` 与构建通过；导师页面实际位于 `frontend/mentors/`，与 `docs/spec/frontend_architecture.md` 第 3 节的 `src/views` 约定不符（记录为目录偏差） |
| B3 | 通过 | C1（秦朗/季远）、C2（`no_relevant_info:true`）、C3（多出处）、C4（出处 `/mentors/12` 可跳转渲染）、C5（mock 降级）、C6（400/422 均为信封）、C7（`session_id` 原样回显） |
| B4 | 通过 | 数据来自 `GET /api/mentors`（13 条 / 8 院系），默认展示首个院系 5 条，经院系/方向目录可访问其余条目；`/mentors/:id` 详情完整；`/mentors/999` 显示"未找到该导师" |

### 4.3 本轮补充观察（不影响判定）

1. `docs/spec/api.md` 与 `docs/spec/features/chat.md` 的示例数据（"张示例""李演示"）与后端种子数据（13 位）已脱节，按文档示例问法复跑会得到"知识库中暂无相关信息"。
2. mock 生成在 `major` 为空时输出 "计算机学院 ）"（多一个空格）。
3. 关键词检索双向子串匹配，`top_k` 取全部种子；"教授"会把 13 位全部召回，"有哪些导师""我想进组做科研"则召回为空。
4. `references[].field` 恒为 `research_directions`，即使 snippet 取自 `topics` / `description`。
5. 前端对 4xx 只显示"对话服务返回 400"，未展示后端中文 `message`；对话文本按 2 字/24ms 逐字渲染，长回答耗时十余秒。
6. `frontend/mentors/data.ts` 仍保留一份导师副本（仅 mock 使用），注释路径指向已迁移的 `demo/backend`。
7. `.gitignore` 已补 `.env.local` / `.env.*.local` 与本地工具目录；#18（无自动化测试与 CI）仍开放。

### 4.4 判定

组内决定（2026-10-28，待组会备案）：**第一阶段验收视为完成（带遗留项）**。

- 可不阻塞因素：A5（UI 设计稿）、A8（部署兼容性结论）、A2 前端签字、#18（测试/CI）、以及 4.3 的细节问题；
- 上述遗留项统一在迭代一开头处理或明确放弃，不在本阶段继续跟踪。

## 5. 结项

- 2026-10-28：阶段一结项。A2 签字补齐（前端负责人已勾选），A5（UI 设计稿）、A8（部署兼容性结论）作为遗留项随迭代一处理或明确放弃。
- 本记录与 `docs/process/phase1/acceptance.md` v1.0 一并归档，不再追加修订。
