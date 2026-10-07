# 后端架构说明

> 版本：v0.1（第一阶段草稿，多数内容【暂定】）

## 1. 技术选型

**当前状态：组内讨论中，接口文档冻结前确定。** 候选方案：

| 方案 | 优势 | 劣势 |
|---|---|---|
| Python FastAPI（当前倾向） | 上手快；自动生成 Swagger 接口文档；LLM / embedding / 向量检索生态为一等公民 | 工程规范性需自我约束 |

数据库：PostgreSQL + pgvector【暂定】——结构化存储与向量检索合一，减少部署组件。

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

## 3. RAG 流程【暂定】

1. 条目审核通过时：将条目文本生成 embedding，写入 pgvector；
2. 用户提问：问题向量化 → 向量检索 Top-K 相关条目；
3. 将检索结果作为上下文提交大模型，要求基于所给内容回答并引用条目；
4. 无相关条目时返回明确提示，不允许模型编造。

## 4. 部署

- 目标环境：课程提供的云服务器（真武 810E，**非 x86 架构**）。
- 第一周任务：确认服务器 CPU 架构与 Docker 镜像（含 pgvector）兼容性。【暂定：容器化部署，docker compose 编排后端 + 数据库】
- 密钥与配置通过环境变量注入，仓库只保留示例文件。

## 5. 测试

【暂定】FastAPI 方案使用 pytest；Spring Boot 方案使用 spring-test + Mockito。接口测试使用 Postman。
