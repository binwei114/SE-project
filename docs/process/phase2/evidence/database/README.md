# 数据库模块验收证据（P2-02）

本目录存放 `backend/app/db`（数据层）的复跑证据，按日期命名，**只增不改**（与 `docs/process/` 的维护规则一致）。

| 文件 | 产生方式（在 `backend/` 下执行） | 说明 |
|---|---|---|
| `migrate-<日期>.txt` | `python -m alembic upgrade head` / `downgrade base` | 空库建表、回滚、再次升级 |
| `seed-<日期>.txt` | `python -m app.db.seed` | 13 位虚构导师导入、向量生成、幂等复跑 |
| `preflight-<日期>.txt` | `python -m app.db.preflight --check-embedding --out <此目录>/preflight-<日期>.txt` | 连接、pgvector、5 表、8 索引、向量维度、Alembic 版本、序列、bootstrap 产物、embedding 连通性 |
| `selfcheck-<日期>.txt` | `python -m app.db.selfcheck --out <此目录>/selfcheck-<日期>.txt` | 向量检索 TOP-3、会话链路、提交事务、序列 |
| `schema-<日期>.txt` | `psql -c "\dt" -c "\di" -c "\d mentor_embeddings"` | 表/索引/触发器/行数的原始输出 |

约定：

- 一律用 `.txt`：仓库 `.gitignore` 忽略了 `*.log`；
- 证据文件**不得包含**真实 token、密码或 API key（预检对连接串打码，embedding 只打印 provider/model）；
- Windows 查看 UTF-8 报告：`Get-Content -Encoding utf8 <文件>`，或直接在 VS Code 打开；
- 复跑步骤与判读要点见 `docs/process/phase2/2026-11-01-p2-02-db-acceptance.md`；
- 验收口径本身以 `docs/process/phase2/acceptance.md` 为准，本目录只提供复跑证据。

## 2026-11-01 复跑摘要

| 文件 | 结果 |
|---|---|
| `migrate-2026-11-01.txt` | 空库 → `20261101_0001 (head)`；`downgrade base` 与再次 upgrade 均成功 |
| `seed-2026-11-01.txt` | 13 条 + 13 向量（`ready=13 failed=0`）；第二次执行条数不变 |
| `preflight-2026-11-01.txt` | FAIL=0（16 项；bootstrap 项在非目标机为 SKIP），结论通过 |
| `selfcheck-2026-11-01.txt` | 5 项全 PASS；检索首位为「陆行」（机器人/强化学习方向） |
| `schema-2026-11-01.txt` | 5 张业务表 + `alembic_version`；8 个业务索引，含 `idx_mentor_embeddings_hnsw`（hnsw, vector_cosine_ops） |

> 本次复跑环境：Windows + Docker `pgvector/pgvector:pg16`（PostgreSQL 16.15 + pgvector 0.8.7，端口 55433）。目标机需用 `scripts/bootstrap_pg.sh`（端口 55432），步骤相同、连接串不同。
