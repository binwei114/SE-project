# Issue #30 / PRD #50 实现与真实联调记录

日期：2026-11-04（Asia/Shanghai）。状态：实现和本地验证完成，待人工代码评审；不自动关闭 #30/#50，不合入 main。

## 已交付

- 前端 `feature/issue-30-public-api`：信封、导师、分页、提交及聊天公共类型；统一 fetch/JSON、中文错误、取消和 30/120 秒超时；不自动重试、不全局弹窗；聊天 JSON 兼容适配；失败恢复原输入。
- `npm run dev` 默认真接口；`npm run dev:sample` 显式样例模式，顶部标记“不入库”，四类页面使用同一虚构种子和数字编号；不因网络失败回退样例。
- 后端 `feature/local-backend-integration`：以 d2b45ff 合入 198906b；五处冲突已处理，集成提交为 `27a9b04`，保留双亲合并历史。导师、审核、会话、RAG 共用一个异步数据库入口；移除新增的 psycopg 和重复 embedding 模块。
- 审核与审计原子提交，发布先提交后索引；共享索引器在写回前锁定条目并校验状态和版本；聊天生成后再次核对数据库公开状态，避免返回已下架引用。
- 接口保持冻结 v1.2；公开列表与详情将空主页规范为空字符串、缺省来源省略，使实际数据与公共类型一致。

## 模块与归属

| 模块 | 入口/记录 |
|---|---|
| 公共请求、错误、取消及超时 | `frontend/src/api/request.ts` |
| 公共契约与业务适配 | `frontend/src/api/types.ts`、`mentors.ts`、`chat.ts` |
| 显式样例 | `frontend/src/api/mode.ts`、`sample.ts`、`sampleMentors.json`；App 展示模式提示 |
| 页面消费 | 原页面沿用 API 入口；对话超时恢复输入，不接管 #6 全部会话交互 |
| 持久化与索引 | 后端集成工作区的共享数据库会话、异步导师仓储与统一索引服务 |
| 冲突细节 | 后端分支 `docs/logs/backend/2026-11-04-local-integration.md` |

样例 JSON 从后端 13 条虚构种子导出，保留固定编号及字段；不是按数组位置临时猜测编号。统一样例模式不证明真实数据库、多轮上下文或模型效果。

## TDD 红 → 绿

| 可观察行为 | 实际红灯 | 最小修复及绿灯 |
|---|---|---|
| 公共导师入口可用 | 类型检查缺失 MentorDto 本地绑定 | 补类型导入，入口测试通过 |
| 已取消请求不发网络 | Promise 仍成功且启动 fetch | 请求前检查取消信号 |
| 导师接口遵循共享数据库依赖 | 注入数据库不可用仍返回 200 | 仓储/路由改用共享 AsyncSession，返回正确 503 |
| 索引失败不撤销发布 | 未配置 provider 返回错误索引状态 | 保留 approved，标为 failed |
| 迟到向量不能覆盖下架/新版本 | 下架条目被写回 ready；新发布时间被旧结果覆盖 | 状态、版本及行锁校验，两个并发场景通过 |
| 回答生成期间下架 | 响应仍含已下架导师及旧回答 | 返回/持久化前数据库复核，失效引用与回答安全降级 |
| 数据库实际拒绝连接 | OSError 漏出统一处理 | 真实连接异常映射中文 503 |
| 可选网址符合公共类型 | 缺省 homepage_url 返回 null | 公开响应规范化，列表/详情契约测试通过 |
| 统一样例列表/详情/提交/聊天 | 每次先为对应行为新增测试并观察网络失败或 404 | 按业务切片补实现，共享样例入口，无网络请求 |
| 聊天超时保留输入 | 浏览器显示错误但输入框为空 | 不覆盖新草稿地恢复原问题，浏览器测试通过 |

信封错误、网络/非法 JSON、响应体读取超时、重复筛选参数和既有业务行为先作特性刻画；已有正确代码不人为回退制造红灯。

## 实际验证结果

| 验证 | 结果 | 数据/网络边界 |
|---|---|---|
| `npm test` | 18 passed | 公共请求、适配和样例；仅外部网络/时间边界使用可控替身 |
| `npm run type-check` / `npm run build` | 通过 | Vue/TypeScript 与生产打包 |
| `npm run test:integration` | 2 passed | 公共 API 函数 → 运行中的 Vite 代理 → 后端 → 真实 PostgreSQL |
| `PW_CHANNEL=chrome npm run test:e2e` | 15 passed | 原页面契约回归 + 120 秒超时输入恢复；契约网络替身不充当真库证据 |
| `PW_CHANNEL=chrome npm run test:live` | 2 passed | 真实浏览/提交读取审核记录；另一个项目验证样例模式标记和零后端请求 |
| 后端 `python -m pytest tests -q` | 90 passed，无 skip | 真实数据库用例 + 既有服务单元测试；延迟模型/embedding 使用本地 HTTP 替身 |

