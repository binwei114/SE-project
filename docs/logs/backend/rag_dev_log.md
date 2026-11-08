# 后端 RAG 开发日志

> 负责人：后端③（P2-04 RAG services）；分支 `feature/backend_rag`（基于 `feature/backend_conversation`）。
> 依据：`docs/spec/phase2/backend_RAG开发计划.md` v1.1（§2 六步管线、§5 降级总表）、
> `docs/spec/phase2/conversation_and_chat_backend_1.md` §7.3/§7.6/§12.2（RAG 空位与接入约定）、
> `docs/spec/api.md` v1.2 §3。验收唯一出处：`docs/process/phase2/acceptance.md`。

## 2026-11-03：RAG 管线接入（第一轮）

### 完成内容

| 文件 | 内容 |
|---|---|
| `app/services/llm.py` | 新增：OpenAI 兼容 chat/completions 封装（总结/重排共用，RAG 计划 §4「复用同一 LLM」）；重试与 embedding 同口径；`parse_json_payload` 容忍围栏/思考标签/前后缀 |
| `app/services/query_rewriter.py` | 新增：多轮上下文 + 当前消息 → 严格 JSON（`intent_summary/constraints/search_query`）；失败/未配置降级为原始 `message` |
| `app/services/reranker.py` | 新增：LLM 重排，只从候选内挑选（编造 `mentor_id` 丢弃，全无效则降级）；输出 `mentor_id + reason + matched_fields`；降级 = 距离/匹配度排序 + 模板理由（只引用客观事实） |
| `app/services/indexer.py` | 新增：approve 衔接的向量构建入口（`build_for_mentor` / `drop_for_mentor`）与修复 CLI（`--mentor-id` / `--all` / `--retry-failed`）；不 commit，事务边界留给调用方（对齐 database_schema §4.2/§4.4） |
| `app/routers/chat.py` | `_rag_placeholder` 替换为 `_run_rag`：⑦总结 → ⑧向量召回 10（embedding 不可用/失败/索引为空 → 关键词降级）→ ⑨重排（逐条复核 approved）→ ⑩生成（无候选跳过 LLM）；references 组装 `mentor_id/mentor_name/field/snippet(≤200)/url/reason`；`degraded` 标记进日志（§7.8） |
| `app/services/retriever.py` | `KeywordRetriever` 增加 `retrieve_scored`（返回命中分，供重排降级排序） |
| `app/core/config.py` / `.env.example` | 新增 `LLM_TIMEOUT_SECONDS`/`LLM_MAX_RETRIES`；`.env.example` 注明 DeepSeek 无 embeddings 接口 |
| `backend/scripts/verify_embedding.py` | 新增：11/3 检查点工具，实测 provider/model/维度一致性，只输出非敏感结果 |
| `backend/tests/test_rag_services.py` | 新增：37 个单元测试（见下） |

### 11/3 检查点结果（embedding provider/model/维度）

- **未通过，需当日登记风险，11/5 复核**：
  - DeepSeek 官方 API **没有 embeddings 接口**（官方更新日志只列 chat/vision/search；网传"DeepSeek embedding 接口"的示例代码格式错误，不可信），LLM key 不能复用作 embedding；
  - 因此 `EMBEDDING_API_KEY/BASE/MODEL` 尚未配置，`scripts/verify_embedding.py` 当前输出 `[FAIL] provider 不可用`（预期行为）；
  - **候选方案（待统筹确认，不擅自定）**：阿里云百炼 `qwen3.7-text-embedding-flash`——OpenAI 兼容 `/embeddings`、默认 1024 维（与 `EMBEDDING_DIM`、库内 `vector(1024)` 一致）、0.000125 元/千 token、开通后 90 天内各 100 万 token 免费额度；配好后填本机 `.env` 再跑 `python scripts/verify_embedding.py` 即可完成验证；
  - LLM（总结/重排/生成）可用 DeepSeek `deepseek-flash`（官方 2026-09-10 更新日志确认现名），个人 key 可测。
