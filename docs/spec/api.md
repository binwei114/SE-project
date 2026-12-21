# 接口文档

> 当前版本：v1.16（2026-12-21，#146，待评审）。新增公开 GET `/api/mentors/colleges`，无参数，统一成功信封内 `data.items: { name: string; count?: number }[]`。从全部 approved 导师学院取首个全角左括号前缀，去首尾空白、去空、去重、按 Unicode 升序。空库返回空数组。列表包含匹配与提交校验不变。
> 历史版本：v1.15（2026-12-21，#147）：在 v1.14（2026-12-14，P4-12-B / #128，对话引导与可点击选项公共契约）基础上，新增已登录用户修改自己显示名的 `PATCH /api/me`，仅在 §0 权限矩阵与 §4 增补接口、字段、校验、错误与来源校验约定，不改邮箱、密码、登录方式与既有认证接口，也不改 v1.14 已定义的 §3 对话引导契约。
> 历史版本：v1.14（2026-12-14，P4-12-B / #128）。在 v1.13 基础上定义对话引导与可点击选项的公共契约：JSON 响应与 SSE `done` 增加 `reply_selection_mode`，与 `suggested_replies` 一起按 §3.3 字段规则校验；历史详情 `items[]` 增加 `suggested_replies`、`reply_selection_mode`、`no_relevant_info`（旧消息默认 `[]`、`single`、`false`）；探索/澄清/一般方向解释的无引用正常正文使用 `references=[]`、`no_relevant_info=false`；选项按「选择 → 确定 → 发送」产生普通用户消息（多选合并为 `我选择：选项一；选项二`）。消息内部附加数据 `messages.interaction` 的存储结构与校验见 `docs/spec/database_schema.md` §11 与 `docs/spec/ORM.md`；公共样例见 `docs/spec/phase4/chat_guidance_examples.json`。
> 历史版本：v1.13（2026-12-09，#132 后端部分）：回复决策三路径与 `answer_basis`/`suggested_replies`。v1.12（2026-12-09，#131 后端部分）：§3.1.1 会话列表项新增 `title`。v1.11（2026-12-02，P4-02 / #102）：§3 响应与 §3.2 `done` 事件新增可选字段 `interest_suggestions`，§3 行为约定补画像融合口径（问题优先），§4.4 的 #102 预告转正。v1.10（2026-12-01，P4-07 / #117）：新增 §1.6 本人提交与补正（列表、详情、重提），§2 状态机补 `rejected → pending`，approve/reject 支持可选的 `expected_updated_at` 版本比对。v1.9（2026-12-01，P4-05 / #116）：新增 §5 个人导师收藏契约并更新 §0 权限矩阵。v1.8（2026-11-30，P4-03 流式最终生成）：新增 `POST /api/chat/stream`（SSE），§0 增设 SSE 例外、§3 新增 §3.2 事件协议。v1.6（2026-11-27，P4-10 会话历史，评审冻结）：§3 新增 §3.1 会话列表与详情读取。v1.5（2026-11-23，P4-01 / #96）：新增 §4.4 账号兴趣画像、§0 权限矩阵条目与 §4.3 的兴趣写入来源约定。v1.4（2026-11-18）：第三阶段 P3-B2 业务接线升版。v1.2 为 2026-10-30 冻结基线；v1.3（2026-11-16）仅改 §0 并转正 §4；v1.4 在 v1.3 基础上更新 §0 权限矩阵三行与审核鉴权、§1 服务端提交者、§2 审核双凭证与本人限制、§3 会话归属与错误码、§4 实现状态。
> 本版性质：v1.1（2026-10-28）自 v1.2 起降回草案，不再作为实现依据；v1.4 为第三阶段实现依据；v1.5 为 P4-01 实现依据；v1.6 为审核与对话接口的实现依据（2026-11-27 评审冻结）；v1.7 仅同步页面实现状态，接口契约仍以 v1.6 为准；v1.8 为流式接口实现依据；v1.9 为个人收藏接口实现依据（P4-05 / #116）；v1.10 为本人提交与补正接口实现依据（P4-07 / #117）；v1.11 为兴趣画像接入对话的实现依据（P4-02 / #102）；v1.12 为会话列表标题字段的实现依据（#131 后端部分）；v1.13 为回复决策三路径的实现依据（#132 后端部分）；v1.14 为对话引导与可点击选项公共契约的实现依据（P4-12-B / #128）；v1.15 为账号显示名修改接口的实现依据（#147）。
> v1.15 变更（2026-12-21，#147）：新增 `PATCH /api/me` 修改已登录用户显示名；请求体仅接受 `display_name`，成功返回用户对象；只更新 `users.display_name` 与 `users.updated_at`，不改邮箱、密码、会话归属与审核权限；校验、错误码与严格 `Origin` 约定见 §4.5；同步 §0 权限矩阵与 §4.3。升版记录见 `docs/process/phase4/2026-12-21-api-md-v1.15-account-display-name.md`。
> v1.14 变更（2026-12-14，P4-12-B / #128，升版随 PR 提交评审）：§3 JSON 响应与 §3.2 `done` 事件新增 `reply_selection_mode`（`single`/`multiple`）；明确 `suggested_replies` 校验规则（去首尾空白、按首次出现顺序去重；1 或 5 个有效选项均可用；非数组、任一元素非字符串或空白项整组归一为 `[]`；非法模式含显式 null 归一为 `[]` 与 `single`；选项与内部状态独立校验）；§3.1.2 历史详情 `items[]` 增加 `suggested_replies`、`reply_selection_mode`、`no_relevant_info`，旧消息缺省 `[]`、`single`、`false`；明确探索、澄清与一般方向解释的无引用正常正文使用 `references=[]`、`no_relevant_info=false`，仅执行导师检索且无相关资料时 `no_relevant_info=true`；新增 §3.3 选项提交与字段契约；存储结构 `messages.interaction` 见 `database_schema.md` §11 / `ORM.md`；公共样例见 `docs/spec/phase4/chat_guidance_examples.json`。
> v1.13 变更（2026-12-09，#132 后端部分，升版随 PR 提交评审）：§3 响应与 §3.2 `done` 事件新增 `answer_basis`（`knowledge_base`/`general`/`mixed`/`clarification`）与 `suggested_replies`（建议问题数组）；重新定义 `no_relevant_info`（仅当本轮执行了导师检索且无相关资料时为 true，未执行检索恒为 false，`references=[]` 不再推出该标志）；检索无结果从固定文案升级为「资料不足说明 + 通用建议或澄清」；新增决策失败错误信封（503「暂时无法理解你的问题，请换个说法或重试」，不回退原始 RAG）；`degraded` 追加 `decision`/`general` 标记。行为细则见 §3 行为约定与 §3.2。
> 冻结范围：第 0 节通用约定、第 1 节导师知识库、第 2 节审核接口、第 3 节 AI 对话（含 v1.6 追加的 §3.1 会话历史、v1.8 追加的 §3.2 流式、v1.14 追加的 §3.3 引导选项），以及文末冻结记录（v1.2 冻结；v1.3 对 §0、v1.4 对 §0–§3、v1.5 对 §0/§4.3/§4.4、v1.6 对 §3、v1.8 对 §0/§3、v1.10 对 §1/§2、v1.12 对 §3、v1.14 对 §3 的改动均经评审升版）。
> 第 4 节用户与认证：v1.2 时仅声明范围（未冻结），随 v1.3 写入实现契约（2026-11-14 PR #88 落地）；第 5 节在 v1.9 写入个人收藏契约；对比页不建独立接口，由页面管理所选导师。
> 变更依据：`docs/process/phase2/2026-10-30-decisions.md`、`docs/process/phase3/2026-11-16-schema-uplift-and-unfreeze.md`、`docs/process/phase3/2026-11-18-api-md-v1.4-b2-wiring.md`、`docs/process/phase4/2026-11-30-api-md-v1.8-chat-stream.md`、`docs/process/phase4/2026-12-01-api-md-v1.9-mentor-favorites.md`、`docs/process/phase4/2026-12-01-api-md-v1.10-p4-07-resubmit.md`、`docs/process/phase4/2026-12-09-api-md-v1.12-chat-title.md`、`docs/process/phase4/2026-12-21-api-md-v1.15-account-display-name.md`；实现基线见 `docs/spec/database_schema.md` 与 `docs/spec/phase2/analysis_models.md`。
> v1.4 变更（2026-11-18，P3-B2 业务接线，经评审升版）：§0 权限矩阵更新 AI 对话/提交/审核三行、§0 审核开关改为 Cookie + `X-Admin-Token` 双凭证鉴权、§1/§2/§3 补服务端提交者与会话归属规则、§4 实现状态更新。契约权威来源 `docs/spec/phase3/auth_contract.md`。
> v1.5 变更（2026-11-23，P4-01 账号兴趣）：§0 权限矩阵新增账号兴趣条目、§4.3 补兴趣写入来源检查、新增 §4.4；升版记录见 `docs/process/phase4/2026-11-27-p4-01-doc-version-bumps.md`。
> v1.6 变更（2026-11-27，P4-10 会话历史，评审冻结）：§3 新增 `GET /api/chat/sessions` 与 `GET /api/chat/sessions/{session_id}`（列表字段、排序、分页、消息分页、只读不续期、403/410 口径），并更新 §3 中“本期不提供会话列表/读取接口”的表述、权限矩阵与附录 A 对照表。设计与测试证据见 `docs/spec/phase4/P4-10-会话历史读取.md`、`docs/process/phase4/2026-11-22-p4-10-evidence.md`；评审记录见 `docs/process/phase4/2026-11-27-api-md-v1.6-chat-history.md`。
> v1.8 变更（2026-11-30，P4-03 流式最终生成，Issue #98，升版随 PR #115 提交评审）：`2026-10-30-decisions.md` D14「本期不做 SSE」按第四阶段任务需求解除，限定为 `/api/chat/stream` 单一入口；§0 数据格式增设 SSE 例外；§3 接口表新增流式行，并修正 `/api/chat` 行权限列与 §0 矩阵不一致的历史遗留（v1.4 起实际要求有效登录，原「公开（游客可用）」为 v1.2 前旧文案）；新增 §3.2 事件协议（`meta`/`delta`/`done`/`error`）、开流前错误口径、落库先于 `done`、半截不显示为成功等行为约定。验证记录见 `docs/process/phase4/2026-11-25-p4-03-stream-evidence.md`；升版记录见 `docs/process/phase4/2026-11-30-api-md-v1.8-chat-stream.md`。
> v1.10 变更（2026-12-01，P4-07 / #117，升版随 PR 提交评审）：新增 §1.6 本人提交与补正（`GET /api/me/submissions`、`GET /api/me/submissions/{id}`、`POST /api/me/submissions/{id}/resubmit`）；§2 状态机补 `rejected → pending`；approve/reject 增加可选 `expected_updated_at`，补正过的条目必须携带版本。升版记录见 `docs/process/phase4/2026-12-01-api-md-v1.10-p4-07-resubmit.md`。

