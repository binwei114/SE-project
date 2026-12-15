# 2026-12-14 第四阶段验收记录（第一轮 正式验收）

> 依据：`docs/process/phase4/acceptance.md` v1.1（唯一验收口径，本文不复制判据；首轮执行时点为 v1.0 冻结，§3.5 措辞勘误见 `docs/process/phase4/2026-12-14-acceptance-errata.md`）
> 执行：审查测试负责人（Q1）；AiWork 协助执行命令与取证
> 性质：第四阶段验收记录（正式入库 `docs/process/phase4/`，只增不改）
> 范围：A1–A11（A12 为注明项，不执行材料定位测试）；对应 Issue #85、#96–#106、#131、#132（#130 可选）
> 结论摘要：**A1–A11 通过（A4 已按契约口径复验通过）；P4 备注：服务器正式环境已补装 `pypinyin 0.55.0` 及工具依赖，工具单测可运行（144 项：142 通过 / 1 skipped / 1 error 为与依赖无关的 Linux 文件名长度错误），仓库 `requirements*.txt` 仍未声明 `pypinyin`（声明缺口待补）。**

## 1. 记录约定

- 结论取 `acceptance.md` 四值：通过 / 不通过 / 未执行 / 有依据的豁免；允许“通过（带说明）”。
- 判据文本以 `docs/process/phase4/acceptance.md` 为准，本表只写编号、证据与结论。
- 证据基线目录：`docs/process/phase4/evidence/acceptance/2026-12-14/`；证据中邮箱已脱敏，不含 Token/Cookie/验证码。
- 服务器为准；本机执行项在 §2 与 §5 单独注明。

## 2. 环境与版本

| 项 | 值 |
|---|---|
| 验收时间 | 2026-12-14 13:10–13:35 UTC（北京时间 21:10–21:35；证据 `01`、`24`） |
| 验收目标代码 | 课程服务器 `~/app` @ `be0df13`；`git status` 无受控文件改动（仅未跟踪备份/旧前端目录） |
| 数据库迁移 | `20261125_0005 (head)`，heads 唯一 |
| 前端部署产物 | 首页引用 `index-LaJYVXdr.js`；资源 200；`/login`、`/admin/review`、`/mentors` 子路由 200 |
| 数据库 | PostgreSQL 16 用户态（55432）/ `mentor_db`；approved 476、pending 1、withdrawn 14（共 491）；向量 476 条（`qwen3.7-text-embedding-flash`，1024 维） |
| 模型配置 | LLM `deepseek-flash` 可用；embedding `openai` 兼容可用；`ADMIN_TOKEN`、SMTP 已配置（仅记录键名有值） |
| 访问方式 | 服务器侧直连 `127.0.0.1:8000`；浏览器 UI 验收在**本机**经 SSH 隧道 `-L 8000:127.0.0.1:8000` + Playwright（系统 Edge）访问 |
| 备份 | `~/backup/mentor_db_20261210_pre_p4.dump`（7.1 MB）、`~/backup/env.bak.20261210_pre_p4`（600）存在（`24`） |
| 复验前环境变更 | 服务器 `backend/.venv` 已安装 `pypinyin 0.55.0` 及 `tools/mentor_collector/requirements.txt` 依赖（`27`）；仓库文件未改 |
| 说明 | 后端 pytest 在服务器测试库运行；前端单测/类型检查/构建、工具单测在本机运行（本机与服务器后端均缺 `soupsieve`，工具单测另见 §5.2）；未使用 cpolar 或其他隧道作证据 |

## 3. 前置条件（P1–P10）

