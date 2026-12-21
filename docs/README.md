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
| `docs/spec/api.md` | 活文档 | 接口契约：通用约定、导师库、审核、AI 对话、认证；附录 A 为数据层实现对照（非契约） | **v1.16**（2026-12-21，#146：新增公开 `GET /api/mentors/colleges` 学院选项契约，详见 §1.2.1）。前版 v1.15（2026-12-21，#147：新增 `PATCH /api/me` 修改当前登录用户显示名；仅更新 `users.display_name` / `updated_at`，不改邮箱、密码、会话与权限；严格 Origin、校验与错误契约见 §4.5；无迁移；升版记录见 `docs/process/phase4/2026-12-21-api-md-v1.15-account-display-name.md`；v1.14：2026-12-14，P4-12-B / #128：对话引导与可点击选项公共契约——JSON/SSE 增加 `reply_selection_mode`，`suggested_replies` 校验细化，历史 `items[]` 增加 `suggested_replies`/`reply_selection_mode`/`no_relevant_info`，明确探索/澄清无引用正常正文语义与 §3.3 提交契约；v1.13：#132 后端部分：回复决策三路径——`answer_basis`/`suggested_replies`、`no_relevant_info` 语义重定义、无结果→资料不足说明+通用/澄清、决策失败显式 503；v1.12：#131 会话标题；v1.11：P4-02 / #102：`interest_suggestions` 与画像融合；v1.10：P4-07 / #117：§1.6 本人提交与补正；v1.9：P4-05 / #116：§5 个人收藏；v1.8：P4-03 流式 §3.2；v1.6：P4-10 会话历史 §3.1；v1.5：P4-01 账号兴趣；v1.4：P3-B2 业务接线；v1.2 为 2026-10-30 冻结基线；v1.1 已降回草案；签字后补；评审记录见 `docs/process/phase4/2026-11-27-api-md-v1.6-chat-history.md`、`docs/process/phase4/2026-11-30-api-md-v1.8-chat-stream.md`、`docs/process/phase4/2026-12-01-api-md-v1.9-mentor-favorites.md`、`docs/process/phase4/2026-12-01-api-md-v1.10-p4-07-resubmit.md`、`docs/process/phase4/2026-12-02-api-md-v1.11-chat-interests.md`、`docs/process/phase4/2026-12-09-api-md-v1.12-chat-title.md`、`docs/process/phase4/2026-12-09-p132-reply-decision-evidence.md`、`docs/process/phase4/2026-12-14-issue128-chat-interaction-evidence.md`） |
| `docs/spec/database_schema.md` | 活文档 | PostgreSQL 16 + pgvector DDL、索引、关键事务、迁移；§7 为第三阶段认证表，§8 为第四阶段账号兴趣表，§9 为个人导师收藏表，§11 为对话引导附加数据 | **v1.5**（2026-12-14，P4-12-B / #128：新增 §11 `messages.interaction` 与迁移 `20261214_0006`；v1.4：2026-12-01，P4-07 / #117：新增 §10 本人补正事务，无表结构变更；v1.3：P4-05 / #116：新增 §9 `mentor_favorites`，迁移 `20261125_0005`；v1.2：P4-01 账号兴趣表；v1.1：2026-11-16 自 phase2/ 上移并追加认证五表；§1–§6 为 v1.0 冻结基线；见 process/phase3 上移/解冻记录与 process/phase4/2026-12-01-api-md-v1.9-mentor-favorites.md`、`docs/process/phase4/2026-12-01-api-md-v1.10-p4-07-resubmit.md`、`docs/process/phase4/2026-12-14-issue128-chat-interaction-evidence.md`） |
| `docs/spec/整体模块与数据关系模型.md` | 活文档 | 系统上下文、模块关系、数据关系、演进路线；§5 为第三阶段认证补充 | **v1.2**（2026-11-16 自 phase2/ 上移并补认证模块关系；§1–§4 为 v1.1 冻结基线） |
| `docs/spec/backend_architecture.md` | 活文档 | 后端分层、RAG 流程、选型与部署；§7 数据层实现；§8 认证模块；§9 会话历史读取；§10 流式最终生成；§11 兴趣画像接入对话；§12 回复决策三路径 | v0.6 冻结（2026-10-30；2026-10-29 组内确认）；2026-11-01 追加 §7、2026-11-14 追加 §8、2026-11-22 追加 §9、2026-11-30 追加 §10、2026-12-02 追加 §11、2026-12-09 追加 §12（#132 后端部分；未改版本号，待评审） |
| `docs/spec/ORM.md` | 活文档 | SQLAlchemy ORM 模型、约束命名、会话/事务、迁移与种子约定（P2-02）；§10 `messages.interaction` | v1.1（2026-12-14，P4-12-B / #128：追加 §10 `messages.interaction` 与公共校验模块；v1.0：2026-11-01，新建） |
| `docs/spec/db_usage.md` | 活文档 | 数据层使用手册：已实现方法、业务查询范式、向量/embedding 用法、踩坑与待补接口（P2-02） | v1.0（2026-11-01，新建） |
| `docs/spec/frontend_architecture.md` | 活文档 | 页面、交互、目录、接口与状态约定 | **v0.19**（2026-12-21，#146：导师库学院筛选与提交/重提改用公开学院选项下拉，保留手填与旧值回填，详见 §2.3）。前版 v0.18（2026-12-21，#144：AppSidebar 统一全站主导航、账号和 ≤860px 抽屉，移除顶部导航；ChatWindow 使用 Teleport 挂载新建和历史控件，会话状态仍归对话页；身份同步阻塞时隐藏私有导航与历史；并保留 #147 的“修改显示名”入口与弹窗表单。前版 v0.17（2026-12-21，#147：两侧栏账号区新增“修改显示名”入口与弹窗表单；校验与后端同规则，成功后合并共享认证状态的 `display_name`，`useAccountDisplay` 全部即时更新；不改邮箱/密码/登录方式，不新增昵称存储；样例模式支持同名接口；v0.16（待评审，2026-12-15，P4-12-C / #130：对话引导会话接入、单多选确认、历史恢复与统一选项归一化；待 #128、#129 合并及真实联合验收）；v0.15：2026-12-09，P4-12-C / #130 组件部分：新增 ChatReplyOptions，可选 `label` 作为 legend；会话接入由 #130 主负责人继续完成；v0.14：2026-12-08，#132：回复依据、资料不足状态、通用回答与澄清展示、建议问题确认提交及历史兼容；2026-12-09 评审与联合验证通过，记录见 `docs/process/phase4/2026-12-09-issue132-review.md`；v0.13：2026-12-08，#131 第二部分：侧栏布局、独立滚动及键盘验证；v0.12：2026-12-07，#131 第一部分：会话标题修复；v0.11：2026-12-02，P4-06 / #104 与 P4-08 / #103：收藏与 2–3 人对比、本人提交与驳回重提；v0.10：2026-12-02，P4-11 / #106：历史会话列表、分页、消息恢复、续聊及身份隔离；v0.9：2026-12-01，P4-04 / #101：§1 数据格式改 SSE、§2.2 流式对话与消息状态/取消隔离/模块职责、§4 受保护流式请求、§5.1 流式专项验证；v0.8：P4-09 管理员审核后台；v0.7：P4-01 兴趣管理；v0.6：2026-10-30 冻结 v0.4；2026-11-18 升版补登录页、2026-11-19 升版补 P3-F2 登录态与守卫，记录见 `docs/process/phase3/2026-11-18-frontend-arch-v0.5-f1-login.md` 与 `docs/process/phase3/2026-11-19-frontend-arch-v0.6-f2-auth.md`；提交页与审核页均做） |
| `docs/spec/phase1/chat.md` | 归档 | 第一阶段对话窗口切片、C1–C7 | v0.3（归档，仅追溯；会话口径已被 v1.2 取代） |
| `docs/spec/phase4/AI对话引导与可点击选项开发方案.md` | 计划 | 对话式兴趣探索、单选与多选确认发送、历史选项恢复、接口与消息存储增量及 #102 衔接 | v0.5，2026-12-02，已批准 |
| `docs/spec/phase4/chat_guidance_examples.json` | 契约样例 | 对话引导公共样例：数据校验（options/mode）、历史恢复（messages）与回复字段用例 | 2026-12-14，#128（P4-12-B） |

