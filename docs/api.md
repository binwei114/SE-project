# 接口文档

> 版本：v0.1（草稿，全部内容【暂定】）(后端已修改并确认，前端确认后可删除此条并删除暂定)
> 前后端共同维护；冻结后方可依据其实现。当前仅包含第一阶段 demo 与迭代一所需的最小接口集，其余接口随迭代补充。

## 0. 通用约定

- 风格：REST，HTTP 方法表意（GET 查询 / POST 创建 / PUT·PATCH 修改 / DELETE 删除）。
- 数据格式：请求与响应均为 JSON。
- 统一响应格式：

```json
{ "code": 0, "message": "ok", "data": { } }
```

- 错误码与异常格式【暂定】；鉴权方式（Session / Token）【暂定，待后端栈确定】。
- 第一阶段课程 demo 要求：`GET /test/hello` 返回 `hello world`。

## 1. 导师知识库（F2/F3）

| 方法 | 路径 | 描述 | 权限 |
|---|---|---|---|
| GET | `/api/mentors` | 分页列出导师条目，支持按学院、研究方向、标签筛选 | 公开 |
| GET | `/api/mentors/{id}` | 导师条目详情（含标签、课题、主页与论文链接） | 公开 |
| POST | `/api/mentors` | 提交新导师条目（含外部链接导入），进入待审核队列 | 登录用户 |

导师条目字段：`id, name, title(职称), college(学院), major(专业), research_directions[](研究方向), topics[](课题内容), description(导师/课题组简介，自由文本，可含招生情况与进组要求，供检索与生成), homepage_url, papers[](标题+链接), tags[], status(pending/approved/rejected), created_by, created_at, updated_at`

> `description` 字段为第一阶段新增建议【暂定，待组会确认】：以自由文本承载面向本科生的实用信息，供 RAG 直接使用；迭代一定稿 F2 数据模型时，再评估是否从中沉淀结构化字段（如招生信息）。

## 2. 审核（F4）

| 方法 | 路径 | 描述 | 权限 |
|---|---|---|---|
| GET | `/api/review/pending` | 待审核条目列表 | 审核管理员 |
| POST | `/api/review/{id}/approve` | 审核通过（入库并生成向量索引） | 审核管理员 |
| POST | `/api/review/{id}/reject` | 驳回（附理由） | 审核管理员 |

## 3. AI 对话（F1）

| 方法 | 路径 | 描述 | 权限 |
|---|---|---|---|
| POST | `/api/chat` | 发送用户消息，返回 AI 回答及引用的知识库出处 | 公开（第一阶段无鉴权、游客可用；用户体系实现后再收紧） |

请求：

```
POST /api/chat
Content-Type: application/json

{
  "message": "我想做体系结构方向的科研，有哪些导师？",
  "session_id": "optional-string"   // 可选，为未来多轮对话预留；第一阶段每条消息独立处理
}
```

响应（成功，code = 0）：

```json
{
  "code": 0,
  "message": "ok",
  "data": {
    "session_id": "uuid",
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

行为约定：

- 检索到相关条目：`references` 非空，回答基于检索结果生成，可含多条引用（支持横向比较类问题）；
- 检索不到：`reply` 为"知识库中暂无相关信息"类提示，`references` 为空，`no_relevant_info: true`，不允许编造；
- LLM/embedding 未配置或不可用：降级为 mock 生成，响应结构不变；LLM 已接入 DeepSeek V4.1 Flash（`deepseek-flash`），配置见 `.env`；
- 参数非法（如空 `message`）：`code != 0`，`message` 给出原因，暂定统一使用HTTP契约码 200，用 code 表达信息（未敲定）。

详细设计与验收用例见 `docs/feature_chat_mvp.md`。

## 4. 用户与认证

【暂定】注册/登录/登出接口待后端栈与鉴权方案确定后补充。校园账号登录（F5）属末次迭代，暂不在本版定义。

## 5. 收藏与对比（F6，迭代二定义）

【暂定】后续迭代补充。
