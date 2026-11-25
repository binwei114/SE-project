# 第二阶段执行基线决策记录（2026-10-30）

> 版本：v1.0（2026-10-30，组内确认后生效；签字后补）
> 性质：决策记录，**只增不改**。后续如需变更，另建按日期命名的记录，并在本文件之后追加，不回改本文件。
> 依据：2026-10-29 组内逐项拍板；2026-10-30 冻结记录确认。
> 适用范围：第二阶段（10/8–11/12）的执行基线。冻结口径见 `docs/process/phase2/2026-10-30-freeze.md`。
> 关联：`docs/spec/api.md` v1.2、`docs/spec/requirements.md` v0.5、`docs/spec/phase2/analysis_models.md`、`docs/spec/phase2/database_schema.md`。

## 1. 决策总表

| 编号 | 决策 | 结论 | 落点 |
|---|---|---|---|
| D1 | 审核接口默认权限 | 审核开关默认关闭（`REVIEW_AUTH_ENABLED=false`），关闭时等同公开，便于课程演示；目标态为管理员，用户体系上线后打开 | `api.md` §0/§2、`backend_architecture.md` |
| D2 | 审核对象与状态机 | 单表 `mentors`；`/api/review/{id}` 的 id 即导师条目 id；`pending → approved/rejected`、`approved → withdrawn`、`withdrawn → pending`；新增 `review_records` 追加式审核记录；已发布内容修改本期不做 | `api.md` §2、`database_schema.md` |
| D3 | 禁止审核本人 | 本期不实现，写明“无身份体系，用户系统上线后启用”；不引入匿名 token | `api.md` §2、`2026-10-28-decision-list.md` 附录 |
| D4 | 提交接口权限 | `POST /api/mentors` 公开 + 宽松频控；输入长度/频率为配置项；用户体系上线后收紧 | `api.md` §1.4/§0 |
| D5 | 会话键 | 后端签发 `session_id`；请求不带键即新建会话，响应返回新键；过期返回 410；前端只保留内存态，不存历史 | `api.md` §3、`backend_RAG开发计划.md` §2/§7 |
| D6 | 会话历史存储与保留 | PostgreSQL `sessions`/`messages`；TTL 7 天，配置项；本期不提供会话读取接口，刷新即新会话 | `database_schema.md`、`backend_RAG开发计划.md` §2 |
| D7 | 11/12 演示范围 | 两个核心功能都演示：F1 完整（多轮 + `reason` + 出处）；F4 提交 + 待审 + 审核 API 闭环；**审核页不做**，用 API 脚本/日志/截图演示 | `acceptance.md` A8、`api.md` §2 |
| D8 | 校园登录/F5 | 留迭代三；11/12 前不做登录页、不做真实鉴权 | `requirements.md` §5、`AI模块...` B5/C1 |
| D9 | 标签与筛选 | `research_directions` 受控词表 + 精确匹配；`tags` 自由但精确匹配；跨维交集、同维并集；同一参数重复出现即多选 | `api.md` §1.2、`requirements.md` §6 |
| D10 | 数据范围 | 保留 8 学院种子数据，口径改为“多院系虚构演示数据；正式运营聚焦信息科学技术学院” | `requirements.md` §1.2、`AGENTS.md` |
| D11 | Top-K | 向量召回 K=10，重排后展示 3；配置项 `RAG_RECALL_K=10`、`RAG_RETURN_K=3` | `api.md` §3、`backend_RAG开发计划.md` §2 |
| D12 | Embedding | 采用 **1024 维 + OpenAI 兼容接口**；provider 与 key 由后端在 `.env` 配置，不再等待 DeepSeek 确认；如实际维度不同，首次建库前改 `database_schema.md` 与 `EMBEDDING_DIM` | `backend_architecture.md`、`database_schema.md` |
| D13 | 非公开条目访问 | 公开访问非 `approved` 条目一律 404，不泄露存在性 | `api.md` §1.2/§1.3 |
| D14 | 对话响应格式 | 统一 JSON；本期不做 SSE；前端移除流式分支 | `api.md` §3、`frontend_architecture.md` §4 |
| D15 | Approve 时 embedding 失败 | 先发布 + 记录 `embedding_status=failed` + 重试/关键词降级；不因 embedding 失败回滚审核结论 | `api.md` §2.3、`database_schema.md` |
| D16 | v1.1 效力 | v1.1 降回草案，不补签；v1.2 一次性冻结；README 与 10/28 冻结记录加 errata | `docs/README.md`、`2026-10-30-freeze.md` |
| D17 | 冻结日期 | 2026-10-29 组内确认、2026-10-30 冻结“执行基线”；不要求交付完整课堂文档，课程文档 11/19 前补齐 | `2026-10-30-freeze.md` |
| D18 | 提交页/审核页 | 做提交页 `/submit`；不做审核页 `/admin/review`；审核 API 保留 | `frontend_architecture.md` §2、`acceptance.md` A5 |
| D19 | F6 收藏对比 | 迭代二实现；11/12 前只保留设计，不排进本期 | `requirements.md` §5 |
| D20 | 部署 | 最终服务器为阿里云 PAI-DSW 非特权容器，Ubuntu 24.04 x86_64，无 Docker、无 sudo、无系统 PostgreSQL；采用用户态源码编译 PostgreSQL 16 + pgvector，或外部托管 PG | `backend_architecture.md` §4、`acceptance.md` A6 |
| D21 | 多轮上下文默认值 | 保留最近 **10 轮或 4000 token**，先到者为准；配置项 `CONTEXT_MAX_TURNS=10`、`CONTEXT_MAX_TOKENS=4000` | `backend_RAG开发计划.md` §2、`backend/.env.example` |
| D22 | 上下文总结输出 | 严格 JSON：`intent_summary` / `constraints` / `search_query`；解析失败时降级为原始 `message` | `backend_RAG开发计划.md` §3.3/§7 |
| D23 | approve 时 embedding | 同步尝试写入向量；失败记 `embedding_status=failed`，不回滚审核结论；后台可重试 | `api.md` §2.3、`database_schema.md` |
| D24 | F4 链接导入与 F1 兴趣标签 | F4 首版只存 `source_url` + 人工整理，不抓取网页；F1 兴趣标签本期不做，留迭代二 | `requirements.md` F1/F4、`frontend_architecture.md` §2.3 |
| D25 | F2/F4 用况编号 | 以《导师库模块》UC-01–05 为准；`analysis_models.md` 按其改名/编号，“查看详情”并入 UC-01 | `analysis_models.md`、`导师库模块用户需求边界与分析.md` |
| D26 | 冻结生效方式 | 2026-10-29 组内确认后生效；签字后补，不作为开工前置 | `2026-10-30-freeze.md` §5、`api.md` 头部 |
| D27 | 提交页交互 | 本期以 `frontend_architecture.md` §2.3 的字段—状态说明替代 Figma 视觉稿，先实现；视觉稿后补 | `frontend_architecture.md` §2.3 |
| D28 | 部署验证节奏 | 先本机/现有 PG 开发；11/12 前在 PAI-DSW 跑 `scripts/bootstrap_pg.sh` 并留日志/截图 | `acceptance.md` A6 |
| D29 | 检索标定节奏 | 本期先不设相似度阈值，按 Top-K + 重排跑通；11/12 前补阈值/召回率标定 | `backend_RAG开发计划.md` §7 |
| D30 | 频控实现 | 进程内内存计数，单实例课程演示够用；阈值走配置，不引入 Redis/DB 计数 | `api.md` §0、`backend_architecture.md` §3.3 |

