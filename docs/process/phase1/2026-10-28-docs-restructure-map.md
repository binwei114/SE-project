# docs 重构前后文件对照（2026-10-28）

> 仅记录本次目录重构的映射关系，不复制文档内容；历史文档中的旧路径按"只增不改"原则保留。
> 迁移方式：全部使用 `git mv`，保留文件历史。

| 现路径 | 整合前路径 | 提供者 | 首次提交 | 来源分支 |
|---|---|---|---|---|
| `docs/README.md` | 无（新建） | Haolin Wen | a3d844c（2026-10-28） | 本分支 `feature/docs-restructure` |
| `docs/spec/requirements.md` | `docs/requirements.md` | Sun Tianyu | a7a12ca（2026-09-30） | `main` |
| `docs/spec/api.md` | `docs/api.md` + `docs/api(草案).md` | Sun Tianyu（原）/ Reanap（草案） | a7a12ca / c303d41 | `main`；草案来自 `origin/docs/DataModelAndAPI` |
| `docs/spec/backend_architecture.md` | `docs/backend_architecture.md` | Sun Tianyu（原）/ Reanap（v0.3） | a7a12ca / c303d41 | `main` + `origin/docs/DataModelAndAPI` |
| `docs/spec/frontend_architecture.md` | `docs/frontend_architecture.md` | Sun Tianyu | a7a12ca（2026-09-30） | `main` |
| `docs/spec/features/chat.md` | `docs/feature_chat_mvp.md` | Haolin Wen | 86209cf（2026-10-04） | `main` |
| `docs/spec/backend_RAG开发计划.md` | `docs/backend_RAG开发计划.md` | Reanap | c303d41（2026-10-19） | `origin/docs/DataModelAndAPI` |
| `docs/spec/整体模块与数据关系模型(草案).md` | `docs/整体模块与数据关系模型(草案).md` | Reanap | c303d41（2026-10-19） | `origin/docs/DataModelAndAPI` |
| `docs/plans/development_plan.md` | `docs/development_plan.md` | Haolin Wen（原）/ Reanap（改 1 行） | f437681（2026-10-04）/ c303d41 | `main` + `origin/docs/DataModelAndAPI` |
| `docs/plans/ai_development_plan.md` | `docs/ai_development_plan.md` | Haolin Wen | f437681（2026-10-04） | `main` |
| `docs/baseline/软件需求说明书.md` | `docs/软件需求说明书.md` | bobo861 | 11d6588（2026-10-11） | `origin/docs/phase1-report`（PR #25） |
| `docs/baseline/软件项目开发计划.md` | `docs/软件项目开发计划.md` | bobo861 | 11d6588（2026-10-11） | 同上 |
| `docs/baseline/assets/用况图.png` | `docs/用况图.png` | bobo861 | 11d6588 | 同上 |
| `docs/baseline/assets/甘特图.png` | `docs/甘特图.png` | bobo861 | 11d6588 | 同上 |
| `docs/deliverables/phase1/assets/课堂报告PPT.pptx` | `docs/课堂报告PPT.pptx` | bobo861 | 11d6588 | 同上 |
| `docs/process/phase1/acceptance.md` | `docs/phase1_acceptance.md` | Haolin Wen | 86209cf（2026-10-04） | `main` |
| `docs/process/phase1/acceptance_record.md` | `docs/phase1_acceptance_record.md` | Sun Tianyu | 7b0c59f（2026-10-07） | `main` |
| `docs/process/phase1/2026-10-07-rerun.md` | `docs/phase1_rerun_20261007.md` | Haolin Wen | 52ee7df（2026-10-07） | `main` |
| `docs/process/phase1/2026-10-28-docs-restructure-map.md` | 无（新建） | Haolin Wen | 本次提交 | 本分支 `feature/docs-restructure` |
| `docs/logs/frontend/frontend_dev_log.md` | `docs/frontend/frontend_dev_log.md` | Wang Yubo | 623a201（2026-10-06） | `origin/frontend/base` |
| `docs/logs/frontend/mentors_dev_log.md` | `docs/frontend/mentors/dev_log.md` | Wang Yubo | 50fd4a4（2026-10-06） | `origin/frontend/mentors` |
| `docs/logs/frontend/scaffold_implementation.md` | `docs/frontend/scaffold_implementation.md` | Wang Yubo | 623a201（2026-10-06） | `origin/frontend/base` |

补充：`backend/docs/ai_development_plan.md` 为重复副本，已在 a3d844c 删除；`docs/logs/backend/` 目前仅有占位 `.gitkeep`。