## 3. `docs/spec/phase3/` 第三阶段产物

| 文件 | 性质 | 内容 | 状态 |
|---|---|---|---|
| `docs/spec/phase3/auth_contract.md` | 契约（T1） | 登录与认证：U01–U22、接口契约、附录 A 后端约定、附录 B 前端调用、附录 C 验证场景 | T1 定稿（实现依据） |
| `docs/spec/phase3/backend_auth_b1.md` | 活文档 | P3-B1 后端认证：迁移/回退、配置、并发与失败恢复、清理、测试与实测、交接 B2/P3-F2/Q1 | 2026-11-14 实现完成，待评审 |
| `docs/spec/phase3/smtp_trial_record.md` | 记录 | 邮件服务选型、连接/TLS/认证与真实收发试通（服务接受 ≠ 实际收件） | 2026-11-14：SendCloud 连接/认证与 `@stu.pku.edu.cn` 收发已通过；`@pku.edu.cn` 待补 |
| `docs/spec/phase4/mentor_batch_guide.md` | 指南 | P4-L1 导师数据采集、各类文件格式（Schema）、`.gitignore` 从零重建与入库展示指南 | v1.0（2026-11-28，新建） |

## 4. `docs/spec/phase2/` 第二阶段产物

| 文件 | 性质 | 内容 | 状态 |
|---|---|---|---|
| `docs/spec/phase2/frontend_public_api.md` | 活文档 | Issue #30 公共调用约定与实施决策 | 已实现，待人工评审 |
| `docs/spec/phase2/analysis_models.md` | 阶段分析 | F1/F4 用况、类、顺序、状态、包图；视图—图—接口对照 | **v1.0 冻结**（2026-10-30；2026-10-29 组内确认） |
| `docs/spec/phase2/AI模块用户需求边界与分析.md` | 阶段分析 | F1 边界、D1–D17、AI 与检索区分 | v1.1 冻结（2026-10-30；2026-10-29 组内确认） |
| `docs/spec/phase2/导师库模块用户需求边界与分析.md` | 阶段分析 | F2/F3/F4 边界、KB/UC/T、6 张分析图 | v1.1 冻结（2026-10-30；2026-10-29 组内确认；§8 已标注回写） |
| `docs/spec/phase2/backend_RAG开发计划.md` | 计划 | RAG 管线：会话、总结、向量、重排、降级 | v1.2（2026-12-02 追加 §8 兴趣画像接入，P4-02 / #102；v1.1 为 2026-10-30 冻结基线） |
| `docs/spec/phase2/前后端对接事项建议.md` | 活文档 | 对接 1–6 的建议稿 | v0.1（已采纳，结论见 10/30 决策记录；不再作为决策依据） |
| `docs/spec/phase2/conversation_and_chat_backend_1.md` | 活文档 | 对话服务（`conversation.py`）与 `POST /api/chat` 编排约定 + 实现落地记录 | v1.1（2026-11-02 追加实现落地记录） |
| `docs/spec/phase2/会话、RAG、审核索引的内部调用约定.md` | 活文档 | 三份后端文档汇总：唯一写方矩阵、三条链路时序、事务提交点、错误码与降级总表、八条口径冲突 | v1.0（2026-11-04，汇总稿） |
| `docs/spec/phase2/rag_services_backend_3.md` | 活文档 | RAG 内部接口交接：入口编排、六个服务签名、降级矩阵、事务边界、七段调试样例 | v1.0（2026-11-04） |