- 降级不受影响：真实链路未就绪期间，RAG 按冻结规则走关键词检索 + 模板理由 + Mock 生成，其他人可正常联调。

### 测试与冒烟（2026-11-03，本机无数据库）

```bash
cd backend
.venv\Scripts\python.exe -m pytest tests -q
# 37 passed, 17 skipped（DB 用例因本机无 PostgreSQL 自动 skip，非失败）
```

- 单元测试覆盖：LLM JSON 解析（围栏/思考标签/前后缀/畸形）、总结三层降级、重排（正常/编造 id/全无效/空数组非降级/top_k 截断）、关键词打分排序、snippet/field 选择与 200 字截断、`_run_rag` 全降级链路（`degraded=[rewrite,vector,rerank,generate]`）、无结果冻结文案、非 approved 不可引用、LLM 重排链路（mock 网络）；
- 冒烟：`TestClient` 加载 `/openapi.json` 200，路由注册正常；`verify_embedding.py` 失败分支输出符合预期；
- **未验证**（诚实声明）：真实 embedding/真实 LLM 端到端（待 provider 定型与 key）；DB 集成路径（`test_chat_api.py` 17 个用例需 PostgreSQL，待有库环境复跑）。

### 已知限制 / 下一步

1. embedding provider 选型待统筹确认后：配 `.env` → `verify_embedding.py` → `python -m app.db.seed` 重建向量 → 真实链路联调取证；
2. approve 事务（后端② P2-03）落地后，在其事务外调用 `indexer.build_for_mentor`（入口已备好，含 `--retry-failed` 修复方式）；
3. `mentors` 路由仍是内存示例数据（他人范围）；`VectorRetriever` 占位类保留未删（chat 实际走 `PgVectorStore`，按 conversation 文档 §3 的调用关系）；
4. 相似度阈值本期不设（冻结决策），召回率标定 11/12 前补（A7）。

## 2026-11-04：LLM 真实链路验证通过；embedding 验证挂起

### LLM 真实链路（`scripts/verify_llm.py`；provider=DeepSeek `deepseek-flash`，key 为后端③个人 key，仅存本机 `.env`）

- **上下文总结**：真实调用成功（`degraded=False`，3759 ms）；多轮指代消解正确——历史"我想做体系结构方向的研究"+ assistant 引用秦朗，当前问题"他的课题是什么？最好对本科生友好"，输出 `search_query="秦朗 计算机体系结构 研究方向 课题 本科生友好"`（指代与偏好均被带入）；
- **重排**：真实调用成功（`degraded=False`，5612 ms）；13 位种子候选、`RAG_RETURN_K=3` 上限下返回 2 条（秦朗/季远），`reason` 仅引用客观字段（研究方向/课题/标签/简介），`matched_fields` 正确，无候选外 mentor_id；
- 结论：总结层与重排层真实 LLM 链路可用；真实链路与 mock 降级**分开记录、未混标**；证据为本机实测输出（脚本不打印 key）。

### embedding 验证：挂起（provider 选型顺位更新）

- 原因：候选百炼的账号实名认证问题（人脸验证需实名人本人，短期内无法解决）；
- 处置：验证挂起，文档保持占位；候选顺位更新——①硅基流动 `BAAI/bge-m3`（免费、1024 维、OpenAI 兼容，仅改 `.env` 三个值）②借组员百炼 key（免费额度 100 万 token）③解决实名后用百炼 `qwen3.7-text-embedding-flash`；
- 影响评估：不影响 LLM 链路与管线开发调试（检索层可用冻结的关键词降级，或 `EMBEDDING_PROVIDER=mock` 的确定性向量跑通全链路）；真实向量链路证据待 provider 就绪后补，未验证能力不宣称已跑通。

### 环境探测（层次 B 准备）

- 本机无 Docker；有 PostgreSQL 12.17 客户端（低于项目要求的 PG16，Windows 编译 pgvector 成本高）；层次 B 方案待定：Docker Desktop 跑 `pgvector/pgvector:pg16`（与目标机一致）/ 等 11/5 服务器冒烟。
