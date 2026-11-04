# 项目文档索引

> 本文件是 `docs/` 的唯一入口：新增或移动文档时同步更新下表，避免多处维护索引。
> 文档状态标记：**草案**（可改）/ **冻结**（改动需评审并升版本）/ **归档**（只读）。
> 文档性质标记：**活文档**（随需求与实现演进）/ **计划**（迭代内实时滚动）/ **阶段分析**（阶段产物，定稿后冻结）/ **提交件**（课程提交时冻结）/ **指南**（整体性约定，随阶段更新）/ **归档**（仅追溯）。
> 当前冻结执行基线：`docs/process/phase2/2026-10-30-decisions.md` + `docs/process/phase2/2026-10-30-freeze.md`（2026-10-30；2026-10-29 组内确认生效，三方签字后补）。

## 1. 分层与规则

| 目录 | 放什么 | 改动规则 |
|---|---|---|
| `docs/spec/` | 随项目演进的文档：需求、接口契约、前后端架构；`phase1/`、`phase2/` 按阶段存放切片、分析与模型 | 长期维护；冻结内容改动须评审并升版本 |
| `docs/baseline/` | 项目基线：课程提交件（按阶段冻结）、整体项目指南（阶段划分、分工、交付材料）与图 | 提交件冻结；指南随阶段更新 |
| `docs/deliverables/` | 阶段汇报材料（PPT 等） | 按批次冻结，提交后不再改写 |
| `docs/process/` | 验收标准、决策记录、冻结记录、验收记录 | **只增不改**，按阶段/日期命名 |
| `docs/logs/` | 开发日志，按 `frontend/`、`backend/` 分层 | 只追加，不回改历史 |

约定：

- 仓库内引用一律使用仓库根相对路径（如 `docs/spec/api.md`）；
- 文档性质在下列表中逐文件标注，**不用目录表达性质**；
- 验收口径只写在 `docs/process/<阶段>/acceptance.md`，其他文档引用而不复制；
- `docs/process/` 与 `docs/logs/` 中的历史记录保留写入时的路径与结论；
- 不引用未入库的临时文件；
- 缺陷跟踪以 GitHub Issues 为准。

## 2. `docs/spec/` 随项目演进的文档

| 文件 | 性质 | 内容 | 状态 |
|---|---|---|---|
| `docs/spec/requirements.md` | 活文档 | 需求规格（F1–F7、N1–N5、优先级、数据范围） | **v0.5 冻结**（2026-10-30；2026-10-29 组内确认；签字后补） |
| `docs/spec/api.md` | 活文档 | 接口契约：通用约定、导师库、审核、AI 对话 | **v1.2 冻结**（2026-10-30；2026-10-29 组内确认；签字后补；v1.1 已降回草案） |
| `docs/spec/backend_architecture.md` | 活文档 | 后端分层、RAG 流程、选型与部署 | v0.6 冻结（2026-10-30；2026-10-29 组内确认） |
| `docs/spec/frontend_architecture.md` | 活文档 | 页面、交互、目录、接口与状态约定 | v0.4 冻结（2026-10-30；2026-10-29 组内确认；提交页做、审核页不做） |
| `docs/spec/phase1/chat.md` | 归档 | 第一阶段对话窗口切片、C1–C7 | v0.3（归档，仅追溯；会话口径已被 v1.2 取代） |

## 3. `docs/spec/phase2/` 第二阶段产物

| 文件 | 性质 | 内容 | 状态 |
|---|---|---|---|
| `docs/spec/phase2/frontend_public_api.md` | 活文档 | Issue #30 公共调用约定与实施决策 | 已实现，待人工评审 |
| `docs/spec/phase2/analysis_models.md` | 阶段分析 | F1/F4 用况、类、顺序、状态、包图；视图—图—接口对照 | **v1.0 冻结**（2026-10-30；2026-10-29 组内确认） |
| `docs/spec/phase2/database_schema.md` | 阶段分析 | PostgreSQL 16 + pgvector DDL、索引、关键事务、迁移 | **v1.0 冻结**（2026-10-30；2026-10-29 组内确认） |
| `docs/spec/phase2/整体模块与数据关系模型.md` | 阶段分析 | 系统上下文、模块关系、数据关系、演进路线 | v1.1 冻结（2026-10-30；2026-10-29 组内确认） |
| `docs/spec/phase2/AI模块用户需求边界与分析.md` | 阶段分析 | F1 边界、D1–D17、AI 与检索区分 | v1.1 冻结（2026-10-30；2026-10-29 组内确认） |
| `docs/spec/phase2/导师库模块用户需求边界与分析.md` | 阶段分析 | F2/F3/F4 边界、KB/UC/T、6 张分析图 | v1.1 冻结（2026-10-30；2026-10-29 组内确认；§8 已标注回写） |
| `docs/spec/phase2/backend_RAG开发计划.md` | 计划 | RAG 管线：会话、总结、向量、重排、降级 | v1.1 冻结（2026-10-30；2026-10-29 组内确认） |
| `docs/spec/phase2/前后端对接事项建议.md` | 活文档 | 对接 1–6 的建议稿 | v0.1（已采纳，结论见 10/30 决策记录；不再作为决策依据） |

## 4. `docs/baseline/` 项目基线

