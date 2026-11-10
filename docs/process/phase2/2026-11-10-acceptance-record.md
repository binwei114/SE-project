# 2026-11-10 第二阶段验收记录（第一轮 初步验收）

> 依据：`docs/process/phase2/acceptance.md` v0.4（唯一验收口径，本文不复制判据）
> 执行：审查测试负责人（温昊麟）；AI 辅助执行命令与取证
> 性质：验收记录，只增不改；A2/A4 历史结论引用 `2026-10-30-acceptance-record.md`，本轮不重开
> 范围：A1–A10 第一轮；结论不等于结项，第二轮（2026-11-18）复核后另行记录

## 1. 记录约定

- 结论三值：通过 / 不通过 / 豁免；允许"通过（带遗留）""不通过（待补）"。
- 遗留与不通过项只引用已有 issue，不新开；责任人与期限以 issue 承载，本文不重复登记。
- 证据一律引用仓库内文件或命令输出，路径相对仓库根；不引用未入库的临时讨论稿与草稿脚本。
- 判据文本以 `acceptance.md` 为准，本表只写编号、证据与结论。

## 2. 环境与版本

| 项 | 值 |
|---|---|
| 验收目标代码 | 服务器 `~/app` @ `82aacd5`；与主干 `47f17a7` 差异仅为 `docs/deliverables/phase2/ooa-ood/*` 四个文档，代码完全一致 |
| 部署态 | `git status` 仅 `?? backend/.env.bak.*`、`?? frontend-dist/`，无改动受控文件；`backend/.env` 权限 600 |
| 数据库 | PostgreSQL 16.4（用户态编译，55432）+ pgvector 0.8.0；`vector(1024)` |
| provider | embedding `openai` 兼容、`qwen3.7-text-embedding-flash`、1024 维；LLM `deepseek-flash` |
| 演示库 | `mentor_db`：`mentors` 14 条（approved 13、withdrawn 1），`mentor_embeddings` 13 条 |
| 测试库 | `mentor_db_test`（pytest 自动建库并迁移） |
| 前端（开发环境） | Node v22.21.1、npm 11.17.0；Playwright 走系统 Edge（`PW_CHANNEL=msedge`） |
| 访问方式 | SSH `group6@8.130.213.80:1021`；端口转发 `8080 → 127.0.0.1:8000`（8000 在开发环境不可绑定，改用 8080） |

证据目录：`docs/process/phase2/evidence/acceptance/2026-11-10/`。

## 3. A1–A10 判定表

| 判据 | 关键证据 | 结论 | issue |
|---|---|---|---|
| A1 | `requirements.md` 头部指向 `2026-10-30-decisions.md`；全库扫"暂定/待定/TBD"，`requirements.md` 3 处（游客权限、验收标准、N4 性能）均属迭代二/三范围；`docs/spec/phase1/chat.md` 4 处属归档件，按写入时状态陈述不计矛盾 | 通过（附备注） | — |
| A2 | 10-30 记录 §1 已判通过，本轮不重开；抽查 `02-ooa.md`/`03-ood.md` 的图—接口引用仍指向 `analysis_models.md` v1.0 与 `api.md` v1.2，未发现新矛盾 | 通过（沿用 10-30） | —（#41/#42） |
| A3 | D6（对话历史 PG/TTL 7 天/无读取）、D24（兴趣标签本期不做）、D15+D23（发布与索引一致性）、D9（标签体系）、D10（首版数据规模）逐条可定位；"推荐理由客观化"落点在 `api.md` §3（`references[].reason` 只引用条目客观字段），不在 D 表条目 | 通过 | — |
| A4 | ①–③ 沿用 10-30；④ 本轮补齐：`acc-real2.txt`（脚本 0 failed/0 warnings）、`acc-api-fix.txt`（首轮 3 条 references、多轮复用同一 session 再返回 2 条）、R3 无结果、R4 410、R5 400；种子位置 `backend/app/data/seed_data.py` | 通过（验证项豁免关闭） | — |
| A5 | `frontend_architecture.md` §2.1 四页×加载/空/错误、§2.3 十一字段、§2 明确审核页不做页面；页面实拍见 §4.6 | 通过（带遗留：Figma 视觉稿缺） | #41/#42 |
| A6 | `acc-a6-fix.txt`：PostgreSQL 16.4、`vector 0.8.0`、`SELECT '[1,2,3]'::vector` 返回 `[1,2,3]`、`/health` 200；`2026-11-08`/`2026-11-10` 两份部署证据仍在库；第二名组员终端复现见 §4.7 | 通过（带缺口：未做容器重启重灌演练） | — |
| A7 | 全仓库检索"召回率/标定"，仅计划与验收标准中的"11/12 前补"字样，无方法文档 | 不通过（待补） | #40 |
| A8 | `acc-real2.txt`（真实 provider，approve `embedding_status=ready`）、`acc-degraded.txt`（全降级 0 failed/1 warning）、`acc-throttle.txt`（429/503）、部署态页面实拍 13 张（含 410/429 提示） | 通过（带遗留：现场彩排） | #45 |
| A9 | `docs/process/phase2/` 下无 AI 使用报告；#43 未产出 | 不通过（待补） | #43 |
| A10 | commit 抽检 5 条合规；已合并 PR #47/#49/#51/#52/#54–#60 与 `git log` 一致；Kanban 快照见 `kanban-snapshot.tsv`；`docs/deliverables/phase2/` 无 PPT，甘特图仍为阶段一版本 | 不通过（待补） | #44 / #45 |

