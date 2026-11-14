# 后端认证实现与交付说明（P3-B1）

> 状态：草案（2026-11-14 实现完成，待人工评审）；契约权威来源 `docs/spec/phase3/auth_contract.md`（T1 定稿）。
> 判定：`docs/process/phase3/acceptance.md` 的 A2/A3/A5/A8/A9 当前**尚不存在于仓库**（`docs/process/phase3/` 目录为空），正式验收判据由 Q1 在 T1 契约确认后补齐，本文只给可复跑的验证证据。

## 1. 交付清单

| 文件 | 变更 | 内容 |
|---|---|---|
| `backend/migrations/versions/20261114_0002_auth.py` | 新增 | 认证 5 张表 + `sessions.user_id` 及其索引/约束 |
| `backend/app/db/models.py` | 修改 | `User` / `AuthSession` / `AuthEmailCode` / `AuthEmailState` / `AuthRateCounter`；`ChatSession.user_id` |
| `backend/app/routers/auth.py` | 新增 | 四个认证接口、SMTP 客户端、验证码/限流事务、身份入口、清理、配置就绪检查 |
| `backend/app/core/config.py` | 修改 | `AUTH_*` / `SMTP_*` 配置（默认值取契约附录 A.1.1） |
| `backend/app/core/errors.py` | 修改 | `ApiError`（支持 `data.retry_after_seconds` 与 `Retry-After`）、多余字段 422 中文原因、认证路径 `Cache-Control: no-store` |
| `backend/app/main.py` | 修改 | 注册认证路由；启动时记录认证配置就绪情况 |
| `backend/app/db/maintenance.py` | 修改 | 维护周期内追加认证数据清理；`python -m app.db.maintenance` 手工清理 |
| `backend/.env.example` | 修改 | 认证/邮件配置示例（只有占位值） |
| `backend/tests/test_auth.py` | 新增 | 35 条认证行为/并发/清理测试 |
| `docs/spec/api.md` | 修改 | §4 由“本期不实现”改为认证接口契约摘要 |
| `docs/spec/backend_architecture.md` | 修改 | 追加 §8 认证模块 |
| `docs/spec/phase3/smtp_trial_record.md` | 新增 | 邮件服务选型与试通记录（SendCloud 连接/认证/TLS 已通过；`@stu.pku.edu.cn` 已完成服务接受 + 实际收件；`@pku.edu.cn` 待补） |

未改动：`chat.py`、`mentors.py`、`review.py` 的鉴权逻辑（B2 接线）；前端。

## 2. 数据模型与迁移

新增表（权威定义见契约附录 A.4.1，此处为落地对照）：

- `users(id UUID PK, email TEXT UNIQUE, display_name TEXT, email_verified_at, created_at, updated_at)`
  - `CHECK email = lower(btrim(email))`：库内只允许规范化值，大小写/空白差异不会建出两个账号；
- `auth_sessions(id UUID PK, user_id FK users ON DELETE RESTRICT, token_hash TEXT UNIQUE, created_at, expires_at, revoked_at)` + `expires_at`/`user_id` 索引；
- `auth_email_codes(id UUID PK, email, code_hash, purpose='login', status, failed_attempts ≥ 0, created_at, expires_at, send_deadline_at)` + `(email, created_at)`、`expires_at`、`(status, send_deadline_at)` 索引；
- `auth_email_states(email TEXT PK, last_accepted_at, latest_code_id FK auth_email_codes ON DELETE SET NULL)`；
- `auth_rate_counters(scope ∈ {email_send, ip_send}, subject_key, window_start, count ≥ 0)`，复合主键 + `window_start` 索引。

业务归属（B1 只做迁移，写入与校验由 B2 负责）：

- `sessions` 增加可空 `user_id UUID FK users(id) ON DELETE RESTRICT` 与 `idx_sessions_user`；历史匿名对话保持 `NULL`，不可被认领；
- 沿用 `mentors.created_by TEXT` 与 `review_records.reviewer TEXT`，新记录由 B2 写 `user:<UUID>`，旧 `anonymous` / `seed` 原样保留（本迁移不改这两列、不改任何既有数据）。

