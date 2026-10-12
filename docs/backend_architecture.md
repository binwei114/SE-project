# 后端架构说明

> 版本：v0.2（第一阶段。**第 1 节技术选型已结论**；其余标注【暂定】处待组内确认）

## 1. 技术选型

**结论（已确定）：Python + FastAPI。** 第一阶段的接口与 demo 均按此实现（`backend/`，依赖见 `backend/requirements.txt`：`fastapi` / `uvicorn[standard]` / `pydantic`）。

选型理由：

- 上手快、开发速度快，与课程阶段节奏匹配；
- 自动生成 Swagger 交互文档（`/docs`），便于验收与前后端联调；
- LLM / embedding / 向量检索（pgvector）生态为一等公民，RAG 是后续核心功能；
- 代码已按 FastAPI 落地，并通过第一阶段 demo（`GET /test/hello`、`GET /api/mentors`、`POST /api/chat`）验证。

已评估而未采用的备选：**Java Spring Boot**——架构成熟规范、认可度高，但学习成本高、开发速度慢，第一阶段不采用；如后续需要，应在迭代阶段重新评估并另开决策记录。

数据库：PostgreSQL + pgvector【暂定：待补服务器镜像兼容性结论，见第 4 节（A8 / Issue #11）】——结构化存储与向量检索合一，减少部署组件。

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

> 本节保留【暂定】**与框架选型无关**：实际实现为 `demo/backend/app/{routers,services,models,core,data}`，与上面的模块划分不一致，待确定正式目录与模块归属后统一（见 Issue #16）。

## 3. RAG 流程【暂定】

1. 条目审核通过时：将条目文本生成 embedding，写入 pgvector；
2. 用户提问：问题向量化 → 向量检索 Top-K 相关条目；
3. 将检索结果作为上下文提交大模型，要求基于所给内容回答并引用条目；
4. 无相关条目时返回明确提示，不允许模型编造。

> 本节保留【暂定】**与框架选型无关**：检索层当前为关键词匹配实现（`KeywordRetriever`），向量检索待 pgvector 接入后替换（两者接口形状一致，可直接替换）。

## 4. 部署

- 目标环境：课程提供的云服务器（真武 810E，**非 x86 架构**）。
- 第一周任务：确认服务器 CPU 架构与 Docker 镜像（含 pgvector）兼容性。【暂定：此处只待"容器化部署方式（docker compose 编排后端 + 数据库）"确认，**与框架选型无关**；结论见 A8 / Issue #11】
- 密钥与配置通过环境变量注入，仓库只保留示例文件。

## 5. 测试

**约定使用 pytest 编写后端接口测试**（随 FastAPI 方案确定；Spring Boot 的 spring-test + Mockito 分支已不采用）。接口调试可使用 Postman，或 `httpx` / FastAPI `TestClient`。

> 当前仓库尚未落地任何自动化测试与 CI，属第一阶段欠债，见 Issue #18。
