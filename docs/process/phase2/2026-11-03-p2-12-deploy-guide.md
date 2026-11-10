# P2-12 阶段版本部署整合说明（初稿）

> 版本：v0.2（2026-11-04 追加 §12 部署形态决策；11/5 冒烟、11/8 实机证据、11/9 补验时按轮次追加新记录文件）
> 负责人：后端③（最终整合）；协作者：后端①（PG/迁移/种子/启动交接）、前端③（构建/访问配置）、统筹（端口/访问协调、证据收集）、审查测试（独立核验）。
> 依据：`docs/spec/backend_architecture.md` §4（v0.6）、`scripts/bootstrap_pg.sh`、`docs/process/phase2/acceptance.md` A6（v0.4）、`docs/process/phase2/2026-10-30-decisions.md` D20/D28。
> 验收唯一规范出处是 `docs/process/phase2/acceptance.md`；本文只是本任务的操作分解，不新增质量阈值。

## 1. 分工边界（与任务分配一致）

| 角色 | 职责 |
|---|---|
| 统筹 | 服务器访问/端口/隧道方式、数据目录持久性、演示入口的确认；汇总启动/停止/重启/初始化/失败恢复清单；收集运行证据 |
| 后端① | PG/pgvector 编译、迁移、种子、应用启动的交接（基础步骤见 `backend/README.md`「交接启动方法」）；11/3 数据库预检 |
| 后端③（本文） | 模型与 embedding 配置、服务版本整合清单、真实/降级模式说明、后端侧恢复操作素材 |
| 前端③ | 前端构建产物服务、`/api` 转发、跨域配置 |
| 审查测试 | 公开接口与两条演示闭环的独立核验 |

约束：**不引入 Docker/sudo 或额外部署平台**（D20）；密钥只进目标机本机 `.env`，日志/截图不得包含真实密钥。

## 2. 目标环境（已确认，backend_architecture.md §4）

- 阿里云 PAI-DSW 非特权容器；Ubuntu 24.04.2 LTS；x86_64；内核 5.10；
- 无 Docker / docker-in-docker；无 `sudo`；无系统 PostgreSQL；
- 有 Python 3.12、gcc 13.3、make 4.3、cmake 3.26、git、curl/wget；
- 数据库：用户态源码编译 PostgreSQL 16 + pgvector，安装 `$HOME/pgsql`、数据 `$HOME/pgdata`、端口 `55432`、仅监听 `127.0.0.1`、本地 `trust` 认证；
- 应用：`uvicorn` 后台运行（容器无 systemd，用 `nohup`/`tmux`）；
- **环境实测核对（2026-11-04，后端③）**：Ubuntu 24.04.2 LTS、Python 3.12.3、gcc/make/curl/git 齐全、32 vCPU、512Gi 内存、数据盘 1.5T（可用 1.4T）——满足 `bootstrap_pg.sh` 用户态编译 PostgreSQL 16 + pgvector 的全部要求。

## 3. 待补信息（占位，本文不做假设）

| 项 | 内容 | 提供方 | 状态 |
|---|---|---|---|
| 服务器访问方式 | **已确认**：SSH `ssh group6@8.130.213.80 -p 1021`（密码认证可用；后端③已配密钥免密）；公网映射现状仅 `1021→22` | 后端③实测 | ✅ 已确认（2026-11-04） |
| 演示入口端口 | **已定稿**：SSH 隧道 `ssh -L 8000:127.0.0.1:8000 group6@8.130.213.80 -p 1021`，浏览器开 `http://localhost:8000`（实测通过）；升级路径 = 课程管理员加 `8000→8000` 映射后直连 `http://8.130.213.80:8000`（直连实测不通，2026-11-04） | 后端③定稿 | ✅ 已确认（详见 §10/§12.2） |
| 数据目录持久性 | **未实测**（未重启过实例）；按平台文档按"可丢失"设计：`$HOME/pgdata` 丢失后重跑 bootstrap+迁移+种子即可恢复（全幂等，§6.1/§6.3）；是否持久盘待课程管理员确认 | 统筹/课程管理员 | 恢复策略已定；持久盘属性待确认 |
| 数据库预检结果 | （bootstrap 实跑输出、扩展/向量查询结果） | 后端① | **待交接（11/3）** |
| 前端构建与服务方式 | （构建产物目录、静态服务与 `/api` 转发配置） | 前端③ | 待交接（11/5） |
| embedding provider 选型 | （候选：阿里云百炼 `qwen3.7-text-embedding-flash`，OpenAI 兼容、默认 1024 维；2026-11-03 已核实 DeepSeek 官方 API 无 embeddings 接口） | 统筹 | **待确认**（已登记风险，11/5 复核） |