## 3. 迁移、回退与服务器更新

### 3.1 迁移

```bash
cd backend
python -m alembic upgrade head      # 20261101_0001 -> 20261114_0002
python -m alembic current           # 期望 20261114_0002 (head)
```

测试库由 `tests/conftest.py` 自动建库并升级到 head；`mentor_db_test` 若已存在旧结构，需先手工 `DROP DATABASE`（本次新增约束名有修正，见 §7.3）。

### 3.2 回退

```bash
cd backend
python -m alembic downgrade 20261101_0001
```

回退会删除 `sessions.user_id` 与 5 张认证表（含全部登录记录与验证码），**不影响**导师、审核记录与对话正文。回退后旧版应用即可启动，但**必须同时知悉**：旧版应用没有强制认证，`/api/chat`、`POST /api/mentors`、`/api/review/**` 会回到公开/单凭证语义，公开写入不得因此启用。

### 3.3 服务器更新步骤（沿用既有部署流程）

1. 先备份：`pg_dump -Fc mentor_db > backup_$(date +%F_%H%M).dump`（本次迁移只增表、加可空列，不删数据）；
2. 拉取代码、安装依赖（本次未新增第三方包，仍为 `fastapi` + `SQLAlchemy[asyncio]` + `asyncpg` + `pgvector`，SMTP 用标准库 `smtplib`）；
3. 写入邮件与登录态环境配置（`.env`，不入库，见 §4）；
4. `alembic upgrade head`；
5. 重启 `uvicorn`，**必须带 `--no-proxy-headers`**（来源 IP 直接取连接对端；否则 `X-Forwarded-For` 可被伪造绕过 IP 额度）；
6. 冒烟：`curl -s -H 'Origin: <允许来源>' -H 'Content-Type: application/json' -d '{"email":"<测试邮箱>"}' http://127.0.0.1:8000/api/auth/email-code`；
7. 本次运行版本：`APP_VERSION` 未改动（`0.1.0`），迁移版本 `20261114_0002`；前端需与 `docs/spec/api.md` §4 对齐后由 P3-F2 一并更新。

## 4. 配置

全部从环境变量读取；`.env.example` 只有占位值，真实值只放本机 `.env`（已被 `.gitignore` 忽略）。

| 变量 | 默认 | 说明 / 关闭的能力 |
|---|---|---|
| `AUTH_SESSION_TTL_SECONDS` | 86400 | 固定到期，不续期 |
| `AUTH_CODE_TTL_SECONDS` | 300 | 验证码 5 分钟有效 |
| `AUTH_CODE_MAX_FAILURES` | 5 | 第 5 次错误后作废 |
| `AUTH_CODE_RESEND_SECONDS` | 60 | 同邮箱重发冷却 |
| `AUTH_CODE_EMAIL_PER_HOUR` | 5 | 固定整点小时窗口 |
| `AUTH_CODE_IP_PER_HOUR` | 100 | 固定整点小时窗口（隧道/代理下多人共享） |
| `AUTH_COOKIE_NAME` | `pku_auth` | 缺失 → 认证与受保护接口 503 |
| `AUTH_COOKIE_SECURE` | `false` | 本地/SSH 隧道 false；公开 HTTPS 必须 true |
| `AUTH_ALLOWED_ORIGINS` | 空 | 逗号分隔的完整 `scheme://host:port`；缺失/含 `*`/`null`/非法项 → 503 |
| `AUTH_CODE_HMAC_KEY` | 空 | ≥32 字节；缺失 → 发送与验证码登录 503 |
| `AUTH_RATE_HMAC_KEY` | 空 | ≥32 字节；缺失 → 发送 503 |
| `AUTH_PRUNE_INTERVAL_SECONDS` | 3600 | 接入既有维护周期；≤0 关闭周期清理 |
| `AUTH_MAIL_MODE` | `smtp` | 运行环境必须 `smtp`；`console` 仅限隔离开发环境 |
| `SMTP_HOST` / `SMTP_PORT` / `SMTP_FROM_ADDRESS` | 空 / 587 / 空 | SMTP 未就绪时发送返回 503，且正式受理前拒绝（不扣额度、不作废旧码） |
| `SMTP_USERNAME` / `SMTP_PASSWORD` | 空 | 需要认证时成对配置；只放环境变量 |
| `SMTP_FROM_NAME` | 本科生科研规划平台 | 发件人显示名 |
| `SMTP_SECURITY` | 空 | 显式 `starttls` / `ssl`，启用证书校验，不回退明文 |
| `SMTP_TOTAL_TIMEOUT_SECONDS` | 10 | 覆盖连接、TLS、认证与服务端接受的总期限；不自动重试 |
| `ADMIN_TOKEN` | 空 | 沿用既有配置；审核由 B2 接线后按双凭证判断 |

