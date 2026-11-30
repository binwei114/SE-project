# AGENTS.md

> 本文件是项目级 AI 指令文件，供 Coding Agents（AiWork 等）在协作开发时阅读。
> 内容应保持精炼；需求与设计细节以 `docs/` 为准，此处只做摘要与指引。
> 标注【暂定】的条目表示组内尚未最终确认，修改前请先与团队对齐。

## 项目概述

本项目为北京大学 2026 年秋季《软件工程》课程第 6 组实践项目：**面向本科生的科研方向与导师规划选择平台**（Web 应用）。

核心功能：

1. **导师/课题组知识库**：标签化的导师信息（学院、专业、研究方向、课题内容、学术主页等），支持用户上传，上传内容需经审核后入库；只收录客观信息，不收录主观评价。
2. **AI 对话窗口（主功能）**：基于知识库的 RAG 问答与导师推荐，回答必须附知识库内出处。
3. **附加功能**：知识库浏览与筛选、收藏与并排对比导师、（末次迭代）校园账号登录与课程信息读取。

范围约定：架构上支持全校；正式运营聚焦信息科学技术学院；首版演示数据为 13 位虚构导师、覆盖 8 个学院。

## 技术栈

| 层 | 选型 | 状态 |
|---|---|---|
| 前端 | Vue 3 + Vite + TypeScript，UI 库 Element Plus | 已确定（2026-10-28 组会） |
| 后端 | FastAPI（已确定；备选 Spring Boot 未采用） | 已确定 |
| 数据库 | PostgreSQL + pgvector（结构化存储 + 向量检索合一） | 已确定（2026-10-28 组会） |
| LLM | 现有大模型 API + RAG，不做微调 | 已确定 |
| 部署 | 阿里云 PAI-DSW 非特权容器，Ubuntu 24.04 x86_64，无 Docker、无 sudo；用户态源码编译 PostgreSQL 16 + pgvector | 已确定（2026-10-29；见阶段二验收 A6） |

详见 `docs/spec/backend_architecture.md` 与 `docs/spec/frontend_architecture.md`。

## 目录结构

```
SE-project/
├── AGENTS.md          # 本文件（AI 协作约定与文档索引）
├── README.md
├── docs/              # 全部项目文档，入口见 docs/README.md
│   ├── spec/          # 随项目演进的文档：需求、接口契约、前后端架构
│   ├── spec/adr/      # 架构决策记录（ADR，2026-11-29 自 docs/adr/ 迁入）
│   ├── spec/phase1/   # 阶段一产物：对话窗口切片
│   ├── spec/phase2/   # 第二阶段产物：边界分析、OOA/OOD 模型、数据表、RAG 计划
│   ├── spec/phase3/   # 第三阶段产物：认证契约与实现记录
│   ├── spec/phase4/   # 第四阶段产物：导师批次格式、重建与入库指南
│   ├── baseline/      # 项目基线：课程提交件、整体项目指南（含图）
│   ├── deliverables/  # 阶段汇报材料（PPT 等）
│   ├── process/       # 验收标准、决策/冻结记录、复跑记录（只增不改）
│   └── logs/          # 开发日志，按 frontend/ backend/ 分层
├── tools/             # 导师采集、补全、细化与批次导出工具（P4-L1）
├── tests/             # 工具单测（mentor_collector / mentor_agent）
├── frontend/          # 前端工程（Vue 3 + Vite + TypeScript）
├── backend/           # 后端工程（FastAPI；data/batches/ 存定稿导师批次清单）
└── scripts/           # 部署/演示脚本（bootstrap_pg.sh 等）
```

## 常用命令

- 前端：`cd frontend` 后 `npm run dev`（开发，默认 `localhost:5173`）、`npm run type-check`、`npm run build`
- 后端：`cd backend` 后 `python -m uvicorn app.main:app --host 127.0.0.1 --port 8000`
- 数据库（最终服务器）：`bash scripts/bootstrap_pg.sh`（用户态编译 PostgreSQL 16 + pgvector，端口 55432）
- 测试：无 CI；后端 `cd backend` 后 `python -m pytest tests`，工具单测在仓库根目录 `python -m unittest discover -s tests -t .`，前端 `cd frontend` 后 `npm run type-check` / `npm test`

## 文档索引

