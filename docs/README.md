# 项目文档索引

> 本文件是 `docs/` 的唯一入口：新增或移动文档时同步更新下表，避免多处维护索引。
> 文档状态标记：**草案**（可改）/ **冻结**（改动需评审并升版本）/ **归档**（只读）。

## 1. 分层与规则

| 目录 | 放什么 | 改动规则 |
|---|---|---|
| `docs/spec/` | 活文档：需求、接口契约、前后端架构、功能设计 | 长期维护；冻结内容改动须评审并升版本 |
| `docs/plans/` | 开发计划、AI 辅助开发计划 | 按阶段更新，保留历史结论 |
| `docs/baseline/` | 项目基线：正式需求说明书、开发计划与图（同时是项目主题与计划依据） | 随项目演进，改动需同步本索引 |
| `docs/deliverables/` | 阶段汇报材料（PPT 等） | 按批次冻结，提交后不再改写 |
| `docs/process/` | 验收标准、验收记录、复跑记录 | **只增不改**，按阶段/轮次或日期命名 |
| `docs/logs/` | 开发日志，按 `frontend/`、`backend/` 分层 | 只追加，不回改历史 |

约定：

- 仓库内引用一律使用仓库根相对路径（如 `docs/spec/api.md`），便于在任意目录下阅读与检索；
- 验收口径只写在 `docs/process/<阶段>/acceptance.md`，其他文档**引用而不复制**，避免同一口径多处维护；
- `docs/process/` 与 `docs/logs/` 中的历史记录保留写入时的路径与结论，不随目录重构回改；
- 缺陷跟踪以 GitHub Issues 为准，仓库内不再维护本地 Issue 索引。

## 2. `docs/spec/` 活文档

| 文件 | 内容 | 状态 |
|---|---|---|
| `docs/spec/requirements.md` | 需求规格（功能 F1–F7、非功能 N1–N4、优先级） | v0.2（第二阶段基线；开放问题已收敛大半） |
| `docs/spec/api.md` | 接口契约；冻结第 0 节通用约定、第 1 节导师库、第 3 节 AI 对话与 `/test/hello` | **v1.0 冻结**（2026-10-07，三方签字齐全）；第 6 节第二阶段接口草案未冻结 |
| `docs/spec/backend_architecture.md` | 后端分层、RAG 流程、选型与部署 | v0.3（2026-10-19，第 3 节 RAG 细化）；A8 部署兼容性结论待补 |
| `docs/spec/frontend_architecture.md` | 页面规划、目录结构、接口与状态约定 | v0.2（2026-10-28 补记目录现状） |
| `docs/spec/features/chat.md` | AI 对话窗口（框架版）范围、接口细化、RAG 伪数据库、C1–C7 验收用例 | v0.3（阶段一已验收，归档基线） |
| `docs/spec/backend_RAG开发计划.md` | 迭代一 RAG 管线细化（多轮上下文、向量检索、LLM 重排序、降级） | v0.1 草案（2026-10-19，待组会确认） |
| `docs/spec/整体模块与数据关系模型(草案).md` | 第二阶段 OOA/OOD：系统上下文、模块关系、数据关系、演进路线 | v0.1 草案（2026-10-19） |

## 3. `docs/plans/` 计划

| 文件 | 内容 | 状态 |
|---|---|---|
| `docs/plans/development_plan.md` | 阶段划分、里程碑、分工与仓库协作约定 | v1.0（阶段一结项） |
| `docs/plans/ai_development_plan.md` | AI 辅助开发工作流、分工、风险与边界 | v0.2（2026-10-11） |

## 4. `docs/baseline/` 项目基线

| 路径 | 内容 |
|---|---|
| `docs/baseline/软件需求说明书.md` | 正式需求说明书（含用况图） |
| `docs/baseline/软件项目开发计划.md` | 正式开发计划（含甘特图、分工与里程碑） |
| `docs/baseline/assets/用况图.png` | 用况图（被需求说明书引用） |
| `docs/baseline/assets/甘特图.png` | 甘特图（被开发计划引用） |

基线优先：正式提交件以本目录为准；`docs/spec/requirements.md`、`docs/plans/development_plan.md` 是工作版摘要，内容不一致时以基线为准，合并去重另行讨论。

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
| `docs/process/phase2/acceptance.md` | 第二阶段验收标准 | v0.1 初稿（2026-10-28，待组会评审，未冻结） |

## 7. `docs/logs/` 开发日志

| 文件 | 内容 |
|---|---|
| `docs/logs/frontend/frontend_dev_log.md` | 前端开发日志与联调约定 |
| `docs/logs/frontend/mentors_dev_log.md` | 导师库页面的设计与实现记录 |
| `docs/logs/frontend/scaffold_implementation.md` | 前端脚手架搭建记录 |
| `docs/logs/backend/` | 后端开发日志（暂无，占位 `.gitkeep`） |

## 8. 已知遗留（文档层面）

1. A5（UI 设计稿）、A8（部署兼容性结论）未产出，已作为第一阶段遗留项记录（见 `docs/process/phase1/acceptance_record.md` 第 4 节）。
2. `docs/spec/api.md` 第 6 节第二阶段接口草案未冻结，落地时升 v1.1 并走前后端与审查确认。
3. `docs/spec/api.md`、`docs/spec/features/chat.md` 的示例数据（"张示例""李演示"）与后端种子数据（13 位）已脱节，按文档示例复跑会得到"知识库中暂无相关信息"。
4. 无自动化测试与 CI（Issue #18）；前端导师页面目录与架构文档不一致（见 `docs/spec/frontend_architecture.md` 第 3 节现状说明）。
5. 第二阶段文档尚未全部归入本目录，待讨论后补齐（不在本次整理范围）。
