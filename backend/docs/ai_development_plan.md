# 第一阶段后端开发框架文档

> 项目：面向本科生的科研方向与导师规划选择平台
> 阶段：第一阶段（Phase 1）
> 框架：FastAPI + Python
> 日期：2026-10-04

## 一、目标与范围

第一阶段目标是搭建后端骨架，实现以下验收标准：

| 编号 | 要求 | 状态 |
|------|------|------|
| B1 | 后端按模块划分：`core/`、`routers/`、`models/`、`services/`、`data/` | 已完成 |
| B3 | `GET /test/hello` 可运行 | 已完成 |
| B4 | B3/B4 接口可运行（导师列表、导师详情、AI 对话） | 已完成 |

## 二、技术选型

| 组件 | 选型 | 说明 |
|------|------|------|
| Web 框架 | FastAPI | 异步支持、自动 OpenAPI 文档 |
| 数据验证 | Pydantic v2 | 模型定义与请求/响应校验 |
| 配置管理 | python-dotenv | 环境变量注入，`.env.example` 示例 |
| 数据库 | PostgreSQL + pgvector（预留） | 第一阶段使用内存示例数据 |
| LLM/向量化 | DeepSeek V4.1 Flash（`deepseek-flash`） | 已实现 LLMGenerator，未配置/失败时降级 MockGenerator |
| 部署 | uvicorn | 开发服务器 |

## 三、目录结构

```
demo/backend/
├── app/
│   ├── __init__.py              # 应用入口，注入 settings
│   ├── main.py                  # FastAPI 应用创建与路由注册
│   ├── dependencies.py          # 依赖注入（第一阶段内存数据）
│   ├── core/
│   │   ├── __init__.py
│   │   └── config.py            # 环境变量配置（Settings 类）
│   │   └── errors.py        # 异常处理配置
│   ├── routers/
│   │   ├── __init__.py          # 汇总导出所有 router
│   │   ├── health.py            # GET /test/hello
│   │   ├── mentors.py           # GET /api/mentors, GET /api/mentors/{id}
│   │   └── chat.py              # POST /api/chat
│   ├── models/
│   │   ├── __init__.py
│   │   └── mentor.py            # Pydantic 模型（Mentor, MentorSummary, MentorFilter）
│   ├── services/
│   │   ├── __init__.py
│   │   ├── retriever.py         # 检索层（BaseRetriever, KeywordRetriever, VectorRetriever 占位）
│   │   └── generator.py         # 生成层（BaseGenerator, MockGenerator, LLMGenerator）
│   └── data/
│       ├── __init__.py
│       └── seed_data.py         # 5 条虚构导师示例数据
├── requirements.txt
├── .env.example                 # 环境变量示例（不包含真实密钥）
├── .gitignore                   # 排除 .env、__pycache__ 等
└── README.md
```

## 四、接口清单

### 4.1 健康检查

| 属性 | 值 |
|------|------|
| 方法 | `GET` |
| 路径 | `/test/hello` |
| 响应 | `{"message": "hello world"}` |
| 用途 | 验证后端服务是否存活 |

### 4.2 导师列表

| 属性 | 值 |
|------|------|
| 方法 | `GET` |
| 路径 | `/api/mentors` |
| 查询参数 | `college`、`major`、`research_direction`、`tag`、`page`、`page_size` |
| 响应 | `Mentor[]` 数组 |
| 说明 | 支持按学院/专业/研究方向/标签筛选与第一阶段分页 |

### 4.3 导师详情

| 属性 | 值 |
|------|------|
| 方法 | `GET` |
| 路径 | `/api/mentors/{mentor_id}` |
| 响应 | 单个 `Mentor` 对象 |
| 说明 | 包含研究方向、课题、论文链接、标签等完整信息 |

### 4.4 AI 对话（RAG 管线）

| 属性 | 值 |
|------|------|
| 方法 | `POST` |
| 路径 | `/api/chat` |
| 请求体 | `{"message": "...", "session_id": "..."}` |
| 响应 | `{"code": 0, "message": "ok", "data": {"reply": "...", "references": [...], "no_relevant_info": bool}}` |
| 流程 | 问题 → 检索（KeywordRetriever）→ 生成（LLMGenerator，默认 DeepSeek V4.1 Flash）→ 出处组装 |
| 降级 | 未配置 LLM/embedding key 时自动使用 MockGenerator |

