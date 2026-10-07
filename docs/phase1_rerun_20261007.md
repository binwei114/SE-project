# 第一阶段验收复跑记录（2026-10-07）

> 性质：对 `docs/phase1_acceptance_record.md` 的**独立复跑与补充**。复跑在本地合并快照上进行，
> 结论与既有 Issue #4–#21 互相印证；文末"新增发现"为既有 Issue 未覆盖项。
> 复跑人：审查测试负责人（温昊麟）+ AiWork 辅助。

## 1. 复跑对象与方法

- 远程分支现状（2026-10-07）：`main` 仅含文档；前端代码在 `frontend/base`（已含 chat、mentors 两个 feature 分支的合并），后端代码在 `backend_demo`。**前后端均未合入 main，也互相未合并。**
- 本地建立合并快照分支 `review/phase1-merge`：`origin/main` ← merge `origin/frontend/base` ← merge `origin/backend_demo`。**两次合并均零冲突**（仅 `.gitignore`、`docs/api.md`、`docs/backend_architecture.md` 各 1 行自动合并，见第 4 节）。
- 环境：Windows 11，Python 3.13.2，Node v24.19.0，npm 11.17.0。后端以 `demo/backend/.venv` 虚拟环境安装 `requirements.txt`，uvicorn 运行于 127.0.0.1:8000（**未配置 LLM/Embedding key，走 mock 降级**，对齐用例 C5）；前端 `npm ci` 后 `vite dev` 运行于 127.0.0.1:5173。
- 页面验证方式：headless Edge 截图人工核验；接口验证：`curl` + UTF-8 请求体文件。

## 2. A 类复核

| # | 复跑结论 | 证据 |
|---|---|---|
| A1 | **通过**（PR #23 已合并，`backend_architecture.md` 选型定为 FastAPI） | git log；注：`phase1_acceptance_record.md` 第 3 节表格仍记"A1 待修复"，需更新 |
| A2 | 接口字段已定义，但 `docs/api.md` 在 `backend_demo` 分支被后端单方修改（新增 DeepSeek 说明），"前后端共同确认"的冻结流程证据不足 | `git diff origin/main origin/backend_demo -- docs/api.md`；Issue #12 |
| A3 | **通过**：`GET /test/hello` → `{"message":"hello world"}`；启动说明见 `demo/backend/README.md` | 复跑 curl 输出 |
| A4 | **通过**：`/test/hello` 页面渲染 "hello world" | 截图（headless Edge） |
| A5 | 仓库内无设计稿证据 | Issue #21 跟踪中 |
| A6 | 需求/计划/AI 计划文档在库；课堂 PPT 不入库不跟踪 | 组内决定 |
| A7 | **通过**（按修订后标准） | 验收记录第 2 节 |
| A8 | **未通过**：`backend_architecture.md` 第 4 节仍为"待补兼容性结论"（Issue #11，截止 10/8） | rg 检索 §4 |

## 3. B 类与 C 用例复跑结果

| 项 | 结论 | 证据与说明 |
|---|---|---|
| B1 后端骨架 | 基本通过 | 目录分层、`.env.example` 占位、无真实密钥（含全历史 `sk-` 扫描）。缺陷见 Issue #16/#17 及第 4 节新增发现 |
| B2 前端骨架 | 基本通过 | 4 条路由均在（`/`、`/mentors`、`/mentors/:id`、`/test/hello`，截图均 200）；`vue-tsc --noEmit` + `vite build` 通过 |
| B3 / C1 | 通过 | "体系结构"提问 → references 含张示例，回答与检索一致 |
| B3 / C2 | 通过 | "食堂哪个窗口好吃" → `no_relevant_info:true`、references 空、无编造 |
| B3 / C3 | 通过 | 张示例 vs 李演示 → 多条 references |
| B3 / C4 | **不通过** | 后端 references 的 `url:/mentors/1`，但前端详情页数据来自本地 `frontend/mentors/data.ts`（slug 型 id 如 `lin-zhiyuan`），`/mentors/1` 截图显示"未找到该导师"（Issue #7/#8） |
| B3 / C5 | 通过 | 无 key 启动正常，mock 生成结构不变 |
| B3 / C6 | **部分通过** | 空 message → 400 `{"detail":...}`；缺字段 → 422 FastAPI 默认格式。均**不含** `code != 0` 字段，与 api.md 统一错误格式不符（Issue #4/#5） |
| B3 / C7 | 通过 | 带旧 session_id 请求正常处理（历史不持久化） |
| B4 | **不通过** | `/mentors` 页面数据来自前端本地 `data.ts` 而非后端 `GET /api/mentors`；前后端两套虚构数据互不一致（Issue #7/#8） |
| 前后端联通 | 通过 | Vite 代理 `POST /api/chat` → 307 → 200（fetch 会自动跟随）；前端默认 dev 走本地 mock（Issue #15），联通需 `VITE_CHAT_MOCK=false` |

