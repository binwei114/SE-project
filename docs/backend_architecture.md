# 后端架构说明

> 版本：v0.1（第一阶段草稿，多数内容【暂定】）

## 1. 技术选型

**当前状态：组内讨论中，接口文档冻结前确定。** 候选方案：

| 方案 | 优势 | 劣势 |
|---|---|---|
| Python FastAPI（当前倾向） | 上手快；自动生成 Swagger 接口文档；LLM / embedding / 向量检索生态为一等公民 | 工程规范性需自我约束 |
| Java Spring Boot | 架构成熟规范、认可度高 | 学习成本高、开发速度慢 |

数据库：PostgreSQL + pgvector【暂定】——结构化存储与向量检索合一，减少部署组件。

LLM 方案（已确定）：调用现有大模型 API + RAG，不做微调。第一阶段接入 **DeepSeek V4.1 Flash**（模型名 `deepseek-flash`，OpenAI 兼容接口，`https://api.deepseek.com`）；未配置 key 或调用失败时自动降级为 mock 生成。

## 2. 模块划分【暂定】

```
backend/
├── mentors/      # 知识库条目 CRUD、标签、筛选（F2/F3）
├── review/       # 上传审核工作流（F4）
├── chat/         # AI 对话：检索 + 生成 + 出处组装（F1）
├── users/        # 注册登录、收藏（F6）
└── common/       # 统一响应、异常处理、日志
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