## 5. `docs/baseline/` 项目基线

| 路径 | 性质 | 内容 | 状态 |
|---|---|---|---|
| `docs/baseline/软件需求说明书.md` | 提交件 | 正式需求说明书（含用况图） | 第一阶段提交，冻结 |
| `docs/baseline/软件项目开发计划.md` | 提交件 | 正式开发计划（含甘特图、分工与里程碑） | 第一阶段提交，冻结；部署/non-x86 表述以 errata 为准 |
| `docs/baseline/项目开发指南.md` | 指南 | 阶段划分、里程碑、分工、各阶段交付材料 | v1.2（2026-10-30；OOA/OOD 落点、A8 证据、PAI-DSW 部署） |
| `docs/baseline/AI辅助开发指南.md` | 指南 | AI 辅助开发工作流、分工、风险与边界 | v0.2（2026-10-11） |
| `docs/baseline/assets/用况图.png` | 资产 | 用况图（被需求说明书引用） | — |
| `docs/baseline/assets/甘特图.png` | 资产 | 甘特图（阶段一版本，阶段二执行情况待更新） | — |

## 6. `docs/deliverables/` 阶段汇报材料

| 路径 | 内容 |
|---|---|
| `docs/deliverables/phase1/assets/课堂报告PPT.pptx` | 第一阶段课堂报告课件 |
| `docs/deliverables/phase2/第二阶段课堂汇报-20261112.pdf` | 第二阶段课堂报告（24 页，提交版；同目录 HTML 为源） |
| `docs/deliverables/phase2/第二阶段课堂汇报-20261112.html` | 第二阶段课堂报告离线源（单文件，截图内嵌） |
| `docs/deliverables/phase2/第二阶段课堂汇报-补充清单与讲稿.md` | 逐页讲稿、证据索引与实机演示提纲 |
| `docs/deliverables/phase2/面向对象分析设计文档最终版.docx` | 课程提交件《面向对象分析设计文档》（2026-11-15） |
| `docs/deliverables/phase2/ooa-ood/design-figures/` | 设计图源：设计类图、会话与提交点、RAG 六步、设计包图 |
| `docs/deliverables/phase2/ooa-ood/html-figures/` | 从 11/12 汇报 HTML 抽取的 14 张图源 |
| `docs/deliverables/phase2/ppt-assets/甘特图.png` | 阶段二执行甘特图 |
| `docs/deliverables/phase2/ppt-assets/项目Backlog.png` | 产品 Backlog |
| `docs/deliverables/phase2/ppt-assets/项目Kanban.png` | 任务看板快照（2026-11-11） |

