# 接口联调手册与更新说明

> 文档版本：v1.0 · 更新日期：2026-11-04 · 负责人：mhxy520279
>
> 核对基线：main `126b944618bd84ac70ee65eab2fe58e02dc1f114`。
> 本文件是实现状态和联调说明，不替代 [api.md v1.2 冻结契约](../api.md)，不修改已有接口或业务代码。
> **第 2–4 节为该 main 提交当前可用接口；第 5–7 节为 mhxy 本地分支新增实现，尚未上传或合入，不能直接在 main 上调用。** 线上部署版本需另行核对，不能由仓库状态推断。

## 1. 访问约定

开发服务：`http://127.0.0.1:8000`。启动命令见 [backend/README.md](../../../backend/README.md)。请求使用 JSON，请求头 `Content-Type: application/json`。业务接口以不带尾斜杠的路径调用。

成功信封：

```json
{"code":0,"message":"ok","data":{}}
```

失败信封：

```json
{"code":404,"message":"导师条目不存在","data":{}}
```

`code=0` 表示成功；失败时 code 等于 HTTP 状态码。不要仅判断 HTTP 200，也不要忽略 4xx 的中文 message。课程健康检查、根路径元信息和框架文档接口当前不使用该信封。main 对业务参数校验统一返回 422；不能把契约规定的部分 400 行为当作 main 已实现行为。

| 方法 | 路径 | main 状态 | 说明 |
|---|---|---|---|
| GET | `/test/hello` | 可用 | 课程健康检查 |
| GET | `/` | 可用 | 服务元信息 |
| GET | `/api/mentors` | 可用 | 示例导师列表、单值筛选、分页 |
| GET | `/api/mentors/{mentor_id}` | 可用 | 示例导师详情 |
| POST | `/api/chat` | 可用 | 单轮关键词检索与生成 |
| GET | `/docs`、`/openapi.json` | 可用 | Swagger 与当前运行实例的结构定义 |
| POST | `/api/mentors` | main 未实现 | 本地新增，见第 5 节 |
| GET/POST | `/api/review/**` | main 未实现 | 本地新增，见第 6 节 |

当前 main 没有用户登录、收藏、对比、提交限流、审核鉴权或会话持久化。切勿根据冻结契约中出现这些能力就认定当前 main 已支持。

## 2. 导师查询（main 当前实现）

### 2.1 GET /api/mentors

| 查询参数 | 类型 | 默认 | 当前行为 |
|---|---|---|---|
| page | integer | 1 | ≥1，否则 422 |
| page_size | integer | 20 | 1–100，否则 422 |
| college | string | 不筛选 | 区分大小写的包含匹配 |
| research_direction | string | 不筛选 | 在方向数组中逐项包含匹配；当前只有单值语义 |
| tag | string | 不筛选 | 在标签数组中逐项包含匹配；当前只有单值语义 |

不同参数同时传入时取交集；空字符串不筛选。不应在当前 main 依赖重复参数的多选效果。数据来自 `SEED_MENTORS`，保持种子顺序；当前路由没有额外 status 过滤，种子均为 approved。不要据此认定 main 已具备完整审核可见性隔离。

```bash
curl -G 'http://127.0.0.1:8000/api/mentors' --data-urlencode 'page=1' --data-urlencode 'page_size=2' --data-urlencode 'research_direction=人工智能'
```

响应结构（items 的条目字段见 2.3）：

```json
{"code":0,"message":"ok","data":{"items":[],"total":0,"page":1,"page_size":2}}
```

上例 JSON 仅展示无匹配页的结构，不是上述查询的固定响应。total 是筛选后、分页前的总数；超出最后一页返回空 items，保留 total。

### 2.2 GET /api/mentors/{mentor_id}

路径参数为整数。成功时 data 是单个导师对象；不存在返回 404，非整数返回 422。当前 main 从种子数组按 id 查找，不接收 status 参数。

```bash
curl 'http://127.0.0.1:8000/api/mentors/1'
```

