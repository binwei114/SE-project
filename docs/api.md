# 接口文档

> 版本：v0.1（草稿，全部内容【暂定】）
> 前后端共同维护；冻结后方可依据其实现。当前仅包含第一阶段 demo 与迭代一所需的最小接口集，其余接口随迭代补充。

## 0. 通用约定

- 风格：REST，HTTP 方法表意（GET 查询 / POST 创建 / PUT·PATCH 修改 / DELETE 删除）。
- 数据格式：请求与响应均为 JSON。
- 统一响应格式【暂定】：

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

导师条目字段【暂定】：`id, name, title(职称), college(学院), major(专业), research_directions[](研究方向), topics[](课题内容), homepage_url, papers[](标题+链接), tags[], status(pending/approved/rejected), created_by, created_at, updated_at`

## 2. 审核（F4）

| 方法 | 路径 | 描述 | 权限 |
|---|---|---|---|
| GET | `/api/review/pending` | 待审核条目列表 | 审核管理员 |
| POST | `/api/review/{id}/approve` | 审核通过（入库并生成向量索引） | 审核管理员 |
| POST | `/api/review/{id}/reject` | 驳回（附理由） | 审核管理员 |

## 3. AI 对话（F1）

| 方法 | 路径 | 描述 | 权限 |
|---|---|---|---|
| POST | `/api/chat` | 发送用户消息，返回 AI 回答及引用的知识库出处 | 登录用户【暂定：游客策略待定】 |

请求【暂定】：`{ "message": "...", "session_id": "..." }`
响应【暂定】：`{ "reply": "...", "references": [{ "mentor_id": 1, "field": "...", "url": "..." }] }`

## 4. 用户与认证

【暂定】注册/登录/登出接口待后端栈与鉴权方案确定后补充。校园账号登录（F5）属末次迭代，暂不在本版定义。

## 5. 收藏与对比（F6，迭代二定义）

【暂定】后续迭代补充。