## 2. 11/12 前“不做清单”

以下内容本期不做，避免与冻结包冲突：

- 校园登录、课程信息读取（F5）；
- 收藏与并排对比（F6，迭代二）；
- 链接跳转完善（F7，迭代二）；
- 审核页 `/admin/review`（审核只做 API）；
- 真实管理员鉴权（开关默认关闭）；
- 对话 SSE 流式输出（统一 JSON）；
- 会话读取/列出/删除接口（刷新即新会话）；
- 已发布内容修改/版本表（本期只做审核记录）；
- 标签管理后台、高级筛选 UI（仅做基础筛选）；
- 自动化部署（docker/compose 不适用；用 `scripts/bootstrap_pg.sh` 手工部署）。

## 3. 未决但不阻塞编码的项

| 项 | 现状 | 处理 |
|---|---|---|
| Embedding provider/key | 已定 1024 维 + OpenAI 兼容接口；provider/key 后填 | 不阻塞接口/表结构；首次建库前确认实际维度 |
| A4 形式项/验证项 | 契约/模型实质内容已具备；A4 核对表见验收记录 §2.1；签字、复跑证据未补；A2 已通过 | 按 `2026-10-30-acceptance-record.md` 豁免，11/12 前补 |
| pgvector 实机编译/启动 | 环境已确认可编译，尚未跑通 | 11/12 前用 `scripts/bootstrap_pg.sh` 验证，留日志 |
| PAI-DSW 端口/公网访问 | 未确认 | 课堂演示前确认；必要时 SSH 隧道 |
| 课程 docx 的完整文字说明 | 未写 | 11/19 前按课程模板补齐，不阻塞编码 |
| A9 AI 使用报告、A10 PPT/甘特图 | 未产出 | 11/12–11/19 补 |

## 4. 组内确认与签字

- 组内确认：2026-10-29（确认后生效；签字仅作后补）
- 前端负责人（王愉博、汪奕成）：__________
- 后端负责人（杨须濡、王尧）：__________
- 审查测试（温昊麟）：__________
- 统筹（孙天宇）：__________
- 日期：2026-10-30

> 本记录经 2026-10-29 组内确认后生效，签字后补；不替代 `docs/process/phase2/2026-10-28-decision-list.md` 的只增不改历史记录，后者已追加本次结论索引。