## 7. `docs/process/` 过程记录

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
| `docs/process/phase2/2026-11-01-p2-02-db-acceptance.md` | P2-02 数据库模块简易验收方法（复跑步骤 + 边界场景 + 证据清单 + 开发库与目标环境差异对照） | v1.0（2026-11-01，只增不改） |
| `docs/process/phase2/evidence/database/` | 数据库模块复跑证据（migrate / seed / preflight / selfcheck / schema） | 2026-11-01 首轮，只增不改 |
| `docs/process/phase2/2026-11-03-p2-12-deploy-guide.md` | P2-12 部署整合说明（分工、版本整合清单、模型/embedding 配置、启动/恢复、A6 证据清单） | v0.1 初稿（2026-11-03；后续轮次追加新文件，不回改） |
| `docs/process/phase2/2026-11-08-p2-12-deploy-execution.md` | P2-12 服务器部署执行记录（实测流程、踩坑修正：阿里镜像/--without-icu/pip 源/pkill 坑） | v1.0（2026-11-08，只增不改） |
| `docs/process/phase2/evidence/deploy/2026-11-08-deploy-evidence.md` | A6 原始证据（PG16.4/vector0.8.0/向量查询/数据状态/API 冒烟/提交号/模式声明） | 2026-11-08，只增不改 |
| `docs/process/phase2/evidence/deploy/2026-11-10-redeploy-evidence.md` | 重新部署到 `7c814f2` 的 A6 复验：版本/扩展/向量/预检/API/96 tests/重启 | 2026-11-10，只增不改 |
| `docs/process/phase2/2026-11-09-p2-12-server-usage.md` | 服务器使用手册（登录/访问/.env 详解/服务管理/前后端更新流程/重灌/失败恢复） | v1.0（2026-11-09，只增不改） |
| `docs/process/phase2/acceptance_record.md` | 第二阶段验收索引与总判定（按轮次指向各日期记录） | 随轮次追加；第一轮 2026-11-10 |
| `docs/process/phase2/2026-11-10-acceptance-record.md` | 第一轮初步验收：A1–A10 判定、复跑明细、缺陷与未关闭项 | v1.0（2026-11-10，只增不改） |
| `docs/process/phase2/ai报告.md` | AI 使用报告（分析设计阶段）：工具与方式、评审机制、两个修正案例 | 2026-11-15 |
| `docs/process/phase2/ai报告.pdf` | 同上，PDF 版 | 2026-11-15 |
| `docs/process/phase2/evidence/acceptance/2026-11-10/` | 第一轮验收原始输出（pytest、F1/F4 脚本、契约样本、A6、429/503、前端四套、Kanban 快照与页面截图） | 2026-11-10，只增不改 |
| `docs/process/phase3/acceptance.md` | 第三阶段验收标准（A1–A10） | **v0.4 草案**（2026-11-15，Q1 维护；待评审，未冻结未执行） |
| `docs/process/phase4/acceptance.md` | 第四阶段验收标准（A1–A12；A12 为注明项，验收测试不执行材料定位；部署门槛、20 题语义检索对比等） | **v1.1**（2026-12-14；在 v1.0 冻结基础上文字勘误：§3.5 `answer_basis` 取值对齐 `api.md` v1.13，判据语义不变；勘误记录见 `docs/process/phase4/2026-12-14-acceptance-errata.md`；v1.0 冻结记录见 `docs/process/phase4/2026-12-14-acceptance-freeze.md`） |
| `docs/process/phase4/2026-12-14-acceptance-freeze.md` | 第四阶段验收标准冻结记录（冻结清单、冻结口径、A12 范围） | v1.0（2026-12-14，只增不改） |
| `docs/process/phase4/2026-12-14-acceptance-errata.md` | 第四阶段验收标准文字勘误记录（v1.0 → v1.1，§3.5 `answer_basis` 与 `no_relevant_info` 措辞对齐 `api.md` v1.13，判据语义不变） | v1.1（2026-12-14，只增不改） |
| `docs/process/phase4/acceptance_record.md` | 第四阶段验收记录（索引与总判定：轮次索引、A1–A12 状态、前置条件、未关闭项） | v1.1（2026-12-14，只增不改） |
| `docs/process/phase4/2026-12-14-acceptance-record.md` | 第四阶段第一轮正式验收记录（A1–A12 判定、复跑明细、A4 复验与原结果存档；结论：通过（带说明）） | v1.1（2026-12-14，只增不改） |
| `docs/process/phase4/evidence/acceptance/2026-12-14/` | 第四阶段第一轮验收脱敏证据（文本 `01`–`32`、A3 题集、`ui/` 截图；不含 Token/Cookie/验证码，邮箱已脱敏） | 2026-12-14，只增不改 |
| `docs/process/phase3/branch-merge-record.md` | 第三阶段分支合并记录（§1 = PR #88 B1 后端认证） | 只增不改；2026-11-15 #88 合并建立 |
| `docs/process/phase3/2026-11-16-schema-uplift-and-unfreeze.md` | 数据模型文档上移与版本升级记录（schema v1.1 / 整体模型 v1.2 / api.md v1.3） | v1.0（2026-11-16，只增不改） |
| `docs/process/phase3/2026-11-18-api-md-v1.4-b2-wiring.md` | api.md 升版记录（v1.3 → v1.4，P3-B2 业务接线；Q1 代拟，随 PR #91） | v1.0（2026-11-18，只增不改） |
| `docs/process/phase3/2026-11-19-mentor-enrichment.md` | Issue #85 本地导师信息采集与资料补全工具阶段报告 | v1.0（2026-11-19，只增不改） |
| `docs/process/phase4/2026-11-23-issue-96-verification.md` | P4-01 账号兴趣交付验证记录（接口、迁移、双账号与浏览器复跑口径） | v1.0（2026-11-23，只增不改；2026-11-27 追加合并前复验） |
| `docs/process/phase4/2026-11-25-p4-l1-mentor-batch-import.md` | P4-L1（Issue #85）首批真实导师两阶段细化、476 人受控入库、1024 维向量索引与回滚验收记录 | v1.0（2026-11-25，只增不改） |
| `docs/process/phase4/2026-11-29-p4-l1-476-reconcile.md` | P4-L1 最终清单 476 条对账勘误（修正原记录 481 口径、筛选数与职称统一） | v1.0（2026-11-29，只增不改） |
| `docs/process/phase4/2026-11-27-p4-01-doc-version-bumps.md` | 文档升版记录（P4-01：api.md v1.5 / database_schema.md v1.2 / frontend_architecture.md v0.7） | v1.0（2026-11-27，只增不改，随 PR #110） |
| `docs/process/phase4/2026-11-29-p4-04-stream-evidence.md` | P4-04 流式对话前端实现与验证记录 | v1.0（2026-11-29，只增不改；2026-12-01 补真实联调复跑） |
| `docs/process/phase4/2026-12-01-p4-04-review-and-joint-verification.md` | P4-04 审查与联合验证记录（真后端 20/20、真浏览器 9/9、E2E 结论） | v1.0（2026-12-01，只增不改，随 PR #120） |
| `docs/process/phase4/2026-11-29-p4-11-history-evidence.md` | P4-11 历史会话前端实现与验证记录 | v1.0（2026-11-29，只增不改；2026-12-02 补联合复验） |
| `docs/process/phase4/2026-12-02-p4-11-review-and-joint-verification.md` | P4-11 审查与联合验证记录（真后端 18/18、真浏览器 9/9、E2E 结论） | v1.0（2026-12-02，只增不改，随 PR #121） |
| `docs/process/phase4/2026-12-09-issue131-sidebar-review.md` | PR #135 审查与联合验证记录（#131 侧栏布局与独立滚动） | v1.0（2026-12-09，只增不改，随 PR #135） |
| `docs/process/phase4/2026-12-08-issue132-frontend-evidence.md` | #132 回复策略前端验证记录 | v1.0（2026-12-08，只增不改，待评审） |
| `docs/process/phase4/2026-12-09-issue132-review.md` | PR #136 审查与联合验证记录（#132 前端） | v1.0（2026-12-09，只增不改，随 PR #136） |
| `docs/process/phase4/2026-12-02-p4-06-p4-08-review.md` | P4-06 / P4-08 审查与联合验证记录（真后端 38/38、真浏览器 25/25、样例模式 6/6） | v1.0（2026-12-02，只增不改，随 PR #123） |
| `docs/logs/frontend/2026-11-29-p4-04.md` | P4-04 前端开发日志 | 2026-11-29，过程记录 |
| `docs/process/phase4/2026-11-25-p4-03-stream-evidence.md` | P4-03 流式最终生成变更与验证证据（事务拆分、失败语义、部署环境复跑清单） | v1.0（2026-11-25，只增不改；随 P4-03 PR #115） |
| `docs/process/phase4/2026-11-30-api-md-v1.8-chat-stream.md` | api.md 升版记录（v1.6 → v1.8：P4-03 流式接口并入 main 后的章节与冻结记录同步） | v1.0（2026-11-30，只增不改，随 PR #115） |
| `docs/process/phase4/2026-12-01-api-md-v1.9-mentor-favorites.md` | 文档升版记录（P4-05：api.md v1.8 → v1.9、database_schema.md v1.2 → v1.3，收藏迁移重挂 `20261125_0005`） | v1.0（2026-12-01，只增不改，随 PR #116） |
| `docs/process/phase4/2026-12-01-api-md-v1.10-p4-07-resubmit.md` | 文档升版记录（P4-07：api.md v1.9 → v1.10、database_schema.md v1.3 → v1.4，新增 §1.6 与 §10） | v1.0（2026-12-01，只增不改，随 PR #117） |
| `docs/process/phase4/2026-12-02-p4-02-interest-evidence.md` | P4-02 兴趣画像接入对话变更与验证证据（含 Q1 固定对照样例 A–G） | v1.0（2026-12-02，只增不改；随 P4-02 / #102 PR） |
| `docs/process/phase4/2026-12-02-api-md-v1.11-chat-interests.md` | api.md 升版记录（v1.10 → v1.11，P4-02 / #102：兴趣画像接入对话） | v1.0（2026-12-02，只增不改） |
| `docs/process/phase4/2026-12-09-p132-reply-decision-evidence.md` | #132 后端回复决策三路径变更与验证证据（含真实 LLM 决策冒烟） | v1.0（2026-12-09，只增不改；随 #132 后端 PR） |
| `docs/process/phase4/2026-12-09-api-md-v1.12-chat-title.md` | api.md 升版记录（v1.11 → v1.12，#131 后端部分：会话列表新增 `title`） | v1.0（2026-12-09，只增不改，随 PR #133） |
| `docs/process/phase4/2026-12-14-issue128-chat-interaction-evidence.md` | #128 对话引导数据基础与公共契约迁移/服务/样例/测试证据 | v1.0（2026-12-14，只增不改；随 #128 PR） |
| `docs/process/phase4/2026-12-21-api-md-v1.15-account-display-name.md` | 文档升版与实现记录（#147：api.md v1.14 → v1.15、frontend_architecture.md v0.16 → v0.17，账号显示名修改） | v1.0（2026-12-21，只增不改） |
| `docs/process/phase4/2026-11-25-mentor-favorites.md` | P4-05 收藏接口验证记录（鉴权、并发、隔离、分页、下架、迁移） | v1.0（2026-11-25，只增不改；随 PR #116） |
| `docs/spec/adr/0001-zero-ddl-controlled-batch-import.md` | ADR：零 DDL 受控批次直导与审核审计状态机对齐（2026-11-29 自 `docs/adr/` 迁入） | 已采纳（2026-11-25） |
| `docs/spec/adr/0002-evidenced-hybrid-mentor-extraction.md` | ADR：本地抓取、DOM 规则优先与原文子串强校验的混合细化抽取（2026-11-29 自 `docs/adr/` 迁入） | 已采纳（2026-11-25） |