## 五、RAG 管线设计（第一阶段）

```
用户问题
   │
   ▼
┌─────────────┐
│ KeywordRetriever │  ← 第一阶段：基于关键词匹配
│ (services/retriever.py) │
└──────┬──────┘
       │ 返回匹配的 Mentor 列表
       ▼
┌─────────────┐
│ LLMGenerator  │  ← DeepSeek V4.1 Flash；未配置/失败时降级 MockGenerator
│ (services/generator.py) │
└──────┬──────┘
       │ 生成回复文本
       ▼
┌─────────────┐
│ 出处组装       │  ← 将 Mentor 信息转为 Reference 对象
│ (chat.py)    │
└──────┬──────┘
       │
       ▼
   ChatResponse
```

后续迭代将替换为：
- `VectorRetriever`（pgvector 向量相似度检索）
- `LLMGenerator`（调用真实大模型 API）

## 六、配置管理

### 6.1 环境变量

通过 `app/core/config.py` 中的 `Settings` 类注入，使用 `pydantic-settings` 的 `BaseSettings` 模式：

| 变量 | 默认值 | 说明 |
|------|--------|------|
| `APP_NAME` | `SE-project-backend` | 应用名称 |
| `APP_VERSION` | `0.1.0` | 应用版本 |
| `DEBUG` | `true` | 调试模式 |
| `HOST` | `0.0.0.0` | 绑定地址 |
| `PORT` | `8000` | 监听端口 |
| `LLM_API_KEY` | 空 | LLM API 密钥（未配置时降级为 Mock） |
| `LLM_API_BASE` | 空 | LLM API 基础 URL |
| `LLM_MODEL` | 空 | LLM 模型名称 |
| `EMBEDDING_API_KEY` | 空 | Embedding API 密钥 |
| `EMBEDDING_API_BASE` | 空 | Embedding API 基础 URL |
| `EMBEDDING_MODEL` | 空 | Embedding 模型名称 |
| `RAG_TOP_K` | `3` | 检索返回数量 |
| `DATABASE_URL` | `postgresql+asyncpg://...` | 数据库连接（预留） |

### 6.2 `.env.example`

项目根目录提供 `.env.example`，仅包含变量名与占位值，不含真实密钥。真实配置通过 `.env` 文件注入，且 `.env` 已加入 `.gitignore`。

## 七、数据模型

### 7.1 Mentor（导师）

```python
class Mentor(BaseModel):
    id: int
    name: str
    title: str
    college: str
    major: str
    research_directions: list[str]
    topics: list[str]
    description: str
    homepage_url: str
    papers: list[Paper]
    tags: list[str]
    status: str          # approved | pending | rejected
    created_by: str
    created_at: datetime
    updated_at: datetime
```

### 7.2 MentorFilter（筛选条件）

```python
class MentorFilter(BaseModel):
    college: str | None = None
    major: str | None = None
    research_direction: str | None = None
    tag: str | None = None
    page: int = 1
    page_size: int = 10
```

## 八、依赖管理

`requirements.txt` 包含第一阶段所需依赖：

```
fastapi>=0.104.0
uvicorn[standard]>=0.24.0
pydantic>=2.5.0
python-dotenv>=1.0.0
```

后续迭代将增加：`asyncpg`（PostgreSQL 异步驱动）、`pgvector`（向量检索）。

## 九、Git 规范

- 分支策略：`master`（可部署）/ `dev`（开发主分支）/ `feature/*`（功能分支）
- Commit 前缀：`feat:` / `fix:` / `docs:` / `style:` / `refactor:` / `perf:` / `test:` / `chore:` / `revert:`
- 禁止 `git push -f`
- 禁止提交密钥与真实配置

## 十、后续迭代计划

| 迭代 | 内容 |
|------|------|
| Phase 2 | 接入 PostgreSQL + pgvector，实现 VectorRetriever |
| Phase 3 | 接入 Embedding 模型与向量检索（provider 待定） |
| Phase 4 | 校园账号登录与课程信息读取（凭据不落库） |
| Phase 5 | 知识库审核工作流、收藏与对比功能 |