# 接口文档

> 版本：v1.0（2026-10-07 冻结）
> 【2026-10-19 第二阶段草案】本版冻结内容未改动；第 6 节为新增的**第二阶段接口草案**（依据 `docs/plans/backend_RAG开发计划.md`，及 6.3「添加导师条目」接口），全部标注【草案】，需前后端与审查测试确认后方可冻结并升版本号。第 6 节草案落地时将影响第 1 节的 `POST /api/mentors`（见 6.3）与第 3 节的响应字段（`references[].reason`、`session_id` 语义），见 6.4 的升版说明。
> 冻结范围：第 0 节通用约定、第 1 节导师知识库查询接口、第 3 节 AI 对话接口，以及 `/test/hello`。
> 冻结依据：第一阶段验收标准 A2；确认记录见文末"冻结记录"。
> 未冻结内容（第 2、4、5 节）仍标【暂定】，随迭代补充；冻结内容的修改须经前后端负责人与审查测试共同确认并升版本号。

## 0. 通用约定

- 风格：REST，HTTP 方法表意（GET 查询 / POST 创建 / PUT·PATCH 修改 / DELETE 删除）。
- 数据格式：请求与响应均为 JSON。
- **路径不含尾斜杠**：所有接口路径以不带尾斜杠的形式定义与调用（如 `/api/chat` 而非 `/api/chat/`）；服务端不得依赖 307 重定向处理带斜杠请求。
- **统一响应信封**：除 `/test/hello` 外，所有接口的响应体统一为：

```json
{ "code": 0, "message": "ok", "data": { } }
```

  - `code`：整数。`0` 表示成功；非 0 表示失败，**与 HTTP 状态码一致**（如 400、404、500）。更细的业务错误码后续需要时再补充进本文档。
  - `message`：字符串。成功时为 `"ok"`；失败时为**可读的中文原因**，前端应直接展示给用户。
  - `data`：成功时的业务数据；失败时为 `{}`。

- **错误格式**：参数非法、资源不存在、服务端异常等失败场景，HTTP 状态码使用对应的 4xx/5xx，**响应体必须是上述信封**（`code != 0`，`message` 给出原因）。不允许返回框架默认的错误结构。
- 鉴权方式【暂定】：第一阶段接口均公开、无鉴权；用户体系实现后再收紧。
- 课程 demo 接口（信封规则的**唯一例外**）：`GET /test/hello` 直接返回

```json
{ "message": "hello world" }
```

## 1. 导师知识库（F2/F3）

| 方法 | 路径 | 描述 | 权限 | 状态 |
|---|---|---|---|---|
| GET | `/api/mentors` | 分页列出导师条目，支持按学院、研究方向、标签筛选 | 公开 | 已冻结 |
| GET | `/api/mentors/{id}` | 导师条目详情（含标签、课题、主页与论文链接） | 公开 | 已冻结 |
| POST | `/api/mentors` | 提交新导师条目（含外部链接导入），进入待审核队列 | 登录用户 | 【暂定】迭代一定义；细化草案见 6.3 |

### 1.1 导师条目字段（已冻结）

| 字段 | 类型 | 说明 |
|---|---|---|
| `id` | 整数 | 导师条目主键，**统一使用数字 id**（前后端、URL、引用出处均一致） |
| `name` | 字符串 | 姓名（示例数据必须为虚构人物） |
| `title` | 字符串 | 职称 |
| `college` | 字符串 | 学院 |
| `major` | 字符串 | 专业 |
| `research_directions` | 字符串数组 | 研究方向 |
| `topics` | 字符串数组 | 课题内容 |
| `description` | 字符串 | 导师/课题组简介（自由文本，可含招生情况与进组要求，供检索与生成） |
| `homepage_url` | 字符串 | 学术主页链接（示例数据使用保留域名 example.com） |
| `papers` | 对象数组 | 论文，`{ "title": 字符串, "url": 字符串 }` |
| `tags` | 字符串数组 | 标签 |
| `status` | 字符串 | `pending` / `approved` / `rejected` |
| `created_by` | 字符串 | 提交者 |
| `created_at` / `updated_at` | 字符串（ISO 8601） | 创建/更新时间 |