## 8. `docs/logs/` 开发日志

| 文件 | 内容 |
|---|---|
| `docs/logs/frontend/2026-11-04-issue30-tdd.md` | #30 TDD 红绿与真实联调过程 |
| `docs/logs/frontend/frontend_dev_log.md` | 前端开发日志与联调约定 |
| `docs/logs/frontend/2026-11-29-p4-11.md` | P4-11 历史会话开发日志 |
| `docs/logs/frontend/2026-12-07-issue131-title.md` | #131 第一部分：会话标题开发日志 |
| `docs/logs/frontend/2026-12-08-issue131-layout.md` | #131 第二部分：侧栏布局开发日志 |
| `docs/logs/frontend/2026-12-08-issue132.md` | #132 回复策略前端开发日志 |
| `docs/logs/frontend/2026-12-02-p4-06-p4-08.md` | P4-06 / P4-08 审查与联调日志 |
| `docs/logs/frontend/mentors_dev_log.md` | 导师库页面设计/实现记录 |
| `docs/logs/frontend/scaffold_implementation.md` | 前端脚手架记录 |
| `docs/logs/backend/rag_dev_log.md` | RAG 管线开发日志（接入、降级、11/3 检查点与风险记录） |
| `docs/logs/backend/deploy_dev_log.md` | 部署整合开发日志（P2-12） |
| `docs/logs/backend/2026-11-25-p4-03.md` | P4-03 流式最终生成开发日志（事务拆分、降级口径、验证结果） |
| `docs/logs/backend/2026-12-02-p4-02.md` | P4-02 兴趣画像接入对话开发日志（对齐口径、融合规则、验证结果） |
| `docs/logs/backend/2026-12-09-p132.md` | #132 后端回复决策三路径开发日志（关键决策、验证结果） |
| `docs/logs/backend/2026-12-14-issue128.md` | #128 对话引导数据基础与公共契约开发日志（校验、迁移、服务、验证结果） |

