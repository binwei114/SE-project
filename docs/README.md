# 项目文档索引

> 本文件是 `docs/` 的唯一入口：新增或移动文档时同步更新下表，避免多处维护索引。
> 文档状态标记：**草案**（可改）/ **冻结**（改动需评审并升版本）/ **归档**（只读）。
> 文档性质标记：**活文档**（随需求与实现演进）/ **计划**（迭代内实时滚动）/ **阶段分析**（阶段产物，定稿后冻结）/ **提交件**（课程提交时冻结）/ **指南**（整体性约定，随阶段更新）/ **归档**（仅追溯）。

## 1. 分层与规则

| 目录 | 放什么 | 改动规则 |
|---|---|---|
| `docs/spec/` | 随项目演进的文档：需求、接口契约、前后端架构、功能设计、阶段分析产物 | 长期维护；冻结内容改动须评审并升版本 |
| `docs/plans/` | 实时/迭代计划（单个迭代内滚动更新） | 随迭代更新，保留历史结论 |
| `docs/baseline/` | 项目基线：课程提交件（按阶段冻结）、整体项目指南（阶段划分、分工、交付材料）与图 | 提交件冻结；指南随阶段更新 |
| `docs/deliverables/` | 阶段汇报材料（PPT 等） | 按批次冻结，提交后不再改写 |
| `docs/process/` | 验收标准、验收记录、复跑记录、路径映射 | **只增不改**，按阶段/轮次或日期命名 |
| `docs/logs/` | 开发日志，按 `frontend/`、`backend/` 分层 | 只追加，不回改历史 |

约定：

- 仓库内引用一律使用仓库根相对路径（如 `docs/spec/api.md`），便于在任意目录下阅读与检索；
- 文档性质在下列表中逐文件标注，**不用目录表达性质**：同一目录内可并存活文档、阶段分析与归档件；
- 验收口径只写在 `docs/process/<阶段>/acceptance.md`，其他文档**引用而不复制**，避免同一口径多处维护；
- `docs/process/` 与 `docs/logs/` 中的历史记录保留写入时的路径与结论，不随目录重构回改；
- 不把临时目录中的文件作为依据引用（`docs/tmp/` 已被 `.gitignore` 忽略）；需要长期引用的材料应先入库到 `docs/baseline/`、`docs/process/` 等受版本管理的目录；
- 缺陷跟踪以 GitHub Issues 为准，仓库内不再维护本地 Issue 索引。

## 2. `docs/spec/` 随项目演进的文档

| 文件 | 性质 | 内容 | 状态 |
|---|---|---|---|
| `docs/spec/requirements.md` | 活文档 | 需求规格（功能 F1–F7、非功能 N1–N5、优先级） | **v0.4 冻结**（2026-10-28 组会通过，第二阶段需求基线） |
| `docs/spec/api.md` | 活文档 | 接口契约；冻结第 0 节、第 1 节导师库（含 `POST /api/mentors`）、第 2 节审核、第 3 节 AI 对话（多轮版）与 `/test/hello` | **v1.1 冻结**（2026-10-28；v1.0 于 2026-10-07 三方签字）；第 4、5 节仍【暂定】 |
| `docs/spec/backend_architecture.md` | 活文档 | 后端分层、RAG 流程、选型与部署 | v0.4（2026-10-28，第 1 节数据库选型去【暂定】）；第 4 节部署兼容性结论待补（A8） |
| `docs/spec/frontend_architecture.md` | 活文档 | 页面规划、目录结构、接口与状态约定 | v0.3（2026-10-28，技术选型去【暂定】并补记目录现状） |
| `docs/spec/features/chat.md` | 归档 | AI 对话窗口（框架版）范围、接口细化、RAG 伪数据库、C1–C7 验收用例 | v0.3（阶段一已验收，归档基线，仅追溯） |
| `docs/spec/整体模块与数据关系模型.md` | 阶段分析 | 第二阶段 OOA/OOD：系统上下文、模块关系、数据关系、演进路线 | **v1.0 冻结**（2026-10-28 组会通过；原 v0.1 草案改名定稿） |
| `docs/spec/features/AI模块用户需求边界与分析.md` | 阶段分析 | F1 AI 模块用户需求边界（A 基线／B 演进／C 决策层）、D1–D17 分窗口收敛清单、AI 与检索的区分、边界分析图 | **v1.0 冻结**（2026-10-28 组会通过；入库版 v0.6） |
| `docs/spec/features/导师库模块用户需求边界与分析.md` | 阶段分析 | 导师库模块（F2/F3/F4）用户需求边界、KB-01–07 功能需求、UC-01–05 用例规约、T01–T10 边界验收场景、6 张分析图 | **v1.0 冻结**（2026-10-28 组会通过；§8 开放问题第 2–8 条保留） |

## 3. `docs/plans/` 实时/迭代计划

