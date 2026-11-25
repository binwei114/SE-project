# 服务器使用手册（PAI-DSW，后端部署）

> 版本：v1.0（2026-11-09，后端③整理；基于 2026-11-08 实际部署，全部命令均实测通过）
> 适用对象：全组成员（访问、日常使用、代码更新、故障处理）。
> 配套文档：部署方案 `2026-11-03-p2-12-deploy-guide.md`、执行记录 `2026-11-08-p2-12-deploy-execution.md`、A6 证据 `evidence/deploy/2026-11-08-deploy-evidence.md`。
> 验收规范出处仍为 `docs/process/phase2/acceptance.md`（A6/A8），本文不新增阈值。

## 1. 服务器与登录方式

| 项 | 值 |
|---|---|
| 服务器 | PAI-DSW 非特权容器，Ubuntu 24.04，32 核 / 512G / 1.4T 盘 |
| SSH 登录 | `ssh group6@8.130.213.80 -p 1021`（密码认证；**建议配公钥免密**，见 §1.1） |
| ⚠️ 多组共享 | 这台机器同时跑着 **group5 等其他组的进程**（端口 18000+）——**只操作自己的进程**，`pkill` 前先 `ps` 确认 USER 是 group6 |
| 账号 | binwei114 仓库配了只读 Deploy key（服务器拉代码用） |

### 1.1 配置免密登录（每人一次，本机执行）

```cmd
ssh-keygen -t ed25519                 （一路回车）
type %USERPROFILE%\.ssh\id_ed25519.pub | ssh -p 1021 group6@8.130.213.80 "mkdir -p ~/.ssh && cat >> ~/.ssh/authorized_keys && chmod 700 ~/.ssh && chmod 600 ~/.ssh/authorized_keys"
ssh -p 1021 group6@8.130.213.80 "echo OK"     （不问密码即成功）
```

生成的新公钥**同时发给后端③**加进仓库 Deploy keys 之外无需任何操作（服务器 SSH 与 GitHub 是两套密钥）。

## 2. 目录布局与部署现状（2026-11-09）

```text
~/app                          代码仓库（git clone main，Deploy key 只读；当前 HEAD 6db0656）
~/app/backend                  后端 FastAPI 源码
~/app/backend/.venv            Python 虚拟环境（依赖已装齐）
~/app/backend/.env             ⭐ 配置文件（600 权限，不入库）——见 §4
~/app/frontend-dist            前端构建产物（上传解压）
~/pgdata                       PostgreSQL 16.4 数据目录（5 表 + 13 条种子 + 13 条向量）
~/pgsql                        PostgreSQL 程序目录
~/server.log / ~/bootstrap.log / ~/deps.log   运行/部署日志
```

- 运行服务：PostgreSQL（端口 55432，仅本机）+ uvicorn（端口 8000，仅本机）；
- 访问：见 §3 隧道；**没有独立持久盘**——实例停止超 15 天或删除会清空，恢复流程见 §7（全幂等，20 分钟内重灌）。

## 3. 访问服务（浏览器）

每台需要看页面的电脑各开一条隧道（保持窗口不关）：

```cmd
ssh -N -L 8000:127.0.0.1:8000 group6@8.130.213.80 -p 1021
```

浏览器打开 `http://localhost:8000`：页面 + 对话 + 导师库 + 提交页全部可用；`/docs` 是接口文档。**API 与页面同源，无需任何额外配置**。

## 4. `.env` 配置详解

位置：`~/app/backend/.env`（从 `.env.example` 复制而来）。查看/编辑：`nano ~/app/backend/.env`。

| 配置项 | 当前值 | 说明 / 能否改 |
|---|---|---|
| `DATABASE_URL` | `postgresql+asyncpg://group6@127.0.0.1:55432/mentor_db` | 数据库连接；**勿改**（与 bootstrap 建库一致） |
| `EMBEDDING_PROVIDER` | `mock` | `mock`=确定性向量（检索链路真实、语义随机）；配真实 provider 时改 `openai` 并填 `EMBEDDING_API_*` |
| `EMBEDDING_API_KEY/BASE/MODEL` | 空 | 真实 provider 就绪后填写（候选：硅基流动 bge-m3 / 百炼 qwen3.7-text-embedding-flash） |
| `EMBEDDING_DIM` | `1024` | 与库内 `vector(1024)` 一致，**勿改** |
| `LLM_API_KEY` | **空** | 填 DeepSeek key 后总结/重排/生成走真实 LLM；不填生成走 Mock 拼装 |
| `LLM_API_BASE` / `LLM_MODEL` | `https://api.deepseek.com` / `deepseek-flash` | 勿改 |
| `DEBUG` | `false` | 勿改（true 会开热重载且多进程） |
| `FRONTEND_DIST_DIR` | `/home/group6/app/frontend-dist` | 前端产物目录，与 §6.2 上传位置一致 |
| `REVIEW_AUTH_ENABLED` | `false` | 审核接口演示口径（true 时需 `X-Admin-Token`） |

