# REVIEW.md — 项目审查档案

> 供代码审查（人工或 AI 辅助）时加载的项目级质量门禁。审查方法见 code-review 流程，本文件只记录本项目特有规则。

## 项目背景

- 北京大学 2026 秋《软件工程》第 6 组：面向本科生的科研方向与导师规划选择平台。
- 技术栈：Vue 3 + Vite + TS + Element Plus（前端），FastAPI（后端，已确定），PostgreSQL + pgvector【暂定】，LLM API + RAG。
- 需求与设计以 `docs/` 为准；接口契约 `docs/api.md` 冻结后方可改实现。

## 项目特有门禁（审查必查）

1. **密钥红线**：仓库中不得出现任何真实密钥/Token/密码；只允许 `.env.example` 示例；真实配置须在 `.gitignore`。LLM API Key 经环境变量注入。
2. **接口契约对齐**：前后端实现的请求/响应字段必须与 `docs/api.md` 一致（当前冻结接口：`/test/hello`、`GET /api/mentors`、`POST /api/chat`）。
3. **内容合规**：知识库只收录客观、可核实的导师信息；示例数据必须为虚构人物；不生成针对真实教师的主观评价。
4. **隐私**：第一阶段对话历史不持久化（需求 N1）；校园账号"凭据不落库"，末次迭代前不实现。
5. **Git 规范**：约定式 commit 前缀（feat/fix/docs/...），每 commit 只做一件事；功能经 `feature/*` 分支 + PR（merge）合入 `main`；禁止 `git push -f`。
6. **可复现性**：每个交付物须附可复现运行步骤（命令 + 预期结果），审查负责人在干净环境复跑。
7. **验收基准**：第一阶段逐项对照 `docs/phase1_acceptance.md`（A 类课程交付物 + B 类项目框架）与 `docs/feature_chat_mvp.md`（B3 对话窗口）。

## 当前阶段关注点（第一阶段验收）

- 前后端骨架能否合并、能否在本机跑通；
- `.env.example` 是否占位、有无真实密钥入库历史；
- 目录结构：后端已统一为 `backend/`（2026-10-07 后端组完成 demo/backend → backend 迁移，Issue #16 关闭）；`demo/` 为旧残留，不应再出现；
- 接口契约以 `docs/api.md` v1.0（2026-10-07 冻结稿）为准：统一信封 `{code,message,data}`，错误保留 4xx 且 body 为信封，路径不含尾斜杠，导师 id 为数字，`/test/hello` 为唯一例外。