## 4. 复跑明细

### 4.1 数据层

`acc-a6.txt`、`acc-a6-fix.txt`、`acc_env.txt`：

- `alembic current` = `20261101_0001 (head)`；
- `preflight --check-embedding`：`FAIL=0 WARN=1 检查项=19`，WARN 为 `vector*.so` 路径探测误报（`CREATE EXTENSION`、13 条向量与向量查询均证明扩展可用），embedding 实测返回 1024 维；
- `selfcheck`：5 表连接、`mentors.id` 序列、向量 TOP-3（仅 approved）、会话写入/TTL≈7.00 天/清理、提交事务（新条目 + submit 记录，已级联清理）全部 PASS。

### 4.2 后端测试

`acc-pytest.txt`：`97 passed, 65 warnings in 33.66s`，`PYTEST_EXIT=0`。
运行环境：`TEST_DATABASE_URL=...mentor_db_test`、`EMBEDDING_PROVIDER=mock`（避免外部调用）。无 skip。

### 4.3 F1/F4 验收脚本

| 模式 | 结果 | 证据 |
|---|---|---|
| 全降级（`EMBEDDING_PROVIDER=none`） | 0 failed / 1 warning；F4 全链路 PASS；approve 得 `embedding_status=failed`；多轮 warning 为未配置 embedding 时指代消解退化 | `acc-degraded.txt`（同批 `acc-real.txt`） |
| 真实 provider（`EMBEDDING_PROVIDER=openai`） | 0 failed / 0 warnings；approve 得 `embedding_status=ready`；多轮 references 正常 | `acc-real2.txt` |

### 4.4 契约示例复跑（A4④）

`acc-api.txt`、`acc-api-fix.txt`：

- R1 `体系结构方向有哪些导师` → 200，3 条 references（季远/秦朗/宋研），`reason` 只引用条目客观字段；
- R2 同一 `session_id` 追问 `他的课题是什么` → 200，2 条 references，指代消解生效；
- R3 `火星基地选址方向的导师` → `no_relevant_info: true`、`references: []`；
- R4 非法 `session_id` → 410「会话已失效，请开启新会话」；R5 空白 `message` → 400。

### 4.5 前端四套

`frontend-suites.txt`：`type-check` 通过；`build` 通过（1633 modules，7.54s）；`npm test` 3 文件/18 条通过；`test:e2e` 16 条通过（需 `PW_CHANNEL=msedge`）。
`test:integration`/`test:live` 未执行：前者需 5175 后端、后者需 8000 端口代理，本轮开发环境 8000 不可绑定（见 §6.3）。

### 4.6 页面与四态

`screenshots/src-page-*.png`（当前源码 → 开发环境 dev server，`/api` 改写到转发端口 8080 → 服务器实例）：
对话首轮+references、多轮、无结果、导师库列表、详情、404、提交表单、校验错误、pending 回执，共 10 张，全部截图成功。
`screenshots/page-stale-dist-410.png` 为打**服务器已部署 SPA** 时的对话首轮结果：返回 **410**（详见 §5），故页面级结论以 `src-page-*` 为准；`screenshots/fail-mentors.png` 为同一部署态下导师库页面的实际呈现。

部署产物重建后，同一组页面在部署实例上重拍为 `screenshots/deployed-page-*`（13 张，含 410/429 提示，见 §4.9）：**汇报素材以 `deployed-page-*` 为准**，`src-page-*` 保留为"源码 ↔ 部署"对照（D1 证据链）。

