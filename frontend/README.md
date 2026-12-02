# 前端工程

Vue 3 + TypeScript + Vite；UI 使用已有组件与 Figma 三页布局。Node.js 22.12+。

## 真实模式启动

```sh
cd frontend
npm ci
npm run dev -- --host 127.0.0.1 --port 5175
```

默认请求真实后端，Vite 将 `/api` 代理到 `127.0.0.1:8000`。跨站联调时在本机 `.env` 设置 `VITE_API_BASE_URL`；不在仓库保存真实配置。后端需使用独立集成分支并启动 PostgreSQL/pgvector，初始化与启动步骤见仓库根目录的 `docs/deliverables/phase2/issue-30/implementation.md`。

路由：`/` 对话、`/mentors` 导师库、`/mentors/:id` 详情、`/compare` 收藏与 2–3 人对比、`/submit` 提交、`/my-submissions` 我的提交与驳回重提、`/admin/review` 管理员审核后台（地址直达，需登录态 + 页内内存 `X-Admin-Token`）、`/login` 北大邮箱验证码登录、`/test/hello` 课程 demo。

登录后可在导师详情收藏，到「我的收藏」里选择 2 或 3 人并排查看；论文缺失会显示「未提供」。本人提交在「我的提交」查看驳回理由，被驳回的条目会回填原表单，重提成功后变为待审核。这两页都需要登录，游客会回到登录页并带上站内回跳地址。样例模式可以操作这两个页面，但数据只在内存里，刷新即失，不能当作真实收件或入库证据。

访问 `/admin/review` 联调前需在后端 `.env` 配置非空 `ADMIN_TOKEN`（见 `backend/.env.example`）；未配置时审核接口返回 `503`。前端不在任何存储或构建环境变量中保存管理员口令。

所有业务请求复用公共 JSON 入口。查询/提交等待 30 秒，聊天 120 秒；不自动重试，不在公共层弹窗；后端中文错误交页面展示。超时仅表示前端停止等待，不能据此判断服务端未执行。

聊天公共入口已对齐 v1.2 JSON，不再发送历史或解析 SSE。旧页面仍保留本地历史和前端会话键逻辑，这部分待 #6 迁移，不能将公共入口测试通过当作完整聊天页面验收通过。

## 显式样例模式

```sh
npm run dev:sample
```

样例模式有醒目标记，导师库、详情、聊天和提交共用同一虚构种子数据与数字编号，不发出后端请求。提交仅展示不入库的待审回执，不增加公开导师。此模式不验证真实数据库、多轮上下文或模型质量。

默认模式下连接失败会显示错误，绝不静默切换样例。旧的 `VITE_CHAT_MOCK` 开关已移除。

## 检查与验证

```sh
npm test                     # 公共入口、业务适配和显式样例的独立行为测试
npm run type-check
npm run build
npm run test:integration     # 需要前端 5175、后端 8000 与真实数据库同时运行
npm run test:e2e             # 浏览器契约响应回归，不能代替真实数据库联调
npm run test:live            # 真实浏览器提交/浏览 + 样例模式；需要后端和数据库
```

浏览器测试可先运行 `npx playwright install chromium`，或使用已安装的 Chrome：macOS/Linux 在命令前设置 `PW_CHANNEL=chrome`，PowerShell 使用 `$env:PW_CHANNEL='chrome'`。

`test:integration` 使用公共 API 函数通过真实前端代理验证提交、待审、发布、聊天引用和下架；可通过 `API_TEST_BASE_URL` 选择另一个已运行的前端代理。审核调用只用于隔离联调环境，无审核页面。

`test:live` 自动启动测试用前端端口 5177 与样例端口 5179；后端仍由用户事先启动。截图写入本轮 #30 交付目录；原有契约测试截图写入忽略的 `test-results`，不覆盖历史交付证据。

部署需将页面路由回退到 `index.html`。`mentors/` 现有目录保持原位，公共调用约定和文件归属见 `docs/spec/phase2/frontend_public_api.md`。
