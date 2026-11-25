# 两个核心功能的 OOA/OOD 

**课程模板对应章节：**《面向对象分析与设计文档》——问题域分析（OOA）、人机交互分析、控制驱动设计（OOD）。

**范围：**核心功能一 F1「AI 对话与知识库问答」；核心功能二 F2/F4「导师库查询、资料提交与审核发布」。本稿与 `docs/spec/phase2/analysis_models.md` v1.0 的模型图配套；不改变冻结需求、接口契约或数据库模型。

## 1. 系统目标和边界

平台为本科生提供可追溯的导师信息浏览，以及基于已审核知识库的 AI 问答。F1 将用户消息、会话上下文、检索结果和客观出处组织成回答；F2/F4 管理导师资料从提交、审核、发布到下架和重新审核的生命周期。

参与者为游客、注册用户、审核管理员及外部 LLM、Embedding、PostgreSQL 服务。当前公开接口允许游客浏览、提问和提交；管理员权限由演示配置控制。账号体系、登录绑定和基于用户画像的个性化推荐不在本阶段实现。外部模型只处理任务输入，不拥有导师资料的审核决定权。

## 2. 用况分析

F1 用况图见 `analysis_models.md` §2，F2/F4 用况图见 §3。参与者目标、触发条件及结果如下。

| 用况 | 参与者与触发 | 主要结果 | 异常/约束 |
|---|---|---|---|
| 提问并获取回答 | 游客/注册用户提交非空问题 | 获取回答、会话键和客观知识库出处 | 无匹配明确告知无相关信息；不能编造导师事实 |
| 多轮追问 | 用户提交已有有效 session_id | 前文参与本轮意图归纳和检索 | 不提供用户浏览会话历史的接口 |
| 查看出处 | 用户选择回答中的导师引用 | 引用关联数字导师 id 和字段片段 | 条目已下架时不得继续作为公开引用返回 |
| 浏览、筛选、查看详情 | 游客或注册用户请求导师库 | 仅可见审核通过的资料 | 不存在和非公开条目统一 404 |
| 提交导师资料 | 用户提交资料或外部主页链接 | 创建 pending 条目及 submit 审计记录 | 来源链接只存不抓取；未审核内容不发布、不建向量 |
| 审核通过或驳回 | 管理员处理待审条目 | approve 发布；reject 保存理由 | 驳回需要非空理由；重复同结论幂等 |
| 下架或恢复 | 管理员处理已发布/已下架条目 | withdraw 隐藏并清理向量；restore 回 pending | 恢复后必须再次审核，不自动发布 |

## 3. 问题域类图及对象说明

AI 对话和导师库共享的领域类图见 `analysis_models.md` §4。下表说明类职责、关键属性及其关系，可直接放入模板的「领域类说明」表。

| 类 | 属性 | 职责与关系 |
|---|---|---|
| Session（会话） | session_id: UUID；created_at、last_active_at、expires_at: UTC 时间 | 表示一个由服务端签发的对话上下文容器；包含 0..* Message。键不是身份凭证；过期策略为 7 天。 |
| Message（消息） | id: 整数；session_id: UUID；role: user/assistant；content: 文本；created_at: UTC 时间；citations: JSON 数组 | 表示一次用户提问或助手回复；每条消息只属于一个 Session。助手消息保存生成时的 Citation 快照。 |
| Citation（引用） | mentor_id: 整数；field、snippet、reason: 字符串 | 表示回答使用的知识库出处；关联导师 id 和客观字段片段。作为消息内 JSON 快照保存，不设置导师外键，以保留历史消息。 |
| Mentor（导师条目） | id、name、title、college、research_directions、topics、description、status、时间等 | 保存导师及课题组客观资料；仅 approved 条目可公开浏览、检索及引用。Mentor 聚合 Paper，关联审核记录和可选向量。 |
| Paper（论文） | title、url: 字符串 | 导师资料中可核实的论文元数据，作为 Mentor 的组成部分。 |
| ReviewRecord（审核记录） | id、mentor_id、decision、reason、reviewer、previous_status、new_status、created_at | 追加式保存 submit/approve/reject/withdraw/restore 操作；记录前后状态和审核理由。 |
| MentorEmbedding（导师向量） | mentor_id、embedding、model、source_fields、updated_at | 为已发布导师提供检索向量；与业务资料分离，生成失败不撤销审核结论。 |

