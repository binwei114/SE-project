# P2-12 重新部署与 A6 复验证据（2026-11-10）

> 执行人：后端③ / AI 辅助执行；服务器：`group6@8.130.213.80 -p 1021`（PAI-DSW 非特权容器）。
> 代码版本：`main` @ `7c814f2`（含 PR #54/#55/#56/#57/#58）。
> 性质：过程证据，只增不改；A6 判据以 `docs/process/phase2/acceptance.md` 为准。

## 1. 部署与重启

- 服务器原 HEAD `6db0656`；本地 `main.py`、`bootstrap_pg.sh` 有部署期手工改动，已先 `git stash` 暂存，再 `git pull --ff-only` 到 `7c814f2`。
- `frontend-dist/` 保留并继续使用；前端代码自 PR #52 后未变，无需重新上传。
- 后端重启：停止旧 group6 uvicorn（端口 8000），用 `.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000` 启动；未触碰 group5 的 18000+ 进程。
- 数据库重启：`pg_ctl ... restart -m fast`，重启后 `pg_isready` 接受连接。

## 2. A6 证据

### 2.1 PostgreSQL 版本

```text
PostgreSQL 16.4 on x86_64-pc-linux-gnu, compiled by gcc (Ubuntu 13.3.0-6ubuntu2~24.04.1) 13.3.0, 64-bit
```

### 2.2 pgvector 扩展与向量查询

```text
extversion = 0.8.0
SELECT '[1,2,3]'::vector; -> [1,2,3]
```

### 2.3 数据状态

```text
approved mentors    : 13
mentor_embeddings   : 13
```

### 2.4 预检

```text
[PASS] bootstrap 数据目录       /home/group6/pgdata/PG_VERSION 存在
[WARN] bootstrap pgvector   未找到 vector*.so
[SKIP] bootstrap 监听端口       脚本默认 55432；实际以 pg_ctl status 为准

合计：FAIL=0 WARN=1 检查项=18
结论：通过
```

WARN 为 `vector*.so` 路径探测误报；`CREATE EXTENSION vector`、13 条向量与向量查询均已证明扩展可用。

### 2.5 API / 页面

| 用例 | 结果 |
|---|---|
| `GET /` | 200 `text/html`（SPA） |
| `GET /mentors/12` | 200 `text/html`（SPA 回退） |
| `GET /assets/index-DTnmMVCf.js` | 200 `text/javascript` |
| `GET /docs` | 200 |
| `GET /health` | 200 `{"code":0,"message":"ok","data":{"status":"ok","database":"ok"}}` |
| `GET /test/hello` | 200 `{"message":"hello world"}` |
| `GET /api/mentors` | 200 |
| `GET /api/review/pending` | 200 |
| `GET /api/not-found` | 404 信封 `{"code":404,...}` |
| `POST /api/chat`（“体系结构方向有哪些导师”） | 200，返回季远/秦朗等 references |

### 2.6 回归

- 服务器本机 `pytest tests -q`：**96 passed**。
- `python scripts/acceptance_phase2.py`：**0 failed / 1 warning**；warning 为未配置 LLM 时多轮指代消解降级，非失败。

## 3. 重启/恢复

- 后端停止 + 启动后：`/test/hello` 200、`/health` 200、`/api/mentors` 200。
- PostgreSQL `pg_ctl restart` 后：`pg_isready` 接受连接、`/health` 200、`/api/mentors` 200。
- 未执行“容器整体重启、pgdata 丢失后重灌”演练；恢复步骤仍以 `2026-11-09-p2-12-server-usage.md` §7 为准。

## 4. 模式与边界

- `EMBEDDING_PROVIDER=mock`；`LLM_API_KEY` 为空，生成走 Mock 拼装。
- 真实 embedding/LLM 链路仍待 #36 提供 key 后复验。
- 本次未打印或保存任何密钥；`.env` 保持服务器本机 600 权限。
- “另一位组员终端复现”尚未执行，需第二名组员按 §3 隧道访问后补记录。