| 路径 | 性质 | 内容 | 状态 |
|---|---|---|---|
| `docs/baseline/软件需求说明书.md` | 提交件 | 正式需求说明书（含用况图） | 第一阶段提交，冻结 |
| `docs/baseline/软件项目开发计划.md` | 提交件 | 正式开发计划（含甘特图、分工与里程碑） | 第一阶段提交，冻结；部署/non-x86 表述以 errata 为准 |
| `docs/baseline/项目开发指南.md` | 指南 | 阶段划分、里程碑、分工、各阶段交付材料 | v1.2（2026-10-30；OOA/OOD 落点、A8 证据、PAI-DSW 部署） |
| `docs/baseline/AI辅助开发指南.md` | 指南 | AI 辅助开发工作流、分工、风险与边界 | v0.2（2026-10-11） |
| `docs/baseline/assets/用况图.png` | 资产 | 用况图（被需求说明书引用） | — |
| `docs/baseline/assets/甘特图.png` | 资产 | 甘特图（阶段一版本，阶段二执行情况待更新） | — |

## 5. `docs/deliverables/` 阶段汇报材料

| 路径 | 内容 |
|---|---|
| `docs/deliverables/phase1/assets/课堂报告PPT.pptx` | 第一阶段课堂报告课件 |
| `docs/deliverables/phase2/` | 第二阶段课堂报告 PPT（待产出） |

## 6. `docs/process/` 过程记录

| 文件 | 内容 | 状态 |
|---|---|---|
| `docs/process/phase1/acceptance.md` | 第一阶段验收标准 | v1.0（归档） |
| `docs/process/phase1/acceptance_record.md` | 第一阶段验收判定/复跑/结论 | v1.0（归档） |
| `docs/process/phase1/2026-10-07-rerun.md` | 第一、二轮复跑原始记录 | 归档 |
| `docs/process/phase2/acceptance.md` | 第二阶段验收标准（A1–A10） | v0.4（2026-10-30 执行基线；评审后冻结 v1.0） |
| `docs/process/phase2/2026-10-30-acceptance-record.md` | 2026-10-30 验收记录（A2 通过、A4 形式项/验证项豁免与证据边界） | v1.0（组内确认） |
| `docs/process/phase2/2026-10-28-decision-list.md` | 待决问题清单（只增不改） | 归档；10/30 已追加结论索引 |
| `docs/process/phase2/2026-10-28-freeze.md` | 2026-10-28 冻结记录 | 归档；v1.1 已于 10/30 降回草案，见新 freeze/errata |
| `docs/process/phase2/2026-10-30-decisions.md` | 第二阶段执行基线决策（D1–D30） | **v1.0 执行基线**（组内确认后生效；签字后补） |
| `docs/process/phase2/2026-10-30-freeze.md` | 2026-10-30 冻结记录（文件、版本、范围、未决项、签字） | **冻结**（2026-10-30 记录；2026-10-29 组内确认生效；签字后补） |

## 7. `docs/logs/` 开发日志

| 文件 | 内容 |
|---|---|
| `docs/logs/frontend/2026-11-04-issue30-tdd.md` | #30 TDD 红绿与真实联调过程 |
| `docs/logs/frontend/frontend_dev_log.md` | 前端开发日志与联调约定 |
| `docs/logs/frontend/mentors_dev_log.md` | 导师库页面设计/实现记录 |
| `docs/logs/frontend/scaffold_implementation.md` | 前端脚手架记录 |
| `docs/logs/backend/` | 后端开发日志（占位 `.gitkeep`） |

## 8. 已知遗留（文档层面）

1. **A5 提交页**：Figma 已有首页/对话/导师库/详情，提交页未出稿；按 `frontend_architecture.md` §2.3 的字段—状态说明实现，后续补视觉稿。
2. **v1.2 签字**：2026-10-29 组内确认已生效，三方签字后补；A2 已通过，A4 形式项（签字）与验证项（示例复跑）按 `2026-10-30-acceptance-record.md` 豁免并 11/12 前补证据；v1.1 已降回草案，不再补签。
3. **示例数据**：`api.md` v1.2 与 RAG 计划的示例已改用 seed 实际姓名；`phase1/chat.md` 为归档件，历史示例（张示例/李演示）保留，不作为复跑依据。
4. **部署**：A6 环境已确认（PAI-DSW x86_64 无 Docker）；`scripts/bootstrap_pg.sh` 已提供，实机编译/启动证据待补。
5. **测试**：无自动化测试与 CI；本期补 pytest 冒烟测试与演示脚本（待补）。
6. **第二阶段材料仍缺**：课堂报告 PPT、AI 使用报告、甘特图阶段二更新、两个核心功能的演示证据（F1 完整 + F4 API 闭环；清单见 `项目开发指南.md` 第 5 节）。
7. **审核页**：本期不做 `/admin/review`；审核用 API 脚本/curl 演示，`frontend_architecture.md` 已移除该页。

## 2026-11-04 新增交付索引

| 文件 | 性质 | 内容 | 状态 |
|---|---|---|---|
| `docs/deliverables/phase2/issue-30/implementation.md` | 交付记录 | #30 TDD 红绿过程、冲突处理、真实联调及启动说明 | 已实现，待人工评审 |
| `docs/deliverables/phase2/issue-30/integration-prd.md` | 计划 | #30 公共层与真实后端集成 PRD：决策、冲突解决、模块及测试 | v0.1 计划；实现结果见同目录 implementation.md |
| `docs/deliverables/phase2/issues-37-38/README.md` | 阶段交付 | 导师库/详情/提交页交互、字段状态、截图、14项测试与真实联调步骤；#41/#42 素材 | 草案，待人工评审与后端联调 |
| `docs/deliverables/phase2/issues-37-38/screenshots/` | 证据 | Playwright契约响应下实际页面截图，非真实数据库验收 | 2026-11-04 |
