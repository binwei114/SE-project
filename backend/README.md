# SE-project 后端

面向本科生的科研方向与导师规划选择平台 - 后端服务。

## 技术栈

- **框架**: FastAPI
- **数据模型**: Pydantic v2
- **配置**: python-dotenv（环境变量注入）
- **检索**: KeywordRetriever（第一阶段）/ VectorRetriever（预留）
- **生成**: LLMGenerator（真实 LLM 调用，默认 DeepSeek V4.1 Flash；无 key 时降级 MockGenerator）

## 项目结构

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

## 快速启动

```bash
# 安装依赖
pip install -r requirements.txt

# 复制环境变量示例
copy .env.example .env

# 启动开发服务器
uvicorn app.main:app --host 0.0.0.0 --port 8000

# 参考验证指令（win）

curl http://localhost:8000/test/hello

# 健康检查

curl -i -X POST http://127.0.0.1:8000/api/chat/ -H 'Content-Type: application/json' -d '{"message":"   "}'

# 返回 code != 0 信封检查

curl -X POST "http://localhost:8000/api/chat/" -H "accept: */*" -H "Content-Type: application/json" -d "{\"message\": \"帮我推荐一位 NLP 方向的导师\", \"session_id\": \"None\"}"
```

## API 端点

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/test/hello` | 健康检查 |
| GET | `/api/mentors` | 列出导师（支持筛选） |
| GET | `/api/mentors/{id}` | 导师详情 |
| POST | `/api/chat` | AI 对话（RAG） |
| GET | `/docs` | Swagger 交互文档 |

## 配置

编辑 `.env` 文件（从 `.env.example` 复制）：

```
APP_NAME=SE-project-backend
APP_VERSION=0.1.0
DEBUG=true
HOST=0.0.0.0
PORT=8000
```

导师库后端接口：[接口说明](../docs/spec/phase2/mentor_library_api.md)。完整提交审核需 USE_SEED_DATA=false 及 PostgreSQL/pgvector；示例模式提交返回503。测试：安装 requirements-dev.txt 后运行 python -m pytest -q。