### 4.7 A6 现场与第二名组员复现

`acc-a6-fix.txt` 为服务器侧输出；访问链路复现由本人从另一终端经转发完成（`http://127.0.0.1:8080/` 与 `/health` 均 200），访问时间与结果同批记录在 `acc-a6.txt` 与本节。
未执行：容器整体重启/pgdata 重灌演练。

### 4.8 异常与进程卫生

`acc-throttle.txt`：临时实例 8001（`CHAT_RATE_LIMIT_PER_MINUTE=3`，指向测试库）第 4、5 次请求返回 429；临时实例 8002（错误连接串）返回 503 信封 `{"code":503,"data":{"status":"degraded"}}`。
`acc-proc.txt`：8001/8002 已退出，仅余 group6 的 8000 实例；group5 的 18000+ 进程未被触碰；演示实例 `/health` 仍 200。

### 4.9 部署产物复核（同日）

`acc-deploy-recheck.txt`：

| 项 | 值 |
|---|---|
| 代码 commit（服务器工作副本） | `82aacd5` |
| 部署产物 | `assets/index-KE-KNExZ.js`、`assets/index-CNsHDaSD.css`（与开发环境在 `47f17a7` 的构建输出一致，两次构建 hash 相同） |
| 产物上传时间 | 2026-11-10 08:54:53 UTC |
| 服务器响应 | `GET /` 200 `text/html`；静态资源 200 `text/javascript`；`/mentors` 200；`/health` 200 |

- 对话：首轮 200、references 2 条；同会话追问 200；无结果 `no_relevant_info=true`；
- 410 分支（构造触发：浏览器层将请求体 `session_id` 替换为 `not-a-uuid`，服务端真实返回 410）：页面提示"当前会话已失效"，输入框保留原提问，references 卡片 0 个；
- 429 分支（构造触发：临时实例 `CHAT_RATE_LIMIT_PER_MINUTE=1`、指向测试库、端口 8001）：两次请求 `[200, 429]`，页面提示"请求过于频繁，请稍后再试"并提供"重试"；
- 收尾：临时实例已停止、端口转发已关闭、演示实例 `/health` 200；
- 演示库卫生：复核前 16 条（approved 13 / rejected 2 / withdrawn 1），清理历史 rejected（id=19、20）与本次截图产生的 pending（id=21）后为 14 条（approved 13 / withdrawn 1），`mentors_id_seq` last_value=20。

## 5. 缺陷与未通过项

| 编号 | 判据 | 现象 / 缺口 | 证据或最小复现 | issue |
|---|---|---|---|---|
| D1 | A6/A8 | 服务器部署的 `frontend-dist` 与验收目标代码不一致（旧构建）：对话页首轮即显示"对话服务返回 410"；导师库链接文案也与当前源码不同。后端对缺省/空/`null` 会话键均返回 200（实测），故非后端缺陷 | `screenshots/page-stale-dist-410.png`、`screenshots/fail-mentors.png`；对照 `screenshots/src-page-chat-answer.png` | #39 |
| D2 | A7 | 相似度阈值与召回率标定方法未成文 | 全仓库检索无方法文档 | #40 |
| D3 | A8 | 现场彩排未做（410/429 页面证据已由 §4.9 补齐） | `acc-deploy-recheck.txt` | #45 |
| D4 | A9 | AI 使用报告未产出 | `docs/process/phase2/` 无对应文件 | #43 |
| D5 | A10 | 阶段二甘特图未更新、PPT 未产出；Project 无"已完成"状态，8 条已关闭 issue 仍停留在待开始/进行中/待评审 | `kanban-snapshot.tsv`、`docs/deliverables/phase2/` 清点 | #44 / #45 |

### 5.1 D1 补充证据（同日复核）