| # | 结论 | 依据 |
|---|---|---|
| P1 | 通过 | `/health` 200 且 `database=ok`；PG 55432 与 uvicorn（PID 4082534）正常（`01`、`24`） |
| P2 | 通过 | 服务器 HEAD `be0df13`；无受控改动（`01`、`24`） |
| P3 | 通过 | `alembic current/heads` = `20261125_0005 (head)`（`01` 及基线检查输出） |
| P4 | 通过（带说明） | 原阻塞项（`pypinyin` 缺失）已在服务器正式环境补装：`pypinyin 0.55.0` + tools 依赖（`27`）；工具单测 `Ran 144 tests`：**142 通过 / 1 skipped / 1 error**，剩余 error 为 `test_export_batch` 长中文文件名在 Linux 触发 `OSError: File name too long`（与 `pypinyin` 无关）；原 `EnglishNameTest` 2 failures + 2 errors 已消除；服务器后端 pytest 250 passed；**仓库 `requirements*.txt` 未改（`pypinyin` 声明缺口仍在，建议后续补入）** |
| P5 | 通过 | `verify_embedding.py`：provider openai、1024 维一致、相关 0.2908 > 无关 0.2678、128 ms；`verify_llm.py`：决策 2719 ms、重排 3969 ms、`degraded=False`（`02`） |
| P6 | 通过 | `ADMIN_TOKEN` 已配置且由 Q1 现场提供；无登录 401、有登录无/错 token 403、齐备 200；临时进程清空 `ADMIN_TOKEN` 后带登录返回 503（`10`、`13`） |
| P7 | 通过 | 真实 SMTP 向测试账号发送验证码 4 次（2 账号×2 次），Q1 确认收到并提供验证码；登录成功 2 账号（`09`、会话确认；本记录不复述验证码/邮箱） |
| P8 | 通过 | 首页 200 且引用 `index-LaJYVXdr.js`；资源 200；`/login`、`/admin/review`、`/mentors` 200（`01`、`24`） |
| P9 | 通过 | `/api/mentors` total=476；approved 476 / pending 1 / withdrawn 14（13 条 seed 均为 withdrawn 且不出现在公开列表）；向量 476（`03`、`21`、`24`） |
| P10 | 通过 | 两个授权测试账号 + 管理员身份现场配合；账号清单未入库/未截图 |

## 4. A1–A12 判定表