## 0. 通用约定

- 风格：REST，HTTP 方法表意（GET 查询 / POST 创建 / PUT·PATCH 修改 / DELETE 删除）。
- 数据格式：请求与响应均为 JSON；**唯一例外**（v1.8，P4-03）：`POST /api/chat/stream` 的响应体为 SSE（`text/event-stream; charset=utf-8`），事件协议见 §3.2。开流前失败仍按统一 JSON 信封返回状态码。
- **路径不含尾斜杠**：所有接口路径以不带尾斜杠的形式定义与调用（如 `/api/chat` 而非 `/api/chat/`）；服务端不得依赖 307 重定向处理带斜杠请求。
- **统一响应信封**：除 `/test/hello` 外，所有接口的响应体统一为：

```json
{ "code": 0, "message": "ok", "data": { } }
```

  - `code`：整数。`0` 表示成功；非 0 表示失败，**与 HTTP 状态码一致**（如 400、404、409、410、429、500）。
  - `message`：字符串。成功时为 `"ok"`；失败时为**可读的中文原因**，前端应直接展示给用户。
  - `data`：成功时的业务数据；失败时为 `{}`。**例外（v1.3 补）**：认证发送限流 429 与"已受理且等待时间可确定"的 SMTP 503 必须返回 `data.retry_after_seconds`（429 同时返回 `Retry-After` 响应头，与正文一致）；细节见 §4.1 与 `docs/spec/phase3/auth_contract.md` §3.1。

- **错误格式**：参数非法、资源不存在、状态冲突、会话过期、频控等失败场景，HTTP 状态码使用对应的 4xx/5xx，**响应体必须是上述信封**（`code != 0`，`message` 给出原因）。不允许返回框架默认的错误结构。
- **权限矩阵**（本期）：

| 能力 | 接口 | 本期权限 | 目标态 |
|---|---|---|---|
| 浏览/筛选/详情 | `GET /api/mentors`、`GET /api/mentors/colleges`、`GET /api/mentors/{id}` | 公开 | 公开 |
| AI 对话 | `POST /api/chat` | **有效登录**（401）；仅创建/继续本人对话（他人/旧匿名会话 403，自己的失效会话 410） | 登录用户 |
| 对话历史 | `GET /api/chat/sessions`、`GET /api/chat/sessions/{id}` | **有效登录**（401）；仅本人有效会话；他人/旧匿名 403，本人失效 410；只读不续期 | 登录用户 |
| 提交条目 | `POST /api/mentors` | **有效登录**（401）+ 宽松频控；服务端记录提交者 | 登录用户 |
| 审核 | `/api/review/**` | **有效登录 Cookie + `X-Admin-Token` 双凭证**（游客 401；仅 Cookie 403） | 管理员 |
| 账号显示名 | `PATCH /api/me` | 有效登录，仅限本人；须来源校验 | 登录用户 |
| 我的兴趣 | `GET /api/me/interests`、`PUT /api/me/interests` | 有效登录，仅限本人；PUT 须来源校验 | 登录用户 |
| 收藏/对比 | 第 5 节 | 本人收藏接口；对比选择由页面管理 | 迭代二 |
| 认证（发送验证码/登录/退出/当前用户） | 第 4 节四个接口 | 公开，须来源校验 | 公开，须来源校验 |

> 注（2026-11-18，v1.4）：认证接口已落地（见第 4 节）；P3-B2 已完成业务接线，AI 对话、提交、审核三行已按实际行为更新（评审升版记录见 §7 冻结记录）。

- **审核鉴权（v1.4 起）**：对结构合法请求按顺序校验——有效登录 Cookie（无 Cookie 返回 401，即使携带正确管理员凭证）→ POST 来源校验（403）→ `ADMIN_TOKEN` 配置就绪（缺失时审核关闭：无登录 401，有登录 503"审核服务暂时不可用"）→ `X-Admin-Token` 常量时间比较（缺失或错误 403"无审核权限"）→ 资源存在性（404）→ 本人限制（403，先于幂等返回）→ 原状态机。
  - `REVIEW_AUTH_ENABLED` 已废弃：**任何取值都执行双凭证校验**，匿名审核旁路已消除；
  - 审核操作者始终取自 Cookie 对应用户，记为内部标识 `user:<UUID>`，不回退固定 `admin`；
  - 禁止审核本人提交（approve/reject/withdraw/restore 四种操作 403"不能审核本人提交的资料"），允许管理员查看本人条目；
  - `ADMIN_TOKEN` 由服务端维护、只在本机 `.env` 配置，不入库；POST 来源校验规则同第 4.3 节。
- **频控**：提交与对话接口按 IP 做宽松频控，本期使用单实例进程内计数；阈值由配置项控制（`SUBMIT_RATE_LIMIT_PER_MINUTE`、`CHAT_RATE_LIMIT_PER_MINUTE`）；超过阈值返回 429，`message` 报出上限。本期不把具体数值写死进契约。
- **时间**：所有时间字段为 ISO 8601 字符串；服务端存 UTC，前端按 Asia/Shanghai 展示。
- 课程 demo 接口（信封规则的**唯一例外**）：`GET /test/hello` 直接返回

```json
{ "message": "hello world" }
```

## 1. 导师知识库（F2/F3）

| 方法 | 路径 | 描述 | 权限 |
|---|---|---|---|
| GET | `/api/mentors` | 分页列出**已发布**导师条目，支持按学院、研究方向、标签筛选 | 公开 |
| GET | `/api/mentors/{id}` | 已发布导师条目详情 | 公开 |
| POST | `/api/mentors` | 提交新导师条目（含外部链接导入），进入待审核队列 | 登录用户 + 频控 |

> **可见性总则**：公开列表、公开详情、AI 检索与引用只认 `status="approved"`；`pending`、`rejected`、`withdrawn` 对公众一律 404，不泄露存在性。管理员通过审核接口查看非公开条目。

### 1.1 导师条目字段

| 字段 | 类型 | 说明 |
|---|---|---|
| `id` | 整数 | 导师条目主键；前后端、URL、引用出处统一使用数字 id |
| `name` | 字符串 | 姓名（示例数据必须为虚构人物） |
| `title` | 字符串 | 职称 |
| `college` | 字符串 | 学院 |
| `major` | 字符串 | 专业；可为空字符串 |
| `research_directions` | 字符串数组 | 研究方向；使用受控词表 |
| `topics` | 字符串数组 | 课题内容 |
| `description` | 字符串 | 导师/课题组简介（自由文本，只允许客观、可核实信息） |
| `homepage_url` | 字符串 | 学术主页链接；示例数据使用保留域名 example.com |
| `papers` | 对象数组 | 论文，`{ "title": 字符串, "url": 字符串 }` |
| `tags` | 字符串数组 | 标签；自由值，筛选时精确匹配 |
| `status` | 字符串 | `pending` / `approved` / `rejected` / `withdrawn` |
| `created_by` | 字符串 | 提交者内部标识；新提交为 `user:<UUID>`（服务端身份，客户端自报无效），种子数据为 `"seed"`，旧匿名提交保留 `"anonymous"`；不返回邮箱或显示名 |
| `created_at` / `updated_at` | 字符串（ISO 8601） | 创建/更新时间 |
| `source_url` | 字符串，可选 | F4 外部链接导入时的来源主页；**服务端只存不抓取** |

管理员查看单条时，额外返回：

| 字段 | 类型 | 说明 |
|---|---|---|
| `embedding_status` | 字符串 | `not_applicable` / `pending` / `ready` / `failed`；非 `approved` 为 `not_applicable` |
| `review_records` | 对象数组 | 历次审核记录，见 2.7；仅 `GET /api/review/{id}` 返回 |

### 1.2 `GET /api/mentors`

查询参数（均可选）：

| 参数 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `page` | 整数 | 1 | 页码，从 1 开始；小于 1 返回 400 |
| `page_size` | 整数 | 20 | 每页条数，1–100；越界返回 400 |
| `college` | 字符串 | — | 按学院筛选，**包含匹配** |
| `research_direction` | 字符串 | — | 按研究方向筛选，**精确匹配**；可重复传参表示多选 |
| `tag` | 字符串 | — | 按标签筛选，**精确匹配**；可重复传参表示多选 |

匹配语义：

- 不同维度之间取**交集**（如 `college` 与 `research_direction` 同时满足）；
- 同一维度多个值取**并集**（任一命中）；
- 只返回 `status="approved"`；默认按 `id` 升序。

响应（HTTP 200）：

```json
{
  "code": 0,
  "message": "ok",
  "data": {
    "items": [
      {
        "id": 12,
        "name": "秦朗",
        "title": "教授",
        "college": "计算机学院",
        "major": "",
        "research_directions": ["计算机体系结构与工程"],
        "topics": ["面向大模型推理的存算一体加速器结构", "近存计算中的数据流调度优化"],
        "description": "研究面向大模型推理的硬件加速结构，关注计算与存储之间的数据搬移开销。",
        "homepage_url": "https://example.com/~qin-lang",
        "papers": [
          { "title": "面向大模型推理的存算一体加速结构（示例）", "url": "https://example.com/papers/12" }
        ],
        "tags": ["体系结构", "硬件加速", "存算一体"],
        "status": "approved",
        "created_by": "seed",
        "created_at": "2026-10-01T00:00:00Z",
        "updated_at": "2026-10-01T00:00:00Z"
      }
    ],
    "total": 1,
    "page": 1,
    "page_size": 20
  }
}
```

