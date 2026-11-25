# 02 OOA（#41，11/12 汇报版）

> 负责人：后端②（#41）。
> 状态：骨架，待各章节供稿后统稿。
> **直接上游 #34/#35/#36：11/10 20:00；本文件汇报可用图：11/11 10:00。** 每图 + 3–5 条说明，能直接进 PPT；终稿排版后续另行安排。
> 图源优先：`docs/spec/phase2/analysis_models.md`，**不重画、不改冻结模型结论**。

## 0. 范围

两个核心功能：

- F1：AI 对话（多轮、references、无结果、降级）；
- F2/F4：导师知识库与提交审核（提交、待审、审核、下架/恢复）。

## 1. 用况视图

### 1.1 F1 用况

- 图源：`analysis_models.md` §2。
- 供稿：前端①（#6）主写用况正文；后端①③核对。
- 汇报版至少写：
  - 参与者；
  - 前置条件；
  - 主流程；
  - 异常流程（无结果、410、429、降级）。
- 状态：`[ ] 图` `[ ] 正文`

### 1.2 F2/F4 用况

- 图源：`analysis_models.md` §3；`导师库模块用户需求边界与分析.md`。
- 供稿：前端②（#37/#38）提供事实素材；后端②核对业务规则。
- 状态：`[ ] 图` `[ ] 正文`

## 2. 类图

- 图源：`analysis_models.md` §4。
- 数据字段：`database_schema.md`、`ORM.md`。
- 汇报版至少覆盖：
  - `Mentor`、`ReviewRecord`、`MentorEmbedding`；
  - `Session`、`Message`、`Citation`；
  - 关系：收录、历次审核、向量、会话包含、引用。
- 缺口：课程模板要求的属性/操作/关系文字表（终稿另行安排）。
- 状态：`[x] 图` `[x] 汇报说明·会话部分`（Mentor/ReviewRecord/MentorEmbedding 待后端②）`[ ] 终稿表`

**汇报说明 · Session / Message / Citation（后端①，#35 供稿）**

- `Session`＝服务端唯一会话凭据：`session_id`(UUID) + `created_at`/`last_active_at`/`expires_at`；`expires_at = now() + SESSION_TTL_DAYS(7 天)`，每次有效请求续期。
- `Message`＝会话内的一条记录：自增 `id` 定序（不用 `created_at`，同毫秒不可靠）、`role ∈ user/assistant`、`content`、`citations`(JSONB)。
- `Citation`＝引用值对象（`mentor_id`/`field`/`snippet`/`reason`），随 `Message` 存 JSONB，**不建外键**。
- 关系：`Session 1 *-- 0..* Message`（删会话级联删消息）；`Message 1 o-- 0..* Citation`；`Citation ..> Mentor` 为弱引用。
- 不建外键的理由：导师下架/清理不连带删除历史消息，历史引用保留当时的客观快照；代价是引用可见性需在生成时复核 `status="approved"`。

## 3. 顺序图

### 3.1 F1 对话顺序图

- 图源：`analysis_models.md` §5。
- 说明重点：会话创建/续期、上下文截断、检索、重排、生成、引用落库、降级。
- 状态：`[x] 图` `[ ] 汇报说明`

### 3.2 F4 审核顺序图（当前缺口）

- 供稿：后端②（#34）。
- 必须覆盖：
  - 提交写 `pending` + `review_records(submit)`；
  - 待审列表/详情；
  - approve → 公开可见 + 索引；
  - reject → 不可见；
  - withdraw → 404 + 删向量；
  - restore → pending；
  - 409 非法迁移。
- 参考：`mentor_library_api.md`、`app/routers/review.py`。
- 状态：`[ ] 图` `[ ] 汇报说明`

## 4. 状态图

### 4.1 会话状态

- 图源：`analysis_models.md` §6.1。
- 供稿：后端①（#35）。
- 汇报版说明：New → Active → Expired；TTL 7 天；过期 410。
- 状态：`[x] 图` `[x] 说明`

**汇报说明（3–5 条）**

- `New`：请求不带 `session_id`（或传空串），后端 `INSERT sessions` 后返回新 `session_id`，前端只在内存保存。
- `Active`：携带有效 `session_id` 的每次请求都续期（`last_active_at=now()`、`expires_at=now()+TTL`），状态自循环。
- `Expired`：超过 TTL 7 天未活动；判定只看 `expires_at > now()`，**不做软删除**，靠惰性清理（`prune_expired`）删除并级联删消息。
- 不存在 / 已过期 / `session_id` 非 UUID，三者对外表现一致：抛 `SessionExpired` → **410**「会话已失效，请开启新会话」；前端清本地 id，下次提问自动新建。
- 消息生命周期与状态对应：每个 `Active` 周期内按轮写入 user + assistant 一对，过期后由 `prune_expired` 随会话一并清除（本期不提供会话读取/列表接口）。

### 4.2 导师条目状态

- 图源：`analysis_models.md` §6.2。
- 供稿：后端②（#34）。
- 汇报版说明：pending/approved/rejected/withdrawn；合法迁移与 409。
- 状态：`[x] 图` `[ ] 迁移表`

## 5. 包图

- 图源：`analysis_models.md` §7。
- 供稿：后端①（#35）。
- 汇报版说明：routers / services / data / db / 前端页面之间的依赖。
- 状态：`[x] 图` `[ ] 包说明`

## 6. 汇报版检查

- [ ] F1/F2-F4 用况图 + 正文；
- [ ] 类图 + 3–5 条说明；
- [ ] F1 顺序图 + 说明；
- [ ] F4 审核顺序图 + 说明；
- [ ] 会话/导师状态图 + 说明；
- [ ] 包图 + 说明；
- [ ] 所有图能导出为 PPT 可用图片；
- [ ] 术语与 `api.md` / `database_schema.md` 一致。
