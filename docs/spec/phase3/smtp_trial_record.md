# 邮件服务选型与试通记录（P3-B1）

> 用途：记录北大邮箱验证码邮件的服务商选型、连接测试与真实收发结果。
> 结论口径：**“服务接受”不等于“实际收件”**；两类允许邮箱（`@stu.pku.edu.cn`、`@pku.edu.cn`）都必须分别记录两者。
> 交付环境禁止以 `console` 模式或控制台输出冒充真实发信结果。

## 1. 当前结论（2026-11-14）

| 事项 | 状态 | 说明 |
|---|---|---|
| 服务商选型 | **已完成** | SendCloud 邮件推送（SMTP 中续）：`smtp.sendcloud.net:587`，`SMTP_SECURITY=starttls` |
| 申请/认证状态 | **已可用** | 账号 `sc_7ko62j_test_***` 认证通过；发件地址 `noreply@udzubk.sendcloud.org`（发信域名 `udzubk.sendcloud.org`） |
| 额度与测试收件资源 | 部分就绪 | 目前仅有一个 `@stu.pku.edu.cn` 可收信邮箱；`@pku.edu.cn` 测试邮箱待补 |
| SMTP 连接/TLS 测试 | **通过** | 见 §3.1（TLSv1.3 + `AUTH 235` + `NOOP 250`） |
| 真实收发测试 | **部分完成** | `@stu.pku.edu.cn`：服务接受 200 且已实际收件；`@pku.edu.cn`：待补 |
| 平台验证码完整链路 | **通过** | 真实邮件里的 6 位码完成登录 → `/me` → 退出 → 旧凭证重放 401，见 §3.3 |

结论：**11-14 连接/认证节点完成**；**11-15 真实收发仅剩 `@pku.edu.cn` 一类**未验证，其余已具备。演示口径：邮件链路可用（限已认证发信域名与已测域名）。

> 脱敏提醒：试通期间曾把真实 host/账号/密码写进受版本控制的 `backend/.env.example`，已即时恢复为占位值；`git` 历史中未出现该凭据（HEAD 仍为占位）。凭据只保留在 `backend/.env`。若该密码曾外发（截图/群聊/对话），建议在 SendCloud 控制台重置。

## 2. 待补信息

| 项 | 需要的内容 | 责任人 |
|---|---|---|
| `@pku.edu.cn` 测试收件邮箱 | 一个可收信的 `@pku.edu.cn` 地址（可写到本机 `.env` 的 `SMTP_TEST_RECIPIENTS`，仅供试通脚本使用） | 待定 |
| 服务额度 | SendCloud 每小时/每日发送上限、退信与投诉策略 | 待定 |
| 发信域名认证 | 正式环境是否需要自定义域名 + SPF/DKIM（当前用默认发信域名） | 待定 |

已提供（非敏感）：服务商 SendCloud；`SMTP_HOST=smtp.sendcloud.net`；`SMTP_PORT=587`；`SMTP_SECURITY=starttls`；`SMTP_FROM_ADDRESS=noreply@udzubk.sendcloud.org`；`SMTP_FROM_NAME=本科生科研规划平台`。

## 3. 记录表

### 3.1 11-14：选型与连接/TLS/认证测试（已完成）

复跑：`cd backend` 后 `python ..\tmp\smtp_probe.py`（临时脚本，验证后删除；相同步骤可用任意 SMTP 客户端执行）。

| 项目 | 结果 |
|---|---|
| 服务商与端点 | SendCloud：`smtp.sendcloud.net:587`（STARTTLS）；banner：`SendCloud ... ESMTP Service Ready` |
| EHLO 特性 | `8BITMIME / CHUNKING / PIPELINING / SMTPUTF8 / STARTTLS / AUTH PLAIN LOGIN` |
| TLS | `STARTTLS 220`，协商结果 **TLSv1.3 / TLS_AES_128_GCM_SHA256**（证书校验开启） |
| 认证 | `AUTH PLAIN/LOGIN` → **235 Authentication successful** |
| 连通性 | `NOOP 250`，`QUIT 221`；总耗时远低于 10 秒总期限 |
| 未完成 | 尚未从目标服务器（PAI-DSW）发起，本次为本机网络 |

### 3.2 11-15：真实收发（一类已完成、一类待补）

| 收件域名 | 服务接受（SMTP） | 实际收件 | 主题/正文正确 | 证据 |
|---|---|---|---|---|
| `@stu.pku.edu.cn` | ✅ `send_message` 返回 `refused={}`；平台接口 `POST /api/auth/email-code` → **200 OK**（记为已受理） | ✅ 目视确认（2026-11-14，用户确认“已收到”） | ✅ 主题“科研规划平台登录验证码”，正文三段与契约 A.3.4 一致 | 本记录 + `auth_email_codes.status=active` |
| `@pku.edu.cn` | ⏳ 待补（暂无该域名测试邮箱） | ⏳ 待补 | — | — |