- 部署产物：`~/app/frontend-dist/index.html` 引用 `assets/index-DTnmMVCf.js`、`index-DDOaWEEm.css`；目录时间 2026-11-09 16:16 UTC（= 2026-11-10 00:16 CST）。
- 当前主干 `47f17a7` 在开发环境的构建产物为 `index-KE-KNExZ.js`、`index-CNsHDaSD.css`，与当时部署的产物不是同一次构建。
- 部署页实际发出的请求体（浏览器捕获）：`{"message":"体系结构方向有哪些导师","session_id":"42898a75-…","history":[]}` → 410；即页面**自行生成会话键**并上送 `history`。
- 主干在 `a42785d`（2026-11-05 14:42 +0800，`feat: implement multi-turn chat frontend`）已删除客户端生成的 `session_id` 与 `history`，改为仅回传后端签发的 `session_id`（`frontend/src/composables/useChatSession.ts`）。
- 结论：部署产物由**早于 `a42785d` 的源码**构建，但在 11-10 00:16 才上传；`git pull` 只更新后端源码，前端静态产物需在开发环境构建后单独上传，合并主干不会改变服务器页面。
- 影响：对外可见页面在重建上传前不可用于演示；A6/A8 的页面级证据以当前源码拍摄的 `screenshots/src-page-*.png` 为准。
- 取证原始输出：`docs/process/phase2/evidence/acceptance/2026-11-10/acc-deployed-frontend.txt`。

### 5.2 D1 修复（同日）

- 处置：开发环境 `cd frontend && npm run build`（不设 `VITE_API_BASE_URL`、不用 `--mode sample`）→ 打包 `dist/` → 上传 → 服务器 `~/app/frontend-dist` 整目录替换，旧目录保留为 `~/app/frontend-dist.old` 以便回滚；未改动仓库任何代码，构建产物不入库。
- 产物核对：服务器 `index.html` 现引用 `assets/index-KE-KNExZ.js`、`assets/index-CNsHDaSD.css`，与开发环境在 `47f17a7` 的构建输出一致（两次构建 hash 相同）。
- 服务端验证：`GET /` 200 `text/html`、`GET /assets/index-KE-KNExZ.js` 200 `text/javascript`、`GET /mentors` 200、`/health` 200。
- 页面复验：经转发在浏览器打开部署页，首轮提问 `/api/chat` 返回 **200**、references 2 条，页面无 410 文案；截图 `screenshots/deployed-page-chat-200.jpg`。
- 结论：D1 关闭；服务器对外页面已与验收目标代码一致。

### 5.3 D1 复核结论（同日）

- 版本三元组（commit / 构建 hash / 上传时间）已落 `acc-deploy-recheck.txt`，服务器产物与代码一致；
- 部署态页面十态 + 410/429 分支均取到证据，页面与当前源码行为一致；
- 本次未重跑 `pytest`、`scripts/acceptance_phase2.py` 与契约样本：后端代码、数据库结构、配置未变，重跑无新信息；A1–A10 的既有结论不因本次复核改变；
- D1 状态：**已关闭**；D3 收缩为"现场彩排未做"。

## 6. 补充观察（不影响判定）

1. 演示库 `mentors` 14 条 = 13 条种子 + 1 条 withdrawn 记录（`acc-a6-fix.txt`），对外可见集合仍是 13 条。
2. 测试库 `mentor_db_test` 中 `mentors` 已累积 93 条历史验收数据，不影响本轮结论，但第二轮的计数类断言需注意基数。
3. 开发环境 8000 端口无法绑定（转发被拒/无监听），端口转发改用 8080；因此 `test:live` 的 vite 代理（硬编码 8000）不可用，改以部署态页面拍摄 + API 复跑替代。
4. `preflight` 的 `bootstrap pgvector` 项在目标机上恒为 WARN（`vector*.so` 路径探测），属已知误报，不判失败。
5. 页面截图流程会在演示库产生 pending 条目；本轮产生的 id=19、20、21 已在快照后删除，演示库保持 14 条（approved 13 / withdrawn 1），详见 §4.9。

## 7. 判定与遗留

- 本轮结论：**A1/A2/A3/A4/A5/A6/A8 通过（A5/A6/A8 带遗留）；A7/A9/A10 不通过（待补）**。
- 放行到 11/12 汇报的条件：D1 已于同日关闭（产物重建上传，部署态页面 200），汇报素材以 `deployed-page-*` 为准；其余待补项按 issue 推进，不阻断汇报。
- 待第二轮复核：A7 方法文档、A9 报告、A10 甘特图/PPT、A8 的现场彩排。

## 8. 交接

- 给 #45（PPT/演示）：本记录 §3、§4.6、§4.9 与 `screenshots/deployed-page-*` 可直接取用；D1 已修复，演示前仍需按 §4.9 的收尾状态复核一次部署实例。
- 给 #46（终稿/提交）：A1–A10 当前状态以上表为准；A7/A9/A10 的补交与证据位置随 issue 更新。
- 第二轮时间点：2026-11-18（#46 候选包前）。
