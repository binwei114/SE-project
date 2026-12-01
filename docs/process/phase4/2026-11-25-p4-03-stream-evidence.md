# P4-03 流式最终生成 · 变更与验证证据

> 日期：2026-11-25　分支：`feature/P4-03-chat-stream`（基于 main `c2f30bc`）　对应 Issue：#98
> 任务：`POST /api/chat` 之外新增 `POST /api/chat/stream`，最终答案正文 SSE 逐步发送，保留 RAG、账号归属与引用能力。
> 契约：`docs/spec/api.md` v1.8 §3.2（初稿时为 v1.5，合并 main 后 main 已到 v1.7，故顺延为 v1.8）；架构：`docs/spec/backend_architecture.md` §10。

## 1. 变更范围

| 文件 | 变更 |
|---|---|
| `backend/app/services/llm.py` | 新增 `stream_chat_completion()`（OpenAI 兼容 `stream:true`，解析 `data:`/`[DONE]`，只透传 `delta.content`，首 token 后不重试）；请求体构造抽 `_chat_payload()`，`chat_completion()` 行为不变 |
| `backend/app/services/generator.py` | 抽出 `build_generation_messages()`；`LLMGenerator.generate()` 复用，prompt 逐字不变 |
| `backend/app/routers/chat.py` | `_run_rag()` 拆为 `_retrieve()`（⑦–⑨）+ `_generate()`（⑩，阻塞版），`POST /api/chat` 编排与日志口径不变；新增 `chat_stream` / `_prepare_stream` / `_event_stream` 及 SSE 编码、Mock 分片、断连检测 |
| `backend/tests/test_chat_stream.py` | 新增 20 例（6 无数据库 + 14 集成） |
| `backend/scripts/verify_chat_stream.py` | 目标环境逐段到达验证脚本（delta 到达时间必须早于 done） |
| `docs/spec/api.md` | v1.7 → v1.8：§0 SSE 例外、§3 接口行与 §3.2 事件协议、§6/§7 记录 |
| `docs/spec/backend_architecture.md` | 新增 §10：流式事务流程、降级/失败语义、代理配置 |

不改动：`POST /api/chat` 对外行为、检索/重排/鉴权实现、前端（后端任务）、数据库 schema。

## 2. 事务与事件时序（实现口径）

```text
A(会话短事务, commit) → B(user 消息短事务, commit) → 检索短事务(只读, rollback 释放)
→ 生成期间不持有任何数据库会话 → 断连检查 → 终检可见性 → C(assistant+引用, commit) → done
```

- 开流前失败（401/403/410/400/422/429/503）按 JSON 信封返回，不开流；
- 生成中断/失败/断开：不发 `done`，不写 assistant 行（历史中该轮只有 user 消息）；
- `done` 在提交点 C 之后发送；
- 生成中引用下架：`error(visibility_changed)` 终止，不把已流出草稿落库。

## 3. 测试与运行结果（2026-11-25，本机 Windows + 本地临时 PG）

本机临时库：pgserver 自带 PostgreSQL 16.2 + pgvector 复制到 ASCII 路径 `D:\pg16tmp`（绕开
initdb 对中文路径的限制），监听 `127.0.0.1:55432`；测试库 `mentor_db_test`（conftest 自动建库+
迁移），种子导入 13 位演示导师（`python -m app.db.seed` 指向测试库）。

| 命令 | 结果 |
|---|---|
| `python -m pytest tests/test_chat_stream.py -q` | **20 passed**（含 14 个数据库集成用例） |
| `python -m pytest tests -q` | **172 passed, 0 failed**（全量回归，`_run_rag` 拆分无回归） |
| `python -m py_compile app/routers/chat.py app/services/llm.py app/services/generator.py` | 通过 |
| `from app.main import app` + openapi 路径检查 | `/api/chat`、`/api/chat/stream` 均注册 |

20 例覆盖：SSE 帧编码与任意字节分片重组（含中文多字节）、Mock 分片、LLM 流式解析/非 200/
首 token 后不重试；开流前 401/403/400/410/越权 403、正常完成（delta 拼接=历史正文=引用一致）、
`done` 时 assistant 已可读、无候选固定文案、首 token 前失败降级 Mock、已输出后失败
`generation_failed` 且不落库、客户端断开不落库、生成中下架 `visibility_changed` 不落库、
落库失败 `storage_failed` 不假称成功、未知异常 `internal_error` 显式终止不无声断流。

复跑本地临时库（进程被清理后）：

```text
D:\pg16tmp\bin\postgres.exe -D D:\pg16tmp\data -p 55432 -h 127.0.0.1
cd backend && .venv\Scripts\python -m pytest tests -q
```

## 4. 环境限制（如实声明）

- 本机临时库为一次性环境（`trust` 认证、仅监听 127.0.0.1、D:\pg16tmp 不入仓库）；与服务器
  用户态 PG 16 + pgvector 的版本/编译方式一致（16.2 vs 16.x），结论可平移但非部署环境；
- 目标模型流式能力与部署链路（反代缓冲）验证**尚未在部署环境执行**，待合并部署后按 §5 复跑并回填结论；
- 本地无 LLM key：流式用例走 Mock 分片路径；`llm.stream_chat_completion` 用伪造传输单测覆盖
  （解析/非 200/首 token 后不重试），真实模型链路待部署环境验证。

## 5. 目标环境复跑清单（合并后执行）

1. 配置 `AUTH_ALLOWED_ORIGINS` 含前端来源；`LLM_API_KEY/BASE/MODEL` 指向真实模型；
2. 验证模型支持流式：`curl -N $LLM_API_BASE/chat/completions -H "Authorization: Bearer …" -d '{"model":"…","messages":[…],"stream":true}'` 应逐行返回 `data:`；
3. 部署环境跑脚本：
   `python scripts/verify_chat_stream.py --base-url http://<后端> --origin http://<前端> --cookie <登录Cookie>`
   （判定：delta 到达时间早于 done；可选 `--history-url` 核对落库正文）；
4. 若经 nginx：确认 §10.4 配置（`proxy_buffering off` 等）后复跑 3；
5. 在部署库跑 `python -m pytest tests/test_chat_stream.py -q`，回填本文件 §3。

## 6. 验收标准对照（Issue 口径）

| 验收点 | 状态 |
|---|---|
| 部署环境生成结束前能收到正文 | 代码+脚本就绪；**部署环境复跑待执行**（§5.3） |
| 成功后历史可读完整正文和引用 | 本地集成用例通过（20/20，含 delta 拼接=历史正文=引用一致、`done` 时 assistant 已可读）；部署环境另用脚本 `--history-url` 核对 |
| 中断或失败有明确终止，半截不显示为成功 | 本地集成用例通过：`error` 事件终止且不落库（已输出后失败/断开/下架/落库失败四类路径均验证） |