### Session、Message、Citation 的职责和关系

Session 管理会话标识、生命周期和消息聚合，不承载用户身份。Message 以 role 区分 user 与 assistant，并以创建时间确定顺序。Citation 是 assistant 消息引用的不可变快照：记录导师数字 id、来源字段、片段和客观匹配理由；它不拥有导师对象，也不控制导师当前是否公开。每个 Message 可有零到多条 Citation；用户消息通常没有引用，助手回复可有多条。关系为 `Session 1 — 0..* Message`，`Message 1 — 0..* Citation`，`Citation —> Mentor`。

将 citations 作为 messages.citations JSONB 保存，而非导师外键关联，可避免导师下架或资料维护删除导致历史对话引用级联丢失。历史快照只说明生成时使用了什么出处，不保证该导师当前仍公开；每次新回答必须重新校验当前 approved 状态。

## 4. AI 对话顺序与消息生命周期

完整对话顺序图见 `analysis_models.md` §5。一次请求按以下阶段运行：

1. 接收 `POST /api/chat`，校验 message；未携带 session_id 时创建会话并签发键，携带时校验会话存在且有效。
2. 校验失败的旧键返回 410，不创建替代会话。会话有效时加载用于上下文的最近消息，先按最多 10 轮、再按最多 4000 token 截断，以先达到的上限为准。
3. 在数据库事务中更新会话活跃时间/到期时间并写入本轮 user Message。该事务提交后才调用外部模型，避免事务跨越网络调用。
4. 归纳对话意图；归纳失败时退回当前 message。生成查询 embedding，检索仅 approved 的导师，最多召回 10 项并重排展示最多 3 项。模型或 embedding 不可用时按既定降级路径处理。
5. 生成回复和 Citation 后，再次检查引用导师仍为 approved；下架资料从本次回复引用中剔除。对话无匹配时返回固定的无相关信息提示，references 为空。
6. 将 assistant Message 与 citations 快照写入数据库并提交，然后返回 `session_id`、reply、references、no_relevant_info。

消息生命周期依次为「接收 → 校验 → user 消息持久化 → 上下文/检索/生成 → approved 状态复核 → assistant 消息与引用快照持久化 → 响应」。请求校验失败且尚未创建消息时无消息记录；410 时不延长旧会话；模型调用或持久化失败按服务端错误信封处理，不返回伪成功。此阶段不提供消息修改、会话历史读取或删除 API。

> **提交点 A：**短数据库事务提交 user Message 和会话续期；外部模型调用在事务外执行。
>
> **提交点 B：**复核引用状态后提交 assistant Message 与 Citation JSON 快照。响应只在提交成功后发出。
>
> **事务边界：**任何数据库事务都不跨越 LLM/Embedding 网络请求；AI 请求中的两个提交点分别维护输入已记录状态和完整回答状态。该划分避免长时间占用数据库锁，也使失败时可判断本轮是否已接收。

## 5. 状态图与会话持久化

会话状态图见 `analysis_models.md` §6.1。新请求建立 New 会话；首次成功创建后为 Active。有效追问续期 `last_active_at` 与 `expires_at`，状态保持 Active。超过 TTL 后会话视为 Expired；旧 session_id 请求返回 HTTP 410 与统一错误信封，客户端需要发起不带旧键的新请求以建立新会话。不存在的键按同一失效语义处理，避免让会话键成为存在性探测接口。

| 当前状态 | 事件 | 下一状态 | 持久化/响应 |
|---|---|---|---|
| New | 首次合法请求创建成功 | Active | 插入 sessions，签发 UUID，写入 user Message |
| Active | TTL 内收到合法追问 | Active | 事务内续期并插入 user Message；随后保存 assistant Message 与引用 |
| Active | 当前时间已达 expires_at | Expired | 不接受续期；返回 410，不写本轮消息 |
| 不存在 | 使用未知 session_id | Expired（对外语义） | 返回相同 410 信封，不创建新会话 |
| Expired | 清理任务删除过期数据 | 终止 | sessions/messages 级联删除；清理周期为运维配置 |

