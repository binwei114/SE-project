# 第三阶段分支合并记录

> 性质：过程记录，**只增不改**；按 PR 分节追加，每节记录该 PR 合并时的审查结论、
> 测试证据、合并前更新、遗留事项与未覆盖声明。本文件（§1）随 PR #88 合并建立。
> 判定与署名：审查测试负责人（温昊麟），日期以签字为准。
> 依据的验收口径：`docs/process/phase3/acceptance.md`（A1–A10）；本文不复制其内容，只记录合并事实。
> 入库口径（2026-11-16 定）：合并测试证据以本记录入库；审查/测试详细草稿属临时文档，不入库。
> 全记录脱敏：不含验证码、凭证原值、完整邮箱、个人测试邮箱地址。

## §1 PR #88 B1 后端认证（feature/P3-B1 → main）

### 1.1 基本信息

- 范围：16 文件、+3395/−18——认证路由 `backend/app/routers/auth.py`（四接口、SMTP 客户端、
  验证码/限流事务、B2 身份入口、清理、配置就绪检查）、迁移 `20261114_0002_auth.py`
  （认证 5 表 + `sessions.user_id`）、models/config/errors/maintenance、`.env.example`、
  `tests/test_auth.py`（35 用例）、`docs/spec/api.md` §4（未冻结范围）、
  `backend_architecture.md` §8、`docs/spec/phase3/` 三份新文档（交付说明、SMTP 试通记录、P3-B1.skill）、
  `docs/README.md` 索引。
- 被审版本：`7786b0a`（基点差处理：#86/#87 合并后 main 合入分支并推送，gh 复核 MERGEABLE/CLEAN）。
- 合并提交：`851b8e1`（2026-11-15，merge commit；message `feat: P3-B1 后端认证（北大邮箱验证码登录）`）。
- 审查方式：以 `docs/spec/phase3/auth_contract.md`（T1 定稿）为权威契约逐条对齐（code-review 五车道：
  代码 × 附录 A 十六项、api.md 一致性、文档对应性、安全红线）+ 合并门槛测试（G1–G4）+
  合并后 main 冒烟（S1–S2）。
- 审查画像：仓库根 `REVIEW.md`（阶段三安全红线已应用）。

### 1.2 审查结论（APPROVE_WITH_COMMENTS，Q1）

- 代码 × 契约附录 A（R1–R16）全部 PASS：邮箱规范化与唯一键、锁序（IP 计数→邮箱协调行→
  邮箱计数→最新码）、超限拒绝不增计数不废旧码、跨窗口重取、失败语义（新码 failed +
  旧 active 一并 invalidated）、迟到成功不虚称、退出 U05（撤销失败 503 不清 Cookie）、
  受理即废旧码、短事务/数据库时钟、并发建号、固定 24h 不续期、凭据只存摘要、清理顺序
  （先置 `latest_code_id` 空再删）、B2 身份入口（DB 故障 503 非游客）、分能力 503。
- api.md 一致性（D1/D3/D4）与文档对应性（E1–E6）PASS；记录项：api.md §0"失败 `data` 为空"
  无认证例外表述（§0 属冻结范围）→ 归 A1 升版包处理（已随 2026-11-16 升版 v1.3 关闭）。
- 安全红线全 PASS：密钥/Token/验证码不入库不入日志（库内只存 SHA-256/HMAC 摘要、
  日志只现脱敏邮箱）；console 模式仅测试路径 + 启动告警；客户端自报 role/多余字段 422；
  无半成品受保护接口外泄。
- 三条 WARNING（均不阻塞，"理论缺口、实际不可达"级防御纵深建议，归合并后 fix 批次或 B2）：
  ① `_draw_code` 20 次重抽后回退随机，与"不与未到期旧码碰撞"存在理论缺口（概率 ~10⁻¹⁰⁰，不可达）；
  ② `activate_send` 条件更新未显式判 `send_deadline_at`（总期限由 `wait_for` + 清理任务双防线保证）；
  ③ `SMTP_PORT` 非法值在 import 期即崩溃，而非按能力 503。

### 1.3 合并门槛测试证据（Q1 复跑，2026-11-15）

