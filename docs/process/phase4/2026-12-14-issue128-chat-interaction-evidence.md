# #128 对话引导数据基础与公共契约 变更与验证证据

> 日期：2026-12-14　分支：`feature/chat-guidance-data`（基于 main `9c7509c`）　对应 Issue：#128（父 #127，下游 #129 / #130）
> 契约：`docs/spec/api.md` v1.14（§3.3）；数据：`docs/spec/database_schema.md` v1.5（§11）；ORM：`docs/spec/ORM.md` v1.1（§10）。

## 1. 变更范围

| 文件 | 变更 |
|---|---|
| `backend/app/models/chat_interaction.py` | 新增公共校验与默认状态：`normalize_reply_options(options, mode="single") -> tuple[list[str], str]`、`normalize_interaction(value) -> dict`、`default_guidance_state() -> dict` |
| `backend/app/db/models.py` | `Message.interaction` JSONB，`nullable=False`，`server_default='{}'::jsonb` |
| `backend/migrations/versions/20261214_0006_chat_interaction.py` | 新增迁移：父版本 `20261125_0005`，升级添加 `messages.interaction`，回退删除该列 |
| `backend/app/services/conversation.py` | `HistoryMessage` 增加 `suggested_replies`/`reply_selection_mode`/`no_relevant_info`；扩展 `append_message(..., *, interaction=None)`；新增 `load_guidance_state(session, session_id, user_id) -> dict \| None`；`get_session_messages` 从规范化 interaction 填充 |
| `backend/tests/test_chat_interaction.py` | 新增：校验规则、公共样例、消息读写/默认值/回滚、历史字段、状态读取/不回溯/只读/越权/过期 |
| `backend/tests/test_chat_interaction_migration.py` | 新增：单 head 断言；临时 schema 含旧消息完成升级、回退、再升级且正文/引用一致 |
| `docs/spec/phase4/chat_guidance_examples.json` | 新增父 issue 规定的公共样例（数据校验 10 项、回复 2 项、历史 5 项） |
| 文档 | `api.md` v1.14（§3 响应/§3.1.2 历史/§3.2 SSE/§3.3 新增/§6/§7）；`database_schema.md` v1.5（§11）；`ORM.md` v1.1（§10）；`docs/README.md` 与 `backend/README.md` 对应条目；开发日志 `docs/logs/backend/2026-12-14-issue128.md` |

## 2. 迁移与公共契约

| 项目 | 值 |
|---|---|
| 迁移父版本 | `20261125_0005` |
| 新迁移修订 | `20261214_0006`（`20261214_0006_chat_interaction.py`） |
| 迁移列 | `messages.interaction JSONB NOT NULL DEFAULT '{}'::jsonb` |
| 迁移 head | `python -m alembic heads` → 唯一 `20261214_0006 (head)` |
| 服务签名 | `append_message(session, session_id, role, content, user_id, citations=None, *, interaction=None) -> int`；`load_guidance_state(session, session_id, user_id) -> dict \| None` |
| 公共样例位置 | `docs/spec/phase4/chat_guidance_examples.json` |

样例名称：`explore_multiple`、`clarify_single`、`no_options`、`legacy_options`、`single_valid_option`、`five_valid_options`、`trim_deduplicate`、`invalid_item`、`blank_item`、`invalid_mode`、`null_mode`、`non_array_options`、`old_history`、`ordinary_no_result`、`state_reset`、`pending_history`、`answered_history`。

## 3. 测试与运行结果（2026-12-14）

环境：本地 PostgreSQL 16 + pgvector 隔离测试库（`TEST_DATABASE_URL` 默认派生 `mentor_db_test`，已导入固定种子数据）。

| 命令 | 结果 |
|---|---|
| `python -m pytest -q -rs tests/test_chat_interaction.py tests/test_chat_interaction_migration.py` | **16 passed** |
| `python -m pytest -q -rs tests/test_chat_interaction.py tests/test_chat_interaction_migration.py tests/test_chat_history.py tests/test_conversation_context.py tests/test_chat_api.py tests/test_chat_stream.py tests/test_chat_interests.py` | **94 passed**（0 failed / 0 skipped） |
| `USE_SEED_DATA=false python -m pytest -q -rs tests`（全量回归） | **266 passed** |
| `python -m alembic heads` | `20261214_0006 (head)` |

## 4. 验收检查对照

| 检查项 | 落点 / 测试 |
|---|---|
| 父 issue 公共样例全部通过；1 项、5 项有效选项保持可用 | `test_public_examples_validation_and_reply_cases`、`test_public_examples_history_cases`、`test_normalize_reply_options_validation_rules` |
| 旧消息和旧 `append_message` 调用兼容，新写入字段默认值正确 | `test_append_message_storage_and_defaults`、`old_history` 样例、迁移回退再升级用例 |
| user、有效 assistant、空对象、非法字段和不支持版本分别有断言 | `test_append_message_storage_and_defaults`、`test_normalize_interaction_*`、`test_normalize_interaction_options_and_state_are_independent` |
| 引导消息后普通 assistant 状态为 null → `load_guidance_state` 返回 None | `test_load_guidance_state_latest_assistant_and_no_backtracking` |
| 最新 assistant 为旧式空对象或损坏状态 → None，不回溯旧引导 | 同上（legacy / damaged / future 分支） |
| 新普通无结果回复 `no_relevant_info=true` 可由历史服务读回 | `ordinary_no_result` 样例、`test_get_session_messages_fills_fields_and_keeps_shape` |
| 历史文本超出上下文截断范围后最新摘要仍可独立读取 | `test_latest_guidance_summary_survives_context_truncation` |
| 越权/过期保持 403/410；读取前后 TTL、`last_active_at` 一致 | `test_load_guidance_state_auth_expiry_and_readonly`（`SessionForbidden`→403、`SessionExpired`→410，commit 守卫与时间对比） |
| 事务回滚后正文、引用和 interaction 均未保存 | `test_append_message_flush_and_rollback_discards_all_fields` |
| 含旧消息的临时 schema 升级、回退、再升级，旧正文/引用一致；head 唯一 | `test_chat_interaction_migration_has_single_head`、`test_old_messages_survive_upgrade_downgrade_upgrade` |

## 5. 边界与交接

- 本任务只改数据与消息服务：`backend/app/routers/chat.py` 的 JSON/SSE/历史 HTTP 字段组装由 A（#129）接入；当前既有路由调用省略 `interaction` 时按 `{}` 兼容。
- `guidance_state` 为服务端内部摘要，不在历史 HTTP 回包公开；`HistoryMessage` 只新增公开字段。
- 迁移回退会删除 `interaction` 附加数据列，但保留既有消息正文与引用；再次升级后旧行恢复默认 `{}`。
