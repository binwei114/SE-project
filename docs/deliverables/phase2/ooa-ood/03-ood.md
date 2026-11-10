# 03 OOD（#42，11/12 汇报版）

> 负责人：前端③（#42）。
> 状态：骨架，待各章节供稿后统稿。
> 汇报版目标：人机交互 / 控制驱动 / 数据管理三部分各 2–4 页，能直接进 PPT。
> 直接上游 #34/#35/#36：11/10 20:00；本文件汇报可用图：11/11 10:00。
> 问题域可作为开头或类图说明，不替代课程要求的三部分。

## 1. 问题域（开头/可选）

- 素材：`analysis_models.md` §4/§6.2；`database_schema.md`。
- 内容：Mentor、ReviewRecord、MentorEmbedding、Session、Message、Citation 的职责与关系。
- 状态：`[x] 会话域设计类说明`（Mentor/ReviewRecord/MentorEmbedding 待后端②）

**会话域类职责（后端①，#35 供稿）**

- `Session`：会话聚合根，只由后端签发（前端不生成）；凭 `expires_at` 自我描述有效期，无状态字段、无软删除标志。
- `Message`：会话内消息，`id` 自增定序；`role` 只取 `user`/`assistant`；不存用户标识（本期无鉴权）。
- `Citation`：引用值对象，`mentor_id`/`field`/`snippet`/`reason`，以 JSONB 数组内嵌于 `Message`，不建单独表、不建外键。
- 关系：`Session 1—0..* Message`（组合，级联删除）；`Message 1—0..* Citation`（聚合/值）；`Citation ..> Mentor`（弱引用，只作快照）。
- 职责归属：持久化只集中在一个会话服务（`services/conversation.py`），其他模块（含 RAG 各服务）不读写 `sessions`/`messages`。

## 2. 人机交互（必须）

### 2.1 对话页

- 素材：`frontend_architecture.md` §2；`issue-30/implementation.md`；#6。
- 汇报版：
  - 消息列表、输入、加载、取消；
  - references 卡片、无结果、410、429、网络错误；
  - 刷新新会话，不持久化历史。
- 供稿：前端①（#6）。
- 状态：`[ ] 页面—状态表`

### 2.2 导师库/详情

- 素材：`issues-37-38/README.md`；`frontend_architecture.md` §2。
- 汇报版：
  - 学院/方向/标签筛选、分页、空态、404；
  - 详情字段、主页、论文、来源；
  - 出处跳转。
- 供稿：前端②（#37）。
- 状态：`[x] 素材` `[ ] 汇总成章`

### 2.3 提交页

- 素材：`issues-37-38/README.md` 字段—状态表与截图。
- 汇报版：
  - 11 字段、受控方向、论文数组；
  - 400/422/429/503；
  - pending 回执，不跳公开详情。
- 供稿：前端②（#38）。
- 状态：`[x] 素材` `[ ] 汇总成章`

## 3. 控制驱动（必须）

### 3.1 对话控制

- 素材：`conversation_and_chat_backend_1.md`；`analysis_models.md` §5/§6.1。
- 内容：会话签发/续期/410、上下文截断、提交点 A/B/C、RAG 编排。
- 供稿：后端①（#35）。
- 状态：`[x] 素材` `[x] 会话控制与持久化段`（RAG 编排段待后端③）

**会话控制与持久化（后端①，#35 供稿）**

- 签发：请求不带 `session_id`（或空串）→ `INSERT sessions(expires_at = now()+7d) RETURNING`；id 由服务端生成，前端存内存，刷新即新会话。
- 续期与 410：携带 id → `UPDATE … WHERE expires_at > now() RETURNING`；无返回行（不存在/已过期/非 UUID）统一 `SessionExpired` → 410「会话已失效，请开启新会话」。
- 上下文截断：`load_context`（`id` 升序、限条数防爆内存）→ `truncate_context` 纯函数：轮数 10 / token 4000 先到者为准，从最新向前取、整条丢弃、结果不以 assistant 开头；只影响送入 LLM 的上下文，不删库。
- 提交点 A/B/C：A＝会话创建或续期后（避免 LLM 长耗时期间持有事务、占用连接）；B＝user 消息后（LLM 失败仍可追溯提问）；C＝assistant 消息 + `citations` 后（库内与响应一致，下一轮上下文不缺条）。
- 事务边界：会话服务只 `flush` 不 `commit`，提交点全部由路由控制；异常时由连接依赖统一 `rollback`；数据库不可用→503，**不**降级成空答案。

| 提交点 | 时机 | 内容 | 不提交的后果 |
|---|---|---|---|
| A | 会话解析后 | `sessions` | 长耗时调用期间占用连接池 |
| B | user 消息写入后 | `messages(user)` | 失败时提问丢失 |
| C | assistant 消息写入后 | `messages(assistant)` + `citations` | 库与响应不一致 |

> 汇报版只讲这 5 条 + 上表；11 步完整编排、错误码全表、降级矩阵留 11/15 终稿（归后端③段）。

### 3.2 审核控制

- 素材：`mentor_library_api.md`；`analysis_models.md` §6.2；审核顺序图（#34）。
- 内容：状态机、行锁、幂等、409、审计追加、索引失败不回滚。
- 供稿：后端②（#34）。
- 状态：`[ ] 审核顺序/状态说明`

### 3.3 RAG 控制与降级

- 素材：`rag_services_backend_3.md`；`backend_RAG开发计划.md`；内部调用约定。
- 内容：总结→检索→重排→生成的降级矩阵；`no_relevant_info`；引用可见性复核。
- 供稿：后端③（#36）。
- 状态：`[x] 素材` `[ ] 汇总成章`

## 4. 数据管理（必须）

- 素材：`database_schema.md`；`ORM.md`；`db_usage.md`；部署证据。
- 内容：
  - 5 张表、约束、索引、迁移；
  - `sessions` TTL；
  - `messages.citations` JSONB；
  - approve 建向量、withdraw 删向量；
  - 开发库/目标机差异。
- 供稿：后端①（#31）。
- 状态：`[x] 素材` `[ ] 汇总成章`

## 5. 分析→设计调整说明

- 素材：`analysis_models.md` §9；各模块实现文档。
- 内容：从 OOA 的类/状态/顺序，到实际模块划分、事务边界、降级策略的调整原因。
- 供稿：后端①/②/③ + 前端③统稿。
- 状态：`[ ] 调整说明`

## 6. 汇报版检查

- [ ] 人机交互：对话/导师库/详情/提交页，至少 3 页；
- [ ] 控制驱动：对话、审核、RAG 三段；
- [ ] 数据管理：5 表 + TTL + 向量维护；
- [ ] 设计调整说明 1 页；
- [ ] 页面—接口—控制—数据能互相对应；
- [ ] 所有图能导出为 PPT 可用图片。