### 2.3 当前导师对象

| 字段 | 类型 | 说明 |
|---|---|---|
| id | integer | 导师数字 id，用于 URL 与引用 |
| name/title/college/major | string | 姓名、职称、学院、专业 |
| research_directions/topics/tags | string[] | 研究方向、课题、标签 |
| description | string | 客观简介 |
| homepage_url | string 或 null | HTTP(S) 学术主页 |
| papers | object[] | 每项包含 title:string、url:string |
| status | string | 当前种子为 approved |
| created_by | string 或 null | 种子来源标识 |
| created_at/updated_at | datetime string | 当前按模型序列化；客户端勿假定所有历史数据都有 UTC 偏移 |

main 模型尚无 source_url、embedding_status、review_records。上述字段不可当作 main 的必返字段。

## 3. AI 对话（main 当前实现）

### POST /api/chat

请求：

```json
{"message":"我想了解人工智能方向的导师","session_id":"可选字符串"}
```

| 字段 | 类型 | main 当前行为 |
|---|---|---|
| message | string，必填 | 缺失或空字符串 422；纯空白 400；尚无 2000 字上限 |
| session_id | string 或 null，可选 | 原样回传非空值；未传或 null 返回空字符串；不创建会话、不载入历史 |
| history 等额外字段 | 任意 | Pydantic 默认忽略，不参与检索 |

成功响应形状（无相关信息示例）：

```json
{
  "code": 0,
  "message": "ok",
  "data": {
    "session_id": "",
    "reply": "知识库中暂无相关信息",
    "references": [],
    "no_relevant_info": true
  }
}
```

相关信息存在时，references 元素形状为：

```json
{"mentor_id":1,"mentor_name":"导师姓名","field":"research_directions","snippet":"研究方向：条目中的方向","url":"/mentors/1"}
```

此处姓名和片段为字段占位说明。当前引用不包含 reason。URL 是前端页面路径，不是 `/api/mentors/1`。

main 使用种子数据做关键词检索，返回全部匹配项，而非冻结方案的召回 10/展示 3。只有同时配置 LLM_API_KEY、LLM_API_BASE、LLM_MODEL 才选择真实生成器，否则使用 mock。此实现尚无 pgvector、多轮上下文、TTL/410、对话频控或引用返回前状态复核。

## 4. 健康检查、错误与调试

`GET /test/hello` 返回 `{"message":"hello world"}`；`GET /` 返回 name、version、docs 三个元信息字段。部署探活使用前者，业务客户端使用业务信封。

| HTTP | main 示例 | 处理方式 |
|---|---|---|
| 400 | 对话消息仅为空白 | 展示 message，修改输入 |
| 404 | 未知导师或未注册路径 | 展示 message；不要认定提交/审核路由已可用 |
| 405 | 向现有路径发送不支持的方法，例如 main 的 POST /api/mentors | 核对实现版本与请求方法 |
| 422 | page 越界、非法整数、缺失 message、非法 JSON | 核对请求格式与参数 |
| 500 | 未捕获服务端异常 | 通用中文错误；联系后端排查 |

调试时以运行实例 `/openapi.json` 为入口，结合本文件标注的实现范围；OpenAPI 只覆盖结构，不表达所有业务状态约束。不要把自动生成的 Swagger 当作冻结需求已全部实现的证据。

## 5. mhxy 本地新增：查询升级与提交（尚未合入）

对应 #33/#34，位于本地 `feature/mhxy-phase2`。以下内容说明本地代码行为，不代表本次文档分支包含这些代码。

### 5.1 查询升级

路径和成功信封保持不变。方向和标签改为精确匹配，并支持重复查询参数：同维并集、跨维交集。学院采用不区分大小写的包含匹配。公开列表按 id 升序，只返回 approved；公开详情对 pending/rejected/withdrawn 和未知 id 均返回 404。page 或 page_size 数值越界改为 400；类型不合法仍为 422。