## 4. 服务版本整合清单（后端③维护）

> 原则：服务器上部署的代码状态以本清单指定的分支/提交号为准；各功能经 PR 合并进 main 后，本清单更新为 main 提交号。**未合并期间不做绕过评审的部署合并**；演示急需时按"PR 已开、评审人知情"的前提临时整合，并在证据中如实记录所用提交号。

| 功能 | Issue | 代码位置（2026-11-03 现状） | 状态 |
|---|---|---|---|
| 冻结基线文档 | — | `main` @ `126b944`（PR #29） | 已合并 |
| 数据层（ORM/迁移/种子/预检） | P2-02 | `feature/backend_conversation`（含 `app/db/**`） | 已实现，待 PR 评审合并 |
| 会话持久化 + chat 编排 | P2-06 | `feature/backend_conversation` @ `e4d9fe9` | 已实现，待 PR 评审合并 |
| RAG services（总结/检索/重排/生成） | P2-04 | `feature/backend_rag` @ `7625f31`（基于 e4d9fe9） | 已实现，待 PR 评审合并 |
| 审核流（review 路由/事务） | P2-03 | 分支待建 | 后端②开发中 |
| 其余阶段成果 | P2-05 / P2-07 | 以项目看板为准，分支建立后补入本表 | 待建 |

> 部署操作：所有功能 PR 合并后，目标机 `git checkout main && git pull`，记录 `git log -1` 提交号作为"部署提交号"写入 A6 证据。

## 5. 模型与 embedding 配置（后端③负责）

### 5.1 配置模板（目标机 `backend/.env`，仅本机，不入库）

**真实模式**（embedding provider 确认后）：

```bash
# LLM（总结/重排/生成）
LLM_API_KEY=<统筹提供，本机 .env 填写>
LLM_API_BASE=https://api.deepseek.com
LLM_MODEL=deepseek-flash

# Embedding（OpenAI 兼容 /embeddings；provider 待统筹确认）
EMBEDDING_PROVIDER=openai
EMBEDDING_API_KEY=<统筹提供>
EMBEDDING_API_BASE=<按 provider 填写>
EMBEDDING_MODEL=<按 provider 填写>
EMBEDDING_DIM=1024        # 必须与库内 vector(1024) 一致
```

**降级模式**（embedding 未就绪期间的演示口径，响应结构不变）：

```bash
LLM_API_KEY=<同上，可选；不填则生成走 mock 拼装>
EMBEDDING_PROVIDER=none   # 检索退化为关键词匹配，reason 用模板
```

### 5.2 当前模式声明（2026-11-03）

- **LLM（总结/重排/生成）**：真实调用可用——DeepSeek `deepseek-flash`（官方 2026-09-10 更新日志确认现名，OpenAI 兼容）；key 由持有者填本机 `.env`；
- **Embedding（检索）**：**降级模式**——provider 未定（DeepSeek 无 embeddings 接口，已核实并登记风险；候选百炼 `qwen3.7-text-embedding-flash` 待统筹确认）。当前检索走关键词匹配、`reason` 为模板理由（仅引用命中字段名/距离，无主观评价）；
- 模式标记：每次 `/api/chat` 请求的后端日志含 `degraded=[vector|rewrite|rerank|generate]` 标记集合；真实链路与降级链路**分别取证、分别记录**，不混标。

### 5.3 模式验证方法

```bash
cd backend
python scripts/verify_embedding.py   # embedding provider/维度实测（不打印 key）
python -m app.db.preflight --check-embedding
# 冒烟一条 chat，看日志 degraded 标记与 references 内容
curl -s -X POST http://127.0.0.1:8000/api/chat -H "Content-Type: application/json" \
     -d '{"message":"我想做体系结构方向的研究"}'
```

## 6. 启动 / 停止 / 重启 / 初始化 / 失败恢复（后端③素材，供统筹汇总）

