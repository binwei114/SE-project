# P2-02 数据库模块：简易验收方法（复跑记录）

> 性质：复跑步骤与实测记录，**只增不改**。
> 验收口径：以 `docs/process/phase2/acceptance.md` 为准（本文件用于支撑 A6 部署兼容性与 A8 实现演示的**数据层前置**，不新立口径）。
> 执行日期：2026-11-01；执行人：后端（杨须濡 / 王尧）由 AI 辅助产出，待人工评审签字。
> 实现范围：`backend/app/db/**`、`backend/app/services/embedding.py`、`backend/app/data/vector_store.py`、`backend/migrations/**`。

## 0. 一句话验收

在 `backend/` 下依次执行四条命令，全部退出码为 0，即数据层可用：

```bash
python -m alembic upgrade head      # 空库建表
python -m app.db.seed               # 导入 13 位虚构导师（幂等）
python -m app.db.preflight --check-embedding   # 结构/配置/连通性预检
python -m app.db.selfcheck          # 链路自检（检索/会话/事务）
```

## 1. 本次复跑环境

| 项 | 值 |
|---|---|
| 操作系统 | Windows（本地复跑机） |
| Python | 3.12.7；SQLAlchemy 2.0.34、alembic 1.13.3、asyncpg 0.32.0、pgvector 0.3.6 |
| 数据库 | PostgreSQL 16.15 + pgvector 0.8.7（Docker `pgvector/pgvector:pg16`，端口 55433，库 `mentor_db`，用户 `group6`，`trust`） |
| embedding | OpenAI 兼容接口，`EMBEDDING_MODEL=qwen3.7-text-embedding-flash`，`EMBEDDING_DIM=1024`（key 只在本机 `.env`） |
| 说明 | 目标机（PAI-DSW）应改用 `scripts/bootstrap_pg.sh` 的用户态 PostgreSQL（端口 55432），步骤除连接串外完全一致 |

## 2. 简易验收步骤（约 10 分钟）

### 步骤 0：准备一个 PostgreSQL 16 + pgvector（本地复跑可跳过）

目标机用 `bash scripts/bootstrap_pg.sh`；本地没有 PostgreSQL 时可用 Docker 一键起一个（本次复跑用的就是它）：

```bash
docker run -d --name se_pg_p2_02 -e POSTGRES_USER=group6 -e POSTGRES_HOST_AUTH_METHOD=trust \
  -e POSTGRES_DB=mentor_db -p 55433:5432 pgvector/pgvector:pg16
# .env 中对应：DATABASE_URL=postgresql+asyncpg://group6@127.0.0.1:55433/mentor_db
docker rm -f se_pg_p2_02    # 验收结束后清理
```

### 步骤 1：配置

```bash
cd backend
cp .env.example .env
# 只在本机 .env 填：DATABASE_URL / EMBEDDING_API_BASE / EMBEDDING_MODEL / EMBEDDING_API_KEY
```

**期望**：`.env` 不出现在 `git status`（已被 `.gitignore` 忽略）；仓库里只有 `.env.example`。

### 步骤 2：空库迁移

```bash
python -m alembic upgrade head
python -m alembic current
```

**期望**：`alembic current` 输出 `20261101_0001 (head)`。

**证据**：`docs/process/phase2/evidence/database/migrate-2026-11-01.txt`（含 `downgrade base` 回滚与再次 upgrade）。

### 步骤 3：种子导入

```bash
python -m app.db.seed
python -m app.db.seed        # 再跑一次，验证幂等
```

**期望**：

```text
provider：openai（available=True）
导入/更新：13 条；库中 mentors 共 13 条
向量：ready=13 failed=0；mentor_embeddings 共 13 条
[OK] 种子导入完成（可重复执行）
```

第二次执行输出相同（条数不增长）。

**证据**：`docs/process/phase2/evidence/database/seed-2026-11-01.txt`。

### 步骤 4：预检