```text
GET /api/mentors?research_direction=人工智能&research_direction=安全&tag=NLP&tag=系统
```

表示方向命中两值之一，且标签命中两值之一。该示例仅表示组合语义，不保证种子数据有匹配。

### 5.2 POST /api/mentors

数据库模式成功返回 HTTP 201：

```json
{"code":0,"message":"ok","data":{"id":14,"status":"pending","message":"已提交，等待审核"}}
```

| 请求字段 | 类型 | 本地实现约束 |
|---|---|---|
| name/title/college | string，必填 | 去首尾空白后非空；上限分别 100/50/100 字 |
| major | string | 默认空字符串；≤100 字 |
| research_directions | string[]，必填 | 至少一项，每项非空且≤50字；必须命中冻结契约 §1.5 的 14 项词表 |
| topics | string[] | 默认 []；每项非空且≤200字 |
| description | string | 默认空；去首尾空白后≤2000字；客观信息要求由人工审核落实，不宣称自动语义审核 |
| homepage_url/source_url | HTTP(S) URL 或 null | 可省略；只存不抓取 |
| papers | object[] | 默认 []；title 为非空字符串，url 为必填 HTTP(S) URL |
| tags | string[] | 默认 []；每项非空且≤50字 |

请求示例：

```json
{
  "name":"虚构示例导师",
  "title":"教授",
  "college":"信息科学技术学院",
  "research_directions":["人工智能"],
  "topics":["检索增强生成"],
  "homepage_url":"https://example.com/faculty/demo",
  "source_url":"https://example.com/source/demo"
}
```

客户端传 id、status、created_by、created_at、updated_at 会被忽略；服务端生成数字 id，固定 created_by=anonymous、status=pending。同一事务写导师与 decision=submit 的审核记录，不发布、不建索引。

错误：业务字段缺失、空白、超长、无效方向、非法 URL 为 400；字段类型错误为 422；超 IP 频控为 429；数据库不可用或示例模式不支持持久提交为 503。错误使用统一信封。

## 6. mhxy 本地新增：审核 API（尚未合入）

所有审核路由统一执行身份开关：REVIEW_AUTH_ENABLED=false 时演示公开，reviewer=anonymous；true 时必须提供 `X-Admin-Token`，与本地 ADMIN_TOKEN 比对，缺失或错误 401，成功 reviewer=admin。令牌不写入审核记录。

| 方法 | 路径 | 请求 | 成功 data |
|---|---|---|---|
| GET | `/api/review/pending` | page=1、page_size=20（1–100） | items/total/page/page_size，只返回 pending，created_at、id 升序 |
| GET | `/api/review/{id}` | 数字 id | item（含 embedding_status）与 review_records |
| POST | `/api/review/{id}/approve` | 无需请求体 | id/status/embedding_status |
| POST | `/api/review/{id}/reject` | `{"reason":"来源无法核实"}` | id/status/reason |
| POST | `/api/review/{id}/withdraw` | `{"reason":"来源失效"}` | id/status/reason |
| POST | `/api/review/{id}/restore` | 无需请求体 | id/status |

reject、withdraw 的 reason 去首尾空白后须非空且≤500字，否则 400；类型错误 422。列表数值分页越界 400，非整数 422；不存在 id 为 404。

状态机：

```text
提交 → pending → approved → withdrawn → pending
              ↘ rejected
```

合法迁移：pending 经 approve/reject 进入 approved/rejected；approved 经 withdraw 进入 withdrawn；withdrawn 经 restore 进入 pending。恢复不会自动发布。

重复到达相同目标态返回 200，不追加审核记录、不覆盖原理由、不重新索引。非法迁移返回 HTTP 409，例如：

```json
{"code":409,"message":"当前状态不允许此操作","data":{"status":"rejected"}}
```

这里 data.status 是冻结契约规定的冲突响应特例；其他错误通常 data={}。

审核详情结构：