| 判据 | 结论 | 关键证据（均在 `evidence/acceptance/2026-12-14/`） | 说明/遗留 |
|---|---|---|---|
| A1 | 通过 | `01`、`03`、`20`；契约 `api.md` v1.13、`database_schema.md` v1.4、`frontend_architecture.md` v0.15 版本可识别；`.env` 仅记键名有值/无值 | 按 §1.2 附表结论；`LLM_REASONING_EFFORT` 为空为已知默认；Issue 映射见 acceptance §1.4 |
| A2 | 通过 | `01`、`02`、`10`、`24`；服务器版本/迁移/前端/数据/配置与备份一致；反向清空 `ADMIN_TOKEN` 后带登录 503；仓库与日志无密钥 | 无遗留 |
| A3 | 通过 | `02`、`03`、`08`、`26`；476 条公开；13 seed 隔离；抽样 5 条（23 于敦山、60 杨玉超、310 刘颖、397 张泽民、450 艾明要）来源页 HTTP 200 且姓名出现；20 题 Top-5：embedding 19/20（95%）≥ 关键词基线 8/20（40%）；10 条词面不重叠构造题 embedding 10/10（要求 ≥6），关键词 0/10；Top-K 标定 recall=10 / eval top5（脚本参数 `RAG_RECALL_K=10`） | 阈值/召回标定记录按 RAG 计划 §7 口径记于 `08` 与 QA 题集 `a3_questions.json`；来源页只核姓名与 HTTP 200，学院/方向以知识库字段与来源页同源批次记录为准 |
| A4 | 通过（复验，带说明） | **复验结果（`30`、`31`）**：`knowledge_base`（3 refs）、`general`（0 refs，no_relevant_info=false）、`clarification`（0 refs）均通过；`mixed`（3 refs + 正文含“以下为通用建议，非知识库内容”标记）通过；无结果探测 `answer_basis=general`、`no_relevant_info=true`、0 refs；多轮 10 轮全部一次成功（`attempts_total=10`、`decision_503_count=0`、distinct replies=10，同 session）；引用 3 条且 UI 点击首条 `/mentors/182` 跳转导师详情成功 | 1) `acceptance.md` §3.5 原 v1.0 措辞写 `general_reply`/`clarify`，实际 `answer_basis` 四值按 `api.md` v1.13 为 `knowledge_base`/`general`/`mixed`/`clarification`，实现符合契约；已按 v1.1 文字勘误对齐（`2026-12-14-acceptance-errata.md`）；2) 原首轮 A4 结果见 §8 简述（已由本复验替代） |
| A5 | 通过（带说明） | `12`、`14`；`verify_chat_stream.py`：`meta → 63 段 delta → done`，首段 13.108s、末段 14.647s、done 14.653s，`PASS`，历史 assistant 正文与 delta 拼接一致；开流前失败：空消息 400 JSON、失效会话 410 JSON、未登录 401 JSON；UI 中途取消显示“已取消本次请求”并保留草稿（截图 `ui/stream_stop.png`） | “重试”按钮未在浏览器单独实操（前端单测/联调证据覆盖）；停止/重试不产生重复消息由既有测试与 API 行为支持 |
| A6 | 通过（带说明） | `11`、`14`、`15`；列表 total=8（验收中随新建变化）、分页 page=2 正常、排序 `last_active_at` 倒序；标题按 `api.md` v1.13：取首条有效用户消息、30 码点截断 + 越界追加 `…`（实测 31 字符=30+省略号）；空会话占位走前端逻辑；恢复详情 `items` 2→4 条并续聊同一 session_id；他人会话 403、非法/过期会话 410 且过期会话不在列表；320/768/1280 无横向溢出；UI 侧栏分组/独立滚动与新建/导航入口存在；键盘聚焦“新对话”后 Enter 可新建 | `320/768` 视口侧栏为隐藏/抽屉态（`sidebarVisible=false`，无溢出）；键盘切换历史会话未单独按键实测；空会话占位未单独构造数据；标题规则以 `api.md` v1.13 为准（acceptance 摘要未写省略号） |
| A7 | 通过（带说明） | `11`、`14`；`GET/PUT /api/me/interests` 正常；未登录 401；双账号初始与修改互不可见；If-Match/ETag 正常；非法方向 400；清空/再设置生效；聊天返回 `interest_suggestions` 字段（只建议）；UI `/interests` 可勾选并保存（“兴趣已保存”） | “已确认兴趣影响推荐”未做前后推荐对照复跑（P4-02 已有证据/单测）；四个已知边界（英文/简称/否定/多义词）列为已知限制，未阻塞 |
| A8 | 通过 | `11`、`14`、`17`；收藏/取消收藏幂等；未登录 401；双账号列表/状态隔离；pending 条目收藏 404；5 并发 PUT 不产生重复；分页正常；UI 对比页选 3 人出现 3 列对比，取消收藏减少列表（截图 `ui/compare*.png`）；清理后 test 账号收藏归零并恢复其原有收藏 | 500 人上限与 409 后无刷新按钮为已知限制；验收中并发/UI 套件同时操作收藏导致一次“清理后 total=2”为测试并发假象，已在 `17` 复核归零并清理 |
| A9 | 通过（带说明） | `11`、`13`、`14`；提交 201 pending；本人列表/详情、他人 404；旧 `expected_updated_at` 重提 409；缺版本重提 400；正常重提回到 pending；驳回理由在详情可见（`latest_rejection_reason`）；UI `/my-submissions` 列表、详情显示“待审核”与驳回理由；游客访问 `/submit` 等回跳 `/login?returnTo=...` | “草稿保留”按页面内存/冲突回填口径（`frontend-hci.md` 明确刷新不持久化）；刷新持久化不属于需求，本轮验证以列表/详情/冲突与前端单测（`favorites-submissions.spec.ts`）为准 |
| A10 | 通过（带说明） | `10`、`13`、`14`；双凭证矩阵 401/403/403/200；POST 无可信 Origin 403；提交→待审（含临时条目 500）→驳回（理由可见）→重提→通过→公开详情 200→向量 1 条就绪；本人 approve/reject/withdraw/restore 全 403；旧版本审核 409；管理员下架→公开 404，restore→`pending`（不自动公开，公开 404 符合契约）；UI 管理员页输入凭证后显示待审队列与临时条目（截图 `ui/admin_review_pending.png` 已遮蔽邮箱） | 审核结果邮件通知：**未实现**，按 acceptance 如实记录（不阻塞）；临时条目 500 验收后已清理（`21`） |
| A11 | 通过（带说明） | `09`、`11`、`15`、`16`、`18`；真实 `@stu` 验证码登录（4 次发送，Q1 确认收到）；登出 200、旧 Cookie 重放 `/api/auth/me` 与受保护接口均 401，DB `revoked_at` 置位；登录态固定 86400s（DB `expires_at = created_at + 24h`，调用过程中不变）；未登录写对话/提交/收藏/兴趣/审核等全 401；游客导师库与详情 200；他人会话 403、过期会话 410；临时进程 `CHAT_RATE_LIMIT_PER_MINUTE=1` 下第二次请求 429 统一信封；回归：服务器后端 pytest 250 passed；本机前端 `type-check`、`vitest`（37 文件 354 项）、`build` 通过；工具单测见 P4（原缺 `pypinyin` 的 4 项失败已随服务器正式环境补装消除） | `@pku.edu.cn` 不测，记为范围外；前端/工具单测在本机运行（已注明） |
| A12 | 注明项，不执行 | — | 按 acceptance §3.13：只注明材料要求，验收测试不执行定位；材料由相关同学自行提交老师并上传仓库 |