要点：

- 两枚 HMAC key 必须跨重启稳定：换 `AUTH_CODE_HMAC_KEY` 会使未用验证码全部失效，换 `AUTH_RATE_HMAC_KEY` 会改变计数键（不能用作绕过额度的手段），均属受控维护并须记录；
- 启动日志会打印不含秘密的就绪情况（缺哪项、关闭哪项能力），不打印任何 key/邮箱/验证码；
- 本机开发配置（`.env`，不入库）现为 **`AUTH_MAIL_MODE=smtp`**（SendCloud：`smtp.sendcloud.net:587`、`starttls`、发件地址 `noreply@udzubk.sendcloud.org`）+ 随机生成的 43 字符两枚 HMAC key + 四个来源入口；自动化测试在用例内强制 `console` 模式，不会发出真实邮件；试通记录见 `docs/spec/phase3/smtp_trial_record.md`。

## 5. 接口实现要点

严格形状、状态码与中文文案见 `docs/spec/api.md` §4 与契约 §3。实现层面的关键点：

- **错误优先级**：来源校验（403/配置缺失 503）→ 能力就绪（503）→ 输入语义校验（400）→ 限流（429）→ 业务；结构错误由框架先给 422（多余字段提示“不支持的字段：x”）；
- **登录**：验证码消费、建号/取号（`INSERT ... ON CONFLICT DO NOTHING` + `SELECT FOR UPDATE`）、撤销本浏览器旧凭证、签发新记录在同一事务；失败回滚后仍有效且未被消费的码可重试；
- **`/me`**：不续期、不重发 Cookie；普通 401 **不下发**清除 Cookie 的 `Set-Cookie`（防止迟到的旧 401 删掉新登录）；
- **退出**：幂等；无 Cookie / 凭证无效 / 过期 / 已撤销 → 200 + 清 Cookie；数据库不可用 → 503，不清 Cookie、不报告成功；
- **凭证**：`secrets.token_urlsafe(32)` 原值只进 HttpOnly Cookie，库内只存 SHA-256；日志只出现脱敏邮箱（`a***@stu.pku.edu.cn`），不出现验证码、凭证或完整邮箱；
- **验证码**：`secrets.randbelow(1_000_000)` 补零 6 位；HMAC 输入含用途、邮箱长度前缀、记录 ID；与本邮箱未过期历史码做 HMAC 比对后重抽，避免旧邮件数字重新生效；
- **响应头**：认证路径的 200/4xx/5xx 一律 `Cache-Control: no-store`；429 另带 `Retry-After`（与正文 `retry_after_seconds` 一致）。

## 6. 并发、失败恢复与清理