| 项 | 结果 |
|---|---|
| G1 全量 pytest | **132 passed, 0 failed, 0 skipped**（test_auth.py 单独 35 passed；真实 PostgreSQL + 真实事务，邮件 console 模式） |
| G2 配置就绪自检 | 认证四能力就绪；仅 2 条预期提示（console 模式声明、ADMIN_TOKEN 待 B2） |
| G3 四接口 HTTP 冒烟 | email-code 200（`retry_after_seconds=60`）→ login 200 发 `pku_auth` Cookie → me 200 → logout 200 清 Cookie；无/非法 Origin 均 403；显示名符合 U14 |
| G4 基点差 | main 合入分支无冲突并推送；gh 复核 mergeable=MERGEABLE、mergeStateStatus=CLEAN |

环境：WSL PostgreSQL 18.6 + pgvector 0.8.1（门槛测试）；`EMBEDDING_PROVIDER=mock`；
测试密钥进程内随机生成不落盘；响应留证均脱敏。

### 1.4 合并后 main 冒烟（S1–S2，2026-11-15，合并后 1 小时内）

- S1：Docker 容器（pgvector/pgvector:pg16，0.0.0.0:55433）新建干净冒烟库，
  main 代码迁移 `20261101_0001 → 20261114_0002` 至 head 成功；库内 11 表（含认证 5 表）+
  vector 扩展 + `sessions.user_id` 可空。
- S2：四接口闭环在 main 上重跑，结果与 G3 一致；独立回读冒烟库核对一致
  （用户已建号、验证码 consumed、登录记录 revoked、限流计数 2 行）。

### 1.5 遗留事项（记录在此，后续跟踪）

| # | 事项 | 后续方向 |
|---|---|---|
| L1 | 10 项测试覆盖缺口（边界等值、并发发送受理、总期限超时/迟到成功注入、双设备、缺限流 key/SMTP 配置用例等） | 不阻塞合并；归 11/17 起验收阶段按 acceptance.md 分工补用例、Q1 复验 |
| L2 | 缺 `@pku.edu.cn` 后缀测试邮箱 | 11/17 验收前解决（A2 两类真实收件留证、V01 双域名对照前置） |
| L3 | A2 真实收件留证 | SendCloud 已在 `smtp_trial_record.md` 记录 `@stu.pku.edu.cn` 双证；`@pku.edu.cn` 与目标环境连接待补 |
| L4 | §1.2 三条 WARNING | 归合并后 fix 批次或 B2 一并处理 |
| L5 | A1 升版包（api.md v1.3、database_schema.md 上移升 v1.1、整体模型上移升 v1.2、本记录建立） | 2026-11-16 随本记录所在升版包落实 |

### 1.6 未覆盖声明

B2 业务接线（对话归属、提交身份、审核双凭证与本人限制）、F1/F2 前端登录与协调、
真实 LLM/向量链路、目标机实机证据，均不在本 PR 范围，由对应任务负责。
**合并 ≠ 验收**：正式判定以 `docs/process/phase3/acceptance.md` 的执行记录为准；
A2 真实邮件留证依赖目标环境，未作为本 PR 合并门槛。

---

## §2 PR #91 B2 业务鉴权接入（feature/P3-B2 → main）

> 本节内容出自 Q1 工作区草稿 `docs/tmp/phase3/branch-merge-record-additions-draft.md`（2026-11-18 入库），
> 按合并时间序补录（#91 先于 #90 合并）。

### 2.1 基本信息

- 范围：15 文件、+968/−182（含 Q1 代拟升版提交）——`dependencies.require_trusted_origin`
  （业务 POST 来源校验，白名单缺失 503 不降级）、`chat.py`/`mentors.py`/`review.py` 鉴权接线
  （401→403→429 顺序）、`conversation.py` 归属校验（新增 `SessionForbidden`，先归属再 TTL）、
  `mentor_repository.py` 提交者与本人限制（先于幂等返回）、`.env.example` 注释、
  `tests/test_authz_business.py`（14 用例）+ `test_chat_api`/`test_mentors`/`test_mentor_integration`
  登录基座改造、`docs/spec/api.md` §0–§4 更新并升 **v1.4**、新增升版记录
  `2026-11-18-api-md-v1.4-b2-wiring.md`、`docs/README.md` 状态列同步。