```json
{
  "code":0,"message":"ok",
  "data":{
    "item":{"id":14,"status":"pending","embedding_status":"not_applicable"},
    "review_records":[{
      "id":31,"mentor_id":14,"decision":"submit","reason":"",
      "reviewer":"anonymous","previous_status":null,"new_status":"pending",
      "created_at":"2026-11-04T08:00:00Z"
    }]
  }
}
```

item 实际还包含第 2.3 节业务字段和可选 source_url，此例只展示审核相关字段；时间和 id 仅为示意。审核记录只追加，decision 为 submit/approve/reject/withdraw/restore；previous_status 对 submit 为 null。

通过审核时先提交 approved 与审核记录，再请求 embedding。成功 ready，失败 failed，不撤销审批结论。非发布态为 not_applicable。下架事务删除向量；向量回写前复核条目状态和版本，防止迟到结果重建下架索引。本地 AI 查询改用 approved 数据并返回前复核可见性，其余会话/RAG 工作仍由 #35/#36 负责。

## 7. 配置与联调前提（本地新增）

| 配置 | 含义 |
|---|---|
| USE_SEED_DATA | 默认 true，兼容第一阶段示例浏览；完整提交/公开查询闭环需设 false |
| DATABASE_URL | PostgreSQL 连接串；兼容当前项目 postgresql+asyncpg:// 写法，仓储内部转换为 psycopg 连接串 |
| REVIEW_AUTH_ENABLED / ADMIN_TOKEN | 审核演示身份开关与本地令牌；不上传真实密钥 |
| SUBMIT_RATE_LIMIT_PER_MINUTE | 默认 10；单进程按直连 IP 计数，超限 429，不信任客户端转发头 |
| EMBEDDING_API_BASE / KEY / MODEL | OpenAI 兼容 embeddings 接口，向量须为 1024 维有限数值；未配置则 failed |

完整数据库环境由 #31 提供，向量检索与完整 RAG 由 #36 集成。本地失败向量目前提供维护调用入口，没有后台调度器；重复 approve 不重试索引。数据库不可用不会静默转为内存持久化。

建议联调顺序：提交→待审列表→审核详情→通过→公开详情→下架→公开 404→恢复→重新审核。另建条目验证驳回、重复审核与冲突 409，并分别测试鉴权开关。真实数据库事务、并发、外部 embedding 成功路径需要在专用环境验证。

## 8. 本次更新、兼容性及证据

| 更新项 | 目的 | 对现有代码的影响 |
|---|---|---|
| 新增本联调手册 | 对齐 main 当前行为和冻结目标，提供请求/响应、参数、错误码及配置说明 | 仅新增 Markdown，无运行时代码变动 |
| 标明 main 与本地实现差异 | 避免误调用尚未合入的提交/审核、多选筛选、会话等能力 | 不宣称本地代码已经上线 |
| 记录 #33/#34 接口增量 | 为前后端集成预先明确状态机、幂等、可见性和索引行为 | 本地功能分支继续保留，未随文档上传 |
| 保留 api.md v1.2 | 尊重现有冻结契约与编号 | 不改原契约、历史日志、数据库或任何业务文件 |

核查来源：main 的 `backend/app/routers/{mentors,chat,health}.py`、`models/mentor.py`、`core/errors.py`、`main.py`；本地新增仓储、提交模型、审核路由及 2026-11-04 开发记录。main 的实现差异是现状说明，不是对冻结需求的降级或重新冻结。

本地功能分支已有 29 项自动化测试通过（包含模拟仓储/连接），不能替代 PostgreSQL/pgvector 端到端验收。本次文档分支另外核对 main 的 OpenAPI、分页/错误行为、健康检查及无结果对话；不调用真实模型，不写入数据库。未取得的实机证据不标记为通过。

后续合入 #33/#34 时，应将第 5–7 节升级为当前实现说明，并重新核查第 2–4 节；合入 #35/#36 后再更新会话、TTL、reason、Top-K 等差异。每次注明对应代码提交，避免文档跑在实现之前。
