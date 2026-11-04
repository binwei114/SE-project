# 导师库后端接口说明

版本：v1.2 · 更新日期：2026-11-04。关联任务：#33、#34。

本文说明导师库查询、提交和审核 API。本说明补充 [api.md v1.2](../api.md)，保留原冻结契约。接口运行需要完成服务部署及数据库配置。

## 1. 运行与配置

在 backend 安装 `requirements.txt`，启动 `python -m uvicorn app.main:app --host 127.0.0.1 --port 8000`。服务地址示例为 `http://127.0.0.1:8000`，Swagger 为 `/docs`，结构定义为 `/openapi.json`。所有接口路径不含尾斜杠。

| 配置项 | 含义 |
|---|---|
| USE_SEED_DATA | 默认 true，兼容示例浏览；完整提交审核闭环需 false |
| DATABASE_URL | PostgreSQL 连接串，使用项目现有 postgresql+asyncpg:// 写法；整合分支仓储复用共享 AsyncSession |
| REVIEW_AUTH_ENABLED | 默认 false，演示时审核公开；true 开启管理员令牌校验 |
| ADMIN_TOKEN | 管理员访问令牌，不入库、不提交仓库 |
| SUBMIT_RATE_LIMIT_PER_MINUTE | 默认 10，单进程按直连 IP 计数，不信任客户端转发头 |
| EMBEDDING_API_BASE / EMBEDDING_API_KEY / EMBEDDING_MODEL | OpenAI 兼容 embeddings 配置；结果要求 1024 维有限数值 |

数据库环境与种子迁移由 #31 集成。`backend/sql/001_phase2.sql` 提取自冻结数据设计，仅供全新空库人工应用：`psql -v ON_ERROR_STOP=1 --single-transaction -d mentor_db -f sql/001_phase2.sql`。包含 pgvector，不可重复执行于已有同名表，不含种子导入。已有迁移环境复用现有迁移，不重复建表。

示例模式提交返回 503；数据库不可用也返回 503，避免静默使用内存存储。开启完整数据库模式后，查询、提交、审核均使用同一数据库。

## 2. 通用响应与数据

成功：`{"code":0,"message":"ok","data":{}}`。

失败：`{"code":404,"message":"导师条目不存在","data":{}}`，code 等于 HTTP 状态码。非法状态迁移的特例是 409 的 data 携带 status。参数类型错误通常 422，业务约束错误 400，频控 429，数据库不可用 503。时间由数据库维护 UTC 时间戳，JSON 按 ISO 8601 输出。健康检查 `/test/hello` 保留原响应，不使用业务信封。

导师字段：

| 字段 | 类型 | 说明 |
|---|---|---|
| id | integer | 服务端生成的稳定数字 id |
| name/title/college/major | string | 姓名、职称、学院、专业 |
| research_directions/topics/tags | string[] | 方向、课题、标签 |
| description | string | 客观简介 |
| homepage_url/source_url | string 或 null | HTTP(S) 链接；来源只存不抓取 |
| papers | object[] | 元素为 title:string、url:string |
| status | enum | pending/approved/rejected/withdrawn |
| created_by | string | 提交固定 anonymous，种子为 seed |
| created_at/updated_at | datetime string | 服务端创建和更新时间 |

公开查询不返回 embedding_status 和 review_records；审核详情额外包含这些技术状态及审计信息。

## 3. 查询接口

### GET /api/mentors

| 参数 | 类型 | 默认及规则 |
|---|---|---|
| page | integer | 1，必须≥1 |
| page_size | integer | 20，1–100 |
| college | string | 可选，包含匹配，不区分大小写 |
| research_direction | 重复 string 参数 | 可选，精确匹配，同维多个值取并集 |
| tag | 重复 string 参数 | 可选，精确匹配，同维多个值取并集 |

不同维度取交集，只返回 approved，按 id 升序。分页数值越界 400；类型错误 422。无匹配或超出末页返回空 items，total 仍为筛选后总数。

```text
GET /api/mentors?page=1&page_size=20&research_direction=人工智能&research_direction=安全&tag=NLP
```

响应结构：

```json
{"code":0,"message":"ok","data":{"items":[],"total":0,"page":1,"page_size":20}}
```

该 JSON 展示空结果的结构，不代表示例查询的固定输出。

### GET /api/mentors/{id}

id 是整数。成功 data 为导师对象；不存在、pending、rejected、withdrawn 均 404，不泄露隐藏条目的存在性。非整数 id 为 422。

## 4. 提交接口

### POST /api/mentors

请求：

```json
{
  "name":"虚构示例导师",
  "title":"教授",
  "college":"信息科学技术学院",
  "major":"计算机科学与技术",
  "research_directions":["人工智能"],
  "topics":["检索增强生成"],
  "description":"研究检索增强生成方法。",
  "homepage_url":"https://example.com/faculty/demo",
  "papers":[{"title":"虚构论文示例","url":"https://example.com/papers/demo"}],
  "tags":["NLP"],
  "source_url":"https://example.com/source/demo"
}
```