> 基础步骤来源：`backend/README.md`「交接启动方法（目标机）」（后端①）；以下为整合稿。最终清单由统筹汇总、技术负责人复核（任务要求），本文是后端侧输入。

### 6.1 初始化（首次或容器重启后 pgdata 丢失）

```bash
bash scripts/bootstrap_pg.sh        # 编译/初始化/建库/CREATE EXTENSION vector（幂等）
$HOME/pgsql/bin/pg_ctl -D $HOME/pgdata -l $HOME/pgdata/postgres.log \
    -o "-p 55432 -k $HOME/pgsql-run" start
cd backend
python -m venv .venv && . .venv/bin/activate   # 若已存在则跳过
pip install -r requirements.txt
cp .env.example .env               # 按 §5 填写（key 不入库）
python -m alembic upgrade head
python -m app.db.seed              # 13 位虚构导师（幂等）；已配 embedding 则批量建向量
python -m app.db.preflight --out ../docs/process/phase2/evidence/deploy/preflight-$(date +%F).txt
```

### 6.2 启动 / 停止 / 重启

```bash
# 启动后端（容器无 systemd）
cd backend && . .venv/bin/activate
nohup python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 > ../server.log 2>&1 &

# 停止
pkill -f "uvicorn app.main:app"
$HOME/pgsql/bin/pg_ctl -D $HOME/pgdata stop

# 重启 = 停止后按 6.2 重新启动；pgdata 完好则无需重跑 6.1
```

### 6.3 失败恢复

| 故障 | 现象 | 恢复操作 |
|---|---|---|
| 容器重启、`$HOME/pgdata` 丢失 | 连接被拒 / 503 | 重跑 6.1（bootstrap 幂等）+ 迁移 + 种子 |
| 后端进程退出 | 页面/接口无响应 | 看 `server.log` 尾部，按 6.2 重启 |
| 数据库不可用（接口 503） | 信封 `知识库暂时不可用` | `pg_ctl status` 查进程；`server.log` 与 `postgres.log` 定位；恢复后重跑 preflight |
| embedding 建库失败（`embedding_status=failed`） | 条目无向量，检索降级 | `python -m app.services.indexer --retry-failed`（或 `--all` 全量重建） |
| key 失效/欠费 | 日志 `degraded` 含 vector/rewrite/rerank/generate | 换 key 改 `.env` 后重启后端；不改变响应结构 |

## 7. A6 证据清单（11/8 前收集；路径 `docs/process/phase2/evidence/deploy/`，按日期命名）

| # | 证据 | 命令/方式 | 要求 |
|---|---|---|---|
| 1 | PostgreSQL 版本 | `SELECT version();`（`$HOME/pgsql/bin/psql -p 55432 -d mentor_db`） | 输出含 PostgreSQL 16.x |
| 2 | pgvector 扩展 | `\dx vector` 或 `SELECT extversion FROM pg_extension WHERE extname='vector';` | 已安装 |
| 3 | 向量查询 | `SELECT '[1,2,3]'::vector;` | 正常返回 |
| 4 | 后端连接 | `python -m app.db.preflight`（`--out` 落盘） | 无 FAIL |
| 5 | API 调用 | `curl /test/hello`、`GET /api/mentors`、`POST /api/chat`（含响应 JSON） | 信封正确；另组员终端按本说明复现一次 |
| 6 | 部署提交号 | `git log -1 --oneline` | 与 §4 清单一致 |
| 7 | 模式声明 | 日志 `degraded` 标记 + `verify_embedding.py` 输出 | 真实/降级分别记录 |

> 所有截图/日志**不得包含** `LLM_API_KEY`、`EMBEDDING_API_KEY`、`ADMIN_TOKEN` 等真实密钥（验收一票否决项）。

## 8. 检查点安排

| 日期 | 事项 | 责任 |
|---|---|---|
| 11/3 | 服务器访问/端口确认（统筹）；数据库预检（后端①） | 结果补入 §3 占位表 |
| 11/5 | 迁移/种子/启动交接（后端①）；前端构建与转发（前端③）；页面/简单 API 冒烟（统筹协助）；**不要求完整 RAG** | 冒烟结果新开轮次记录 |
| 11/6 后 | 服务交接完成，集中整合 | 本清单更新 |
| 11/8 | 完整实机证据（§7） | 后端③收集，审查测试核验 |
| 11/9 | 补验缓冲 | — |