- 被审版本：`52a59c3`（Q1 代拟 api.md v1.4 升版提交随 PR 合入；此前 head `9d5ceb6`）。
- 合并提交：`e394584`（2026-11-18，merge commit）。
- 审查方式：以 `docs/spec/phase3/auth_contract.md` 为权威契约逐条对齐（R1–R12）+ api.md 一致性
  （D1–D4）+ 文档对应性（E1–E4）+ 安全红线 + 合并门槛（G1–G4）+ 合并后 main 冒烟（S1–S2）；
  GitHub 留痕：review approve（APPROVE_WITH_COMMENTS）+ 审查评论。
- 关联：issue #80 保持 OPEN（合并≠验收）；升版记录见 §2.2 D2。

### 2.2 审查结论（APPROVE_WITH_COMMENTS，Q1）

- 代码 × 契约（R1–R12）全 PASS：对话先认证（依赖序 401→403→429，缺配置 503 优先于 401）、
  归属先于 TTL（他人/历史匿名 403 即使过期也先 403；不存在/非法 ID 410；`touch_session`
  UPDATE 双重条件）、拒绝无副作用（`get_db_session` 异常 rollback，G3 落库核对）、
  审核执行顺序（Cookie 401 → POST 来源 403 → `ADMIN_TOKEN` 缺失 503 → 凭证常量时间比较 403；
  GET 免检来源；操作者恒取 Cookie 用户）、本人限制在 404 之后、幂等返回之前且只比较
  `user:<UUID>` 规范化标识、提交者与提交审计均为服务端身份（客户端伪造 `created_by`/`role`/
  `status` 无效）、业务 POST 来源校验白名单缺失 503 不降级公开写入、`REVIEW_AUTH_ENABLED`
  代码中不再读取（匿名旁路彻底消除）、身份查询走 B1 独立短事务（V22 前置）、错误文案与契约
  错误表逐字一致、既有 P2 行为回归无弱化、V14–V18/V22 覆盖映射成立。
- api.md 一致性（D1–D4）全 PASS：**D2 冻结流程阻塞项经 Q1 代拟提交 `52a59c3` 关闭**——api.md 升
  v1.4（版本头/冻结范围/变更依据/§7 冻结记录），「审核鉴权（v1.4 起）」「本人限制（v1.4 起）」
  版本归属修正，升版记录只增不改，README 状态列同步；D1 变更内容与代码实际行为逐项一致。
- 文档对应性（E1–E4）：`.env.example` 仅占位值无密钥；B1 交付说明 §9.1 交接清单严格落地；
  PR 描述未含 pytest 计数，以审查评论补记；合并记录本节为合并后追加（草稿随本轮入库）。
- 安全红线 PASS：无密钥/Token 入库（`.env.example` 逐行核对）；console 邮件模式仅测试夹具与
  隔离冒烟脚本；凭证/验证码原值不落日志（B1 脱敏邮箱日志）；客户端自报身份字段无效。
- 非阻塞意见（COMMENTS，gh review 留痕）：① `mentors.py` 中 `require_identity` 同时声明于路由
  `dependencies` 与函数参数（依赖缓存保证一致，无行为影响，可后续清理）；② TEST-GAP：业务
  接口在来源白名单配置缺失时的 503 无专项用例（B1 已覆盖认证接口侧），入验收期/backlog；③
  测试基座确定性本地值（如 `local-test-token`）仅测试代码、非真实凭证，可接受。

### 2.3 合并门槛测试证据（Q1 本机复跑，2026-11-18）

| 项 | 结果 |
|---|---|
| G1 全量 pytest | **152 passed, 0 failed, 0 skipped**，两次复跑一致（干净库 `mentor_db_b2_g1_20261118`，Docker pgvector/pgvector:pg16 0.0.0.0:55433，trust） |
| G2 配置就绪自检 | 本机 `.env` 未配认证项 → 5 项预期提示（来源白名单 / HMAC×2 / 邮件 / `ADMIN_TOKEN` 各按能力 503），措辞与契约 §3.6 一致 |
| G3 独立业务闭环冒烟 | **7 组全过**：游客 chat/submit 401；登录 + 新会话绑定 `user_id`；他人 403 无副作用·历史匿名 403·本人过期 410；伪造 Origin 403；提交者与审计为 `user:<UUID>` 且伪造字段无效；审核双凭证矩阵 + 本人限制先于幂等 + 操作者审计；公开输出无邮箱泄露 |
| G4 mergeable | MERGEABLE / CLEAN（升版提交推送后复核） |

环境：backend venv；G3 为不依赖 pytest 夹具的独立脚本（console 模式 + 确定性密钥 + 显式来源白名单，
与 conftest 基座密钥不同源）；留证脱敏。