- 无匹配：`items: []`、`total: 0`，HTTP 200。
- 参数非法：HTTP 400，信封 `{ "code": 400, "message": "page_size 必须在 1–100 之间", "data": {} }`。

#### 1.2.1 `GET /api/mentors/colleges`

无需登录，不接受分页参数。成功返回统一信封，示例数据为 `{"items":[{"name":"智能学院"},{"name":"计算机学院"}]}`。取所有审核通过的学院名，按第一个中文左括号截断，去除首尾空白、空串和重复值后按 Unicode 升序排列。空结果返回空数组。当前验收数据预期 8 项，数量随数据变化。列表仍按包含关系筛选，提交允许手填。

### 1.3 `GET /api/mentors/{id}`

- 路径参数 `id`：数字 id。
- 成功（HTTP 200）：`data` 为完整导师条目对象（字段同 1.1，不含 `review_records`）。
- 非 `approved` 或不存在：HTTP 404，信封 `{ "code": 404, "message": "导师条目不存在", "data": {} }`。

### 1.4 `POST /api/mentors` 提交导师条目

> 提交即写入 `mentors` 表（`status="pending"`），但不发布、不建索引；审核通过后才对公开查询可见并写入 pgvector。

请求：

```json
POST /api/mentors
Content-Type: application/json

{
  "name": "示例导师",
  "title": "副教授",
  "college": "信息科学技术学院",
  "major": "计算机科学与技术",
  "research_directions": ["人工智能"],
  "topics": ["检索增强生成"],
  "description": "课题组简介（客观信息，可含招生情况与进组要求）",
  "homepage_url": "https://example.com/~example",
  "papers": [
    { "title": "论文标题（虚构示例）", "url": "https://example.com/papers/example" }
  ],
  "tags": ["NLP", "组内有本科生科研项目"],
  "source_url": "https://faculty.example.edu/profile"
}
```

字段约定：

| 字段 | 必填 | 说明 |
|---|---|---|
| `name` | 是 | 去首尾空白后不得为空；长度 ≤ 100 |
| `title` | 是 | 职称；长度 ≤ 50 |
| `college` | 是 | 学院；长度 ≤ 100 |
| `major` | 否 | 专业；长度 ≤ 100 |
| `research_directions` | 是 | 字符串数组，至少 1 项；每项长度 ≤ 50；受控词表校验 |
| `topics` | 否 | 字符串数组；每项长度 ≤ 200 |
| `description` | 否 | 自由文本；长度 ≤ 2000；禁止主观评价 |
| `homepage_url` | 否 | URL 格式校验 |
| `papers` | 否 | 对象数组；`title` 必填，`url` 必填且 URL 格式 |
| `tags` | 否 | 字符串数组；每项长度 ≤ 50 |
| `source_url` | 否 | URL 格式校验；只存不抓取 |

服务端处理：

- 请求体中的 `id`、`status`、`created_by`、`created_at`、`updated_at` 为服务端管理字段，即使传入也忽略；
- 自动填充 `status="pending"`、`created_at`/`updated_at`（服务端时间）；`created_by` 与提交审计 `reviewer` 均取服务端当前用户（`user:<UUID>`），请求体中的 `created_by`、`status`、`role` 等字段即使传入也忽略；
- 生成数字 `id`；同一事务内写入 `mentors` 与一条 `review_records`（`decision="submit"`，`previous_status=null`），用于审核历史；
- 不做网页抓取；`source_url` 仅留痕。

响应（HTTP 201；客户端同时接受 200）：

```json
{
  "code": 0,
  "message": "ok",
  "data": {
    "id": 14,
    "status": "pending",
    "message": "已提交，等待审核"
  }
}
```

错误情形：

| HTTP | `message` 示例 | 触发条件 |
|---|---|---|
| 400 | `name 不能为空` | 必填字段缺失/空白 |
| 400 | `research_directions 至少需要 1 项` | 数组为空 |
| 400 | `research_directions 包含未收录的方向` | 受控词表校验失败 |
| 400 | `homepage_url 格式不合法` | URL 格式失败 |
| 400 | `description 超过 2000 字上限` | 长度超限 |
| 422 | `字段类型不正确` | 类型不符（如 `papers` 不是数组） |
| 429 | `提交过于频繁，请稍后再试` | 超过提交频控 |

降级约定：第一阶段无用户体系时，`created_by` 固定 `"anonymous"`；接口形状不变。数据库不可用时，提交接口返回 503，不静默丢数据。

### 1.5 初始受控词表（`research_directions`）

本期使用与种子数据一致的方向词表；新增方向由管理员维护，不在前端自由输入：

| # | 方向 |
|---|---|
| 1 | 生物系统与计算生物学 |
| 2 | 信息、数据、网络与通信科学 |
| 3 | 信号处理 |
| 4 | 集成电路 |
| 5 | 程序设计系统 |
| 6 | 人工智能 |
| 7 | 控制、智能系统与机器人 |
| 8 | 操作系统与网络 |
| 9 | 数据库管理系统 |
| 10 | 安全 |
| 11 | 理论 |
| 12 | 计算机图形学 |
| 13 | 人机交互 |
| 14 | 计算机体系结构与工程 |

- 方向词表在 backend 实现时落为常量模块（或数据库 `directions` 表），前端从 `GET /api/mentors` 的返回中收集现有方向作为筛选选项；
- `tags` 仍为自由值，但筛选时精确匹配；
- 新增/改名方向须同时更新词表与已有序目，属于迭代一数据维护任务。

### 1.6 本人提交与补正（P4-07，#99）

各接口均从登录 Cookie 解析提交者。未登录返回 401；详情和重提对不存在或其他账号的条目统一返回 404。游客导师查询接口继续只展示 approved。

| 方法与路径 | 成功信封中的 data |
|---|---|
| GET `/api/me/submissions?page=1&page_size=20` | `{items,total,page,page_size}`，按 id 倒序，page ≥ 1，page_size 为 1–100。 |
| GET `/api/me/submissions/{id}` | 原导师条目字段（含 status、updated_at）及 latest_rejection_reason；无驳回记录时为 null。 |
| POST `/api/me/submissions/{id}/resubmit` | `{id,status:"pending",updated_at}`，保留原 id。要求合法 Origin，并沿用提交频控。 |

列表每项与本人详情同形。列表与详情的条目字段为 `mentors` 整行（含 `embedding_status`；`homepage_url`、`source_url` 为空时为 `null`），另加 `latest_rejection_reason`。编辑页回填 name、title、college、major、research_directions、topics、description、homepage_url、papers、tags、source_url；重提以完整业务表单替换旧内容，校验同首次提交。请求另带 `expected_updated_at`（详情返回的含时区时间戳，原样传回）。服务端管理身份与状态。仅本人当前 rejected 版本可重提；状态或版本不符返回 409，客户端应重新读取详情。最新驳回理由在重提后仍可回看。

审核页 approve 和 reject 的 JSON 请求体支持相同的 `expected_updated_at`；reject 同时传 reason。锁内比对失败返回 409，应刷新详情后重新决定。首次提交沿用无版本审核兼容行为；有过补正的条目必须携带版本，缺失同样返回 409。版本检查在本人审核限制之后、幂等判断之前执行。

## 2. 审核（F4，P4-09 起提供管理页面）

> `/admin/review` 管理页面由 P4-09 实现（见 `frontend_architecture.md` §2.7）；接口契约不变，仍可用脚本/curl 或 API 调试工具演示并保留日志与截图。审核接口的 `{id}` 一律指导师条目 id（单表）。
> `REVIEW_AUTH_ENABLED` 已废弃（v1.4 起任何取值都执行双凭证校验）；审核接口要求有效登录 Cookie + `X-Admin-Token`，游客 401、仅 Cookie 403、`ADMIN_TOKEN` 缺失且有登录时 503。

| 方法 | 路径 | 描述 |
|---|---|---|
| GET | `/api/review/pending` | 待审核条目列表（分页） |
| GET | `/api/review/{id}` | 审核视角的条目详情，含 `review_records` 与 `embedding_status` |
| POST | `/api/review/{id}/approve` | 通过：`pending → approved`，触发 embedding |
| POST | `/api/review/{id}/reject` | 驳回：`pending → rejected`，附理由 |
| POST | `/api/review/{id}/withdraw` | 下架：`approved → withdrawn`，附理由 |
| POST | `/api/review/{id}/restore` | 恢复：`withdrawn → pending`，重新审核 |

状态机（唯一合法迁移）：

```text
(提交) → pending
pending → approved | rejected
rejected → pending（原提交者补正）
approved → withdrawn
withdrawn → pending
```

- 非合法迁移返回 409，并在 `data.status` 回带当前状态；
- 通过版本检查后，同一结论重复调用（如已 approved 再 approve、已 rejected 再 reject）返回 200，不重复写审核记录、不重复发布；
- 本人限制（v1.4 起）：approve/reject/withdraw/restore 对本人提交一律 403"不能审核本人提交的资料"，且先于幂等状态返回执行；管理员可以查看本人提交；
- 审核记录只追加，不覆盖；`review_records` 见 2.7。

### 2.1 `GET /api/review/pending`

查询参数：`page`（默认 1）、`page_size`（默认 20，1–100）。只返回 `status="pending"`，按 `created_at` 升序。

响应：

```json
{
  "code": 0,
  "message": "ok",
  "data": {
    "items": [ { "id": 14, "name": "示例导师", "status": "pending", "...": "..." } ],
    "total": 1,
    "page": 1,
    "page_size": 20
  }
}
```

`items` 的字段同 1.1（含全部字段），便于审核脚本直接查看；不返回 `review_records`。

### 2.2 `GET /api/review/{id}`