## 5. 复跑明细

### 5.1 环境与基线与自检

- 基线：`01_baseline_p1_p2_p3_p8.txt`、`02_p5_selfchecks.txt`、`03_db_counts.txt`、`24_final_verify.txt`（健康/首页/子路由/版本/数据/备份/最终进程）。
- 配置键检查仅输出“键名=SET/EMPTY”（`01`/终端基线输出）：LLM/EMBEDDING/ADMIN_TOKEN/SMTP/各限额均有值；`LLM_REASONING_EFFORT` 为空。

### 5.2 自动化测试

| 项 | 环境 | 结果 | 证据 |
|---|---|---|---|
| 后端 pytest | 服务器 `backend/.venv`，测试库 | **250 passed, 67 warnings in 83.93s** | `04_backend_pytest_server.txt` |
| 前端 type-check | 本机 Node/npm | 通过 | `06_frontend_typecheck.txt` |
| 前端 vitest | 本机 | **37 files / 354 tests passed**（含 `chat-reply-options.spec.ts` 6 项，可选 #130 组件） | `07_frontend_test.txt` |
| 前端 build | 本机 | 通过，产物 `index-LaJYVXdr.js`（361.97 kB），与服务器一致 | `25_frontend_build.txt` |
| 工具单测（未装依赖） | 服务器/本机 | 缺 `soupsieve` ImportError，无法收集 | 终端输出（见 `22` 前置） |
| 工具单测（按 tools 依赖临时安装） | 服务器（`PYTHONPATH=/tmp/tool_deps`） | **144 tests: 2 failures + 2 errors + 1 skipped**（`EnglishNameTest` 因缺 `pypinyin` 返回空） | `22_tool_tests_server.txt` |
| 工具单测（临时补装 pypinyin 后定向） | 服务器 | `tests.mentor_agent.test_search_providers` 24 tests **OK** | `23_tool_tests_with_pypinyin.txt` |
| 工具单测（正式环境安装后） | 服务器 `backend/.venv`（已装 pypinyin 0.55.0 + tools 依赖） | **144 tests：142 通过 / 1 skipped / 1 error**；剩余 error 为 `test_export_batch` 长中文文件名 `File name too long` | `28_tool_tests_server_formal.txt` |

> 结论：主后端测试全绿；服务器正式环境安装 `pypinyin` 后，原依赖缺失导致的工具单测失败已消除；余 1 项与依赖无关的文件名长度错误；`pypinyin` 仍未补入仓库 requirements 声明。临时依赖目录已清理。

### 5.3 A3 真实数据与语义检索

- 数据：approved=476、pending=1、withdrawn=14（其中 seed=13）；向量 476、模型 `qwen3.7-text-embedding-flash`（`03`、`21`）。
- 来源抽样：5 条来源页 HTTP 200 且页面含姓名（`26`）。
- 20 题对比（`08_a3_embedding_vs_keyword.txt`；题集 `a3_questions.json`；`RAG_RECALL_K=10`，评测取 Top-5）：
  - 总命中：embedding **19/20（95%）**，关键词 **8/20（40%）**；
  - 10 条词面不重叠构造题：embedding **10/10**，关键词 **0/10**（门槛：embedding 至少 6/10）；
  - 未命中 1 题为“量子计算方向有哪些导师？”（向量 Top-5 未命中预期 3 人，关键词亦 0）；总体仍高于基线且构造题达门槛，判通过。
- 自检：1024 维、相关 0.2908 > 无关 0.2678、147/128 ms（`02`）。

### 5.4 A4–A8 业务与 UI

- API 套件 1（`11_api_suite_1.txt`，40 项）：33 项按脚本断言通过；6 项断言因测试脚本按验收摘要写错/交互假象，经复核符合契约：
  - `A4_general_reply`/`A4_clarify`：实际 `answer_basis` 为 `general`/`clarification`（符合 `api.md` v1.13，见 §4 A4 说明）；
  - `A4_mixed_probe`：该次探测为 `knowledge_base`，但多轮与流式中出现 `mixed` 且标记正文验证（`17`、`12`）；
  - `A6_title_30_codepoints`：按 `api.md` v1.13 30 字 + `…`（31 字符）符合；
  - `A6_continue_persisted`：详情字段名为 `items`，复核为 2→4 条（`17`）；
  - `A8_remove_cleanup`：与 UI 套件并发导致统计假象，复核后归零（`17`）。
