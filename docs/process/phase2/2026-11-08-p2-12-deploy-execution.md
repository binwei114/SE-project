# P2-12 服务器部署执行记录（2026-11-08）

> 执行人：后端③（AiWork 协作执行，人工批准每步）；服务器：`group6@8.130.213.80 -p 1021`。代码版本：`main` @ `6db0656`（git clone，Deploy key 只读）。证据汇总：`evidence/deploy/2026-11-08-deploy-evidence.md`。
> 部署指南（§6 骨架）在本次实测中被修正四处，修正点已列入本文件，待回填仓库脚本/指南。

## 1. 实际执行序列（成功路径）

| 步骤 | 操作 | 结果 |
|---|---|---|
| 1 | 服务器生成 GitHub Deploy key；binwei114 添加到仓库（只读） | clone 可用 |
| 2 | `git clone --depth 1 -b main git@github.com:binwei114/SE-project.git ~/app` | HEAD `6db0656` |
| 3 | **启动 PG 编译**（`nohup bash scripts/bootstrap_pg.sh`，后台） | 首次卡在源码下载（见 §2-1） |
| 3' | 改阿里镜像预下载源码后重启脚本 | 下载 1.4 秒 |
| 4 | `make -j32` 编译 PG16 → initdb → 启动 55432 → 建库 → clone/编译 pgvector 0.8.0 → `CREATE EXTENSION` | 全链成功（编译 28 秒 + pgvector 6 秒） |
| 5 | 重建 venv + pip install（阿里源） | 依赖装完（首次卡死见 §2-2） |
| 6 | 创建 `backend/.env`（DATABASE_URL / `EMBEDDING_PROVIDER=mock` / DEBUG=false / `chmod 600`） | — |
| 7 | `alembic upgrade head`（5 表）→ `seed`（13 条 + 13 向量）→ `preflight`（FAIL=0） | 全过 |
| 8 | `nohup uvicorn --host 127.0.0.1 --port 8000` | 服务运行 |
| 9 | 冒烟：hello / chat 命中 / 400 / 410 / 预检 / A6 五项证据 | 见证据文件 |

## 2. 实测踩坑与修正（部署指南待回填项）

1. **PG 源码官方源极慢**：`ftp.postgresql.org` 从服务器 ~7KB/s（预估 1.5 小时）；改用 `mirrors.aliyun.com/postgresql/source/v16.4/`（1.4 秒）。**建议 bootstrap_pg.sh 增加 `PG_SOURCE_URL` 环境变量默认指向阿里镜像**。
2. **configure 缺 `--without-icu`**：容器无 ICU 开发库 → `configure: error: ICU library not found`。已改脚本加 `--without-icu`（`initdb --locale=C` 不依赖 ICU，无功能损失）。**脚本修改已在服务器生效，待回填 main**。
3. **pip 静默卡死**：`pip install -q` 跑 20 分钟无进展（默认源）；重建 venv + 显式 `-i https://mirrors.aliyun.com/pypi/simple/` 后 1 分钟装完。**建议指南标注显式源**。
4. **远程 pkill 自匹配自杀**：`pkill -f '模式'` 的模式若与同命令行内其他命令文本匹配会杀掉执行的 shell 自身（三次踩坑：URL 含 `postgresql-16.4`、下载命令含 `curl -fL`/`pip install`）；安全做法 = 杀进程与启动命令**分开两次 SSH** + 模式用字符类（如 `curl -f[L]`）。
5. **多写方竞态**：孤儿 curl 与新下载进程竞争同一 tar.bz2 会产生损坏文件——重启脚本前必须先清 `~/pg-build/*.tar.bz2`。

## 3. 持久性实测补记

- 实例**未重启**过（未实测重启丢数据场景）；`/mnt/workspace` 存在但为 rootfs 的一部分（**非独立持久盘**），未挂载独立数据卷——确认"pgdata 随实例生命周期"假设成立；
- 恢复演练（§6.3 杀进程→重灌）待执行：bootstrap/迁移/种子全幂等，恢复路径已验证过一遍（本文件 §1 步骤 3-7 即完整恢复序列）。

## 4. 遗留

1. 真实 embedding provider / LLM key：演示前填入（mock 模式下页面与闭环已可演示）；
2. 前端 dist：前端③本地 build 后上传 + `FRONTEND_DIST_DIR` 生效（当前 main 无挂载代码——该代码在 `backend_deploy` 分支待合并，合并后 pull 即生效）；
3. A6 证据的"组员终端复现"与重启/恢复演练：待演示终端就绪；
4. bootstrap_pg.sh 的两处修正（镜像 URL、--without-icu）需 PR 回填 main。