TTL 默认 7 天。每次有效请求续期为当前时间加 TTL；刷新页面不恢复旧会话，因而在前端不传旧 session_id 时创建新会话。会话表保存 session_id、created_at、last_active_at、expires_at；消息表保存 session_id、role、content、citations JSONB、created_at，并以外键级联删除。数据库索引支持按 expires_at 清理及按 session_id、created_at 读取上下文。上下文只取最近 10 轮且预算不超过 4000 token，不将超限历史交给模型。

### 导师资料状态（第二核心功能）

状态图见 `analysis_models.md` §6.2：提交→pending→approved 或 rejected；approved→withdrawn；withdrawn→pending。状态与审核记录在同一事务内更新。重复相同结论返回成功但不重复写记录或发布；不合法迁移返回 409 并回传当前状态。恢复为 pending 后需重新 approve。向量状态独立于业务状态：approved 后从 pending 变为 ready 或 failed；下架时删除索引；迟到的向量结果写入前复核状态和版本。

## 6. OOD 控制驱动与包说明

包图见 `analysis_models.md` §7，控制顺序为 `router → application/service → repository/model → PostgreSQL`；Service 调用 LLM/Embedding 时与数据库事务隔离。

| 包/层 | 职责 | 依赖方向 |
|---|---|---|
| routers/API | 接收请求、校验参数、统一信封与 HTTP 状态 | 依赖服务层 |
| conversation/session services | 会话签发、TTL 校验与续期、上下文裁剪、消息生命周期控制 | 依赖仓储层及生成/检索服务 |
| RAG services | 意图归纳、Embedding、Retriever、Reranker、Generator、出处组装 | 依赖模型客户端与只读导师仓储 |
| mentor/review services | 导师提交、审核状态机、审计记录、索引触发与下架清理 | 依赖导师/审核仓储与 embedding 客户端 |
| repositories/data | 数据库事务、消息/会话持久化、导师筛选、行锁和追加记录 | 依赖 PostgreSQL/pgvector |
| domain models | Session、Message、Citation、Mentor 等领域对象及状态约束 | 不依赖 HTTP 或外部服务 |
| core/config/errors | 环境配置、频控、统一异常映射 | 为入口和服务提供基础能力 |

审核事务同样不得包住 embedding 网络调用：先原子提交 approved 和审核记录，再请求 embedding，独立更新 embedding_status。撤回资料时先提交 withdrawn 和审核记录并删除向量；查询引用前再次检查 approved。这些边界把外部服务不稳定与业务状态迁移隔离。

## 7. 追踪关系及模板放置建议

| 模板栏目 | 对应内容 |
|---|---|
| 系统边界与参与者 | 本文 §1，`analysis_models.md` §2–3 用况图 |
| 领域对象/类图 | `analysis_models.md` §4 与本文 §3 属性职责表 |
| 顺序图 | `analysis_models.md` §5 与本文 §4 生命周期、消息表 |
| 状态图 | `analysis_models.md` §6.1 会话、§6.2 导师条目及本文 §5 状态解释 |
| 包图/职责 | `analysis_models.md` §7 与本文 §6 包职责表 |
| 接口、数据库映射 | `api.md` v1.2、`database_schema.md` 表结构/事务 |

F1 用况覆盖提问、追问、查看出处、无结果、拒答与降级；导师库用况覆盖 UC-01–05。本稿属于课程汇报级摘要，每节 3–5 条要点；完整 UML 图、类字段、接口参数和 SQL 约束见引用文档。冻结件 `analysis_models.md`、`api.md` 与 `database_schema.md` 保持原版本，本文补充文字，不重定义规则。

## 8. 验收检查

- Session 是会话聚合，Message 是有序历史，Citation 是回答中的引用快照，三者关系及职责清楚。
- New/Active/Expired 状态、首次签发、有效续期、TTL 7 天和失效 410 语义一致。
- 上下文截断为最近 10 轮或 4000 token，先达到者优先。
- user 与 assistant 消息分别在提交点 A/B 落库，外部模型调用位于事务之外。
- Citation 返回前复核导师 approved；历史 JSON 快照不被下架级联删除。
- 导师审核迁移、重复操作幂等、恢复需重审、向量失败不撤销审核结论。