入口：`docs/README.md`（分层说明、各文档状态与责任人）。常用直达：

- 需求：`docs/spec/requirements.md`
- 接口契约：`docs/spec/api.md`（前后端共同维护，冻结后方可改实现）
- 架构：`docs/spec/backend_architecture.md`、`docs/spec/frontend_architecture.md`
- 功能设计：`docs/spec/phase1/chat.md`（AI 对话窗口框架版，阶段一归档）
- 第二阶段边界分析：`docs/spec/phase2/AI模块用户需求边界与分析.md`（v1.1）、`docs/spec/phase2/导师库模块用户需求边界与分析.md`（v1.1）
- 第二阶段 OOA/OOD 模型：`docs/spec/phase2/analysis_models.md`（v1.0）、`docs/spec/整体模块与数据关系模型.md`（v1.2，2026-11-16 上移至 spec/）
- 数据表/DDL：`docs/spec/database_schema.md`（v1.2，§8 追加账号兴趣表，§7 为认证五表，§1–§6 为 v1.0 冻结基线）
- 迭代一 RAG 方案：`docs/spec/phase2/backend_RAG开发计划.md`（v1.1）
- 第二阶段决策/冻结：`docs/process/phase2/2026-10-30-decisions.md`、`docs/process/phase2/2026-10-30-freeze.md`
- 项目指南：`docs/baseline/项目开发指南.md`、`docs/baseline/AI辅助开发指南.md`
- 第一阶段验收：`docs/process/phase1/acceptance.md`（通过标准）、`docs/process/phase1/acceptance_record.md`（判定与复跑记录）
- 导师批次入库：`docs/spec/phase4/mentor_batch_guide.md`（格式与从零重建）、`backend/data/batches/README.md`（定稿清单与命令）
- 架构决策：`docs/spec/adr/0001-zero-ddl-controlled-batch-import.md`、`docs/spec/adr/0002-evidenced-hybrid-mentor-extraction.md`
- P4-L1 验收与勘误：`docs/process/phase4/2026-11-25-p4-l1-mentor-batch-import.md`、`docs/process/phase4/2026-11-29-p4-l1-476-reconcile.md`
- 项目基线：`docs/baseline/`（提交件：软件需求说明书、软件项目开发计划；现行指南：项目开发指南、AI 辅助开发指南；含图）；阶段汇报材料：`docs/deliverables/phase1/`（PPT）

维护规则：

- 验收口径只写在 `docs/process/<阶段>/acceptance.md`，其他文档引用而不复制；
- 文档冻结状态以 `docs/README.md` 的状态列与 `docs/process/phase2/2026-10-30-freeze.md` 为准；2026-10-30 执行基线为组内确认生效、签字后补；v1.1 已于 2026-10-30 降回草案；冻结件改动须评审并升版本号；
- `docs/process/` 与 `docs/logs/` 只增不改，按轮次或日期命名，不再改写历史记录中的旧路径。

## Git 规范

- 分支：`main` 保持可部署；每个功能开 `feature/*` 分支，经 Pull Request 合并（用 merge，不用 rebase，便于助教查看历史）。
- Commit message 使用约定式前缀：`feat:` / `fix:` / `docs:` / `style:` / `refactor:` / `perf:` / `test:` / `chore:` / `revert:`，禁止使用"最新版本""fix bug"之类无意义信息；每个 commit 只针对一个问题。
- **提交信息不附 `Co-authored-by` 尾注**：AI 工具辅助产生的改动同样只署提交者本人，不添加协作方署名行。
- 禁止 `git push -f`；任何对远程历史的修改需组长及涉及成员同意。

## 禁忌（必须遵守）

- **禁止将任何密钥、Token、配置密码提交进仓库**；配置信息只保留示例文件（如 `.env.example`），真实配置加入 `.gitignore`。
- AI 生成的代码必须经人工评审后方可合并，禁止未理解即提交。
- 知识库只收录**客观、可核实**的导师信息；不生成、不收录针对真实教师的主观评价内容。
- 涉及用户凭据（校园账号）时遵守"凭据不落库"原则，相关功能在末次迭代前不实现。

## AI 协作约定

- 使用 AI 辅助开发的流程与分工见 `docs/baseline/AI辅助开发指南.md`。
- 各阶段需留存 AI 使用过程性文档（会话记录、评审记录），存入 `docs/`。