### 1.2 `GET /api/mentors`（已冻结）

查询参数（均可选）：

| 参数 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `page` | 整数 | 1 | 页码，从 1 开始 |
| `page_size` | 整数 | 20 | 每页条数 |
| `college` | 字符串 | — | 按学院筛选（包含匹配） |
| `research_direction` | 字符串 | — | 按研究方向筛选 |
| `tag` | 字符串 | — | 按标签筛选 |

响应（成功，HTTP 200）：

```json
{
  "code": 0,
  "message": "ok",
  "data": {
    "items": [ { "id": 1, "name": "张示例", "...": "..." } ],
    "total": 5,
    "page": 1,
    "page_size": 20
  }
}
```

### 1.3 `GET /api/mentors/{id}`（已冻结）

- 路径参数 `id`：数字 id（同 1.1）。
- 成功（HTTP 200）：`data` 为完整导师条目对象（字段同 1.1）。
- 条目不存在：HTTP 404，信封 `{ "code": 404, "message": "导师条目不存在", "data": {} }`。

## 2. 审核（F4）【暂定：迭代一定义】

| 方法 | 路径 | 描述 | 权限 |
|---|---|---|---|
| GET | `/api/review/pending` | 待审核条目列表 | 审核管理员 |
| POST | `/api/review/{id}/approve` | 审核通过（入库并生成向量索引） | 审核管理员 |
| POST | `/api/review/{id}/reject` | 驳回（附理由） | 审核管理员 |

## 3. AI 对话（F1，已冻结）

| 方法 | 路径 | 描述 | 权限 |
|---|---|---|---|
| POST | `/api/chat` | 发送用户消息，返回 AI 回答及引用的知识库出处 | 公开（第一阶段无鉴权、游客可用；用户体系实现后再收紧） |

请求：

```
POST /api/chat
Content-Type: application/json

{
  "message": "我想做体系结构方向的科研，有哪些导师？",
  "session_id": "optional-string"
}
```

- `message`：字符串，必填，**去除首尾空白后不得为空**，否则按参数非法处理（见下）。
- `session_id`：字符串，可选。**由前端生成并传入，后端原样返回**；未传入时响应中返回空字符串 `""`。第一阶段不要求后端签发 UUID，每条消息独立处理（无多轮上下文）。
- 其他字段（如 `history`）：第一阶段**不支持**，收到即忽略，不报错。

响应（成功，HTTP 200，code = 0）：

```json
{
  "code": 0,
  "message": "ok",
  "data": {
    "session_id": "前端传入的原值，未传则为空字符串",
    "reply": "根据知识库，体系结构方向有两位导师……",
    "references": [
      {
        "mentor_id": 1,
        "mentor_name": "张示例",
        "field": "research_directions",
        "snippet": "研究方向：计算机体系结构、存算一体",
        "url": "/mentors/1"
      }
    ],
    "no_relevant_info": false
  }
}
```

- `references[].mentor_id`：数字 id（同 1.1）。
- `references[].url`：站内路径，固定形状 `/mentors/{数字id}`，前端据此跳转详情页。

行为约定：

- 检索到相关条目：`references` 非空，回答基于检索结果生成，可含多条引用（支持横向比较类问题）；
- 检索不到：`reply` 为"知识库中暂无相关信息"类提示，`references` 为空，`no_relevant_info: true`，不允许编造；
- LLM/embedding 未配置或不可用：降级为 mock 生成，响应结构不变；LLM 已接入 DeepSeek V4.1 Flash（`deepseek-flash`），配置见 `.env`；
- 参数非法（空 `message`、缺字段、非 JSON 请求体等）：HTTP 400/422，响应体为信封 `{ "code": 400, "message": "message 不能为空", "data": {} }`（`message` 为可读中文原因，与第 0 节错误格式一致）。

详细设计与验收用例见 `docs/spec/features/chat.md`。

## 4. 用户与认证

【暂定】注册/登录/登出接口待用户体系与鉴权方案确定后补充。校园账号登录（F5）属末次迭代，暂不在本版定义。

## 5. 收藏与对比（F6，迭代二定义）

【暂定】后续迭代补充。

