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