数据库已执行既有 Alembic 初始迁移（20261101_0001），创建 vector 扩展（实测 0.8.7）及五张业务表，导入 13 条虚构种子。清理后公开导师为 13，非公开条目残留向量为 0；会话及消息表已有本轮真实写入记录。真实接口链路验证：pending 提交公开 404 → 审核通过公开可见 → 聊天引用及 reason → 多轮复用后端签发键 → 下架后公开 404 且聊天不再引用。

另以隔离库临时审计故障验证提交事务整体回滚；以实际不可连接数据库测试 503。故障触发器在测试结束删除；红灯测试留下的旧发布/失效向量已清理，不重置已有表或审核历史。

**本轮模型回复是 MockGenerator，向量是显式 mock provider 或可控 HTTP fixture。HTTP、数据库连接、事务、会话、消息和引用持久化没有模拟。未宣称真实大模型效果或部署环境验收完成。**

### 真实页面截图

- `screenshots/real-mentors.png`：页面读取真实后端/数据库的导师库。
- `screenshots/real-detail.png`：同一条目详情。
- `screenshots/real-submission.png`：真实页面提交产生的待审回执，测试从审核接口读回同名条目及审计。

## 本地复跑

两个工作目录均位于主仓库的 `.worktrees` 下，原工作区未提交的文档修改保留。

### 数据库与后端

现有隔离容器为 `seproject-issue30-db`，镜像 `pgvector/pgvector:pg16`，数据卷 `seproject-issue30-pgdata`。恢复现有环境：

```sh
docker start seproject-issue30-db
docker exec seproject-issue30-db pg_isready -U issue30 -d issue30
cd .worktrees/backend-integration/backend
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

首次建立新环境时使用 PostgreSQL 16 + pgvector 的独立空库；安装依赖并把自己的数据库连接串写入本机 `backend/.env`（被忽略），然后执行：

```sh
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r requirements.txt
.venv/bin/python -m alembic upgrade head
.venv/bin/python -m app.db.seed --skip-embedding
```

本轮配置：`USE_SEED_DATA=false`、`EMBEDDING_PROVIDER=mock`、LLM 配置为空；审核无鉴权仅用于隔离课程联调。不要把生成器模拟与数据库内存模式混为一谈。数据库密码、Token 均不写入日志或 PRD。

本机 OrbStack 的已发布环回端口出现 PostgreSQL 握手超时，已验证容器私网连接可用。因此本机 `.env` 使用容器私网地址和 5432 端口；可通过下式重新查询地址后更新本地连接串，不在代码硬编码私网 IP：

```sh
docker inspect --format '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' seproject-issue30-db
```

仅执行 Alembic 迁移，不再次执行导师模块独立建表 SQL。本地容器启动不替代课程服务器无 Docker 部署验证。

### 前端及测试

从主仓库另开终端：

```sh
cd .worktrees/figma-ui/frontend
npm ci
npm run dev -- --host 127.0.0.1 --port 5175
```

真实浏览：`http://127.0.0.1:5175/mentors`。保持后端、数据库和前端同时运行，在前端目录执行公共 HTTP 集成测试与浏览器真实链路测试。

后端测试在后端目录运行 `.venv/bin/python -m pytest tests -q`，需要已迁移数据库。浏览器测试使用本机 Chrome 时设置 `PW_CHANNEL=chrome`；也可安装 Playwright Chromium 后不指定 channel。

## 边界与评审

- #6 仍需移除旧聊天页面的 localStorage 历史、前端生成会话键和历史切换；完成其 410 重开、出处呈现及真实模型联调。本次公共入口通过不代表完整聊天页面通过。
- #37/#38 的独立验收、人机交互材料交接、最终人工评审仍按原 Issue 完成，合入代码不自动关闭任务。
- 本次新增测试均围绕确认的模块及关键行为；没有改动冻结 API/数据库结构，也没有引入新的业务端点。
- 保留已有依赖的弃用警告，不扩展到无关清理。代码待人工评审；交付分支独立提交及推送，不合入 main。

## 交付复核（2026-11-04）

- 对照 #30 工作清单，公共类型、错误入口、调用示例、代理配置、显式样例和交接说明均已提供。前端 PR 以 `feature/issues-37-38` 为基线，包含此前 Figma UI 提交及本次公共层；后端集成为独立依赖分支。
- 交付前再次执行 `npm test`：18 passed；`npm run build`：通过。其余真实联调及回归结果见上表。
- Chrome 手工实测：导师库 13 条，体系结构方向筛选 2 条，详情与背景正常；实际聊天页面仍返回“会话已失效”，原输入保留，明确移交 #6。
- #30 保持 OPEN，待评审人与独立验收人登记姓名和日期后，由项目流程决定关闭。