> “服务接受”与“实际收件”分别记录：本次两列均已获得；`refused={}` 仅代表服务器接受到投递请求。

### 3.3 平台验证码端到端（真实邮件，已完成）

| 步骤 | 结果 |
|---|---|
| `POST /api/auth/email-code` | 200，`data.retry_after_seconds=60`；验证码状态 `sending → active`，`expires_at=+300s`、`send_deadline_at=+10s` |
| 同邮箱即时重发 | 429“请求过于频繁，请稍后重试”，`retry_after_seconds=56`（60 秒冷却） |
| `POST /api/auth/login`（真实邮件中的 6 位码） | 200；`user.id` 为 UUID，`display_name=北大用户2938`（本地部分后 4 位） |
| `Set-Cookie` | `pku_auth`（值不记录）；属性 `HttpOnly; Max-Age=86400; Path=/api; SameSite=lax`（本地 `Secure=false`） |
| `expires_at` | `2026-11-15T14:19:21Z`（= 签发 + 24 小时，未续期） |
| `GET /api/auth/me` | 200，`expires_at` 不变（不续期） |
| `POST /api/auth/logout` | 200；`Set-Cookie` 清除：`Max-Age=0; Path=/api; HttpOnly; SameSite=lax` |
| 旧凭证重放 `/me` | 401“登录已失效，请重新登录” |

## 4. 已就绪的代码侧内容（不依赖选型）

- SMTP 客户端：标准库 `smtplib`，显式 `SMTP_SECURITY=starttls|ssl` 并启用证书校验，`SMTP_TOTAL_TIMEOUT_SECONDS`（默认 10 秒）是整个尝试（连接 + TLS + 认证 + 服务端接受）的总期限，由事件循环侧 `wait_for` 强制执行；不自动重试；
- 邮件模板：主题“科研规划平台登录验证码”，正文为契约附录 A.3.4 的三行文本；
- 失败语义：明确失败/总期限超时 → 新旧验证码均不可用、保留计数与冷却、返回 503“验证码发送失败，请稍后重试”；SMTP 已接受但数据库激活失败 → 503“服务暂时不可用，请稍后重试”；
- 不记录敏感信息：日志只出现脱敏邮箱（`a***@stu.pku.edu.cn`），不出现验证码、凭据、完整邮箱；异常只记录异常类型；
- 配置就绪检查：启动日志标识 SMTP 配置是否完整；不完整时发送接口在正式受理前返回 503，**不扣额度、不作废现有码**；
- 隔离开发模式：`AUTH_MAIL_MODE=console` 只在隔离开发/测试环境使用（验证码不下发，仅供自动化测试读取），启动日志会明确告警。

## 5. 复跑步骤（当前配置已可直接复跑）

1. 确认本机 `backend/.env`（不入库）已配置：`AUTH_MAIL_MODE=smtp`、`SMTP_HOST`、`SMTP_PORT`、`SMTP_SECURITY`、`SMTP_USERNAME`、`SMTP_PASSWORD`、`SMTP_FROM_ADDRESS`、`SMTP_FROM_NAME`，以及仅给试通脚本用的 `SMTP_TEST_RECIPIENTS`（应用不读该变量）；
2. 确认配置就绪（不打印秘密）：

   ```bash
   cd backend
   python -c "from app.routers.auth import describe_auth_readiness as d; print(*d(), sep='\n')"
   ```

3. 以真实邮件模式启动并请求发送（`--no-proxy-headers` 为部署约定）：

   ```bash
   cd backend
   python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers
   ```

   ```bash
   curl -s -H 'Origin: <白名单内入口>' -H 'Content-Type: application/json' \
        -d '{"email":"<测试邮箱>"}' http://127.0.0.1:8000/api/auth/email-code
   ```

   - 返回 200 只代表“服务已接受投递”，必须在 §3.2 单独记录实际收件；
   - 返回 503 时记录返回文案与 `data.retry_after_seconds`，并核对发送额度/冷却是否已被消耗（已受理的失败也计数）；
4. 收到邮件后用其中的 6 位码完成一次登录，确认 `Set-Cookie: pku_auth=...; HttpOnly; Path=/api; SameSite=lax` 与 `/api/auth/me` 正常；
5. 把结果填入 §3，同时更新本文档“当前结论”。

## 6. 服务商限制与待确认项

| 项 | 影响 | 状态 |
|---|---|---|
| 发件地址必须在已认证发信域名下 | 需要 `noreply@udzubk.sendcloud.org` 这类完整地址；只写域名会被服务端拒绝 | 已确认并修正 |
| 发送频率/日额度 | 若低于“每小时 5 次/邮箱”，会与契约参数冲突，需反馈 T1 | 待从控制台核实 |
| `@pku.edu.cn` 可达性 | 校园域名收信策略（白名单/垃圾箱）可能影响演示；需专门验证 | 待补测试邮箱 |
| 退信与投诉处理 | 影响发信域名信誉，需保留退信渠道 | 待定 |