**修改流程**：`nano` 改保存 → 重启后端（§5）→ `curl` 冒烟（§10）。
**安全规则**：key 不发群、不进日志截图；文件保持 `chmod 600`；**演示/验收结束后清空 `LLM_API_KEY` 或去平台撤销该 key**。

## 5. 服务管理命令速查（均在服务器上执行）

```bash
# 状态检查（三条都看）
pgrep -fa 'uvicorn app[.]main'                     # 后端进程（应 ≥1）
~/pgsql/bin/pg_ctl -D ~/pgdata status              # 数据库
curl -s -m 5 http://127.0.0.1:8000/test/hello      # 接口探活 → {"message":"hello world"}

# 后端启动
cd ~/app/backend
nohup .venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 > ~/server.log 2>&1 < /dev/null &

# 后端停止（⚠️ 字符类写法，防止误杀；勿改动方括号内文本）
pkill -f 'uvicorn app[.]main'

# 重启 = 停止 + 启动；数据库重启
~/pgsql/bin/pg_ctl -D ~/pgdata stop
~/pgsql/bin/pg_ctl -D ~/pgdata -l ~/pgdata/postgres.log -o "-p 55432 -k ~/pgsql-run" start

# 日志
tail -f ~/server.log                # 后端（含 chat.rag 降级标记与耗时）
tail -20 ~/pgdata/postgres.log      # 数据库
```

> ⚠️ **pkill 坑**：模式与同一条命令里的其他文本匹配时会误杀自己——`pkill` 单独一条命令执行，模式固定用 `'uvicorn app[.]main'`。这台机器上有 group5 组的 uvicorn 进程（端口 18000+），上述模式不会碰到它们。

## 6. 修改代码后怎么更新（核心）

### 6.0 前置约定

- **一切改动走 PR 合并进 main**（代码改动必须 PR；文档可直接提交）——服务器只认 main；
- 本地验证先过：后端 `pytest`（37 个单测），前端 `npm run type-check` + 本地页面自测。

### 6.1 后端修改（任一后端成员）

```bash
# ① 本机：改代码 → 验证 → push 分支 → GitHub 提 PR → 组内评审合并进 main

# ② 服务器：拉取并重启
cd ~/app && git pull
cd backend && .venv/bin/pip install -r requirements.txt -i https://mirrors.aliyun.com/pypi/simple/   # 仅 requirements 变化时
.venv/bin/python -m alembic upgrade head                                                              # 仅迁移变化时
pkill -f 'uvicorn app[.]main'
nohup .venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 > ~/server.log 2>&1 < /dev/null &
curl -s -m 5 http://127.0.0.1:8000/test/hello                                                        # 冒烟
```

### 6.2 前端修改（前端③ 或任何成员）

```bash
# ① 本机 frontend/：改代码 → npm run build（⚠️ 不要设置 VITE_API_BASE_URL；不要 --mode sample）
#    产物在 frontend/dist/

# ② 本机：打包上传（一条命令）
tar -czf fe-dist.tar.gz -C frontend/dist . && scp -P 1021 fe-dist.tar.gz group6@8.130.213.80:~/

# ③ 服务器：解压覆盖（无需重启后端，刷新页面即生效）
mkdir -p ~/app/frontend-dist && tar -xzf ~/fe-dist.tar.gz -C ~/app/frontend-dist && rm ~/fe-dist.tar.gz
```

### 6.3 ⚠️ 当前服务器 `backend/app/main.py` 为手动补丁状态（pull 前必读）

为让页面先行上线，服务器上的 `main.py` 已**手动追加了前端挂载代码**（该改动尚在 `backend_deploy` 分支待合并）——`git status` 会显示 `main.py` 已修改。`git pull` 前处理：

```bash
git stash          # 暂存手动补丁
git pull
git stash drop     # 若该次 pull 已包含挂载代码（backend_deploy 已合并）→ 补丁随 main 到达，丢弃 stash 即归一
# 若 pull 后页面打不开（main 还没有挂载代码）→ git stash pop 恢复补丁
```