- **锁顺序**：`IP 计数行 → 邮箱协调行 → 邮箱计数行 → 最新验证码行`（登录只锁后两者）；等待锁期间跨越小时边界则按新华窗重取计数（最多重试 3 次）；
- **同码并发**：后到请求只会看到 `consumed`，返回 400，不会复用前一次结果再签发凭证；
- **并发首次建号**：唯一约束 + `ON CONFLICT DO NOTHING` + `FOR UPDATE`，只产生一个账号；冲突后同一事务内继续，不重复建号；
- **SMTP 明确失败/总期限超时**：新码 `failed`、在该事务后作废旧 active 码，保留计数与冷却，返回 503（等待秒数已知时作为 `data.retry_after_seconds`）；
- **SMTP 已接受但激活失败**：码保持不可用，返回 503“服务暂时不可用，请稍后重试”（邮件可能已送达，不宣称回滚）；
- **重启**：不清理有效验证码与计数；维护任务启动即把超过 `send_deadline_at` 的遗留 `sending` 置 `failed`，不补激活；
- **清理**（`prune_auth_records`）：过期验证码/登录记录在 `expires_at` 超过 24 小时后删除（先清 `latest_code_id` 引用）；计数窗口结束后 1 小时以上删除；邮箱协调行 24 小时无受理且无可用码删除；不删除用户、导师、审核记录与对话正文；
- **运行方式**：自动接入既有维护周期（`start_cleanup_task`，创建后立即执行一次）；手工执行 `python -m app.db.maintenance`。

## 7. 测试

### 7.1 命令与结果

```bash
cd backend
python -m pytest tests -q --no-header -p no:cacheprovider
# 132 passed in 8.63s      （2026-11-14，本地开发库 127.0.0.1:55434 / mentor_db_test）
# 132 passed in 7.36s      （同日复跑：.env 已切为 AUTH_MAIL_MODE=smtp，用例内仍强制 console、不发真实邮件）

python -m pytest tests/test_auth.py -q --no-header -p no:cacheprovider
# 35 passed in 2.47s
```

### 7.2 覆盖矩阵（`backend/tests/test_auth.py`）

| 契约场景 | 用例 |
|---|---|
| V01 两类邮箱、大小写/空白、伪造后缀、多 `@`、前导零 | `test_email_code_normalizes_address_and_returns_wait`、`test_email_code_rejects_invalid_addresses`、`test_leading_zero_code_is_preserved` |
| V02 过期即失效 | `test_expired_code_is_rejected` |
| V03 输错 4 次再正确 / 第 5 次作废 / 错误计数已提交 | `test_wrong_code_counts_and_invalidates_after_limit`、`test_code_format_error_does_not_consume_attempts` |
| V04 冷却、邮箱/小时与 IP/小时额度、等待秒数 | `test_resend_cooling_blocks_and_reports_wait`、`test_hourly_email_quota_is_fixed_window`、`test_ip_quota_shared_by_source` |
| V05 重发后旧码失效、新码不撞旧值 | `test_resend_invalidates_previous_code` |
| V06 SMTP 失败 | `test_smtp_failure_invalidates_codes_and_reports_503` |
| V08 同码并发、并发建号 | `test_concurrent_same_code_succeeds_at_most_once`、`test_concurrent_first_login_creates_single_user` |
| V10 固定 24 小时期限、凭证与对话 ID 分离 | `test_login_creates_user_sets_cookie_and_me_returns_identity`（`/me` 不续期、`token_hash` 与 Cookie 不同、`auth_sessions` 与 `sessions` 分离） |
| V11 撤销与重放、重复退出 | `test_logout_revokes_session_and_rejects_replay`、`test_expired_session_is_not_accepted` |
| V12/V19 401 不清 Cookie、来源校验 | `test_me_without_or_with_unknown_cookie_is_401`、`test_untrusted_or_missing_origin_is_rejected` |
| V18 缺配置按能力关闭 | `test_missing_origin_config_disables_auth`、`test_missing_code_key_blocks_send_and_login_but_keeps_sessions` |
| V21 清理规则 | `test_prune_keeps_valid_records_only`、`test_prune_marks_stale_sending_codes_failed` |
| 迁移覆盖 T1 模型 | `test_auth_migration_creates_tables_and_user_ownership` |
| B2 身份入口 | `test_identity_entry_points_for_b2` |

