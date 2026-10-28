# 2026-10-28 文档结构调整：路径映射与影响记录

> 性质：归档记录（只增不改）。对应 `docs/README.md` 2026-10-28 的结构调整。
> 用途：记录本次文档移动的 old → new 路径对照、改动理由与受影响引用，供检索历史路径时定位现文件。

## 1. 移动清单

| 原路径 | 现路径 | 理由 |
|---|---|---|
| `docs/plans/development_plan.md` | `docs/baseline/项目开发指南.md` | 该文件是整体性项目指南（阶段划分、里程碑、分工、各阶段交付材料），不是迭代内实时计划；`docs/plans/` 改为承载实时/迭代计划。同时更名以与 baseline 中已冻结的提交件 `软件项目开发计划.md` 区分。 |
| `docs/plans/ai_development_plan.md` | `docs/baseline/AI辅助开发指南.md` | 同上：属跨阶段的整体约定，随阶段增补而非迭代内滚动；更名与文件名语义一致。 |
| `docs/spec/backend_RAG开发计划.md` | `docs/plans/backend_RAG开发计划.md` | 该文件是迭代一的实施计划（实时计划），不属于随项目演进的 spec 文档。 |

目录变化：`docs/plans/` 未删除，现保留 `backend_RAG开发计划.md`；`docs/spec/` 不再包含计划类文档。

## 2. 结构规则变化

- `docs/spec/` 的定义由“活文档”放宽为“随项目演进的文档”，并在 `docs/README.md` 第 2 节逐文件标注性质（活文档 / 阶段分析 / 归档），不再用目录表达性质。
- `docs/baseline/` 内部区分**提交件**（课程提交时冻结）与**指南**（随阶段更新）；原“基线优先、一律以基线为准”改述为“提交件用于课程追溯、指南为推进口径”。
- 新增约定：不引用临时目录（`docs/tmp/`）中的文件作为依据；需长期引用的材料先行入库。

## 3. 已更新的引用（活文档与索引）

| 文件 | 位置 | 处理 |
|---|---|---|
| `docs/README.md` | 第 1、2、3、4、6、8 节 | 按新分层重排；新增“性质”列；新增本记录索引行 |
| `AGENTS.md` | 目录结构（`plans/`、`baseline/` 注释）、文档索引（迭代一 RAG 方案、项目指南、项目基线）、AI 协作约定 | 路径改为新位置 |
| `docs/process/phase2/acceptance.md` | 文首对应计划、第 1 节、A3、A5 | 路径改为新位置；A1 中“不依赖 `docs/tmp/`”改述为“不依赖临时目录” |
| `docs/spec/api.md` | 文首草案说明、第 6 节依据、`session_id` 草案说明 | RAG 计划路径改为 `docs/plans/` |
| `docs/spec/backend_architecture.md` | 版本行、第 3 节修改依据、降级说明 | 同上 |
| `docs/spec/requirements.md` | 第 6 节开放问题 | 同上 |
| `docs/spec/features/chat.md` | 版本行 | 同上 |
| `docs/spec/整体模块与数据关系模型(草案).md` | 依据文档行 | RAG 计划与项目开发指南路径改为新位置 |
| `docs/spec/features/AI模块用户需求边界与分析.md` | 入库修订说明、上游依据、甘特图题注 | 同上 |
| `docs/spec/features/导师库模块用户需求边界与分析.md` | 修订说明、KB-07 依据、§9 依据材料 | 同上 |
| `docs/baseline/项目开发指南.md` | 版本行、第 5–8 节表格 | 标题改为“项目开发指南”；AI 指南与 RAG 计划路径改为新位置 |
| `docs/baseline/AI辅助开发指南.md` | 标题、版本行 | 标题改为“AI 辅助开发指南”，记录原名 |

## 4. 未追改的归档件（保留写入时路径）

以下文件属“只增不改”的过程记录，文中 `docs/plans/…` 为写入当时的事实，按本表回溯，不做改写：

| 文件 | 位置 | 原路径 | 现路径 |
|---|---|---|---|
| `docs/process/phase1/acceptance.md` | 文首对应计划 | `docs/plans/development_plan.md` | `docs/baseline/项目开发指南.md` |
| `docs/process/phase1/acceptance_record.md` | 第 2 节第 3 条、A6、A7 | `docs/plans/development_plan.md`、`docs/plans/ai_development_plan.md` | `docs/baseline/项目开发指南.md`、`docs/baseline/AI辅助开发指南.md` |
| `docs/process/phase1/2026-10-28-docs-restructure-map.md` | 第 1 节表 | `docs/plans/development_plan.md`、`docs/plans/ai_development_plan.md`、`docs/spec/backend_RAG开发计划.md` | 见本文件第 1 节 |

## 5. 验证口径

- 检索 `docs/plans/development_plan.md`、`docs/plans/ai_development_plan.md`、`docs/spec/backend_RAG开发计划.md`：仅应命中本文件第 1、4 节与上述归档件；
- 新路径逐一存在性检查；`git status` 中三处移动应显示为 `renamed`；
- 本次为纯文档结构调整，未改动需求、接口契约与代码。