## 9. 已知遗留（文档层面）

1. **A5 提交页**：Figma 已有首页/对话/导师库/详情，提交页未出稿；按 `frontend_architecture.md` §2.3 的字段—状态说明实现，后续补视觉稿。
2. **v1.2 签字**：2026-10-29 组内确认已生效，三方签字后补；A2 已通过，A4 形式项（签字）与验证项（示例复跑）按 `2026-10-30-acceptance-record.md` 豁免并 11/12 前补证据；v1.1 已降回草案，不再补签。
3. **示例数据**：`api.md` v1.2 与 RAG 计划的示例已改用 seed 实际姓名；`phase1/chat.md` 为归档件，历史示例（张示例/李演示）保留，不作为复跑依据。
4. **部署**：A6 环境已确认（PAI-DSW x86_64 无 Docker）；`scripts/bootstrap_pg.sh` 已提供，实机编译/启动证据待补。
5. **测试**：无 CI；`backend/tests/` 已落地 pytest（chat 会话/错误码/频控，2026-11-02；RAG 服务单元测试，2026-11-03），其余接口随接线补；数据层另有 `python -m app.db.preflight` 与 `python -m app.db.selfcheck` 两个 CLI 冒烟入口（见 `backend/README.md`）。
6. **数据层接线**：`backend/app/db`（ORM/迁移/种子/预检）已落地并通过本地复跑；chat 路由已接数据库并接入 RAG 管线（2026-11-03，向量检索走 `PgVectorStore`），`mentors` 路由仍用内存示例数据；接口级证据（`api.md` 附录 A）待补。
7. **第二阶段材料**：课堂报告 PDF/HTML、AI 使用报告、阶段二甘特图、Backlog/Kanban、OOAD 文档均已入库；演示证据见 A8 验收记录；OOAD 的设计顺序图、状态图、包图按组内口径不做。
8. **审核页**：P4-09 已实现 `/admin/review`（`frontend_architecture.md` v0.8 §2.7）；早期"只做 API、不做页面"的口径随之失效。