- 多轮与 mixed：`17` 中 `A4_mixed_marker_seen=7`；`19` 补测成功；会话 `user=12, assistant=10`（2 次决策 503 后重试成功）。
- 流式：`12` 逐段到达与落库一致（63 delta；13.108→14.653s）；错误信封 400/410/401。
- 浏览器 UI（`14_ui_acceptance.txt` + `ui/*.png`）：
  - 登录页、游客访问 `/mentors`、`/mentors/23`、游客访问受保护路由回跳 `/login?returnTo=...`：通过；
  - 聊天页引用 3 条可点击跳转 `/mentors/182`；停止后“已取消本次请求”；响应式 320/768/1280 无横向溢出；键盘新建；历史恢复；兴趣保存；收藏对比 3 人及取消收藏；我的提交列表/详情；提交表单；管理员审核页解锁并显示待审列表（截图邮箱已遮蔽）。
  - 注：`/submit` 刷新不保留草稿为设计口径（无 localStorage；`frontend-hci.md` §“保留输入”只指页面内存），故该项不通过为测试假设错误，不作缺陷。

### 5.5 A9/A10 闭环

- `13_api_suite_2.txt`（27 项，26 通过）：唯一“失败”为 `A10_public_after_restore`（restore 后状态为 `pending`，按契约公开应为 404，实际 404 正确；脚本误期望公开）。
- 关键结果：提交→待审→驳回→重提（旧版本 409、缺版本 400）→通过→公开 200→向量就绪→下架→公开 404→restore→pending；本人限制四种操作全 403；双凭证 401/403/200；缺 `ADMIN_TOKEN` 503（`10`）；无可信 Origin POST 403。
- 审核结果邮件通知未实现（已记录）。

### 5.6 A11 认证与回归

- 真实验证码登录 2 账号成功，`expires_at` 距离登录 86400s；`15`：过期会话 410、他人会话（含过期归属）403、过期会话列表不可见、清理成功；`16`：登出 200、清 Cookie、旧凭证访问 `/api/auth/me`、受保护接口、写操作均 401、DB revoked；`18`：429 首 200 次 429 统一信封；`11`：未登录写接口全 401、游客导师浏览正常、`/api/chat` 回归通过。
- 自动化回归：见 §5.2（后端/前端全绿；工具单测失败归 P4）。

### 5.7 清理与收尾

- 验收结束清理（`21_cleanup_verify.txt`）：删除临时导师 500（review_records 6/embedding/mentor 等）；删除验收创建会话（11）与消息（43）、测试账号利益/收藏/认证会话、账号 B（本次登录新建）、测试邮箱验证码/状态/限流计数；恢复测试账号 A 原有收藏 32、43（验收中清理前记录的原有项）；删除服务器临时脚本/Cookie 文件/临时端口进程日志；仅保留生产 uvicorn（4082534）与原有进程。
- 清理后：approved 476 / pending 1 / withdrawn 14、总计 491、向量 476；`/api/mentors/500` 404；`/health` 200；HEAD `be0df13`；首页 200；无临时进程（`21`、`24`）。
- 本机执行项：前端单测/类型检查/构建、工具单测、浏览器 PS 测试（Playwright Edge 经 SSH 隧道）；其余均在服务器。

## 6. 未关闭项与 issue 对照

| 编号 | 判据/项 | 摘要 | 建议 |
|---|---|---|---|
| D1 | P4 / A11 | 服务器正式环境已安装 `pypinyin 0.55.0` 与 tools 依赖；原依赖缺失失败消除（工具单测 142 通过/1 skipped/1 error，余 1 项为长中文文件名 `File name too long`）；**仓库 requirements 仍未声明 pypinyin** | 建议在相应 requirements 补声明，避免干净环境复现；余 1 项工具测试错误可另议 |
| D2 | A4 | `acceptance.md` §3.5 原 v1.0 括号用 `general_reply`/`clarify`，契约实值 `general`/`clarification`；实现符合 api v1.13 | 已在 `acceptance.md` v1.1 文字勘误对齐（`2026-12-14-acceptance-errata.md`）；不改代码 |
| D3 | A10 | 审核结果邮件通知未实现 | 按 acceptance 如实记录未实现，不阻塞 |
| D4 | A5 | 浏览器“重试”未单独实操；停止已实测 | 前端单测/联调证据覆盖；下轮可补一条 UI 重试 |
| D5 | A6 | 320/768 侧栏为隐藏/抽屉态；键盘新建已验，键盘切换历史未单独按键实测；空会话占位未构造数据 | 下轮可补 |
| D6 | A7 | “已确认兴趣影响推荐”未做前后对照复跑 | 沿用 P4-02 既有证据；下轮可补 |
| D7 | A9 | 草稿保留按页面内存口径，刷新不持久化（设计如此） | 无需修改；记录口径 |
| D8 | A4 | 首轮真实 LLM 决策偶发非法 JSON→503（2 次）；A4 复验 10 轮 0 次 503 | 首轮现象保留记录；复验未复现，不阻塞 |
| D9 | A4 | 首轮 `no_relevant_info=true` 未在真实探测触发；A4 复验已触发（`general`、`no_relevant_info=true`、0 refs） | 已由复验覆盖，关闭 |
| D10 | A12 | 注明项不执行，材料由相关同学自行提交 | 不在本轮验收测试范围 |