- 返回任意状态的条目（审核视角），`data` 为：

```json
{
  "item": { "id": 14, "status": "pending", "embedding_status": "not_applicable", "...": "..." },
  "review_records": [
    {
      "id": 31,
      "mentor_id": 14,
      "decision": "submit",
      "reason": "",
      "reviewer": "anonymous",
      "previous_status": null,
      "new_status": "pending",
      "created_at": "2026-10-30T10:00:00Z"
    }
  ]
}
```

- 条目不存在：404。

### 2.3 `POST /api/review/{id}/approve`

无请求体；可选携带版本 `{ "expected_updated_at": "2026-12-01T10:00:00Z" }`（语义见 §1.6）。成功（HTTP 200）：

```json
{
  "code": 0,
  "message": "ok",
  "data": { "id": 14, "status": "approved", "embedding_status": "ready" }
}
```

- 仅 `pending` 可 approve；`approved` 重复调用返回 200（不重复发布、不重复写向量）；
- `rejected`/`withdrawn` 调用返回 409，`data.status` 为当前状态；
- 状态更新与 `review_records` 写入同一事务；
- embedding 采用“先发布、索引尽力而为”：状态先置 `approved`，再尝试写入 `mentor_embeddings`；失败时 `embedding_status="failed"`，不改变审核结论，后台重试；RAG 可降级关键词检索；
- 向量写入成功时 `embedding_status="ready"`；本期同步实现，失败返回 `"failed"`；异步实现留后续迭代。

### 2.4 `POST /api/review/{id}/reject`

请求：

```json
{ "reason": "主页链接无法核实" }
```

- `reason` 必填，去首尾空白后不得为空；长度 ≤ 500；否则 400；
- `expected_updated_at` 可选，语义同 §1.6；补正过的条目必须携带，缺失或过期返回 409；
- 仅 `pending` 可 reject；已 `rejected` 重复调用返回 200（不覆盖原理由）；`approved`/`withdrawn` 返回 409；
- 成功：

```json
{
  "code": 0,
  "message": "ok",
  "data": { "id": 14, "status": "rejected", "reason": "主页链接无法核实" }
}
```

- 写一条 `review_records`（`decision="reject"`，`new_status="rejected"`）。

### 2.5 `POST /api/review/{id}/withdraw`

请求：

```json
{ "reason": "来源失效，暂停公开" }
```

- `reason` 必填，长度 ≤ 500；
- 仅 `approved` 可 withdraw；已 `withdrawn` 重复调用返回 200；其他状态返回 409；
- 成功：`{ "id": 14, "status": "withdrawn", "reason": "..." }`；
- 写 `review_records`；删除或失效 `mentor_embeddings` 对应行；即使清理失败，RAG 返回引用前必须复核 `status="approved"`。

### 2.6 `POST /api/review/{id}/restore`

无请求体。

- 仅 `withdrawn` 可 restore；`pending` 重复调用返回 200；其他状态返回 409；
- 成功：`{ "id": 14, "status": "pending" }`；
- 写 `review_records`（`decision="restore"`，`new_status="pending"`）；不自动发布，需重新 approve。

### 2.7 `review_records` 形状

```json
{
  "id": 31,
  "mentor_id": 14,
  "decision": "submit | approve | reject | withdraw | restore",
  "reason": "",
  "reviewer": "anonymous",
  "previous_status": null,
  "new_status": "pending",
  "created_at": "2026-10-30T10:00:00Z"
}
```

- 追加式，不更新、不删除；
- `reviewer`：审核操作者内部标识；新记录为 `user:<UUID>`（取自登录 Cookie，不回退固定 `admin`）；旧 `anonymous` / `seed` 原样保留；
- `previous_status` 对 `submit` 为 `null`。

## 3. AI 对话（F1）

| 方法 | 路径 | 描述 | 权限 |
|---|---|---|---|
| POST | `/api/chat` | 发送用户消息，返回 AI 回答及知识库出处 | 有效登录（401）；仅创建/继续本人对话（他人/旧匿名会话 403，自己的失效会话 410） |
| POST | `/api/chat/stream` | 发送用户消息，最终答案正文以 SSE 逐段返回（v1.8，P4-03） | 同 `/api/chat`（有效登录） |
| GET | `/api/chat/sessions` | 列出本人有效会话（最近活动倒序、分页） | 有效登录（401） |
| GET | `/api/chat/sessions/{session_id}` | 读取本人有效会话的消息（`id` 升序、分页） | 有效登录（401）；他人/旧匿名 403；本人失效 410 |

请求：

```json
{
  "message": "我想做体系结构方向的科研，有哪些导师？",
  "session_id": "可选；首次不传"
}
```

- `message`：必填；去首尾空白后非空；长度 ≤ 2000；超限 400。
- `session_id`：可选。**由后端签发**：
  - 首次请求不传（或传空字符串），后端新建会话（绑定当前登录用户）并在响应返回新 `session_id`；
  - 后续请求原样回传；后端按该键维护多轮上下文；
  - 传 `session_id` 时**先校验归属再续期**：仅会话所有者可继续；他人或旧匿名会话（`user_id IS NULL`，不可认领）返回 403"无权访问该对话"，即使已过期也先 403；
  - 本人会话过期、不存在或非法 ID 返回 410，`message` 说明会话已失效，前端应开新会话；
  - 归属/失效拒绝路径不读取上下文、不续期、不追加消息、不调用 RAG（无业务副作用）；
  - `session_id` 不是身份凭证，不得据此放行任何受限操作。
- `history` 等其他字段：**不支持**，收到即忽略，不报错；多轮上下文由服务端按 `session_id` 维护。
- v1.5 起提供会话列表与详情读取（见 §3.1），前端刷新后可找回有效对话；删除、重命名、搜索、导出与旧匿名会话认领仍不提供。

响应（HTTP 200）：

```json
{
  "code": 0,
  "message": "ok",
  "data": {
    "session_id": "b7c3...",
    "reply": "根据知识库，体系结构方向有两位导师……",
    "references": [
      {
        "mentor_id": 12,
        "mentor_name": "秦朗",
        "field": "research_directions",
        "snippet": "研究方向：计算机体系结构与工程",
        "url": "/mentors/12",
        "reason": "研究方向为计算机体系结构与工程，与提问方向一致"
      }
    ],
    "no_relevant_info": false,
    "answer_basis": "knowledge_base",
    "suggested_replies": [],
    "reply_selection_mode": "single",
    "interest_suggestions": []
  }
}
```

- `references[].mentor_id`：数字 id；`url` 固定 `/mentors/{id}`；
- `references[].field`：`research_directions` / `topics` / `description` / `tags` / `papers` 之一；
- `references[].snippet`：条目内客观文本片段，≤ 200 字；
- `references[].reason`：LLM 重排给出的客观选择理由，只引用条目内客观字段，不得编造；重排不可用时为模板化理由（引用命中字段名）；
- 引用条目必须 `status="approved"`；返回前复核状态，`withdrawn` 不得出现；
- `answer_basis`（v1.13，#132）：`knowledge_base`（知识库依据）/ `general`（通用建议，非知识库内容）/ `mixed`（知识库 + 明确标注的通用建议）/ `clarification`（澄清问题）。仅 `knowledge_base`/`mixed` 附非空 `references`；`general`/`clarification` 引用为空。混合回答正文以「（以下为通用建议，非知识库内容）」分节，导师事实仍只来自知识库；
- `no_relevant_info`（v1.13 语义，v1.14 补充）：**仅当本轮执行了导师检索且检索结果中没有与当前问题相关的资料时为 true；未执行导师检索（通用/澄清/探索轮）恒为 false。** `references=[]` 不再推出该标志——是否使用知识库依据由 `answer_basis` 表达，两者独立判定；探索、澄清和一般方向解释的 `references=[]` 是正常无引用正文，前端照常展示正文；
- `suggested_replies`（v1.13 引入，v1.14 校验细化）：字符串数组，可点击选项/建议下一步。逐项去首尾空白、按首次出现顺序精确去重；1 个或 5 个有效选项均保持可用，不设数量与文本长度拒绝规则；原始非数组、任一元素非字符串或空白项时整组归一为 `[]`；缺失或空数组表示无选项；
- `reply_selection_mode`（v1.14，#128）：`single` 或 `multiple`；缺失按 `single`；显式非法值（含 `null`）归一为空选项与 `single`；与 `suggested_replies` 独立校验；JSON 与 SSE `done` 同字段同语义；
- `interest_suggestions`（v1.11，P4-02 / #102）：字符串数组，取值同 §1.5 研究方向词表。当前消息中**明确出现**且**尚未确认保存**的方向作为候选返回；已确认的标签不再重复出现；无候选时为 `[]`。候选只做建议：界面展示、用户勾选确认后经 `PUT /api/me/interests` 保存（§4.4），服务端不自动写入画像；字段缺省或为空时沿用普通对话行为，旧客户端忽略该字段即可兼容。

行为约定：