### 2.4 合并后 main 冒烟（S1–S2，2026-11-18，合并后 1 小时内）

- S1：干净库 `mentor_db_smoke_b2_20261118` 上 main（`e394584`）迁移 `20261101_0001 → 20261114_0002`
  成功；库内 11 表（业务 5 + 认证 5 + `alembic_version`）。
- S2：G3 七组闭环在 main 上重跑全过（`G3_SMOKE_OK 7 groups`），结果与分支一致。

### 2.5 遗留事项（记录在此，后续跟踪）

| # | 事项 | 后续方向 |
|---|---|---|
| L1 | C2：业务接口来源白名单配置缺失 503 无专项用例（V18 B2 侧 TEST-GAP） | 验收期补用例，Q1 复验 |
| L2 | B1 既有 10 项 TEST-GAP、3 条 WARNING | 沿用 §1 L1/L4，归验收/fix 批次 |
| L3 | 缺 `@pku.edu.cn` 测试邮箱 | A2 前置（沿用 §1 L2），11/17 验收期解决 |
| L4 | C1：`mentors.py` `require_identity` 冗余声明 | 后续清理，不阻塞 |
| L5 | issue #80 维持 OPEN | 合并≠验收；A4/A5/A6 复验排入验收执行期（Q1） |

### 2.6 未覆盖声明

F1/F2 前端（#81/#82）、真实 LLM/向量链路、目标机实机证据不在本 PR 范围，由对应任务负责。
**合并 ≠ 验收**：正式判定以 `docs/process/phase3/acceptance.md` 的执行记录为准。

---

## §3 PR #90 F1 前端登录页（feature/p3-f1-login → main）

### 3.1 基本信息

- 范围：12 文件、+552/−4，纯前端——`/login` 登录页（`LoginView.vue`）、认证调用入口
  `src/auth/`（`email.ts` 邮箱规范化/掩码、`index.ts` 发送与登录、`returnTo.ts` 统一回跳解析器）、
  `request.ts`（`ApiError` 增可选 `data` 携带 `retry_after_seconds`）、样例模式补认证接口、
  顶栏"登录"入口、路由注册、`tests/unit/auth.spec.ts`（14 用例）、`tests/login.spec.ts`（3 用例）。
- 被审版本：`754c99f`（作者提交）+ Q1 补登 `d45f13a`（frontend_architecture.md 升 v0.5 +
  升版记录 + README 状态列同步，冻结件升版流程）。
- 合并提交：`419b226`（2026-11-18，merge commit）；合并基点：main `e394584` × 分支 `d45f13a`，
  gh 复核 MERGEABLE/CLEAN。
- 审查方式：以 `auth_contract.md` §5.1–5.3 为权威逐条对齐（code-review 五车道；
  审查画像 `REVIEW.md` FOUND_AND_USED）+ 合并门槛测试（G1–G4）+ 合并后冒烟（S1–S2）。
- 决策记录（2026-11-18，温昊麟确认四项）：commit `Co-authored-by: Cursor` 尾注接受不处理不注明；
  frontend_architecture.md 由 Q1 起草补登；G3 真实联调为合并门槛；issue #81 归属（汪奕成=Jimmy Wang）无需修改。

### 3.2 审查结论（APPROVE_WITH_COMMENTS，Q1）

- R1–R12 全部 PASS：邮箱规范化（前端严于后端、服务端权威）、调用签名（同源 credentials、
  响应形状二次校验）、改邮箱清理/迟到响应取消（generation + AbortController，全 src 零存储写入）、
  发送成功文案逐字一致/失败不误报、回跳白名单矩阵（`//evil`、`/%2F%2F`、`/login` 循环等 12 例）、
  样例模式互斥不自动降级、身份确认后才导航（换号提示先退出）、无半成品接口外泄、
  错误文案与后端 `MSG_*` 逐字一致、防重复互斥、既有用例零回归、V 编号覆盖（F2 缺口单列）。
- 2 条 WARNING（不阻塞）：PR body 测试计数缺失（已以 PR 评论补记）；frontend_architecture.md
  未随动（已随合并闭环）。
- 红线全 PASS：无密钥入库；凭据不落库/日志/URL/存储（rg 0 命中 + 测试断言）；
  样例模式明示且仅离线；无身份自报。

