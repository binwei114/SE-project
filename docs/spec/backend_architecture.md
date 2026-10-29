# 后端架构说明

> 版本：v0.6（2026-10-30：部署环境改为 PAI-DSW x86_64 非特权容器，确定用户态源码编译 PostgreSQL 16 + pgvector；补审核/会话/embedding 模块；Top-K 改为召回 10/展示 3；2026-10-29 组内确认 embedding 1024 维 + OpenAI 兼容、频控用内存计数）
> 历史：v0.5（2026-10-29 更新遗留项）；v0.4（2026-10-28 数据库选型结论）；v0.3（第二阶段 RAG 细化）；v0.2（第一阶段选型结论）。

## 1. 技术选型

**结论（已确定）：Python + FastAPI。** 第一阶段接口与 demo 均按此实现（`backend/`，依赖见 `backend/requirements.txt`）。

选型理由：

- 上手快、开发速度快，与课程阶段节奏匹配；
- 自动生成 Swagger 交互文档（`/docs`），便于验收与前后端联调；
- LLM / embedding / 向量检索（pgvector）生态为一等公民，RAG 是核心功能；
- 代码已按 FastAPI 落地，并通过第一阶段 demo（`GET /test/hello`、`GET /api/mentors`、`POST /api/chat`）验证；
- 最终服务器无 Java，Spring Boot 备选不再适用。

数据库（已确定）：PostgreSQL 16 + pgvector——结构化存储与向量检索合一。

LLM 方案（已确定）：调用现有大模型 API + RAG，不做微调。第一阶段接入 **DeepSeek V4.1 Flash**（模型名 `deepseek-flash`，OpenAI 兼容接口，`https://api.deepseek.com`）；未配置 key 或调用失败时自动降级为 mock 生成。

Embedding（已定，2026-10-29）：**1024 维 + OpenAI 兼容接口**；provider 与 key 由后端在 `.env` 配置；如实际维度不同，首次建库前同步修改 `database_schema.md` 与 `EMBEDDING_DIM`。

## 2. 模块划分

```text
backend/
├── app/
│   ├── main.py              # FastAPI 入口、CORS、异常处理注册
│   ├── dependencies.py      # 依赖注入
│   ├── core/
│   │   ├── config.py        # 环境变量（LLM/EMBEDDING/DATABASE/开关）
│   │   └── errors.py        # 统一信封与异常处理
│   ├── routers/
│   │   ├── health.py        # /test/hello
│   │   ├── mentors.py       # GET/POST /api/mentors
│   │   ├── review.py        # /api/review/**（本期只做 API）
│   │   └── chat.py          # POST /api/chat
│   ├── models/              # Pydantic 请求/响应模型
│   ├── services/
│   │   ├── conversation.py  # 会话/消息、TTL
│   │   ├── query_rewriter.py# 多轮上下文总结
│   │   ├── retriever.py     # 关键词/向量检索
│   │   ├── reranker.py      # LLM 重排 + 模板理由降级
│   │   ├── embedding.py     # embedding API 封装
│   │   └── generator.py     # LLM/mock 生成
│   ├── data/
│   │   ├── seed_data.py     # 13 位虚构导师
│   │   └── vector_store.py  # pgvector 封装（含内存回退）
│   └── db/                  # SQLAlchemy 模型、会话、迁移入口（新增）
├── migrations/              # Alembic
├── requirements.txt
└── .env.example
```

> 实际实现按上表逐步落位；`review.py`、`conversation.py`、`query_rewriter.py`、`reranker.py`、`embedding.py`、`db/` 为第二阶段新增。旧 `services/retriever.py` 的 `VectorRetriever` 占位由 pgvector 实现替换。

## 3. RAG 流程

> 完整分步设计见 `docs/spec/phase2/backend_RAG开发计划.md` v1.1；本节省略细节。

### 3.1 管线总览

```text
① 会话上下文管理         按后端签发的 session_id 读取/追加多轮消息
② LLM 上下文总结         压缩多轮为 intent_summary / constraints / search_query
③ 查询向量化             对 search_query（降级时为原始 message）生成 embedding
④ 向量检索                pgvector 召回 K=10 候选
⑤ LLM 重排序              只从候选内精筛，输出 mentor_id + reason；最终展示 3 条
⑥ 格式化输出              组装 reply + references，按统一信封返回
```