```bash
python -m app.db.preflight --check-embedding --out ../docs/process/phase2/evidence/database/preflight-2026-11-01.txt
```

**期望**：`FAIL=0`，首行以后逐项 PASS（bootstrap 项在非目标机为 SKIP），末行“结论：通过”，退出码 0。

关键 PASS 项：`PostgreSQL 16.x`、`pgvector extversion=0.8.x`、`SELECT '[1,2,3]'::vector -> [1,2,3]`、5 张表行数、8 个索引齐全、`vector(1024) = EMBEDDING_DIM`、`Alembic current = head`、`last_value ≥ max(id)`、embedding 返回 1024 维。

**证据**：`evidence/database/preflight-2026-11-01.txt`。

### 步骤 5：链路自检

```bash
python -m app.db.selfcheck --query "我想做机器人操作与强化学习方向的研究" \
  --out ../docs/process/phase2/evidence/database/selfcheck-2026-11-01.txt
```

**期望**（本次实测）：

```text
[PASS] 连接与表：行数 {'mentors': 13, 'mentor_embeddings': 13, 'sessions': 0, 'messages': 0, ...}
[PASS] mentors.id 序列：last_value=14 ≥ max(id)=13
[PASS] 向量检索 TOP-3：query=「我想做机器人操作与强化学习方向的研究」→ 5.陆行 d=0.4618；6.林知远 d=0.6698；2.叶衡 d=0.6917
[PASS] 会话链路：session_id=... 写入 2 条消息，TTL≈7.00 天，已清理
[PASS] 提交事务：新条目 id=14（序列自增）＋1 条 submit 记录，已级联清理
结论：通过
```

**判读要点**：

1. 向量检索首位为「陆行」（具身智能/机器人学习），语义相关 → embedding + pgvector 链路真实可用；
2. TOP-3 全部来自 `status='approved'`（检索 SQL 先 JOIN `mentors` 再过滤）；
3. 自检写入的会话/临时条目全部自动清理，`mentors` 仍为 13 条。

### 步骤 6（可选）：看一眼结构

```bash
docker exec <容器> psql -U group6 -d mentor_db -c "\di"
```

**期望**：8 个业务索引 + 主键索引；`idx_mentor_embeddings_hnsw` 类型为 `hnsw (embedding vector_cosine_ops)`。
**证据**：`evidence/database/schema-2026-11-01.txt`。

## 3. 边界场景（各 1 分钟）

| 场景 | 操作 | 期望结果 | 本次结论 |
|---|---|---|---|
| 未配置 embedding | `EMBEDDING_PROVIDER=none` 后 `seed` + `selfcheck` | seed 打印 `[INFO] embedding 未配置`；`mentor_embeddings` 0 行；selfcheck 的向量检索项为 `SKIP`，其余 PASS | 通过 |
| 空库迁移 + 回滚 | 新库 `alembic upgrade head` → `downgrade base` → 再次 `upgrade head` | 三次均成功；回滚后预检报 5 张表缺失、`Alembic 版本` FAIL（退出码 1）；再 upgrade 后恢复通过 | 通过 |
| 数据库不可用 | `DATABASE_URL` 指向不存在的端口后 `preflight` | 首项 `[FAIL] 数据库连接 ConnectionRefusedError`，退出码 1，不抛栈 | 通过 |
| 种子重复执行 | 连续 `seed` 两次 | 行数保持 13/13，无重复条目 | 通过 |

## 4. 证据清单（`docs/process/phase2/evidence/database/`）

| 文件 | 内容 |
|---|---|
| `migrate-2026-11-01.txt` | 空库 upgrade / downgrade / 再 upgrade |
| `seed-2026-11-01.txt` | 种子导入 + 幂等复跑 |
| `preflight-2026-11-01.txt` | 16 项预检（含真实 embedding 调用） |
| `selfcheck-2026-11-01.txt` | 5 项链路自检 |
| `schema-2026-11-01.txt` | `\dt` / `\di` / `\d mentor_embeddings` / 触发器 / 行数 |

