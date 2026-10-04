# SE-project 后端

面向本科生的科研方向与导师规划选择平台 - 后端服务。

## 技术栈

- **框架**: FastAPI
- **数据模型**: Pydantic v2
- **配置**: python-dotenv（环境变量注入）
- **检索**: KeywordRetriever（第一阶段）/ VectorRetriever（预留）
- **生成**: MockGenerator（第一阶段）/ LLMGenerator（预留）

## 项目结构

```
demo/backend/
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
└── .gitignore
```

## 快速启动

```bash
# 安装依赖
pip install -r requirements.txt

# 复制环境变量示例
copy .env.example .env

# 启动开发服务器
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

# 参考验证指令（win）

curl http://localhost:8000/test/hello

curl -X POST "http://localhost:8000/api/chat/" -H "accept: */*" -H "Content-Type: application/json" -d "{\"message\": \"帮我推荐一位AI方向的导师\", \"session_id\": \"None\"}"
{"code":0,"message":"ok","data":{"session_id":"None","reply":"知识库中暂无相关信息","references":[],"no_relevant_info":true}}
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

## 阶段说明

- **第一阶段**: 后端骨架 + 内存示例数据 + Mock 生成器
- **后续**: 接入 PostgreSQL+pgvector、真实 LLM/embedding API

