# P2-12 服务器部署实测证据（2026-11-08）

> 执行人：后端③；服务器：PAI-DSW 非特权容器（`group6@8.130.213.80 -p 1021`，SSH 密钥免密）；代码：`main` @ `6db0656`（经 PR #51 集成 + #47 前端 + 合并记录）；模式：`EMBEDDING_PROVIDER=mock`（真实 provider 待定，演示前可切换）、LLM key 未填（生成走 Mock）。
> 本文件为 A6 原始证据汇总；操作全流程见 `docs/process/phase2/2026-11-08-p2-12-deploy-execution.md`。

## 1. PostgreSQL 版本（A6-①）

```text
PostgreSQL 16.4 on x86_64-pc-linux-gnu, compiled by gcc (Ubuntu 13.3.0-6ubuntu2~24.04.1) 13.3.0, 64-bit
```

命令：`~/pgsql/bin/psql -h 127.0.0.1 -p 55432 -d mentor_db -f ~/a6.sql`（SQL 文件见仓库 `.sandbox-tmp` 工作稿，此处为输出记录）。

## 2. pgvector 扩展（A6-②）

```text
 extname | extversion
---------+------------
 vector  | 0.8.0
```

## 3. 向量查询（A6-③）

```text
 vector_query_ok
-----------------
 [1,2,3]
```

## 4. 数据状态

```text
 approved_mentors : 13     （种子 13 条，status=approved）
 embedding_rows   : 13     （mock 向量 ready=13）
 sessions         : 2      （冒烟产生的会话）
```

## 5. 后端连接与结构预检（A6-④）

`python -m app.db.preflight`：`FAIL=0 WARN=1 检查项=18，结论：通过`（唯一 WARN 为 vector.so 路径探测误报——`CREATE EXTENSION` 与 seed 建向量已证明扩展可用）。

## 6. API 调用（A6-⑤）

| 用例 | 结果 |
|---|---|
| `GET /test/hello` | `{"message":"hello world"}` |
| `POST /api/chat`（"体系结构方向有哪些导师"） | 200；签发 `session_id`；命中季远/秦朗（mock 向量检索+降级重排）；`references` 结构完整 |
| `POST /api/chat`（空白消息） | 400 信封 `{"code":400,"message":"message 不能为空"}` |
| `POST /api/chat`（伪造 session_id） | 410 信封 `{"code":410,"message":"会话已失效，请开启新会话"}` |
| `POST /api/chat`（无语义查询，mock 模式） | 返回近邻条目——**冻结设计预期**（mock 无语义 + 本期不设阈值；`no_relevant_info` 路径由关键词 0 命中触发，见单测 `test_run_rag_no_result`） |

## 7. 部署提交号（A6-⑥）

`git -C ~/app log --oneline -1` → `6db0656 docs: 合并记录追加 PR #52 一节（审查结论、测试证据、遗留与未覆盖）`

## 8. 模式声明（A6-⑦）

- **LLM（总结/重排/生成）**：服务器 `.env` 中 `LLM_API_KEY` 留空 → 生成走 `MockGenerator`（页面/闭环可演示，回答为模板拼装）；演示前可填真实 key 升级；
- **Embedding**：`EMBEDDING_PROVIDER=mock`（确定性向量，检索链路真实可用，语义质量不代表真实 provider）；
- 真实 embedding provider 仍未定（11/3 已登记风险，候选硅基流动 bge-m3 / 借组员百炼 key），真实向量+真实 LLM 链路的证据待 provider 就绪后补录，**未宣称已跑通**。

## 9. 部署过程关键事实（与部署指南 §6 的差异修正）

| 项 | 实测结论 |
|---|---|
| PG 源码下载 | 官方源 `ftp.postgresql.org` 从服务器仅 ~7KB/s（1.5 小时）；**改用阿里镜像** `mirrors.aliyun.com/postgresql/source/`（1.4 秒）——已回填指南 |
| configure 参数 | 脚本缺 `--without-icu`（容器无 ICU 开发库 → `configure: error: ICU library not found`）；已加 `--without-icu`（`initdb --locale=C` 不依赖 ICU，无功能损失）——**待回填 main 的 bootstrap_pg.sh** |
| 依赖安装 | 首次 pip 静默安装卡死 20 分钟；重建 venv + 显式阿里源后 1 分钟装完——已回填指南 |
| 编译耗时 | 32 核 `make -j32`：PG 编译 28 秒、pgvector 6 秒（远低于预估 1 小时） |
| 进程清理 | 远程 `pkill -f` 的模式不得与同命令行内其他命令文本匹配（会自杀）；已改用字符类技巧 |

## 10. 与验收要求的对照

- A6 五项证据（version/extension/vector 查询/后端连接/API 调用）：**已采集**（§1–§6）；
- "另一位组员演示终端复现"：待演示终端配置（公钥分发 + 隧道命令，见部署指南 §10）；
- 重启/恢复演练：待执行（脚本 §6.3 就绪）；
- 已知遗留：真实 embedding/LLM 链路证据待 provider 就绪；前端 dist 待前端③交付后上传。