### 3.3 合并门槛测试证据（Q1 复跑，2026-11-18）

| 项 | 结果 |
|---|---|
| G1 前端全量 | type-check 0 错误；vitest **5 文件 41 用例全过**；playwright e2e **24/24**（新增 login 3 用例 + 既有 21 零回归）；`npm run build` 通过 |
| G2 样例模式冒烟 | 12/12（文案逐字、脱敏、冷却禁用、改邮箱清理、回跳、URL 不含码） |
| G3 真实后端联调（本地 console 邮件） | 17/17 断言：发送 200/429（`retry_after_seconds=60`）/错码 400 文案逐字一致、登录回跳 `/mentors`、`/me` 本人；Set-Cookie 以 curl 独立旁证（`HttpOnly; Max-Age=86400; Path=/api; SameSite=lax`）；游客 `/me` 401 文案一致 |
| G4 基点差 | MERGEABLE / CLEAN（docs 提交推送后重查） |

环境：Win11 / Node 22 / Edge headless（`PW_CHANNEL=msedge`）；Docker pg16+pgvector（55433）
干净库 `mentor_db_f1_g3_20261118`，迁移至 head；测试邮箱均为脱敏别名，console outbox 取码。

### 3.4 合并后 main 冒烟（S1–S2，2026-11-18，合并后 1 小时内）

- git 直连间歇不通，无法 `git pull`；以本地 `--no-commit` 试合并构造与 GitHub 合并提交
  同树工作区（main `e394584` × `d45f13a`，自动合并无冲突），冒烟后已 abort，未产生本地提交。
- S1：集成树 `npm run build` 通过（type-check + vite build）。
- S2：G2 样例冒烟 12/12 通过；G3 真实联调服务端序列重跑一致
  （email-code 200→429→login 400→login 200→mentors 200→/me 200）。
- 本地 main 落后 origin/main（`419b226`），待网络恢复后 `git pull --ff-only` 同步。

### 3.5 遗留事项（记录在此，后续跟踪）

| # | 事项 | 后续方向 |
|---|---|---|
| L1 | A7/V12/V13/V19/V23 大部分判据缺口 | 待 P3-F2（issue #82，登录态/守卫/401/退出/多标签）交付后按 acceptance.md 验收；F2 复用 `src/auth` 与 `returnTo.ts` |
| L2 | 11/19 演示口径：登录回跳后暂无"已登录"状态展示 | 彩排话术与 R1 对齐；不临时加功能 |
| L3 | ~~PR #91（B2）合并记录条目未追加~~ | 已于 2026-11-18 补录为 §2（本记录按合并时间序重排：#88 → #91 → #90） |
| L4 | 缺 `@pku.edu.cn` 后缀测试邮箱 | 沿用 #88 轮遗留，A2 前解决 |

### 3.6 未覆盖声明

F2 前端登录态与协调、B1/B2 后端行为本身的验收、真实环境（阿里云）回归，
均不在本 PR 范围。**合并 ≠ 验收**：正式判定以 `docs/process/phase3/acceptance.md` 为准。

---
## §4 PR #92 P3-F2 前端认证状态管理与路由保护（feat/p3-f2-auth-guard → main）

### 4.1 基本信息

- 范围：40 文件、+6068/−59——`useAuth.ts`（五状态机、`authRound` 轮次、initialize/logout/
  revalidate/acceptVerifiedLogin/invalidateAuthFromProtected401）、`protectedRequest.ts`（受保护
  请求 401 协调与旧账号响应隔离）、`authMutationLock.ts`（Web Locks 串行，降级实例内队列）、
  `authSyncChannel.ts`/`authSyncLifecycle.ts`（BroadcastChannel + focus/可见性重验证）、
  `useAuthNavigation.ts`（路由级导航、503 保留组件与草稿）、`router/authGuard.ts`、
  `router/index.ts`（`/` 与 `/submit` 加守卫，新增 `/auth-unavailable`）、
  `views/AuthUnavailableView.vue`、`views/LoginView.vue`（接入认证锁与跨标签页通知）、
  `api/chat.ts`/`api/mentors.ts`（受保护接线）、`api/sample.ts`（样例 me/logout/身份）、
  `api/types.ts`、`views/SubmitView.vue`（提交取消与卸载清理）、`vitest.config.ts`、
  15 个 vitest spec、`tests/login.spec.ts` 3 用例。
  diff 另含 F1 全套文件（分支基点在 #90 合并之前），F1 部分已见 §3，本节不重复。