## 6. 第二阶段接口草案【2026-10-19 新增，全部为草案，未冻结】

> 依据：`docs/plans/backend_RAG开发计划.md`（多轮对话 + 上下文总结 + 向量检索 + LLM 重排序管线）。
> 约定：本节所有字段与行为均为草案；信封格式、错误格式、路径不含尾斜杠等第 0 节通用约定继续适用。

### 6.1 `POST /api/chat`（多轮版）【草案：将替代第 3 节，冻结前需升版本】

请求（相对第 3 节的变化点以 ▲ 标注）：

```json
{
  "message": "最好组里有面向本科生的项目",
  "session_id": "frontend-generated-uuid"    // ▲ 语义升级：会话上下文键；前端同一会话内传相同值
}
```

- `session_id` ▲【草案】：由「原样返回」升级为**多轮会话上下文键**。前端在同一会话的多轮请求中传相同值；未传入时后端视为单轮独立请求，行为兼容第 3 节。会话历史是否持久化【暂定，见 backend_RAG开发计划.md §7.1】。
- `message`、其他字段的行为与第 3 节一致。

响应（成功，HTTP 200，code = 0）：

```json
{
  "code": 0,
  "message": "ok",
  "data": {
    "session_id": "frontend-generated-uuid",
    "reply": "结合前面的对话，组内有面向本科生项目的 NLP 方向导师是李演示……",
    "references": [
      {
        "mentor_id": 2,
        "mentor_name": "李演示",
        "field": "research_directions",
        "snippet": "研究方向：自然语言处理、大语言模型",
        "url": "/mentors/2",
        "reason": "研究方向为自然语言处理与大语言模型，组内设有面向本科生的科研项目"   // ▲ 新增
      }
    ],
    "no_relevant_info": false
  }
}
```

- `references[].reason` ▲【草案】：LLM 重排序给出的**客观选择理由**，只引用条目内客观字段，不得编造；重排序 LLM 不可用时为模板化理由（引用命中字段名）。
- 行为约定（继承第 3 节并扩展）：
  - 多轮上下文参与检索意图总结（LLM 上下文总结失败时降级为原始 message 检索，响应结构不变）；
  - 向量检索召回 Top-K 候选（K=5~10）后由 LLM 重排序精筛；候选均不相关时返回 `no_relevant_info: true`；
  - embedding/LLM 未配置或不可用时逐层降级（关键词检索 / mock 生成），响应结构不变。

### 6.2 审核接口【草案：细化第 2 节【暂定】内容】

| 方法 | 路径 | 描述 | 权限 |
|---|---|---|---|
| GET | `/api/review/pending` | 待审核条目列表（分页，参数同 1.2 的 page/page_size） | 审核管理员 |
| POST | `/api/review/{id}/approve` | 审核通过：条目 `status` 置为 `approved`，**触发 embedding 生成并写入 pgvector** | 审核管理员 |
| POST | `/api/review/{id}/reject` | 驳回：`status` 置为 `rejected` | 审核管理员 |

请求/响应示例：

```json
// POST /api/review/{id}/reject 请求体
{ "reason": "主页链接无法核实" }

// 成功响应（HTTP 200）
{ "code": 0, "message": "ok", "data": { "id": 14, "status": "approved" } }
```

- 条目不存在：HTTP 404，信封 `{ "code": 404, "message": "导师条目不存在", "data": {} }`。
- `reason`（驳回理由）必填，去除首尾空白后不得为空，否则 HTTP 400。
- 鉴权【暂定】：审核接口面向审核管理员，待用户体系（第 4 节）确定后收紧；第一阶段演示环境以配置开关模拟权限【暂定】。

### 6.3 `POST /api/mentors` 添加导师条目【草案：细化第 1 节表格中【暂定】的 POST 行】

> 依据：`docs/spec/requirements.md` F2/F4 与上传审核流程（用户提交条目 → 待审核 → 管理员通过/驳回）。本接口只创建条目并进入审核队列，**不直接对公众可见**；审核通过后（6.2 approve）才入库并对查询接口可见、触发向量索引。

请求：