缩短等待的做法：用例通过 `monkeypatch` 调整冷却/额度阈值、直接改写 `expires_at`、隔离 `console` 邮件模式；不等待 24 小时，也不做真实发信。

### 7.3 过程中修掉的问题（留档）

1. Alembic `op.create_table` 会把 `CheckConstraint(name=...)` 交给 `ck_%(table_name)s_%(constraint_name)s` 约定再前缀一次，导致 `ck_auth_email_codes_ck_auth_email_codes_...` 双前缀、与 ORM 不一致 → 迁移改为只给短名（`status_allowed` 等），重建迁移后与 `Base.metadata` 一致；
2. 初版在 `lifespan` 中新增认证清理调用，使原本“不依赖数据库”的 `test_health.py` / `test_static_mount.py` 用例在启动时建连接池并报 `Event loop is closed` → 认证清理改由维护任务创建后立即执行一次，`lifespan` 不再新增数据库访问，两文件恢复通过。

## 8. 接口实测（真实 uvicorn 进程）

```bash
cd backend
python -m uvicorn app.main:app --host 127.0.0.1 --port 8014 --no-proxy-headers
# 另一终端（Origin 取白名单内入口）：
curl -s -o /dev/null -w '%{http_code}\n' -H 'Origin: http://localhost:8000' -H 'Content-Type: application/json' -d '{"email":"a@example.com"}' http://127.0.0.1:8014/api/auth/email-code   # 400 请输入有效的北大邮箱
curl -s -H 'Origin: http://localhost:8000' -H 'Content-Type: application/json' -d '{"email":"<新邮箱>@stu.pku.edu.cn"}' http://127.0.0.1:8014/api/auth/email-code                                # 200 data.retry_after_seconds=60
curl -s -H 'Origin: http://localhost:8000' -H 'Content-Type: application/json' -d '{"email":"<新邮箱>@stu.pku.edu.cn","code":"12"}' http://127.0.0.1:8014/api/auth/login                    # 400 验证码须为6位数字
curl -s -H 'Origin: http://localhost:8000' -H 'Content-Type: application/json' -d '{"email":"<新邮箱>@stu.pku.edu.cn","code":"000000"}' http://127.0.0.1:8014/api/auth/login                # 400 验证码错误或已失效
curl -s -H 'Origin: http://localhost:8000' -H 'Content-Type: application/json' -d '{"email":"<新邮箱>@stu.pku.edu.cn","code":"000000","role":"admin"}' http://127.0.0.1:8014/api/auth/login  # 422 不支持的字段：role
curl -s http://127.0.0.1:8014/api/auth/me                                                                  # 401 登录已失效，请重新登录
curl -s -X POST -H 'Origin: http://localhost:8000' http://127.0.0.1:8014/api/auth/logout                    # 200 + Set-Cookie: pku_auth=""; Max-Age=0; Path=/api; HttpOnly; SameSite=lax
curl -s -X POST -H 'Content-Type: application/json' -d '{"email":"<邮箱>"}' http://127.0.0.1:8014/api/auth/email-code   # 403 请求来源不受信任
```

实测结论（2026-11-14，本机）：9 个用例全部符合契约；成功响应均带 `Cache-Control: no-store`；未登录 `/me` 的 401 **不带** `Set-Cookie`；退出响应 Cookie 清除属性为 `Max-Age=0; Path=/api; HttpOnly; SameSite=lax`。

### 8.1 真实邮件链路（SendCloud，2026-11-14）