- 被审版本：merge commit `5f2d034`（父 main `fe54598` × 分支 `1f0a094`，gh 复核父子一致）。
- 合并提交：`5f2d034`（2026-11-18 16:26，merge commit；合并人 mhxy520279）。
- **流程事实：本 PR 在 GitHub 上 reviews=0 / comments=0 即被合并，合并先于审查。**
  2026-11-18 由 Q1（温昊麟）完成合并后补审与门槛复测，结论 APPROVE_WITH_COMMENTS；
  详细报告为 Q1 工作区草稿 `docs/tmp/phase3/pr92-review-report.md`、
  `docs/tmp/phase3/pr92-test-report-draft.md`（未随本记录入库）。
- 审查方式：以 `auth_contract.md` §5.2/§5.3 为权威逐条对齐（R1–R12）+ 文档一致性（D1–D4）
  + 安全红线 + 合并后门槛复测（G1–G4）+ 合并后 main 冒烟（S1–S2）；GitHub 留痕以 issue
  comment 补记（已合并 PR 不能发 review）。
- 决策记录（2026-11-18，温昊麟确认四项）：「未评审即合并」如实记录并留 PR 评论；
  frontend_architecture.md 由 Q1 起草 v0.6 升版（照 `d45f13a` 模式，独立 docs PR）；
  issue #82 留待 A7 正式验收后关闭；G 全绿前不宣布 11/19 演示版本。
  2026-11-19 追加决策：F-1（e2e 缺后端基座）**暂不处理**，注明为遗留事项，
  由 Q1 在第三阶段整体测试与验收时统一补齐。

### 4.2 审查结论（APPROVE_WITH_COMMENTS，Q1）

- R1–R11 全部 PASS：五状态机语义（`initializing` 受保护页不闪现；`unavailable` 保留组件实例
  但页面 `inert`+`aria-hidden`，与"不显示前一账号资料"语义相容）、轮次隔离（旧轮次成功/401
  不写入新账号，等待期间换号抛 AbortError）、公开页 `/me` 401 不跳登录（guard 公开页不等待）、
  登录串行 + `logout_pending` 拒绝新登录、退出语义（服务端确认才 guest、失败保持
  `logout_pending` 可重试、旧凭证重放 401）、跨标签页（通知不传凭证、Web Locks 兜底）、
  回跳（全部调用点复用 `resolveReturnTo`，无第二套解析）、请求层边界（chat/submit 走
  `protectedRequest`，GET 导师保持公开）、清理责任（`useChatSession().startNew()` +
  卸载取消 + `routeViewKey` 含 authRound 使换号丢弃旧草稿）、展示与文案、样例模式
  （`sampleIdentity` 模块级内存，刷新即重置为预期语义）。
- 1 项 HIGH（F-1，A9）：既有 24 条 Playwright 业务用例在无后端时因守卫初始化请求
  `/api/auth/me` 全部 30s 超时（`ECONNREFUSED`），**恰好全部停在登录页**，构成
  acceptance A9 禁止的"停留在登录页掩盖回归"形态。**2026-11-19 Q1 决策：暂不处理**，
  如实注明为遗留事项，由 Q1 在第三阶段整体测试与验收时统一补齐 e2e 后端基座；
  补齐前 A9 记"未执行/有依据的例外"，不记通过。
- 2 项 WARNING：① `tests/unit/auth-state.spec.ts` 4 个退出用例失败，已用探针确证为
  **测试代码时序缺陷**（同步断言/调用异步副作用；两处补 `await Promise.resolve()` 让位后
  12/12 全过），**非产品缺陷**——PR 描述"Vitest：119 项测试通过"不成立，真实复跑
  115 passed / 4 failed；② 跨标签页浏览器兼容范围未落文档（契约附录 B.2 要求记录），
  随 v0.6 补登。
- 红线全 PASS：无密钥/Token 入库；`rg` 扫描前端源码与测试均无 `localStorage`/
  `sessionStorage`/`document.cookie`/`setItem`/`getItem`，无 `X-Admin-Token`/`ADMIN_TOKEN`
  引用；BroadcastChannel 只发 `{type:'auth-changed'}`，不含凭证；样例模式仅离线演示、
  不自动降级；无新增管理员 UI。

### 4.3 合并后门槛复测证据（Q1 复跑，2026-11-18）