## 10. 第四阶段（P4）文档与证据

| 路径 | 性质 | 内容 | 状态 |
|---|---|---|---|
| `docs/spec/phase4/P4-10-会话历史读取.md` | 活文档（阶段交付） | P4-10 会话历史读取：范围、已确认决策、接口契约摘要、实现落点、验收对照、文档更新 | 2026-11-22 实现，2026-11-27 评审冻结（随 PR #109） |
| `docs/process/phase4/2026-11-22-p4-10-evidence.md` | 交付证据 | 环境与版本、改动文件、pytest 命令与结果、用例—验收点映射、待办移交 | 2026-11-22，只增不改 |
| `docs/process/phase4/2026-11-27-api-md-v1.6-chat-history.md` | 评审记录 | `api.md` v1.5 → v1.6 升版并冻结：改动范围、未动内容、评审依据 | 2026-11-27 |
| `docs/process/phase4/2026-12-15-final-verification.md` | 收尾验证 | PR #141 后最终 main 复验；应用/前端代码与验收基线一致；D1 工具链遗留关闭 | 2026-12-15，只增不改 |
| `docs/process/phase4/2026-12-15-performance-stress.md` | 性能/压力记录 | 公开 API/页面/对话的并发与浏览器计时；说明不含 OTP 压测及证据边界 | 2026-12-15，只增不改 |
| `docs/process/phase4/evidence/2026-12-15/` | 测试证据 | 最终 main 后端/前端/工具测试、性能 JSON、浏览器计时和服务器环境 | 2026-12-15，只增不改 |

