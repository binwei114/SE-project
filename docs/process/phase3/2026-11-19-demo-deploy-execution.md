# 第三阶段课堂演示部署执行记录（2026-11-19）

> 执行人：AiWork 协作执行，逐阶段经用户批准｜服务器：`group6@8.130.213.80 -p 1021`
> 计划依据：`docs/tmp/phase3/p3-demo-deploy-plan.md`（v0.1）
> 边界：本记录只记部署与工程自检，**不构成验收判据**；验收口径仍在 `docs/process/phase3/acceptance.md`。

## 1 版本与范围

| 项 | 值 |
|---|---|
| 部署前 HEAD | `e7ea10c`（feat: 支持 AI 对话 Markdown 安全渲染 #65） |
| 部署后 HEAD | `70e70af`（含 #88 B1、#90 F1、#91 B2、#92 F2，#93/#94 文档） |
| 数据库迁移 | `20261101_0001` → `20261114_0002`（新增 `users`、`auth_sessions`、`auth_email_codes`、`auth_email_states`、`auth_rate_counters`） |
| 前端产物 | 本地 `npm run build` → `index-DvMXPky4.js`（301.65 kB），上传至 `~/app/frontend-dist` |
| 后端依赖 | `requirements.txt` 自 `6db0656` 未变，未重装 |

## 2 阶段 A｜本地准备（通过）

| 检查 | 命令 | 结果 |
|---|---|---|
| 类型检查 | `npm run type-check` | 0 error |
| 构建 | `npm run build` | 成功，1670 modules，7.41s |
| 后端测试 | `.venv/Scripts/python -m pytest -q` | **152 passed**，67 warnings，23.08s |

## 3 阶段 B｜备份（完成）

`~/backup/` 下：`mentor_db_20261119_demo.dump`（243K）、`env.bak.20261119_demo`、`frontend-dist.bak.20261119_demo/`、`old-head.txt`（`e7ea10ca5811...`）。

## 4 阶段 C｜代码更新（完成）

`git fetch --depth 1 origin main` + `git reset --hard FETCH_HEAD` → `70e70af`。执行前核查：工作区仅有未跟踪的备份目录，无被修改的跟踪文件，未触发回填 `bootstrap_pg.sh` 的覆盖风险。

## 5 阶段 D｜迁移（完成）

`alembic upgrade head` 成功；`alembic current` = `20261114_0002 (head)`；表数 6 → 11。

## 6 阶段 E｜配置（完成）

`.env` 追加 17 个键（认证 6 项 + 邮件 8 项 + 收件测试地址），`chmod 600`，当前 3230 字节。
两枚 HMAC 密钥在服务器现场生成（`secrets.token_urlsafe(32)`），未经过聊天传输；脚本执行后已删除（本地临时文件同步删除）。
`describe_auth_readiness()` 输出仅剩一条：`ADMIN_TOKEN 缺失：审核能力关闭（由 B2 接线后返回 503）`。

## 7 阶段 F｜前端产物（完成）

`scp -r frontend/dist` → `~/app/frontend-dist-new` → 原目录改名 `frontend-dist.prev-20261119` → 新目录就位。
校验：`frontend-dist/assets/index-DvMXPky4.js` 命中 `auth-unavailable` 字符串，说明是含守卫的新构建；目录 992K。

## 8 阶段 G｜重启（完成）

`pkill -u group6 -f 'uvicorn app[.]main'`（加 `-u group6` 限定，避免误伤 group5 的 `app.main:app` 进程）→ 新进程 `2402` 启动，绑定 `127.0.0.1:8000`，带 `--no-proxy-headers`。
启动日志仅 `ADMIN_TOKEN 缺失` 一条提示，无 traceback。

## 9 阶段 H｜冒烟（通过）

| # | 探测 | 结果 |
|---|---|---|
| 1 | `GET /test/hello` | `{"message":"hello world"}` |
| 2 | `GET /api/mentors`（带 Origin） | 200 |
| 3 | `GET /api/auth/me`（无 Cookie） | **401**（认证生效，非 503） |
| 4 | `POST /api/chat`（无 Cookie） | **401** |
| 5 | `POST /api/auth/email-code`（`a@example.com`） | **400**（域名白名单生效） |
| 6 | `GET /` | 200，返回 `index-DvMXPky4.js` |
| 7 | `POST /api/auth/email-code`（`2400012978@stu.pku.edu.cn`） | **200**，`retry_after_seconds=60`，耗时 0.31s |

第 7 项数据库侧核对：`auth_email_codes` 最新一条 `status=active`，`expires_at=2026-11-19 03:36:21 UTC`；`users` 表 0 行（尚未有人完成登录）。

> **"服务接受"≠"实际收件"**：第 7 项只证明服务器到 SendCloud 的投递被受理。**2026-11-19 收件人已目视确认收到该封验证码邮件**（未进垃圾箱），故本环境"服务接受 + 实际收件"两列均成立；`@pku.edu.cn` 一类仍待补（验收期）。

## 10 与计划的偏差

| 偏差 | 原因 | 处理 |
|---|---|---|
| 未执行 `npm ci` | 本地 `node_modules` 已存在且 `package.json`/lock 与 main 一致（哈希 `455909e`） | 直接 `type-check` + `build`，结果正常 |
| `pkill` 增加 `-u group6` | 服务器上 group5 也跑 `uvicorn app.main:app`（端口 18000+），原模式会尝试终止他组进程 | 限定用户，实测未影响他组 |
| 备份使用固定后缀（非时间戳） | cmd 转义把远程 `$(date)` 破坏成语法错误 | 改用 `20261119_demo` 后缀，满足可追溯要求 |
| 未配置 `ADMIN_TOKEN` | 计划 §5 Q4 待定（是否演示审核流程） | 待确认后补一行即可 |

## 11 待办

1. ~~**实际收件确认**~~：已完成（2026-11-19 收件人目视确认）。
2. **登录端到端（阶段 I）**：由用户在浏览器经 SSH 隧道完成 `/` 被挡 → 登录 → `/me` → 退出 → 旧凭证 401；结果回填本记录 §9 之后。
3. **Q4 决策**：暂不演示审核流程（`ADMIN_TOKEN` 保持为空，审核接口按契约 503）；若彩排后仍有余量再考虑。
4. **阶段 J 彩排**：投屏、隧道、断网恢复、发码耗时记录。
5. **收尾**：演示后在 SendCloud 控制台重置本次 `API_KEY`（该值曾在即时通讯中出现）；并把 `AUTH_CODE_EMAIL_PER_HOUR` 由 30 改回 5。