## 7. 总判定

- **阶段结论：通过（带说明）**。服务器正式环境补装 `pypinyin` 后，原 P4 阻塞项（依赖缺失导致工具单测 2 failures + 2 errors）已消除；工具单测可运行（144 项：142 通过 / 1 skipped / 1 error，剩余 error 与依赖无关，为长中文样例名在 Linux 的 `File name too long`）。
- A1–A11 主体判据均通过（A4 已按契约口径完成复验；A5–A11 带前述说明）；A12 按注明项不执行。
- 遗留说明：仓库 `requirements*.txt` 仍未声明 `pypinyin`（建议后续补入）；工具单测余 1 项文件名长度环境错误；其余说明项见 §6。

## 8. A4 复验与原结果存档

### 8.1 A4 复验（2026-12-14，替代首轮 A4 结论）

- 前置：服务器正式环境安装 `pypinyin 0.55.0` 及 tools 依赖（`27`）；该步骤同时验证了原 P4 阻塞根因。
- API 复验（`30_a4_retest.txt`，6/6 通过；复验账号重新走真实验证码登录，`29`）：
  - `knowledge_base`：`answer_basis=knowledge_base`、3 条引用（`/mentors/182`、`/mentors/207`、`/mentors/369`）、`no_relevant_info=false`；
  - `general`：`answer_basis=general`、0 refs、`no_relevant_info=false`；
  - `clarification`：`answer_basis=clarification`、0 refs、`no_relevant_info=false`；
  - `mixed`：`answer_basis=mixed`、3 refs、正文含“以下为通用建议，非知识库内容”标记；
  - 无结果探测“火星基地选址方向有哪些导师？”：`answer_basis=general`、`no_relevant_info=true`、0 refs（此前首轮未触发的 true 分支本次已实测）；
  - 多轮 10 轮全部一次成功：`successful_rounds=10`、`attempts_total=10`、`decision_503_count=0`、`distinct_replies=10`，会话 ID 一致。
- 浏览器 UI 复验（`31_a4_retest_ui.txt` + `ui/a4_retest_refs.png`、`ui/a4_retest_mentor_detail.png`）：聊天页返回 3 条引用，首条 href `/mentors/182`，点击进入蒋婷婷导师详情并显示“研究方向”。
- 收尾清理（`32_a4_retest_cleanup.txt`）：删除本次复验会话/消息/认证会话与验证码状态；数据恢复 476/1/14、向量 476；`/health` 200；`pypinyin=0.55.0` 保留在正式环境；收藏 32/43 保持恢复后的状态。

### 8.2 原 A4 首轮结果（已由复验替代，仅简短存档）

- 首轮证据：`11_api_suite_1.txt`、`14_ui_acceptance.txt`、`17_recheck.txt`、`19_a4_multiturn_topup.txt`。
- 概述：首轮 API 套件 1 共 40 项 33 项按脚本原断言通过；其中 `A4_general_reply`/`A4_clarify` 因脚本按验收摘要措辞（`general_reply`/`clarify`）断言而标失败，实际返回 `general`/`clarification`（符合 api v1.13）；`A4_mixed_probe` 单次探测未触发 `mixed`（多轮中 7 条正文含通用建议标记）；`no_relevant_info=true` 未在首轮真实探测触发；多轮 12 次提问（2 次决策 503 后重试）达到 10 条成功 assistant 应答；UI 引用可点击 `/mentors/182`。
- 首轮结论：通过（带说明）；现 A4 结论以 §4 与本节 8.1 复验结果为准。