**正路收尾**：`backend_deploy` 分支（挂载代码 + 部署文档 + 证据）提 PR 合并进 main 后，服务器 pull 即归一，此节删除。

## 7. 初始化 / 重灌（pgdata 丢失、换实例、实例重启后服务全没）

全幂等序列（可反复执行；当前服务器脚本已含 `--without-icu` 修复）：

```bash
cd ~/app && bash scripts/bootstrap_pg.sh          # 编译(已装则跳过)→initdb(已装则跳过)→启动→建库→pgvector→扩展
~/pgsql/bin/pg_ctl -D ~/pgdata -l ~/pgdata/postgres.log -o "-p 55432 -k ~/pgsql-run" start   # 脚本内已启动，此处为确认
cd ~/app/backend
[ -d .venv ] || python3 -m venv .venv
.venv/bin/pip install -r requirements.txt -i https://mirrors.aliyun.com/pypi/simple/
cp -n .env.example .env                            # 已有 .env 则跳过（新环境按 §4 重新配置）
.venv/bin/python -m alembic upgrade head
.venv/bin/python -m app.db.seed                    # 13 条种子 + mock 向量
.venv/bin/python -m app.db.preflight               # 期望 FAIL=0
nohup .venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 > ~/server.log 2>&1 < /dev/null &
```

> ⚠️ 若是**全新 clone**（~/app 不存在）：先 clone（§2 仓库地址），并注意 main 上的 `bootstrap_pg.sh` 尚未合入 `--without-icu` 修复——手动 `sed -i 's/--without-zlib/--without-zlib --without-icu/' scripts/bootstrap_pg.sh` 后再跑（或等修复 PR 合并）。

## 8. 失败恢复速查

| 现象 | 定位 | 处理 |
|---|---|---|
| 页面/接口全无响应 | 后端进程死 | `pgrep -fa 'uvicorn app[.]main'` 确认 → §5 启动 → `tail ~/server.log` 看死因 |
| 接口返回 503 | 数据库不可用 | `~/pgsql/bin/pg_ctl -D ~/pgdata status` → 没跑则 §5 启动；pgdata 丢失则 §7 重灌 |
| 回答是模板拼装 | LLM key 未填/失效（正常降级） | §4 填 key 重启；或确认 mock 口径接受 |
| 检索结果语义不符 | `EMBEDDING_PROVIDER=mock`（正常） | 换真实 provider 后 `--retry-failed`/`--all` 重建向量 |
| 条目改了但检索还是旧内容 | 向量未重建 | `python -m app.services.indexer --mentor-id <id>` 或 `--all` |
| 410 会话失效 | 正常（TTL/伪造） | 前端自动开新会话，无需处理 |
| 429 | 触发频控 | 等 1 分钟或调 `CHAT_RATE_LIMIT_PER_MINUTE` |
| 8000 被占 | 他组进程（18000+ 是 group5 的，勿碰） | `ps -ef | grep uvicorn` 确认 USER=group6 的才可 pkill |

## 9. 注意事项与红线

1. **多组共享机器**：任何 kill/清理前 `ps -ef` 确认进程 USER=`group6`；group5 等他组进程**绝对不碰**（Operation not permitted 就是保护）；
2. **密钥安全**：`.env` 不入库不进截图日志；演示/验收结束清空 `LLM_API_KEY` 或撤销 key；
3. **DSW 实例**：停止超 15 天系统盘清空（pgdata 丢失→§7 重灌）；按量计费，长期不用停机省钱；`/mnt/workspace` 不是持久盘；
4. **两套连接体系**：后端②审核仓储走 psycopg、RAG/会话走 asyncpg（组内已拍板并存）——各自独立，不要互相"统一"；
5. **验证习惯**：每次改动/重启后跑 §10 清单三条 curl，再交给他人复现。

## 10. 每次部署/重启后的验证清单

```bash
curl -s -m 5 http://127.0.0.1:8000/test/hello                                                    # {"message":"hello world"}
curl -s -m 10 -X POST http://127.0.0.1:8000/api/chat -H 'Content-Type: application/json' -d '{"message":"体系结构方向有哪些导师"}'   # 200 + references 含季远/秦朗
curl -s -m 5 -X POST http://127.0.0.1:8000/api/chat -H 'Content-Type: application/json' -d '{"message":"  "}'                      # 400 信封
curl -s -m 5 -X POST http://127.0.0.1:8000/api/chat -H 'Content-Type: application/json' -d '{"message":"x","session_id":"not-a-uuid"}'   # 410 信封
```

浏览器（经隧道）逐页点：首页对话 → 导师库 → 详情 → 提交页。