| 项 | 结果 |
|---|---|
| G1 type-check / build | PASS（0 错误）/ PASS（✓ built in 6.23s） |
| G1 vitest | **115 passed / 4 failed**（19 文件 119 用例；4 失败全部位于 `auth-state.spec.ts`，探针确证为测试时序缺陷） |
| G1 e2e（webServer 仅前端、无后端） | **24 条既有业务用例全部失败**（各 30s 超时；`POST /api/auth/me` ECONNREFUSED）→ F-1 |
| G2 样例模式 e2e | **5/5**：样例登录→守卫直达 `/`→顶栏显示名、429 冷却与改邮箱清理、游客导 `/login?returnTo=/`、公开页直达、刷新后样例身份重置 |
| G3 真实后端联调（ASGI 全链路） | **17/17**：游客 `/me` 401；发码 200；立即重发 429（`retry_after_seconds=60`）；错码 400（文案逐字）；登录 200 + `Set-Cookie`（HttpOnly / Path=/api / SameSite=lax / Max-Age=86400）、正文无 token；登录后 `/me` 本人；登录后 `POST /api/chat` 非 401；游客 `POST /api/chat` 401；退出 200 + 清 Cookie（Max-Age=0）；退出后旧凭证重放 401；A→B 换号后 `/me` 为 B、旧凭证 A 重放 401；非法 Origin 403；无 Origin 403 |
| G4 红线扫描 + 合并复核 | 扫描 0 命中；`5f2d034` 父提交 = `fe54598` × `1f0a094` |

环境：Node v22.21.1 / npm 11.17.0；Edge headless（`PW_CHANNEL=msedge`）；
Docker `se_pg_p2_02`（pgvector/pgvector:pg16，127.0.0.1:55433，trust）干净库
`mentor_db_f2_g3`，迁移 `20261101_0001 → 20261114_0002` 至 head；后端 console 邮件模式
（隔离开发，仅测试路径）+ 显式来源白名单（5173/5178/8000）+ 测试 HMAC key（进程内生成、
不落盘）；集成树经 `gh api` 全量拉取至临时工作树；留证均脱敏（不含验证码原值、Cookie 值、
完整邮箱）。

### 4.4 合并后 main 冒烟（S1–S2，2026-11-18）

- S1：集成树 `npm run build` 通过（G1 已覆盖，等价）。
- S2：G2（5/5）与 G3（17/17）关键序列均在集成树（`5f2d034`）上执行，结果与分支一致。
- 本地 main 落后 origin 两个合并（#92/#93）且 git 直连 github.com 不通，以
  `5f2d034` 集成树等价"合并后 main 树"；网络恢复后以本地 main `git pull --ff-only`
  复跑 G1 快速子集复核一致。

### 4.5 遗留事项（记录在此，后续跟踪）

| # | 事项 | 后续方向 |
|---|---|---|
| L1 | F-1：既有 e2e 无后端时全部停在登录页（A9 禁止形态） | **2026-11-19 Q1 决策：暂不处理**；由 Q1 在第三阶段整体测试与验收时统一补齐 e2e 后端基座（推荐真实后端方案）；补齐前 A9 记未执行/例外 |
| L2 | F-2：`auth-state.spec.ts` 4 个退出用例为测试时序缺陷 | backlog：作者修（补微任务让位或轮询断言），不改产品语义 |
| L3 | F-3：跨标签页浏览器兼容范围未落文档 | 随 `frontend_architecture.md` v0.6 补登 |
| L4 | `frontend_architecture.md` F2 随动（契约 §6） | Q1 起草 v0.6 升版 + 升版记录 + README 状态列同步，独立 docs PR |
| L5 | issue #82 维持 OPEN | 决策 3：留待 A7 正式验收后关闭 |
| L6 | #93（docs 归档）同样未审即合并 | 独立补审小计划（文档审） |
| L7 | main 无分支保护 | 建议 11/19 后由 owner 开保护（至少 1 review + 禁止 force push） |

### 4.6 未覆盖声明

目标环境（阿里云部署后）实机回归、A2 真实邮件收件证据、A3 后端 Cookie/清理证据、
F-1 补齐后的 e2e 全量回归，均不在本次合并后补审范围，由对应任务与验收执行记录负责。
**合并 ≠ 验收**：正式判定以 `docs/process/phase3/acceptance.md` 执行记录为准。