## 5. 结论与遗留

**结论**：数据层（5 张表 + 迁移 + 种子 + 预检 + 自检）在 PostgreSQL 16 + pgvector 上跑通；已配置真实 embedding 时向量检索语义合理，未配置时降级为关键词且结构不变。

**遗留（不阻塞本次交付，供后续任务）**：

1. **路由未接线**：`GET/POST /api/mentors`、`/api/review/**`、`/api/chat` 仍用内存示例数据；`VectorRetriever` 占位待替换为 `app/data/vector_store.py`。
2. **未落 pytest**：当前只有 `python -m app.db.preflight` / `selfcheck` 两个 CLI 冒烟入口；pytest 用例按 `acceptance.md` 第 5 节计划补齐。
3. **目标机待实测**：本次在本地 Docker 容器完成；A6 要求的目标机 `bootstrap_pg.sh` 实机证据（`SELECT version()`、`CREATE EXTENSION vector` 等）仍需在 PAI-DSW 上补。
4. **文档版本待评审**：`backend_architecture.md` 以“追加 §7、不改版本号”的方式记录实现，`api.md` 以“附录 A、不改版本号”的方式记录数据层对照；是否需要正式升版由组内评审决定。

## 6. 追加记录：`alembic upgrade head` 报 TimeoutError 的根因与处置（2026-11-01）

### 6.1 现象

在本地 `.env` 使用默认连接串（`...@127.0.0.1:55432/mentor_db`）时，`python -m alembic upgrade head`
长时间无输出、最终抛 `TimeoutError`，无法完成验收。

### 6.2 根因

本机 `127.0.0.1:55432` **已被与本项目无关的安全客户端占用**（`isecspdaemon`，InfoSec SP Client）。
该进程会接受 TCP 连接但不进行 PostgreSQL 握手，于是连接既不被拒（不是 `ConnectionRefused`）、
也不被建立，只能一直挂到超时——表现就是 `TimeoutError`。

排查命令（Windows）：

```powershell
Get-NetTCPConnection -State Listen -LocalPort 55432 | Select-Object LocalAddress,LocalPort,OwningProcess
#   LocalAddress LocalPort OwningProcess
#   127.0.0.1        55432         25332
Get-Process -Id 25332     # → isecspdaemon（非 PostgreSQL）
```

> 判据：端口有监听但 `Test-NetConnection`/连接一直挂起 → 十有八九是“非 PostgreSQL 进程占坑”；
> 若立即报 `ConnectionRefused`/`WinError 1225`，则是数据库没起来，属于另一类问题。

### 6.3 处置

1. **本地验收改用空闲端口**：Docker 容器映射到 `55434`，`.env` 同步改为
   `DATABASE_URL=postgresql+asyncpg://group6@127.0.0.1:55434/mentor_db`；
   目标机（PAI-DSW）不受影响，仍用 `scripts/bootstrap_pg.sh` 的真 PostgreSQL（55432）。
2. **代码修复**：`backend/migrations/env.py` 原先用 `async_engine_from_config` 自建引擎，
   绕过了 `app/db/session.py`，因此 `DB_CONNECT_TIMEOUT_SECONDS` 不生效（要等 asyncpg 默认 60s）。
   现改为**复用 `get_engine()`**，连接池与超时与运行时一致；并在连接类异常时输出可操作提示
   （端口占用排查命令 / 数据库是否启动 / 连接串是否与实际一致），不再只抛裸栈。

### 6.4 本轮（55434）复跑结果

| 命令 | 结果 |
|---|---|
| `python -m alembic upgrade head` / `current` | 建表成功；`20261101_0001 (head)` |
| `python -m app.db.seed` | 13 条导师 + 13 条向量（`ready=13 failed=0`） |
| `python -m app.db.preflight --check-embedding` | 16 项 `FAIL=0`，结论“通过”（bootstrap 项 SKIP） |
| `python -m app.db.selfcheck` | 5 项全 PASS：检索首位 `5.陆行 d=0.4675`；会话 TTL≈7.00 天；新条目 id=14 同事务写入并级联清理 |