## 4. 新增发现（既有 Issue 未覆盖）

1. **`.gitignore` 末行畸形**：合并后末行为 `Thumbs.db"server.log"  `（两条规则粘连），`server.log` 的忽略规则实际**无效**——这是 #17（server.log 被重复提交）未被根除的原因之一。
2. **`demo/backend/docs/ai_development_plan.md` 重复副本且 GBK 乱码**（与根目录 `docs/ai_development_plan.md` 重复，内容如"绌?"等乱码），应删除。
3. **前端虚构导师姓名的合规风险**：前端使用"林知远/周景/许清"等拟真姓名，违反 `feature_chat_mvp.md` §4.4"严禁将虚构信息关联到真实教师姓名"的精神（存在与真实教师重名风险），建议统一为"张示例"式显式虚构名，且前后端共用同一份种子数据。
4. **CORS 配置无效组合**：`main.py` `allow_origins=["*"]` 与 `allow_credentials=True` 并用，浏览器规范下凭据请求会被拒绝；当前无鉴权暂无影响，建议改为显式域名列表。
5. **导师列表接口未包统一响应格式**：`GET /api/mentors` 返回裸数组，与 api.md §0 的 `{code,message,data}` 约定不一致（该约定本身仍【暂定】，需冻结决策后对齐）。
6. **B4 范围蔓延**：前端导师库已实现搜索/筛选/排序（B4 明确"不做筛选"），投入超出第一阶段范围，建议组内确认保留还是后置。
7. **`docs/issues/phase1/00-index.md` 被验收记录引用但未入库**。

## 5. 遗留人工项

- 前端 `VITE_CHAT_MOCK=false` 下的浏览器端对话交互（流式渲染、出处卡片点击跳转）本次以接口级证据替代，建议人工走查一遍；
- A5 设计稿、A8 兼容性结论需责任同学补齐。

---

# 第二轮复跑（2026-10-07 晚，api.md v1.0 对齐后）

> 触发：后端组在 `backend_demo` 推送新提交（目录迁移 `demo/backend/` → `backend/`、mentors 返回格式修复、hello 格式修改、api.md 单方批注）；同日 api.md v1.0 冻结稿定稿（统一信封），前后端代码按 v1.0 完成对齐。本轮从头重建审查快照并全量复跑。

## R2.1 复跑对象

- 重建 `review/phase1-merge`：`origin/main`(c19251d) ← merge `origin/frontend/base` ← merge `origin/backend_demo`(283fce4)。`frontend/base` 零冲突；`backend_demo` 仅 `docs/backend_architecture.md` 一处冲突（选型理由段，已按 main 的 PR #23 定稿版保留，并顺手把 `demo/backend/` 路径引用改为 `backend/`）。
- 在快照上叠加 v1.0 对齐改动（来源：本地 `wip/api-align-local` 分支，移植到新 `backend/` 结构）：
  - 新增 `backend/app/core/errors.py`：全局异常处理，所有错误响应统一为信封；
  - `routers/mentors.py`：`GET /api/mentors` 改 `{items,total,page,page_size}` 信封、无尾斜杠；详情不存在返回 404 信封；
  - `routers/chat.py`：去掉尾斜杠（`@router.post("")`）；
  - `routers/health.py`：按冻结稿返回 `{"message":"hello world"}`（后端组 4371fd3 改为裸字符串，与 v1.0 不符，已按冻结稿回改）；
  - `main.py`：注册异常处理；CORS `allow_origins=["*"]` 与 `allow_credentials=True` 的无效组合改为 `allow_credentials=False`；
  - `data/seed_data.py`：示例数据扩充为 13 位虚构导师（原前端 11 位 + 新增体系结构方向秦朗/季远，保证 C1/C3 有检索目标）；
  - 前端：新增 `src/api/mentors.ts`；`MentorLibrary.vue`/`MentorDetail.vue` 改为从后端取数（修 #7/#8/#5）；mock 默认关闭（`.env.example` 同步）；`data.ts` 同步新增 2 位导师并补上 architecture 方向归属；
  - 仓库卫生：修复 `.gitignore` 末行畸形（`Thumbs.db"server.log"`）；`backend/server.log` 移出跟踪。

## R2.2 接口实测（后端 127.0.0.1:8000，无 LLM key，mock 降级）