- 每条有效输入得到与当前问题及上下文相关的回应（v1.13，#132）：由回复决策服务（`reply_decision`，JSON 与 SSE 共用入口）判断本轮路径——`mentor_search`（检索导师资料并基于知识库回答）、`general_reply`（通用回答，明确标注非知识库内容，不附导师引用）、`clarify`（生成聚焦澄清问题并可带建议问题）。当前输入与本轮明确修正优先；历史只用于理解指代、省略与对话进展，不把旧请求自动当成本轮请求；短输入（含「。」等纯标点）由决策结合上下文判断，不按标点或长度特判；
- 检索到相关条目：`answer_basis` 为 `knowledge_base`（含通用建议分节时为 `mixed`），`references` 非空，`reply` 基于知识库候选生成（生成同时接收当前原话与近期上下文）；
- 检索不到（执行了检索）：`no_relevant_info=true`，正文包含资料不足说明并继续给通用建议或澄清（`answer_basis` 为 `general`/`clarification`），`references=[]`，不编造导师；未配置 LLM 时回退固定澄清引导文案与建议问题（`degraded` 含 `general`）；
- 通用问题（未触发导师检索）：`answer_basis=general`、`no_relevant_info=false`、`references=[]`；具体导师事实（姓名、招生情况、指导方式）不得用模型记忆回答，须说明知识库缺少该信息；
- 澄清轮：`answer_basis=clarification`、`no_relevant_info=false`、`references=[]`；照常创建/续期会话、落 user 与 assistant 消息；
- 探索/引导轮（v1.14）：`references=[]`、`no_relevant_info=false`，正文正常展示；可附带 `suggested_replies` 与 `reply_selection_mode`（见 §3.3）；
- 回复决策失败（LLM 已配置但调用/解析失败）：返回 503 信封「暂时无法理解你的问题，请换个说法或重试」（JSON 请求直接返回；SSE 请求开流前返回），**不回退为原始消息走导师检索**，不落 assistant 消息；模型未配置时决策降级为 `mentor_search`（`degraded` 含 `decision`），沿用关键词/Mock 降级链路；
- 多轮上下文与兴趣画像参与决策：总结失败降级口径由决策降级覆盖；画像只在当前问题未指明研究方向时并入检索串（问题优先）；
- 向量召回 K=10 候选，LLM 重排后展示 3 条（配置 `RAG_RECALL_K=10`、`RAG_RETURN_K=3`）；
- 逐层降级（关键词检索 / mock 生成）时响应结构不变；LLM 已接入 DeepSeek V4.1 Flash（`deepseek-flash`），embedding 方案见 `backend_architecture.md`；
- 参数非法：400/422；未登录：401；权限不足/来源不受信任/他人会话：403；会话过期：410；频控：429；服务端异常：500。错误体均为信封，例如：

```json
{ "code": 410, "message": "会话已失效，请开启新会话", "data": {} }
```

```json
{ "code": 429, "message": "请求过于频繁，请稍后再试", "data": {} }
```

### 3.1 会话历史（v1.5 追加）

> 目标：用户刷新页面后可找回本人有效对话，并继续用 `POST /api/chat` 续聊。
> 两个接口均为**只读**：不续期、不更新 `last_active_at` / `expires_at`、不触发 RAG、不写 `messages`；来源校验只针对 POST，GET 不校验 `Origin`。

#### 3.1.1 `GET /api/chat/sessions`

查询参数：

| 参数 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `page` | 整数 | 1 | 页码，从 1 开始；小于 1 返回 400 |
| `page_size` | 整数 | 20 | 每页条数，1–100；越界返回 400 |

匹配与排序：

- 只返回 `user_id = 当前用户 AND expires_at > now()` 的会话；他人会话、历史匿名会话（`user_id IS NULL`）、本人过期会话均不出现；
- 排序：`last_active_at` 倒序；相同时按 `session_id` 倒序兜底，保证分页稳定。

响应（HTTP 200）：

```json
{
  "code": 0,
  "message": "ok",
  "data": {
    "items": [
      {
        "session_id": "b7c3...",
        "created_at": "2026-11-22T03:00:00Z",
        "last_active_at": "2026-11-22T03:05:00Z",
        "expires_at": "2026-11-29T03:05:00Z",
        "message_count": 6,
        "title": "我想做体系结构方向的研究",
        "last_message": "根据知识库，体系结构方向有两位导师……"
      }
    ],
    "total": 1,
    "page": 1,
    "page_size": 20
  }
}
```

- `total`：本人有效会话总数（不是当前页条数）；
- `message_count`：该会话消息总数；
- `title`：会话标题，取该会话按消息 `id` 升序的**首条有效用户消息**。先去除首尾空白，并把连续空白（含换行、制表符）整理为一个空格；整理后至少包含一个 Unicode 字母、数字或 CJK 字符才算有效，纯标点、纯空白、纯符号/emoji 的首条消息跳过、继续看下一条；没有有效用户消息时为空字符串。标题按 Unicode 码点截断至 30 字，超过 30 字追加省略号 `…`，恰好 30 字不追加（组合 emoji 可能被按码点截断，但不产生非法字符）。标题由已有消息实时计算，不新增数据库列；列表批量取得标题，不逐会话查询；
- `last_message`：最后一条消息正文去首尾空白后截断至 100 字（超出直接截断，不加省略号）；无消息时为空字符串；不返回 `citations`。该字段语义不变，与 `title` 相互独立，标题不能用改写 `last_message` 的方式得到；
- 兼容性：`title` 为新增字段，旧客户端忽略该字段即可，无破坏性变更，不要求迁移；
- 无会话：`items: []`、`total: 0`，HTTP 200；
- 未登录：401；分页参数越界：400；数据库不可用：503；错误体均为信封。

#### 3.1.2 `GET /api/chat/sessions/{session_id}`

- 路径参数 `session_id`：后端签发的 UUID 字符串。
- 查询参数同 3.1.1。

校验顺序（拒绝路径无任何写入）：

1. 未登录 → 401 `登录已失效，请重新登录`；
2. `page` / `page_size` 越界 → 400；
3. 归属与有效期（归属先于 TTL）：
   - 他人或旧匿名会话（`user_id IS NULL`）→ 403 `无权访问该对话`，即使已过期也先 403；
   - 会话不存在、`session_id` 非法、或本人会话 `expires_at <= now()` → 410 `会话已失效，请开启新会话`。

响应（HTTP 200）：

```json
{
  "code": 0,
  "message": "ok",
  "data": {
    "session_id": "b7c3...",
    "created_at": "2026-11-22T03:00:00Z",
    "last_active_at": "2026-11-22T03:05:00Z",
    "expires_at": "2026-11-29T03:05:00Z",
    "items": [
      {
        "id": 101,
        "role": "user",
        "content": "我想做体系结构方向的研究",
        "citations": [],
        "suggested_replies": [],
        "reply_selection_mode": "single",
        "no_relevant_info": false,
        "created_at": "2026-11-22T03:04:00Z"
      },
      {
        "id": 102,
        "role": "assistant",
        "content": "根据知识库，体系结构方向有两位导师……",
        "citations": [
          {
            "mentor_id": 12,
            "mentor_name": "秦朗",
            "field": "research_directions",
            "snippet": "研究方向：计算机体系结构与工程",
            "url": "/mentors/12",
            "reason": "研究方向与提问一致"
          }
        ],
        "suggested_replies": [],
        "reply_selection_mode": "single",
        "no_relevant_info": false,
        "created_at": "2026-11-22T03:05:00Z"
      }
    ],
    "total": 2,
    "page": 1,
    "page_size": 20
  }
}
```

- `items` 按消息 `id` 升序；`citations` 为该条 assistant 消息落库的 `references` 原样（无引用时为 `[]`）；
- 每条 `items[]` 含 `suggested_replies`、`reply_selection_mode`、`no_relevant_info`（v1.14，见 §3.3）：从该消息规范化后的内部附加数据填充；旧消息或空附加数据缺省为 `suggested_replies=[]`、`reply_selection_mode="single"`、`no_relevant_info=false`；`no_relevant_info=true` 的新无结果回复在历史中保持为 `true`；
- 内部引导摘要 `guidance_state` 不通过历史接口公开；服务端继续对话时按最新一条 assistant 的 `interaction` 决定是否处于引导态，缺失、为 null 或非法表示未激活，不向更早消息回溯（存储结构见 `database_schema.md` §11）；
- 前端可操作规则：只有历史最后一条成功 AI 消息且末尾无用户回答时，其选项可操作；已回答问题的选项保留展示但禁用；历史末尾为用户消息时旧选项全部禁用；
- `total` 为该会话消息总数；翻页直到 `page * page_size >= total` 即可取回全部历史，超出末页返回空 `items`；
- 读取**不续期**：重复调用不改变 `expires_at` / `last_active_at`；随后 `POST /api/chat` 带同一 `session_id` 仍可续聊（写路径照常续期）。

### 3.2 `POST /api/chat/stream`（SSE 流式，v1.8）

请求体与 `POST /api/chat` **完全一致**（`message` / `session_id`；`history` 等未知字段忽略）。保留
`POST /api/chat` 不变；流式为新增并行入口，前端按需选择。

**响应**：`200` + `Content-Type: text/event-stream; charset=utf-8`，响应头 `Cache-Control: no-store`、
`Connection: keep-alive`、`X-Accel-Buffering: no`（反向代理不整段缓冲）。

事件按序为 `meta → delta* → done`；任何失败改为发一个 `error` 后立即终止。事件体为单行 JSON：

```text
event: meta
data: {"session_id":"b7c3…"}

event: delta
data: {"text":"根据知识库，体系结构方向"}

event: done
data: {"session_id":"b7c3…","references":[{"mentor_id":12,"mentor_name":"秦朗","field":"research_directions","snippet":"研究方向：计算机体系结构与工程","url":"/mentors/12","reason":"研究方向为计算机体系结构与工程，与提问方向一致"}],"no_relevant_info":false,"degraded":[],"answer_basis":"knowledge_base","suggested_replies":[],"reply_selection_mode":"single","interest_suggestions":[]}

event: error
data: {"code":"generation_failed","message":"生成中断，请重试","session_id":"b7c3…","retryable":true}
```

- `meta`：开流即发，只带 `session_id`（前端后续轮次原样回传）；
- `delta`：正文增量片段，`text` 为 UTF-8 原文；客户端按到达顺序拼接，`done` 不回传全文；
- `done`：最终引用与标志——`references`（形状同 §3，含 `status="approved"` 复核）、`no_relevant_info`
  （v1.13 语义：仅当本轮执行导师检索且无相关资料时为 true）、`degraded`（取值同 §3 降级口径，另含
  `visibility`：生成前后可见性复核剔除了条目）、`answer_basis` / `suggested_replies` / `reply_selection_mode`
  （v1.13 引入 `suggested_replies`；v1.14 增加 `reply_selection_mode`，与 §3 JSON 回包及 §3.3 同字段同语义）、
  `interest_suggestions`（v1.11：见 §3 响应说明与 §4.4）；成功 `done` 送达后前端才启用本轮选项，
  `meta → delta* → done` 顺序与失败终止语义不变；