| 文件 | 性质 | 内容 | 状态 |
|---|---|---|---|
| `docs/plans/backend_RAG开发计划.md` | 计划 | 迭代一 RAG 管线细化（多轮上下文、向量检索、LLM 重排序、降级） | **v1.0 冻结**（2026-10-28 组会通过，迭代一实施基线）；§7 开放问题保留 |

## 4. `docs/baseline/` 项目基线

| 路径 | 性质 | 内容 | 状态 |
|---|---|---|---|
| `docs/baseline/软件需求说明书.md` | 提交件 | 正式需求说明书（含用况图） | 第一阶段提交，冻结 |
| `docs/baseline/软件项目开发计划.md` | 提交件 | 正式开发计划（含甘特图、分工与里程碑） | 第一阶段提交，冻结 |
| `docs/baseline/项目开发指南.md` | 指南 | 阶段划分、里程碑、团队分工、各阶段任务清单与课程交付材料落点 | v1.1（2026-10-28）；原名 `docs/plans/development_plan.md` |
| `docs/baseline/AI辅助开发指南.md` | 指南 | AI 辅助开发工作流、分工、风险与边界 | v0.2（2026-10-11）；原名 `docs/plans/ai_development_plan.md` |
| `docs/baseline/assets/用况图.png` | 资产 | 用况图（被需求说明书引用） | — |
| `docs/baseline/assets/甘特图.png` | 资产 | 甘特图（被项目开发指南引用，执行情况按阶段更新） | — |

口径说明：**提交件**是课程提交时的冻结版本，只用于追溯；**指南**随阶段更新，是推进工作的现行依据。二者内容不一致时，以现行指南为推进口径、以提交件为课程追溯对象（取代原“基线优先、一律以基线为准”的表述）。

## 5. `docs/deliverables/` 阶段汇报材料

| 路径 | 内容 |
|---|---|
| `docs/deliverables/phase1/assets/课堂报告PPT.pptx` | 第一阶段课堂报告课件 |

## 6. `docs/process/` 过程记录

| 文件 | 内容 | 状态 |
|---|---|---|
| `docs/process/phase1/acceptance.md` | 第一阶段验收标准（A 类课程交付物 + B 类项目框架） | v1.0（阶段一结项归档） |
| `docs/process/phase1/acceptance_record.md` | 验收判定、组内决定、第三轮复跑与最终结论 | v1.0（结项，含遗留项） |
| `docs/process/phase1/2026-10-07-rerun.md` | 第一、二轮独立复跑的原始记录 | 归档，保留当时的路径与结论 |
| `docs/process/phase1/2026-10-28-docs-restructure-map.md` | docs 重构前后文件对照（路径映射，不含文档内容） | 归档 |
| `docs/process/phase2/acceptance.md` | 第二阶段验收标准 | v0.2 初稿（2026-10-28 修订；组会已评审，本次不冻结） |
| `docs/process/phase2/2026-10-28-docs-move-map.md` | 2026-10-28 文档结构调整的路径映射（plans→baseline、RAG 计划迁 plans） | 归档 |
| `docs/process/phase2/2026-10-28-freeze.md` | 2026-10-28 组会冻结记录（冻结件、版本、冻结范围、未决项、改动规则） | 归档；后续冻结按日期另建记录 |

## 7. `docs/logs/` 开发日志

| 文件 | 内容 |
|---|---|
| `docs/logs/frontend/frontend_dev_log.md` | 前端开发日志与联调约定 |
| `docs/logs/frontend/mentors_dev_log.md` | 导师库页面的设计与实现记录 |
| `docs/logs/frontend/scaffold_implementation.md` | 前端脚手架搭建记录 |
| `docs/logs/backend/` | 后端开发日志（暂无，占位 `.gitkeep`） |

## 8. 已知遗留（文档层面）

1. A5（UI 设计稿）、A8（部署兼容性结论）未产出，已作为第一阶段遗留项记录（见 `docs/process/phase1/acceptance_record.md` 第 4 节）。
2. `docs/spec/api.md` 第 4 节用户与认证、第 5 节收藏与对比仍为【暂定】，随迭代补充；v1.1 的三方签字待补（见该文"冻结记录"）；`docs/spec/backend_architecture.md` 第 4 节容器化部署方式待确认（A8）。
3. `docs/spec/api.md`、`docs/spec/features/chat.md` 的示例数据（"张示例""李演示"）与后端种子数据（13 位）已脱节，按文档示例复跑会得到"知识库中暂无相关信息"。
4. 无自动化测试与 CI（Issue #18）；前端导师页面目录与架构文档不一致（见 `docs/spec/frontend_architecture.md` 第 3 节现状说明）。
5. 第二阶段材料仍缺：阶段二课堂报告 PPT、分析设计阶段的 AI 使用报告、至少 1 个核心功能的演示证据（清单见 `docs/baseline/项目开发指南.md` 第 5 节）；`docs/process/phase3` 及以后、`docs/deliverables/phase2` 及以后尚未建立。