## 2026-11-04 新增交付索引

| 文件 | 性质 | 内容 | 状态 |
|---|---|---|---|
| `docs/deliverables/phase2/issue-30/implementation.md` | 交付记录 | #30 TDD 红绿过程、冲突处理、真实联调及启动说明 | 已实现，待人工评审 |
| `docs/deliverables/phase2/issue-30/integration-prd.md` | 计划 | #30 公共层与真实后端集成 PRD：决策、冲突解决、模块及测试 | v0.1 计划；实现结果见同目录 implementation.md |
| `docs/deliverables/phase2/issues-37-38/README.md` | 阶段交付 | 导师库/详情/提交页交互、字段状态、截图、14项测试与真实联调步骤；#41/#42 素材 | 已评审并完成真实联调（2026-11-08，随 PR #47） |
| `docs/deliverables/phase2/issues-37-38/screenshots/` | 证据 | Playwright契约响应下实际页面截图，非真实数据库验收 | 2026-11-04 |

## 2026-11-04 后端整合记录

| 文件 | 内容 | 状态 |
|---|---|---|
| `docs/logs/backend/2026-11-04-local-integration.md` | 五处冲突、共享异步仓储、索引/引用并发保护及 90 项真实/边界测试 | 待人工评审 |
| `docs/spec/phase2/mentor_library_api.md` | 导师查询、提交、审核 API 与本地整合差异 | 模块说明，接口以冻结 v1.2 为准 |

## 2026-11-14 新增交付索引（第三阶段 P3-B1）

| 文件 | 性质 | 内容 | 状态 |
|---|---|---|---|
| `docs/spec/phase3/backend_auth_b1.md` | 交付说明 | 认证迁移/回退、配置、并发与失败恢复、清理、测试与实测、交接 B2/P3-F2/Q1 | 已实现，待人工评审 |
| `docs/spec/phase3/smtp_trial_record.md` | 记录 | 邮件服务选型与真实收发试通（服务接受 ≠ 实际收件） | SendCloud：连接/TLS/认证与 `@stu.pku.edu.cn` 收发已通过；`@pku.edu.cn` 待补 |
| `backend/app/routers/auth.py` | 实现 | 四个认证接口 + SMTP 客户端 + 验证码/限流事务 + B2 身份入口 + 清理 | 已实现，待人工评审 |
| `backend/migrations/versions/20261114_0002_auth.py` | 迁移 | 认证 5 表 + `sessions.user_id`（不删既有数据） | 已在本地 dev/test 库执行 |
| `backend/tests/test_auth.py` | 测试 | 35 条认证用例（规范化/次数/限流/并发/撤销重放/清理） | 全量 132 passed（2026-11-14） |

## 第三阶段课堂与文档交付

- [课堂报告、讲稿、演示与验收材料](deliverables/phase3/README.md)
- [代码风格与评审检查](spec/code_style.md)