- `error`：`code` 为稳定机器码：`generation_failed`（已输出后生成失败）、`empty_generation`（正文为空）、
  `visibility_changed`（生成中引用条目下架）、`storage_failed`（落库失败）、`internal_error`。

**帧与分片**：每帧为 `event: <name>\n` + `data: <单行 JSON>\n` + 空行；JSON 转义保证 `data` 恒为单行。
网络可能把一帧拆到多个 TCP 分片（也可能拆在多字节 UTF-8 字符或空行分隔符中间），客户端必须按空行
重组帧、按整体解码。

**行为约定**：

- 开流前失败（鉴权 401 / 来源 403 / 频控 429 / 参数 400·422 / 会话 403·410 / 检索 503 / **决策失败 503**）按 §0 JSON 信封
  返回状态码，**不开流**；开流后失败只能用 `error` 事件表达；
- 服务端复用检索、重排、鉴权与会话写入：user 消息照常先落库；**未完成正文不写成助手回复**——
  生成中断/失败/客户端断开时 `messages` 中不新增 assistant 行；
- `done` 严格在 assistant 消息与 `citations` 落库（提交点 C）之后发送：客户端收到 `done` 即可从会话
  历史（P4-10 读取接口）读到完整正文与引用；半截正文不得显示为成功；
- 引用可见性覆盖最终引用：开流前复核一次，生成结束后再复核一次；生成中条目下架（`withdrawn` 等）→
  发 `error(visibility_changed)` 终止，不把已流出草稿落库（已发出的正文无法撤回，缓冲整段会失去流式
  意义，故取"终止"而非"替换草稿"）；
- 降级矩阵与 §3 一致：未配置 LLM 或**首 token 前**生成失败 → Mock 拼装分片输出并在 `done.degraded`
  标记 `generate`；**已输出正文后**生成失败 → `error(generation_failed)` 终止，不降级替换（避免拼接出
  两种来源混杂的半截回复）；
- 无候选：`delta` 发固定文案「知识库中暂无相关信息」（单段），`done.no_relevant_info=true`、
  `references=[]`，不调用 LLM；
- 客户端断开：服务端停止生成且不落库 assistant（历史中该轮只有 user 消息）；
- 本期范围：只流式化最终答案正文；推理过程输出、后台生成、断点续传不在本期（`reasoning_content`
  等推理字段不外发）。

### 3.3 对话引导选项字段与提交契约（v1.14，#128）

JSON 响应 `data`、SSE `done.data`、历史详情每条 `items[]` 使用下列字段：

| 字段 | 类型 | 缺省与兼容规则 |
|---|---|---|
| `suggested_replies` | `string[]` | 缺失或空数组表示无选项 |
| `reply_selection_mode` | `single` 或 `multiple` | 缺失按 `single`；显式非法值（含 `null`）停用该组选项 |
| `no_relevant_info` | `boolean` | JSON/SSE 沿用现有必填规则；旧历史缺失时为 `false` |

校验规则：

- 选项逐项去除首尾空白，按首次出现顺序精确去重；1 个或 5 个有效选项都保持可用；「通常 2–4 个」用于生成提示和界面设计，不作为数量拒绝条件；不新增文本长度拒绝规则；
- 原始非数组、任一元素非字符串或空白项时，整组选项归一为 `[]`；
- 非法模式归一为空选项和 `single`（显式 `null` 视为非法模式）；选项与状态独立校验，合法部分保留；
- 字段默认值为 `suggested_replies=[]`、`reply_selection_mode="single"`、`no_relevant_info=false`、`guidance_state=null`；
- 正文与自由输入在新选项字段异常时保持可用；原有 SSE、引用和兴趣候选校验沿用；
- 探索、澄清与一般方向解释的无引用回答使用 `references=[]`、`no_relevant_info=false`，正常展示正文；导师检索确实无结果时使用 `references=[]`、`no_relevant_info=true`，说明情况并引导调整条件。

选项提交：

- 选项文本直接展示；单选确认发送所选原文；多选按展示顺序拼成 `我选择：选项一；选项二`，一次确认提交一条普通用户消息；
- 请求保持 `{message, session_id?}`，沿用现有消息长度校验与错误处理；每次确认产生一次发送请求；
- JSON/SSE 的选项、模式、兴趣候选与无结果标志一致；SSE 使用 `meta → delta* → done`，选项在成功 `done` 后启用；
- `messages.interaction` 保存选项、选择模式、无结果标志与内部 `guidance_state` 摘要（结构见 `database_schema.md` §11）：user 消息存 `{}`，assistant 保存规范化完整对象；内部摘要仅服务端继续对话使用，不在历史 HTTP 回包公开；
- 服务端读取引导态以按 `id` 倒序的最新一条 assistant 为准；该消息附加数据为空、版本不支持、状态缺失/为 null/非法时返回未激活（`None`），不向更早消息回溯；
- 公共固定样例见 `docs/spec/phase4/chat_guidance_examples.json`（`{"cases":[{"name","input","expected"}]}`）：数据校验样例使用 `options`/`mode`，历史样例使用 `messages`（`expected` 含公开字段、`options_enabled` 与 `guidance_state`），回复样例使用公开回复字段。

## 4. 用户与认证（F5）

> 契约权威来源：`docs/spec/phase3/auth_contract.md`（T1 定稿）。本节只列前后端联调必需的接口形状、错误码与 Cookie 约定；字段级规则、事务、限流与清理细节以该契约附录 A 为准。
>
> 实现状态（2026-11-17，P3-B2 已接线）：四个认证接口落地（`backend/app/routers/auth.py`，迁移 `20261114_0002`）；**业务接口鉴权已完成接线**——`POST /api/chat`、`POST /api/mentors` 要求有效登录，`/api/review/**` 执行双凭证，权限/错误行为见第 0 节矩阵与第 3 节归属规则。
>
> #147 已实现（2026-12-21）：`PATCH /api/me` 允许已登录用户修改自己的显示名，见 §4.5。

登录方式：北大邮箱验证码（仅 `@stu.pku.edu.cn`、`@pku.edu.cn`）；首次登录自动创建普通账号，已有邮箱复用账号；登录态为 HttpOnly Cookie `pku_auth`（`Path=/api`、`SameSite=Lax`、不设置 `Domain`），服务端保存登录记录并支持撤销；有效期自签发起固定 24 小时，不续期。

| 方法 | 路径 | 描述 | 权限 |
|---|---|---|---|
| POST | `/api/auth/email-code` | 发送登录验证码，返回再次发送前的最短等待秒数 | 公开，须来源校验 |
| POST | `/api/auth/login` | 校验验证码并登录（首次自动建号），通过 `Set-Cookie` 签发凭证 | 公开，须来源校验 |
| POST | `/api/auth/logout` | 服务端撤销当前登录态并清除 Cookie（幂等） | 须来源校验 |
| GET | `/api/auth/me` | 返回当前登录用户与到期时间，不续期、不重发 Cookie | 需有效 Cookie |
| PATCH | `/api/me` | 修改当前登录用户的显示名，返回更新后的用户对象 | 需有效 Cookie，须来源校验 |

### 4.1 请求与响应形状

`POST /api/auth/email-code`：

```json
{ "email": "example1234@stu.pku.edu.cn" }
```

成功（HTTP 200；`retry_after_seconds` 为实际剩余等待秒数，不硬编码 60/300）：

```json
{ "code": 0, "message": "ok", "data": { "retry_after_seconds": 57 } }
```

`POST /api/auth/login`：

```json
{ "email": "example1234@stu.pku.edu.cn", "code": "012345" }
```

成功（HTTP 200；凭证只在 `Set-Cookie` 中，正文不含 token，也不返回 `role` / `is_new_user`）：

```json
{
  "code": 0,
  "message": "ok",
  "data": {
    "user": {
      "id": "00000000-0000-4000-8000-000000001234",
      "email": "example1234@stu.pku.edu.cn",
      "display_name": "北大用户1234"
    },
    "expires_at": "2026-11-15T04:00:00Z"
  }
}
```

`GET /api/auth/me` 返回与登录成功相同的 `data`；`POST /api/auth/logout` 成功返回 `{"code": 0, "message": "ok", "data": {}}` 并清除 Cookie，无 Cookie 或凭证已失效同样返回 200。

`PATCH /api/me`（#147，详见 §4.5）：

```json
{ "display_name": "张三" }
```

成功（HTTP 200；`data` 为更新后的用户对象，字段与 `/api/auth/me` 的 `user` 相同）：

```json
{
  "code": 0,
  "message": "ok",
  "data": {
    "id": "00000000-0000-4000-8000-000000001234",
    "email": "example1234@stu.pku.edu.cn",
    "display_name": "张三"
  }
}
```

- 时间字段为带 `Z` 的 ISO 8601 UTC 字符串，前端按 Asia/Shanghai 展示；
- 认证响应与携带本人身份的响应均带 `Cache-Control: no-store`；
- 失败响应 `data` 为空，**例外**：429 必须返回 `data.retry_after_seconds`（且 `Retry-After` 响应头与正文一致）；已受理且等待时间可确定的 SMTP 503 也返回该字段；
- 等待秒数为后端计算的非负整数、向上取整；多项限制同时触发时取最长者。

### 4.2 认证错误码

| 场景 | HTTP / code | message |
|---|---|---|
| 邮箱格式/域名不合法 | 400 | 请输入有效的北大邮箱 |
| 验证码字符串不为 6 位 ASCII 数字 | 400 | 验证码须为6位数字 |
| 码错误、过期、已消费、已作废或次数耗尽 | 400 | 验证码错误或已失效 |
| Cookie 缺失、损坏、过期、撤销或无对应有效用户 | 401 | 登录已失效，请重新登录 |
| `Origin` 缺失、`null`、非法或不在白名单 | 403 | 请求来源不受信任 |
| 发送验证码限流（60 秒冷却 / 邮箱 5 次每小时 / IP 100 次每小时） | 429 | 请求过于频繁，请稍后重试 |
| SMTP 明确失败或整体期限超时 | 503 | 验证码发送失败，请稍后重试 |
| 数据库等必要服务不可用、配置缺失 | 503 | 服务暂时不可用，请稍后重试 |
| `PATCH /api/me` 显示名为空、超过 20 个 Unicode 码点、含控制字符/换行或含不支持字符 | 400 | 显示名不能为空 / 显示名不能超过 20 个字符 / 显示名不能包含控制字符或换行 / 显示名包含不支持的字符 |
| 缺字段、类型错误、多余字段 | 422 | 中文参数校验原因 |