配套容器（验收后可清理）：

```bash
docker run -d --name se_pg_p2_02 -e POSTGRES_USER=group6 -e POSTGRES_HOST_AUTH_METHOD=trust \
  -e POSTGRES_DB=mentor_db -p 55434:5432 pgvector/pgvector:pg16
docker rm -f se_pg_p2_02
```

> `docs/process/phase2/evidence/database/` 下的五份证据由上一轮同版本容器（端口 55433）产出，
> PostgreSQL 16.15 / pgvector 0.8.7 与结果一致；端口差异不影响判读。

## 7. 开发库与目标环境的差异对照（2026-11-01 追加）

> 目的：说明本次复跑用的「开发库」（本地 Docker）与最终交付的「目标环境」（PAI-DSW 用户态编译）**哪些结论可沿用、哪些必须在目标机复验**。
> 目标机参数取自 `scripts/bootstrap_pg.sh`（`PG_VERSION`/`PGVECTOR_REF`/`PG_PREFIX`/`PGDATA`/`PGPORT`/`initdb`/`configure` 的默认值）；开发库参数取自本次实测。

### 7.1 对照表

| 维度 | 开发库（本地复跑） | 目标环境（PAI-DSW） | 是否影响结论 |
|---|---|---|---|
| 部署形态 | Docker 镜像 `pgvector/pgvector:pg16`（Debian 12 基础，Docker Desktop / WSL2） | **无 Docker、无 sudo**，用户态源码编译（`scripts/bootstrap_pg.sh`） | 表结构无关；**A6 证据必须在目标机产出** |
| PostgreSQL 版本 | **16.15**（`Debian 16.15-1.pgdg12+2`，gcc 12.2.0 构建） | **16.4**（`PG_VERSION` 默认值，可用环境变量覆盖） | 主版本一致（16），小版本差异需复验迁移与索引 |
| pgvector 版本 | **0.8.7**（镜像预装） | **v0.8.0**（`PGVECTOR_REF` 默认，源码编译） | HNSW/`vector_cosine_ops` 两版均支持，需在 0.8.0 上复验 |
| 安装路径 | 镜像系统路径（`/usr/lib/postgresql/16` 等） | `$HOME/pgsql`（`PG_PREFIX`） | 否（仅影响运维命令路径） |
| 数据目录 | `/var/lib/postgresql/data`（Docker **匿名卷**，宿主侧 `/var/lib/docker/volumes/<卷ID>/_data`） | `$HOME/pgdata`（`PGDATA`） | 影响持久性，见 7.4 |
| 端口 | 容器内 `5432` → 宿主映射 **55434** | **55432**（`PGPORT`） | 开发机 55432 被安全客户端占用（见 §6），故不能直接复刻 |
| 监听地址 | 容器内 `0.0.0.0` + Docker 端口映射 | `listen_addresses = '127.0.0.1'`，socket 在 `$HOME/pgsql-run`（**仅回环**） | 影响安全面与访问方式（见 7.3-5） |
| 认证 | `POSTGRES_HOST_AUTH_METHOD=trust`，用户 `group6`，无口令 | `initdb --auth=trust`，用户为容器登录用户（`id -un`），无口令 | 否（两者都是本地 `trust`，仅课程演示） |
| locale / 编码 | 未显式指定，沿用镜像默认 `initdb` 参数（编码 UTF8） | 显式 `--locale=C --encoding=UTF8` | **可能影响文本排序与 `ILIKE` 行为**，见 7.3-3 |
| 编译选项 | 官方镜像构建（含 readline/zlib） | `--without-readline --without-zlib` | `pg_dump` 压缩（`-Z`）等不可用；向量功能不受影响 |
| 进程管理 / 生命周期 | `docker run` / `docker rm`；匿名卷随容器删除而消失 | 无 systemd，`pg_ctl` + `nohup`/`tmux` 常驻；容器重启后 `$HOME/pgdata` 可能丢失 | 影响演示前准备步骤 |
| 时区 | 容器默认 UTC；所有时间列为 `timestamptz` | 容器 TZ 视镜像而定；`timestamptz` 存绝对时间 | 否（展示层统一转 Asia/Shanghai） |
| 连接串 | `postgresql+asyncpg://group6@127.0.0.1:55434/mentor_db` | `postgresql+asyncpg://<登录用户>@127.0.0.1:55432/mentor_db` | 仅配置项差异 |
| 访问方式 | 本机回环 | PAI-DSW 公网/端口暴露方式**待确认**（可能需 SSH 隧道） | 影响演示与联调方式 |
| preflight 的 bootstrap 检查项 | `SKIP`（无 `$HOME/pgsql`） | 应为 `PASS`（`bin/postgres`、`PG_VERSION`、`vector*.so`） | 目标机验收时该项**不能是 SKIP** |