配套：条目 approve 时，将检索文本（研究方向 + 课题 + 标签 + 简介 + 论文标题）生成 embedding 写入 pgvector；失败记 `embedding_status=failed`，不改变审核结论，后台重试。

### 3.2 相对 v0.2 的变更点

| 变更 | 内容 | 类型 |
|---|---|---|
| 1 | 用户问题先经“多轮上下文 → LLM 总结”得到检索意图 | 修改 |
| 2 | 向量 Top-K 作为候选，再经 LLM 重排序精筛 | 修改 |
| 3 | `session_id` 改为后端签发，会话/消息落 PostgreSQL | 修改 |
| 4 | `references` 增加 `reason` | 新增 |
| 5 | Top-K 固定为召回 10 / 展示 3 | 修改 |

### 3.3 降级原则

各层 LLM / embedding 不可用或未配置 key 时逐层降级（总结退化为原始 message、向量检索退化为关键词匹配、重排序退化为距离排序 + 模板理由、生成退化为 mock 拼装），**响应结构均不变**；检索不到时 `no_relevant_info: true`，不允许编造。降级总表见 RAG 计划第 5 节。
- 频控：进程内内存计数（单实例课程演示够用），阈值走配置；本期不引入 Redis/DB 计数。

## 4. 部署

- **目标环境（已确认，2026-10-29）**：阿里云 PAI-DSW 非特权容器；Ubuntu 24.04.2 LTS；`x86_64`；内核 5.10；无 Docker / docker-in-docker；无 `sudo`；无系统 PostgreSQL；有 Python 3.12、gcc 13.3、make 4.3、cmake 3.26、git、curl/wget。
- **结论**：不使用 `docker compose`，也不存在 pgvector 多架构镜像问题；采用**用户态源码编译 PostgreSQL 16 + pgvector**，或外部托管 PostgreSQL。
- **安装位置**：`$HOME/pgsql`（安装目录）、`$HOME/pgdata`（数据目录）、端口 `55432`；本地 `trust` 认证，仅监听 `127.0.0.1`。
- **启动**：`pg_ctl` + `uvicorn` 后台运行；容器无 systemd，需用 `nohup`/`tmux` 或启动脚本。数据目录不要默认放 `/mnt/data`（OSS 挂载未必支持 PostgreSQL 的锁/fsync）。
- **脚本**：`scripts/bootstrap_pg.sh`（下载/编译/初始化/启动/建库/`CREATE EXTENSION vector`）。
- **验收证据**：`SELECT version();`、`CREATE EXTENSION vector;`、`SELECT '[1,2,3]'::vector;`、后端连接成功、`GET /api/mentors` 与 `POST /api/chat` 日志/截图。详见阶段二验收 A6。
- **风险**：PAI-DSW 端口/公网访问方式待确认；如只能 SSH 隧道，课堂演示前定好访问方式。容器重启后 `$HOME/pgdata` 可能丢失，需接受“重灌种子”或使用持久盘。
- 密钥与配置通过环境变量注入，仓库只保留示例文件（`.env.example`）。

## 5. 测试

**约定使用 pytest 编写后端接口测试**（随 FastAPI 方案确定）。接口调试可使用 `httpx` / FastAPI `TestClient`。

本期至少覆盖：

- `GET /api/mentors` 公开过滤、筛选、分页；
- `POST /api/mentors` 成功/必填/受控词表/URL 校验；
- review 状态机：pending→approved/rejected、approved→withdrawn、withdrawn→pending、409/幂等；
- `POST /api/chat`：单轮/多轮、410、无结果、`reason`、降级；
- 统一信封与错误码。

> 当前仓库尚未落地自动化测试与 CI；本期先补 pytest 冒烟测试和演示脚本（待补）。

## 6. 与前端/契约的对应

- 接口契约：`docs/spec/api.md` v1.2；
- 数据表：`docs/spec/phase2/database_schema.md`；
- 模型与顺序：`docs/spec/phase2/analysis_models.md`；
- 页面/状态：`docs/spec/frontend_architecture.md` v0.4。