### 4.3 来源校验、Cookie 与配置就绪

- 所有 POST（含认证、AI、提交、审核）和 `PUT /api/me/interests`、`PATCH /api/me` 执行严格 `Origin` 白名单校验：来源须与配置中某个完整 `scheme://host:port` 完全相等，缺失/`null`/不匹配返回 403；
- Cookie 属性：`HttpOnly`、`SameSite=Lax`、`Path=/api`、不设置 `Domain`、`Max-Age=86400`；本地/SSH 隧道模式 `Secure=false`，公开 HTTPS 必须 `true`；清除时使用相同 name/path 并设 `Max-Age=0`；
- 配置缺失时按能力关闭：SMTP 缺失 → 发送 503（正式受理前拒绝，不扣额度、不作废旧码）；验证码或限流 HMAC key 缺失 → 发送/验证码登录 503；`AUTH_ALLOWED_ORIGINS` 或 Cookie 配置缺失 → 认证与受保护接口 503；`ADMIN_TOKEN` 缺失 → 审核关闭（无登录 401，有登录 503"审核服务暂时不可用"）；公开导师浏览照常可用；
- 前端 `fetch` 使用 `credentials: 'same-origin'`；凭证不进入响应正文、`localStorage`、URL 或日志。

### 4.4 账号兴趣（P4-01 / #96）

| 方法 | 路径 | 行为 |
|---|---|---|
| GET | `/api/me/interests` | 读取本人已保存的兴趣标签。新账号或未保存过兴趣的既有账号返回 `[]`。 |
| PUT | `/api/me/interests` | 整体替换本人已保存的兴趣标签，空数组清空。未提供 `If-Match` 时以最后一次成功写入为准。 |

PUT 请求体为 `{"tags":["人工智能"]}`。GET 和 PUT 成功均返回 HTTP 200 和 `{"code":0,"message":"ok","data":{"tags":["人工智能"]}}`，响应带 `Cache-Control: no-store`。后端从登录 Cookie 对应的身份定位账号。请求最多提交 14 项原始标签，每项最多 50 字符。标签使用 §1.5 的研究方向词表，去首尾空白，按首次出现顺序去重。

GET 和成功的 PUT 返回 `ETag`。提交候选兴趣时把读取画像获得的单个 `ETag` 原样放入 `If-Match`；服务端对本人画像原子校验再写入。收到 412 时读取最新画像，更新预览并等待用户再次确认。

| HTTP / code | 场景 |
|---|---|
| 400 | 存在空白或词表外标签，整次写入被拒绝 |
| 401 | 无有效登录 |
| 403 | PUT 的 `Origin` 缺失、为 `null` 或不在白名单 |
| 412 | `If-Match` 与当前账号画像快照不匹配，本次写入被拒绝 |
| 422 | JSON 畸形、`tags` 缺失、不是字符串数组、标签超限，或请求包含额外字段 |
| 503 | 身份配置或数据库不可用 |

#102 已实现（v1.11）：`POST /api/chat` 响应 `data` 与 `POST /api/chat/stream` 的 `done` 事件均返回可选字段 `interest_suggestions: string[]`（同词表、同语义，详见 §3）。界面展示候选，由用户勾选并确认后用上述 PUT 保存最终集合。字段缺省或为空时沿用普通对话行为。

### 4.5 账号显示名（#147）

| 方法 | 路径 | 行为 |
|---|---|---|
| PATCH | `/api/me` | 修改当前登录用户的显示名，返回更新后的用户对象 |

请求体仅包含 `display_name`（字符串）；包含其他字段、缺少该字段或类型错误返回 422。成功返回 HTTP 200、`Cache-Control: no-store` 与通用信封，`data` 为用户对象（字段与 `/api/auth/me` 的 `user` 相同，至少含 `id`、`email`、`display_name`）：`{"code":0,"message":"ok","data":{"id":"…","email":"…","display_name":"…"}}`。

- 需要有效登录 Cookie；无有效登录返回 401。仅修改登录身份对应的本人记录，请求参数不能指定其他用户；
- 沿用现有严格 `Origin` 白名单校验（PATCH 已纳入 §4.3 约定）：来源缺失、`null` 或不匹配返回 403；
- 校验顺序：先拒绝控制字符与换行（含制表符、零宽等控制/格式字符，含首尾），再去掉首尾空白后按 Unicode 码点计长度须为 1–20；允许中英文、数字、空格与常用标点；不要求唯一（邮箱才是唯一身份，重名继续用脱敏邮箱区分）；
- 校验失败返回 400 和明确的中文 `message`，不返回堆栈或内部细节，原显示名保持不变；
- 仅更新 `users.display_name` 与 `users.updated_at`；无需数据库迁移。登录身份、邮箱、密码、会话归属与审核权限均不变，也不保留审核/提交历史中的显示名快照；
- 未修改过的用户继续使用默认名「北大用户XXXX」；修改成功后刷新、重新登录仍返回新显示名；数据库或身份配置不可用返回 503。

| HTTP / code | 场景 |
|---|---|
| 400 | 显示名为空、超过 20 个 Unicode 码点、含控制字符/换行或含不支持字符 |
| 401 | 无有效登录 |
| 403 | `Origin` 缺失、为 `null` 或不在白名单 |
| 422 | JSON 畸形、缺少 `display_name`、类型错误或包含多余字段 |
| 503 | 身份配置或数据库不可用 |

## 5. 收藏与对比（F6）

登录后使用同源 Cookie。账号从服务端会话取得。PUT 和 DELETE 还需携带命中白名单的 Origin。成功均返回 HTTP 200 和通用信封，表中为 `data` 字段。

| 方法与路径 | 成功响应及语义 |
|---|---|
| GET `/api/me/favorites?page=1&page_size=20` | `{items, total, page, page_size}`。只包含本人收藏中当前已公开的导师，按导师 ID 升序排列。每项与公开导师详情字段一致。 |
| GET `/api/me/favorites/{mentor_id}` | `{"mentor_id": 42, "is_favorite": false}`。详情页可直接初始化收藏按钮。 |
| PUT `/api/me/favorites/{mentor_id}` | 无请求体，设置收藏并返回 `{"mentor_id": 42, "is_favorite": true}`。重复和并发请求得到相同结果。 |
| DELETE `/api/me/favorites/{mentor_id}` | 无请求体，取消本人收藏，返回 `{"mentor_id": 42, "is_favorite": false}`。未收藏、已下架或不存在均可重复取消。 |

页码从 1 开始，每页默认 20 条，可设为 1–100；越界数值返回 400。空页的 `items` 为 `[]`，`total` 仍是本人可见收藏总数。查询状态和新增收藏对缺失、待审、驳回、下架的导师统一返回 404。下架后关系保留，列表和总数立即隐藏该导师；再次公开后仍在本人名单内，除非已取消。

游客请求返回 401，写请求来源校验失败返回 403。仅种子模式不支持持久化收藏，已登录访问返回 503。P4-06 的并排对比可使用列表的公开字段及详情链接；选中的 2–3 位导师由页面管理。

## 6. 与 v1.1 的差异 / 变更说明

| 变更 | v1.1 | v1.2 |
|---|---|---|
| 版本效力 | 2026-10-28 冻结（签字未补） | v1.1 降回草案；v1.2 一次性冻结 |
| 审核对象 | 未明确 id 指提交还是条目 | 单表，id=导师条目 id；补状态机、409、幂等、审核记录 |
| 下架/恢复 | 无 | 新增 `withdrawn` 与 withdraw/restore |
| 提交后状态 | 只写“进入审核队列” | 明确“提交即落库 pending，不发布不建索引” |
| 公开过滤 | 未写 | 公开只返回 approved；非 approved 404 |
| 会话键 | 前端生成、后端原样返回 | 后端签发；过期 410；TTL 7 天；本期无读取接口 |
| 对话格式 | 未明确 | 统一 JSON，不做 SSE |
| Top-K | 5~10 | 召回 10 / 展示 3 |
| 审核鉴权 | 配置开关，无默认值 | `REVIEW_AUTH_ENABLED=false` 默认关闭 |
| 示例数据 | 张示例/李演示 | 改为与 `seed_data.py` 一致的虚构姓名 |
| 对话流式（v1.8） | 无 | 新增 `POST /api/chat/stream`：SSE `meta`/`delta`/`done`/`error`；`done` 在落库后发送 |
| 兴趣画像接入对话（v1.11） | 无 | 对话响应与 `done` 事件新增 `interest_suggestions`；已确认兴趣参与宽泛推荐检索（问题优先） |
| 回复决策三路径（v1.13） | 无 | `answer_basis` / `suggested_replies`；`no_relevant_info` 语义重定义；无结果→资料不足说明+通用/澄清；决策失败显式 503 |
| 对话引导选项（v1.14，#128） | 无 | JSON/SSE 增加 `reply_selection_mode`；历史 `items[]` 增加 `suggested_replies`/`reply_selection_mode`/`no_relevant_info`（旧消息默认 `[]`/`single`/`false`）；明确选项校验与探索无引用正常正文语义 |
| 账号显示名修改（v1.15，#147） | 无 | 新增 `PATCH /api/me`：仅修改本人 `display_name`，严格 Origin、401/403/400/422/503；不改邮箱、密码、会话与权限 |

## 7. 冻结记录

