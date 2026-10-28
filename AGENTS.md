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

范围约定：架构上支持全校，首版只录入信息科学技术学院数据。

## 技术栈

| 层 | 选型 | 状态 |
|---|---|---|
| 前端 | Vue 3 + Vite + TypeScript，UI 库 Element Plus | 【暂定】 |
| 后端 | FastAPI（已确定；备选 Spring Boot 未采用） | 已确定 |
| 数据库 | PostgreSQL + pgvector（结构化存储 + 向量检索合一） | 【暂定】 |
| LLM | 现有大模型 API + RAG，不做微调 | 已确定 |
| 部署 | 课程提供的云服务器（真武 810E，非 x86 架构，镜像兼容性待验证） | 【暂定】 |

详见 `docs/spec/backend_architecture.md` 与 `docs/spec/frontend_architecture.md`。

## 目录结构

```
SE-project/
├── AGENTS.md          # 本文件（AI 协作约定与文档索引）
├── README.md
├── docs/              # 全部项目文档，入口见 docs/README.md
│   ├── spec/          # 活文档：需求、接口契约、前后端架构、功能设计
│   ├── plans/         # 开发计划与 AI 辅助开发计划
│   ├── deliverables/  # 课程交付物（按阶段冻结，含 PPT 与图）
│   ├── process/       # 验收标准、验收记录、复跑记录（只增不改）
│   └── logs/          # 开发日志与实现记录
├── frontend/          # 前端工程（Vue 3 + Vite + TypeScript）
└── backend/           # 后端工程（FastAPI）
```

## 常用命令

【暂定】（代码框架搭建后补充，例如 `npm run dev` / `uvicorn ...` / 测试命令）

## 文档索引

入口：`docs/README.md`（分层说明、各文档状态与责任人）。常用直达：

- 需求：`docs/spec/requirements.md`
- 接口契约：`docs/spec/api.md`（前后端共同维护，冻结后方可改实现）
- 架构：`docs/spec/backend_architecture.md`、`docs/spec/frontend_architecture.md`
- 功能设计：`docs/spec/features/chat.md`（AI 对话窗口框架版）
- 计划：`docs/plans/development_plan.md`、`docs/plans/ai_development_plan.md`
- 第一阶段验收：`docs/process/phase1/acceptance.md`（通过标准）、`docs/process/phase1/acceptance_record.md`（判定与复跑记录）
- 课程交付物：`docs/deliverables/phase1/`（需求说明书、开发计划、PPT 与用况图/甘特图）

维护规则：

- 验收口径只写在 `docs/process/<阶段>/acceptance.md`，其他文档引用而不复制；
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

- 使用 AI 辅助开发的流程与分工见 `docs/plans/ai_development_plan.md`。
- 各阶段需留存 AI 使用过程性文档（会话记录、评审记录），存入 `docs/`。