| 用例 | 结果 | 证据 |
|---|---|---|
| `GET /test/hello` | ✅ `{"message":"hello world"}` | curl |
| `GET /api/mentors` | ✅ 信封 `data:{items,total:13,page,page_size}`，字段齐 1.1 节全表 | `.sandbox-tmp/m_list.json` |
| 分页/筛选参数 | ✅ `?page=1&page_size=3` → items=3、total=13（经前端代理同测通过） | `.sandbox-tmp/proxy_list.json` |
| `GET /api/mentors/1` | ✅ 完整条目（温予，example.com 链接） | `.sandbox-tmp/m_1.json` |
| `GET /api/mentors/999` | ✅ HTTP 404 信封 `{code:404,message:"导师条目不存在"}` | curl |
| `GET /api/mentors/abc` | ✅ HTTP 422 信封"参数 mentor_id 类型不合法" | curl |
| 未知路径 | ✅ HTTP 404 信封"请求的资源不存在" | curl |
| C1 体系结构提问 | ✅ references=[秦朗/mentors/12, 季远/mentors/13]，回答与检索一致 | `.sandbox-tmp/r2_c1.out` |
| C2 无关提问 | ✅ `no_relevant_info:true`、references 空、无编造 | `.sandbox-tmp/r2_c2.out` |
| C3 横向比较 | ✅ 多出处：周景（NLP/检索）+ 秦朗、季远（体系结构） | `.sandbox-tmp/r2_c3.out` |
| C6a 空白 message | ✅ HTTP 400 信封"message 不能为空" | curl |
| C6b 缺 message 字段 | ✅ HTTP 422 信封"缺少必填字段：message" | curl |
| C5 mock 降级 | ✅ 无 `.env` 启动正常，响应结构不变 | 本轮全部对话用例即 mock 产出 |
| C7 无/旧 session_id | ✅ 正常处理，未传时回显 `""`，传入原样回显 | r2_c1/r2_c2 |
| 尾斜杠 `POST /api/chat/` | 307 跳转（FastAPI redirect_slashes 兜底）；规范路径 `/api/chat` 直连 200，不再依赖 307 | curl |
| Vite 代理链路 | ✅ `POST 5173/api/chat` 直连 200（原 307→200 二跳消除） | `.sandbox-tmp/proxy_chat.out` |

## R2.3 前端实测

- `npm run build`（含 `vue-tsc --noEmit`）通过，vite 8.3.3 构建成功。
- 截图核验（headless Edge，存 `Temp\se-shots\r2_*.png`）：
  - `/`：对话首页正常（新对话、建议问题、输入框）；
  - `/mentors`：「13 位示例导师 · 8 个院系」，数据来自后端（含新增秦朗）；
  - `/mentors/12`：秦朗详情页完整渲染（研究方向、课题、主页与论文链接均展示）——C4 通过；
  - `/mentors/999`：正常显示"未找到该导师"（404 信封被前端正确解释，不再白屏/报错）。
- 注意：Vite 8 默认只监听 IPv6 `[::1]:5173`，`curl 127.0.0.1:5173` 不通，需用 `localhost`。

## R2.4 逐项结论变化

| 项 | 第一轮 | 第二轮 |
|---|---|---|
| B4 导师库数据来自后端 | ❌ | ✅ |
| C4 出处链接跳转详情 | ❌ | ✅ |
| C6 错误信封 | ⚠️ | ✅ |
| #16 目录二义 | 开放 | ✅ 后端组已迁移 `backend/` |
| A2 接口冻结 | 未冻结 | v1.0 冻结稿已就位，**待前后端负责人在文末签字勾选** |
| A5 UI 设计稿 | 缺（#21） | 仍缺，截止 10/7（今天） |
| A8 部署调研结论 | 缺（#11 被标完成但文档无结论） | 仍缺，截止 10/8（明天） |

## R2.5 本轮新增/确认发现

1. 远端 `backend_demo` 上的 mentors 修复（db20395）信封 `data` 仍为裸数组（无分页字段），详情不存在返回 `code:-1, data:null` 且 HTTP 200（且 `data: Mentor` 模型遇 None 会触发响应校验错误）——**远端分支本身仍未达 v1.0**，本轮通过的是叠加本地对齐后的合并快照，修复需随 PR 合入。
2. `backend/docs/ai_development_plan.md` 内容正常（非乱码），但与 `docs/ai_development_plan.md` 同名不同内容，建议改名（如 `backend_dev_notes.md`）消除二义。
3. 前端导师库仍保留搜索/筛选/排序 UI，超出 B4"不做筛选"的范围声明——功能无害，建议验收口径上注明"超出最低要求"。
4. 对话首页侧边栏"历史对话"（localStorage 持久化）与范围文档"对话历史不持久化"冲突，Issue #6 仍开放。
5. 旧 `demo/` 目录在工作区有残留（`.venv`、旧 `__pycache__` 等未跟踪文件），合并后应删除。
6. 合并快照分支 `review/phase1-merge` 与对齐分支 `wip/api-align-local` 均为本地分支，未推送；修复代码尚未以 `feature/*` + PR 形式入库。