- v1.0（2026-10-07）：冻结第 0 节、第 1.1–1.3 节、第 3 节与 `/test/hello`。决策点：统一信封；`code` 与 HTTP 状态码一致；数字 id；路径不含尾斜杠；`session_id` 前端生成；`history` 不支持。
- v1.1（2026-10-28）：曾冻结第 2 节审核接口、`POST /api/mentors`、第 3 节多轮版与 6.1–6.3。**2026-10-30 起降回草案，不再作为实现依据。**
- v1.2（2026-10-30）：按 `2026-10-30-decisions.md` 收口审核、提交、会话、公开过滤、JSON、Top-K、示例数据与部署相关口径；本版为第二阶段执行基线。
- v1.3（2026-11-16）：§0 补"失败 `data` 为空"的认证例外表述、权限矩阵追加认证四接口行、§4 由范围声明转为已实现契约；评审升版记录见 `2026-11-16-schema-uplift-and-unfreeze.md`。
- v1.4（2026-11-18）：P3-B2 业务接线；§0 权限矩阵三行与审核鉴权、§1 服务端提交者、§2 审核双凭证与本人限制、§3 会话归属与错误码、§4 实现状态；评审升版记录见 `2026-11-18-api-md-v1.4-b2-wiring.md`（Q1 代拟，随 PR #91）。
- v1.5（2026-11-23）：#96 账号兴趣画像增量，范围为 §0 权限矩阵、§4.3 来源检查及新增 §4.4。
- v1.6（2026-11-27）：P4-10 会话历史读取；§3 追加 §3.1（`GET /api/chat/sessions`、`GET /api/chat/sessions/{session_id}`、字段/排序/分页/只读与 403/410 口径），更新 §3“本期不提供会话列表/读取接口”表述、权限矩阵与附录 A；评审记录见 `docs/process/phase4/2026-11-27-api-md-v1.6-chat-history.md`（随 PR #109）。
- v1.8（2026-11-30，P4-03，Issue #98）：`2026-10-30-decisions.md` D14「本期不做 SSE」按第四阶段任务需求解除，
  限定为 `/api/chat/stream` 单一入口；§0 数据格式增设 SSE 例外、§3 新增流式行与 §3.2 事件协议，并修正
  §3 接口表 `/api/chat` 权限列与 §0 矩阵不一致的历史遗留。
  升版随 P4-03 PR（Issue #98）提交评审；验证记录见 `docs/process/phase4/2026-11-25-p4-03-stream-evidence.md`，
  升版记录见 `docs/process/phase4/2026-11-30-api-md-v1.8-chat-stream.md`。
- v1.11（2026-12-02，P4-02，Issue #102）：账号兴趣画像接入 AI 对话。§3 响应与 §3.2 `done`
  事件新增可选字段 `interest_suggestions`（词表同 §1.5，= 消息命中方向 − 已确认标签，只建议不写库）；
  §3 行为约定补画像融合口径（当前问题未指明方向时并入检索，问题优先）；§4.4 的 #102 预告转正。
  升版随 P4-02 PR（Issue #102）提交评审；验证与固定对照样例见
  `docs/process/phase4/2026-12-02-p4-02-interest-evidence.md`，
  升版记录见 `docs/process/phase4/2026-12-02-api-md-v1.11-chat-interests.md`。
- v1.15（2026-12-21，#147）：新增 `PATCH /api/me` 修改当前登录用户显示名。§0 权限矩阵新增账号显示名行；
  §4 接口表、请求/响应示例、校验与错误、§4.3 Origin 约定与新增 §4.5 同步；仅更新
  `users.display_name` / `updated_at`，无迁移，不改邮箱、密码、登录方式、会话归属与审核权限。
  升版随 #147 PR 提交评审；升版记录见 `docs/process/phase4/2026-12-21-api-md-v1.15-account-display-name.md`。
- v1.13（2026-12-09，#132 后端部分）：AI 对话升级为回复决策三路径（`reply_decision` 共享入口：
  `mentor_search`/`general_reply`/`clarify`）。§3 与 §3.2 新增 `answer_basis`/`suggested_replies`；
  `no_relevant_info` 语义重定义（仅执行了检索且无相关资料为 true）；无结果回复升级为
  「资料不足说明 + 通用建议或澄清」；决策失败显式 503 信封（不回退原始 RAG）；
  旧 `query_rewriter` 改写职责并入决策入口。升版随 #132 后端 PR 提交评审；验证记录见
  `docs/process/phase4/2026-12-09-p132-reply-decision-evidence.md`。
- v1.12（2026-12-09，#131 后端部分）：§3.1.1 会话列表项新增 `title`（首条有效用户消息，
  空白归一后按码点截断 30 字，超出加 `…`，无有效首问为空字符串；由已有消息实时计算，
  不新增数据库列），`last_message` 语义不变、与标题分离；旧客户端忽略新字段即可。
  升版随 PR #133 提交评审；审查与测试记录见 `docs/tmp/phase4/pr133-review-report.md`、
  `docs/tmp/phase4/pr133-test-report-draft.md`，升版记录见
  `docs/process/phase4/2026-12-09-api-md-v1.12-chat-title.md`。
- v1.14（2026-12-14，P4-12-B / #128）：§3 JSON 响应与 §3.2 `done` 新增 `reply_selection_mode`；细化 `suggested_replies` 校验（去空白/去重、1 或 5 项可用、非法数组或模式停用选项）；§3.1.2 历史 `items[]` 增加 `suggested_replies`、`reply_selection_mode`、`no_relevant_info`（旧消息默认 `[]`/`single`/`false`，内部 `guidance_state` 不公开）；明确探索/澄清无引用正常正文语义；新增 §3.3 选项契约与公共样例 `docs/spec/phase4/chat_guidance_examples.json`。存储 `messages.interaction` 见 `database_schema.md` §11 与 `ORM.md`；升版随 PR 提交评审。
- v1.2 组内确认（2026-10-29 生效；三方签字后补，确认记录另存）：
  - [ ] 前端负责人（王愉博、汪奕成）
  - [ ] 后端负责人（杨须濡、王尧）
  - [ ] 审查测试（温昊麟）
  - [ ] 日期：2026-10-30

## 附录 A. 数据层实现对照（非 HTTP 契约，2026-11-01 追加）

> 本附录由 P2-02 数据库模块交付时追加，**不属于上述冻结范围，不改变第 0–3 节的契约内容**（追加时版本号为 v1.2；v1.3 升版仅同步本行路径引用，附录内容未变）。
> 表结构与约束以 `docs/spec/database_schema.md` v1.2 为准（§1–§6 为 v1.0 冻结基线），ORM 细节见 `docs/spec/ORM.md`，实现位置见 `backend/app/db/`。

### A.1 接口 → 表/操作

| 接口 | 表与操作 | 实现落点（后续接线用） |
|---|---|---|
| `GET /api/mentors` | `mentors WHERE status='approved'` + 分页/`college ILIKE`/数组 `&&` | `app/db/models.py::Mentor` |
| `GET /api/mentors/{id}` | `mentors WHERE id=$1 AND status='approved'` | 同上 |
| `POST /api/mentors` | 同事务 `INSERT mentors` + `INSERT review_records(decision='submit')` | `session_scope()` + 两个 ORM 模型 |
| `GET /api/review/pending` | `mentors WHERE status='pending'`，按 `created_at` 升序 | `Mentor` |
| `GET /api/review/{id}` | `mentors` + `review_records WHERE mentor_id=$1 ORDER BY id` | `Mentor.review_records` |
| `approve` | `UPDATE mentors SET status='approved', embedding_status='pending'` + `review_records`；随后写 `mentor_embeddings`，成功置 `ready`、失败置 `failed` | `app/data/vector_store.py::PgVectorStore.upsert` |
| `reject` / `withdraw` | 改状态 + `review_records`；withdraw 另删 `mentor_embeddings` 行 | `PgVectorStore.delete` |
| `restore` | `withdrawn → pending`，`embedding_status='not_applicable'` | — |
| `POST /api/chat` | 读/续期 `sessions`、追加 `messages`；检索 `mentor_embeddings JOIN mentors ... status='approved'` | `app/data/vector_store.py::PgVectorStore.search` |
| `GET /api/chat/sessions` | `sessions WHERE user_id=$1 AND expires_at>now()` 排序/分页 + `messages` 条数与最后一条 | `conversation.list_sessions` |
| `GET /api/chat/sessions/{id}` | 归属与 TTL 校验后 `messages WHERE session_id=$1 ORDER BY id` 分页 | `conversation.get_session_messages` |

### A.2 与契约相关的实现约定（不新增对外字段）

- **会话过期**：`sessions.expires_at = now() + SESSION_TTL_DAYS`（默认 7 天）且 `expires_at > now()` 才算有效，否则 `POST /api/chat` 返回 410；会话 id 由后端签发（`gen_random_uuid()`）。
- **幂等审核**：重复 approve/reject 一律返回 200，**不新增 `review_records` 行、不重复写向量**；`review_records` 只追加，不 update/delete。
- **embedding 失败**：只置 `embedding_status='failed'`，不回滚审核结论；向量检索降级为关键词，响应结构不变。
- **数据库不可用**：写入类接口返回 503（`code=503`），不静默丢数据；健康检查用 `app/db/health.py::check_database()`。
- **向量可见性**：检索 SQL 先 JOIN `mentors` 并过滤 `status='approved'`，即使 `mentor_embeddings` 有残留也不会被召回。


## 附录 B. 运维探活端点（非 HTTP 契约，2026-11-10 追加）

> 本附录只记录部署/运维使用的探活端点，**不属于第 0–3 节的业务契约，不改变 v1.2 契约内容**；前端与业务调用方不应依赖它。
> 实现：`backend/app/routers/health.py::health`；探测逻辑：`backend/app/db/health.py::check_database(with_tables=False)`。

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/health` | 数据库连通性探活；不检查业务表/索引 |

- 数据库可用：HTTP 200，统一信封 `{"code":0,"message":"ok","data":{"status":"ok","database":"ok"}}`。
- 数据库不可用：HTTP 503，统一信封 `{"code":503,"message":"数据库不可用","data":{"status":"degraded","database":"unavailable"}}`。
- 该端点不替代 `/test/hello`；后者仍是课程 demo 心跳和信封规则的唯一例外。