### 7.2 可直接沿用的结论（与部署形态无关）

- **表结构**：5 张表、CHECK 约束、8 个索引、`hnsw (embedding vector_cosine_ops)` 由同一条迁移 `20261101_0001` 建立，与镜像/编译方式无关；
- **行为约定**：`vector(1024)` 与 `EMBEDDING_DIM` 一致性校验、种子固定 id + `setval` 幂等、会话 TTL、检索只取 `status='approved'`、`updated_at` 触发器，均由 SQL/应用层决定；
- **embedding 链路**：两侧 provider/模型/维度一致（OpenAI 兼容、`EMBEDDING_DIM=1024`），key 各自配置在本机 `.env`，不进仓库。

### 7.3 必须在目标机复验（对应 A6 证据）

1. `scripts/bootstrap_pg.sh` 实机编译成功，并留下 `SELECT version();`、`CREATE EXTENSION vector;`、`SELECT '[1,2,3]'::vector;` 的输出；
2. 目标机执行 `python -m alembic upgrade head` 后，`python -m app.db.preflight` 的 **bootstrap 项由 SKIP 变 PASS**，且 `FAIL=0`；
3. **locale=C 的影响**：公开列表依赖 `college ILIKE '%…%'` 与数组重叠（`&&`），`ORDER BY` 依赖 `id`；需在 `locale=C` 库上确认中文包含匹配与排序与开发库一致（本项目按 `id` 升序，预期无差异，但要留一条实测记录）；
4. **PostgreSQL 16.4 + pgvector 0.8.0** 上 HNSW 索引可创建，`<=>` 余弦检索结果与本文 §5 的 TOP-3 判读一致（查询串「我想做机器人操作与强化学习方向的研究」）；
5. 仅监听 `127.0.0.1` 的情况下的访问方式（SSH 隧道或前端同机部署）与 `pg_ctl` 常驻可用性；容器重启后 `$HOME/pgdata` 是否仍在（不在则重跑 `bootstrap` → `alembic upgrade head` → `seed`）。

### 7.4 开发库是可丢弃的

本次复跑容器 `se_pg_p2_02`（宿主端口 55434）在验收后已删除，**数据随匿名卷一并消失**——这正说明开发库只用于验证流程，不作为数据留存位置。重建成本约 1 分钟：

```bash
docker run -d --name se_pg_p2_02 -e POSTGRES_USER=group6 -e POSTGRES_HOST_AUTH_METHOD=trust \
  -e POSTGRES_DB=mentor_db -p 55434:5432 pgvector/pgvector:pg16
cd backend && python -m alembic upgrade head && python -m app.db.seed
```

目标机则需要"半持久"准备：`$HOME/pgdata` 尽量放在容器重启后仍保留的路径（架构文档 §4 已提示不要默认放 `/mnt/data`），并在演示前固定执行一次迁移 + 种子 + 预检。