| 字段 | 约束 |
|---|---|
| name/title/college | 必填字符串；去首尾空白后非空；最大长度 100/50/100 |
| major | 默认空字符串，最大100字 |
| research_directions | 必填非空字符串数组；每项≤50字，精确命中冻结契约 §1.5 的14项受控词表 |
| topics | 默认 []，每项非空且≤200字 |
| description | 默认空字符串，≤2000字；客观信息由人工审核，不宣称自动内容审核 |
| homepage_url/source_url | 可省略或 null，否则必须 HTTP(S) URL；服务端不抓取 |
| papers | 默认 []；每项 title 非空、url 必填且 HTTP(S) |
| tags | 默认 []；每项非空且≤50字 |

忽略客户端 id/status/created_by/created_at/updated_at。服务端固定 pending 和 anonymous，原子写入导师及一条 submit 审核记录，不发布、不建索引。

成功 HTTP 201：

```json
{"code":0,"message":"ok","data":{"id":14,"status":"pending","message":"已提交，等待审核"}}
```

字段缺失、空白、超长、未知方向、非法 URL 为 400；字段类型错误 422；超过 IP 频控 429；数据库不可用或示例模式 503。

## 5. 审核接口

开启鉴权时每个接口都要求 `X-Admin-Token: <ADMIN_TOKEN>`，缺失/错误为401，审核人记 admin。关闭时记 anonymous，令牌不写入记录。

| 方法 | 路径 | 请求 | 成功 data |
|---|---|---|---|
| GET | `/api/review/pending` | page=1、page_size=20，约束同查询接口 | items/total/page/page_size，仅pending，created_at、id升序 |
| GET | `/api/review/{id}` | 整数id | item 与 review_records |
| POST | `/api/review/{id}/approve` | 无需请求体 | id/status/embedding_status |
| POST | `/api/review/{id}/reject` | `{"reason":"来源无法核实"}` | id/status/reason |
| POST | `/api/review/{id}/withdraw` | `{"reason":"来源失效"}` | id/status/reason |
| POST | `/api/review/{id}/restore` | 无需请求体 | id/status |

reason 去首尾空白后须非空且≤500字，否则400；类型错误422。未知id为404。

合法迁移：pending→approved（approve）、pending→rejected（reject）、approved→withdrawn（withdraw）、withdrawn→pending（restore）。恢复不自动发布。相同目标态重复调用返回200，不追加记录、不覆盖理由、不重建索引。其他迁移409：

```json
{"code":409,"message":"当前状态不允许此操作","data":{"status":"rejected"}}
```

审核详情示意：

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

item 实际还包含导师业务字段；示例只列审核相关字段，id、时间均为示意。审核记录追加保存，decision 为 submit/approve/reject/withdraw/restore，submit 的 previous_status 为 null。

状态迁移持行锁，与审核记录同事务提交。审批先发布，再尝试向量化；成功ready，失败failed，不撤销审核。非发布态not_applicable。下架事务删除向量；向量回写前复核状态与版本，避免迟到结果恢复旧索引。失败向量可通过维护命令 `python -m app.services.indexer --mentor-id <id>` 重试，调用前确认仍approved；当前没有后台调度器。

## 6. 验证及更新记录

`pip install -r requirements.txt -r requirements-dev.txt` 后，在 backend 运行 `python -m pytest -q`。覆盖精确多选筛选、分页、鉴权、输入校验、服务端字段隔离、503、频控、16种状态迁移组合、重复审核和迟到向量保护。自动化测试使用模拟数据库连接验证接口和状态机行为。集成验收需在 PostgreSQL/pgvector 环境中验证真实事务、并发操作、外部 embedding 调用及完整提交审核闭环。

数据库集成验证流程：提交→待审→详情→通过→公开详情→下架→公开404→恢复→重新审核；另建条目测试驳回、重复审核、冲突409与鉴权开关。#31负责数据库环境，#35/#36负责会话及完整RAG。

| 日期/版本 | 更新内容 |
|---|---|
| 2026-11-04 v1.0 | 补充导师库接口说明，明确接口参数、响应结构和错误码 |
| 2026-11-04 v1.1 | 增加查询、提交与审核接口说明，补充配置、状态机、幂等和测试方法 |
| 2026-11-04 v1.2 | 统一采用导师库正式命名，整理部署条件与集成验证说明 |

接口更新内容：方向和标签支持精确多选筛选；公开查询仅返回已发布条目；新增提交、待审核列表、审核详情、通过、驳回、下架及恢复接口；增加 PostgreSQL 仓储、事务审计、审核鉴权、提交频控、embedding 调用和迟到写入保护。对话接口读取同一数据库中的已发布资料，并在返回前复核条目可见性；响应结构不变。分页数值越界返回 400，筛选值按 api.md v1.2 使用精确匹配。


## 2026-11-04 本地整合说明

本地集成分支将导师仓储与审核路由适配到现有异步数据库入口，移除第二套 psycopg 连接和独立 embedding 实现。审核采用共享 provider/indexer，保留发布先提交、索引失败不撤销、下架删除向量及迟到结果的状态/版本保护。建库仅执行既有 Alembic 迁移链，不叠加执行本模块原独立 SQL。

原使用模拟同步连接的状态矩阵已迁为公开 HTTP 和真实数据库测试；全后端当前 90 项通过，模型与向量明确模拟，未代表真实模型验收。详细冲突处理和红绿记录见 `docs/logs/backend/2026-11-04-local-integration.md`。