```json
POST /api/mentors
Content-Type: application/json

{
  "name": "示例导师",
  "title": "副教授",
  "college": "信息科学技术学院",
  "major": "计算机科学与技术",
  "research_directions": ["自然语言处理"],
  "topics": ["检索增强生成"],
  "description": "课题组简介（客观信息，可含招生情况与进组要求）",
  "homepage_url": "https://example.com/~example",
  "papers": [
    { "title": "论文标题（虚构示例）", "url": "https://example.com/papers/example" }
  ],
  "tags": ["NLP", "组内有本科生科研项目"],
  "source_url": "https://faculty.example.edu/profile"      // 可选，F4 外部链接导入时的来源链接
}
```

字段约定：

| 字段 | 必填 | 说明 |
|---|---|---|
| `name` | 是 | 姓名字符串，去除首尾空白后不得为空 |
| `title` | 是 | 职称 |
| `college` | 是 | 学院（首版聚焦信息科学技术学院） |
| `major` | 否 | 专业 |
| `research_directions` | 是 | 字符串数组，至少 1 项 |
| `topics` | 否 | 字符串数组 |
| `description` | 否 | 自由文本简介；**只允许客观、可核实信息**，禁止主观评价（AGENTS.md 禁忌） |
| `homepage_url` | 否 | URL 格式校验 |
| `papers` | 否 | 对象数组 `{ "title": 字符串必填, "url": 字符串必填且 URL 格式 }` |
| `tags` | 否 | 字符串数组 |
| `source_url` | 否 | F4 外部链接导入时的来源主页链接，供审核员核验真实性（N2） |

服务端处理约定：

- 请求体中的 `id`、`status`、`created_by`、`created_at`、`updated_at` 为服务端管理字段，**即使传入也忽略**（不报错）；
- 服务端自动填充：`status = "pending"`（进入待审核队列）、`created_by`（第一阶段无用户体系，取固定值如 `"anonymous"`【暂定】）、`created_at` / `updated_at`（服务端时间）；
- 服务端生成条目 `id`（数字，规则沿用第 1.1 节的数字 id 约定）。

响应（成功，HTTP 200 或 201，code = 0）：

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

- `data.id`：新建条目的数字 id，提交者可凭此在审核驳回后修改重新提交（对齐 requirements.md §3.1 上传审核流程）。
- 成功状态码用 200 还是 201【暂定：建议 201，随本节冻结时确认】。

错误情形（响应体均为统一信封，与第 0 节一致）：

| HTTP | `message` 示例 | 触发条件 |
|---|---|---|
| 400 | `name 不能为空` | 必填字段缺失 / 去除首尾空白后为空 |
| 400 | `research_directions 至少需要 1 项` | 数组字段为空 |
| 400 | `homepage_url 格式不合法` | URL 字段格式校验失败 |
| 422 | `字段类型不正确` | 类型不符（如 `papers` 不是数组） |
| 401 | `需要登录后提交`【暂定】 | 用户体系实现后，未登录提交 |

降级约定：第一阶段（无用户体系、无数据库）实现时，可先以内存数据 + 固定 `created_by` 落地本接口，接口形状不变【暂定】。

### 6.4 版本升级说明【草案生效时执行】

- 第 3 节按 6.1 修改后升版本为 v1.1（变更点：`session_id` 语义、`references[].reason`、多轮行为约定），须经前端负责人与审查测试签字确认；
- 第 2 节按 6.2 补充后随 v1.1 一并冻结。
- 第 1 节 `POST /api/mentors` 按 6.3 补充后随 v1.1 一并冻结（变更点：新增提交条目请求/响应契约、服务端字段管理约定、错误码表）。

## 冻结记录

- v1.0（2026-10-07）：冻结第 0 节、第 1.1–1.3 节、第 3 节与 `/test/hello`。决策点：统一信封格式；`code` 与 HTTP 状态码一致；错误场景保留 4xx/5xx 且 body 为信封；导师 id 统一为数字；路径不含尾斜杠；`session_id` 由前端生成、后端原样返回；`history` 第一阶段不支持。
- 第一阶段确认签字（验收标准 A2 要求，确认后勾选）：
  - [x] 前端负责人（王愉博、汪奕成）
  - [x] 后端负责人（杨须濡、王尧）
  - [x] 审查测试（温昊麟）