| 步骤 | 结果 |
|---|---|
| SMTP 连接 / STARTTLS / AUTH | `220` → `STARTTLS 220`（TLSv1.3 / `TLS_AES_128_GCM_SHA256`）→ `AUTH 235` → `NOOP 250` |
| 直连发送（绕过接口域名限制的传输验证） | `send_message` 返回 `refused={}`（服务已接受投递） |
| `POST /api/auth/email-code`（`@stu.pku.edu.cn`） | `200 OK`；验证码 `sending → active`；同邮箱即时重发 `429`，`retry_after_seconds=56` |
| 实际收件 | 已确认收到主题为“科研规划平台登录验证码”的邮件（与契约 A.3.4 正文一致） |
| 真实验证码登录 | `200`；`display_name=北大用户2938`；Cookie `pku_auth`：`HttpOnly; Max-Age=86400; Path=/api; SameSite=lax`；`expires_at=2026-11-15T14:19:21Z`（= 14:19:21 + 24h） |
| `/me` → 退出 → 重放 | `200`（`expires_at` 不变）→ `200` + 清除 Cookie（`Max-Age=0`）→ 旧凭证 `401` |
| 待补 | `@pku.edu.cn` 测试邮箱（暂无可用地址）；从服务器发起的连接测试 |

完整记录：`docs/spec/phase3/smtp_trial_record.md`。

## 9. 交接

### 9.1 交 B2（业务归属与权限）

- 迁移已包含 `sessions.user_id` 与 `created_by`/`reviewer` 的字符串口径，B2 **无需再为同一模型写迁移**；
- 直接复用：`Depends(require_identity)`（无有效登录 401）、`Depends(optional_identity)`（公开接口区分游客）、`actor_key(identity)` → `"user:<UUID>"`；
- `resolve_identity()` 的 503 语义仅在“配置缺失/数据库不可用”时出现；403/410 与归属判断由 B2 按契约 §4.2 实现，注意“先认证、再归属、再处理自己的有效期”；
- 审核双凭证：审核先 `require_identity`（401），再来源校验，再 `ADMIN_TOKEN` 常量时间比较（403），本人限制先于幂等返回。

### 9.2 交 P3-F2（前端联调）

- 接口与错误形状：`docs/spec/api.md` §4；前端 `ApiError` 需保留 `data.retry_after_seconds`；
- Cookie：`Path=/api`、`HttpOnly`、`SameSite=Lax`、不设 `Domain`；前端 `fetch` 用 `credentials: 'same-origin'`，不读/不写 Cookie；
- 调试时请求必须带白名单内的 `Origin`；生产/隧道入口变化需同步 `AUTH_ALLOWED_ORIGINS`；
- 普通 401 不清 Cookie：前端只清自身状态，只有明确退出才调 `/api/auth/logout`。

### 9.3 交 Q1（验收）

- 可复跑验证见 §7（`pytest`）与 §8（真实进程 curl）；数据库证据：`SELECT count(*) FROM users|auth_sessions|auth_email_codes|auth_rate_counters`；
- 真实邮件链路：`@stu.pku.edu.cn` 已通过服务接受 + 实际收件 + 真实验证码登录；`@pku.edu.cn` 仍缺测试邮箱（需补一类域名）；**不得**以 `console` 模式的结果冒充交付证据；
- `docs/process/phase3/acceptance.md` 缺失，A2/A3/A5/A8/A9 判据待 Q1 补齐后据此正式判定。

## 10. 已知限制 / 待办

1. 真实邮件：SendCloud 已选定并完成连接/认证与 `@stu.pku.edu.cn` 收发；**`@pku.edu.cn` 一类域名待补测试邮箱**，且尚未从服务器（PAI-DSW）发起连接测试；
2. 前端尚未接线（P3-F2）；`chat`/`mentors`/`review` 尚未强制登录（B2）；
3. 部署形态假设单进程 uvicorn；多进程时计数与锁仍由 PostgreSQL 保证，但 `--no-proxy-headers` 与来源白名单必须在每个进程一致；
4. 登录接口未设独立小时配额（按契约 A.3.3 由“每码 5 次错误上限 + 发送限流”保护），一般无效请求流量防护按实际访问量评估；
5. 管理员凭证（`ADMIN_TOKEN`）能力未在本任务启用，仅在启动日志中标识就绪状态。