## 9. 向 P2-14 提供的素材（持久化/运行环境）

- 运行环境：单容器部署，FastAPI（uvicorn，`127.0.0.1:8000`）+ 用户态 PostgreSQL 16 + pgvector（`127.0.0.1:55432`），无 Docker/sudo；
- 持久化：结构化数据与向量存 `mentor_db`（5 表 + HNSW 索引）；会话 `sessions`/`messages` TTL 7 天惰性清理；数据目录 `$HOME/pgdata`，**容器重启可能丢失**（恢复=重跑 bootstrap+迁移+种子，见 §6.1/§6.3）；
- 配置：全部经 `.env` 环境变量注入，仓库仅 `.env.example`；密钥不落库不入库；
- 种子：13 位虚构导师固定 id 1–13 幂等导入（`created_by='seed'`）。

## 10. 向 P2-17 提供的素材（演示入口与恢复）

- 演示入口（定稿）：SSH 隧道方式——演示终端执行 ssh -L 8000:127.0.0.1:8000 group6@8.130.213.80 -p 1021，浏览器开 http://localhost:8000；演示终端需能 SSH 出站并持有已授权密钥（演示人提供公钥，后端③加入服务器 authorized_keys）；若课程管理员后续开放 8000 公网映射，可升级为直接访问 http://8.130.213.80:8000；
- 恢复步骤：见 §6.3 失败恢复表（后端侧）；完整清单以统筹汇总版为准。

## 11. 已知限制（2026-11-03）

1. 公网 IP:8000 直连实测不通（8000 不在课程方映射表），演示入口采用 SSH 隧道方式（已验证）；数据目录持久性未实测，恢复策略已定（重灌）；公网 URL 与持久盘需求找课程管理员；
2. embedding provider 未定，当前后端只能以"LLM 真实 + 检索降级"模式演示；真实向量链路证据待 provider 确认后补；
3. P2-03/P2-05/P2-07 成果未合并，§4 清单不完整；
4. 前端构建与 `/api` 转发配置待前端③交接（11/5）。

## 12. 部署形态决策（2026-11-04，后端③）

### 12.1 决策

**部署形态：方案 A——单进程一体化**。FastAPI 在伺服 `/api` 的同时挂载前端静态产物（`dist/`），页面与接口**同源、一个 URL**；进程只有 PG + uvicorn 两个，故障面最小。备选：SSH 隧道兜底（§12.2-③）。

### 12.2 访问通道三步走（按成本从低到高逐级尝试）

| 步骤 | 方式 | 前提/成本 | 状态 |
|---|---|---|---|
| ① | 公网 http://8.130.213.80:8000 直连 | 零成本 | **❌ 实测不通**（2026-11-04：远端服务存活、本地自测可达，公网 curl 超时——8000 不在映射表；如需公网 URL 找课程管理员加映射） |
| ② | 若 ① 不通：找课程管理员/统筹把 8000 加入映射表，或 PAI 控制台配 DNAT+EIP | 需控制台权限，可能有少量费用 | 备用 |
| ③ | 演示入口：演示终端 ssh -L 8000:127.0.0.1:8000 后浏览器开 localhost:8000 | 只需 SSH；每台演示终端都要开隧道，课堂网络需放行 SSH 出站 | **✅ 已验证，定稿采用** |

### 12.3 落地事项与分工

| 事项 | 负责 | 状态 |
|---|---|---|
| 后端静态挂载 + SPA 刷新回退（约 30 行，走独立小 PR） | 后端③ | 待实现 |
| 前端 `npm run build` 产出 `dist/` 并确认 vite `base` 配置为 `/` | 前端③ | 待交接 |
| `dist` 上服务器方式：**前端③本地构建后压缩传输**（服务器不装 Node） | 前端③ → 后端③ | 推荐方案，待确认 |
| uvicorn 监听地址：走公网暴露须 `--host 0.0.0.0`（SSH 隧道可保持 `127.0.0.1`）；安全组放行 | 后端③/统筹 | 待实施 |
| 无鉴权接口公网开放期间：安全组限制来源 IP，或仅演示/联调时段开启 | 统筹 | 待实施 |
