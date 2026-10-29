# 后端架构说明

> 版本：v0.5（2026-10-29：仅更新遗留项与验证目标归属，技术结论未变——部署兼容性改列本轮验证目标，已关闭的跟踪项不再引用。历史：v0.4（2026-10-28：第 1 节数据库选型去【暂定】，RAG 计划已冻结为 v1.0；第 3 节依据《docs/spec/phase2/backend_RAG开发计划.md》v1.0）；v0.3 第二阶段第 3 节 RAG 细化；v0.2 第一阶段第 1 节技术选型已结论）

## 1. 技术选型

**结论（已确定）：Python + FastAPI。** 第一阶段的接口与 demo 均按此实现（`backend/`，依赖见 `backend/requirements.txt`：`fastapi` / `uvicorn[standard]` / `pydantic`）。

选型理由：

- 上手快、开发速度快，与课程阶段节奏匹配；
- 自动生成 Swagger 交互文档（`/docs`），便于验收与前后端联调；
- LLM / embedding / 向量检索（pgvector）生态为一等公民，RAG 是后续核心功能；
- 代码已按 FastAPI 落地，并通过第一阶段 demo（`GET /test/hello`、`GET /api/mentors`、`POST /api/chat`）验证。

已评估而未采用的备选：**Java Spring Boot**——架构成熟规范、认可度高，但学习成本高、开发速度慢，第一阶段不采用；如后续需要，应在迭代阶段重新评估并另开决策记录。

数据库（已确定）：PostgreSQL + pgvector——结构化存储与向量检索合一，减少部署组件；服务器镜像兼容性结论见第 4 节（本轮验证目标，见阶段二验收 A6）。

LLM 方案（已确定）：调用现有大模型 API + RAG，不做微调。第一阶段接入 **DeepSeek V4.1 Flash**（模型名 `deepseek-flash`，OpenAI 兼容接口，`https://api.deepseek.com`）；未配置 key 或调用失败时自动降级为 mock 生成。

## 2. 模块划分

```
backend/
├── app/
│   ├── __init__.py
│   ├── main.py              # FastAPI 应用入口
│   ├── dependencies.py      # 依赖注入
│   ├── core/
│   │   ├── __init__.py
│   │   └── config.py        # 环境变量配置
│   │   └── errors.py        # 异常处理配置
│   ├── routers/
│   │   ├── __init__.py
│   │   ├── health.py        # 健康检查路由
│   │   ├── mentors.py       # 导师知识库路由
│   │   └── chat.py          # AI 对话路由
│   ├── models/
│   │   ├── __init__.py
│   │   └── mentor.py        # Pydantic 数据模型
│   ├── services/
│   │   ├── __init__.py
│   │   ├── retriever.py     # 检索层（基类 + 实现）
│   │   └── generator.py     # 生成层（基类 + 实现）
│   └── data/
│       ├── __init__.py
│       └── seed_data.py     # 示例数据
├── requirements.txt
├── .env.example
```

> 【2026-10-19 更新】实际实现已落位 `backend/app/{routers,services,models,core,data}`，与上面模块划分一致（`core/errors.py` 已实现，另含 `app/dependencies.py` 依赖注入），Issue #16 的目录归属问题已解决。整体模块与数据关系模型详见 `docs/spec/phase2/整体模块与数据关系模型.md`。

## 3. RAG 流程【2026-10-19 修改：v0.2 的 4 步线性流程已细化为 6 步管线】

> 修改依据：《docs/spec/phase2/backend_RAG开发计划.md》（第二阶段 OOA/OOD 产物）。原「检索不到相关条目时返回明确提示，不允许模型编造」的约束继续有效。完整分步设计（输入/处理/输出/模块归属/降级策略）、数据结构与开放问题见该计划文档；整体模块与数据关系见 `docs/spec/phase2/整体模块与数据关系模型.md`。

### 3.1 管线总览

```text
① 会话上下文管理【新增】   按 session_id 读取/追加多轮消息与历史引用
② LLM 上下文总结【新增】   压缩多轮为 intent_summary / constraints / search_query
③ 查询向量化              对 search_query（降级时为原始 message）生成 embedding
④ 向量检索 Top-K          pgvector 相似度召回候选（K=5~10，为重排序留冗余）
⑤ LLM 重排序【新增】      只从候选内精筛，输出 mentor_id + reason（禁止编造）
⑥ 格式化输出              组装 reply + references（新增 reason 字段）按统一信封返回
```

配套：条目审核通过入库时，将条目检索文本（研究方向 + 课题 + 标签 + 简介 + 论文标题）生成 embedding 写入 pgvector（计划文档步骤 1）。

### 3.2 相对 v0.2 的变更点

| 变更 | 内容 | 类型 |
|---|---|---|
| 1 | 用户问题不再直接向量化，先经「多轮上下文 → LLM 总结」得到检索意图 | 修改 |
| 2 | 向量检索 Top-K 结果作为候选，再经 LLM 重排序精筛后生成 | 修改 |
| 3 | 新增会话上下文管理，`session_id` 升级为会话上下文键（多轮） | 新增 |
| 4 | `references` 新增 `reason`（客观选择理由）字段 | 新增 |

### 3.3 降级原则

各层 LLM / embedding 不可用或未配置 key 时逐层降级（总结退化为原始 message、向量检索退化为关键词匹配 `KeywordRetriever`、重排序退化为相似度排序 + 模板化理由、生成退化为 mock 拼装），**响应结构均不变**；检索不到时 `no_relevant_info: true`，不允许编造。降级总表见《docs/spec/phase2/backend_RAG开发计划.md》第 5 节。

## 4. 部署

- 目标环境：课程提供的云服务器（真武 810E，**非 x86 架构**）。
- 第一周任务：确认服务器 CPU 架构与 Docker 镜像（含 pgvector）兼容性。【本轮验证目标：只待"容器化部署方式（docker compose 编排后端 + 数据库）"与镜像兼容性确认，**与框架选型无关**；结论见阶段二验收 A6】
- 密钥与配置通过环境变量注入，仓库只保留示例文件。

## 5. 测试

**约定使用 pytest 编写后端接口测试**（随 FastAPI 方案确定；Spring Boot 的 spring-test + Mockito 分支已不采用）。接口调试可使用 Postman，或 `httpx` / FastAPI `TestClient`。

> 当前仓库尚未落地任何自动化测试与 CI。
