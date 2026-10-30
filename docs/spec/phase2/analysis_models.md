# 第二阶段 OOA/OOD 模型补充（F1 / F2·F4）

> 版本：v1.0（2026-10-30，第二阶段执行基线；2026-10-29 F2/F4 UC 编号按导师库 UC-01–05 对齐）
> 目的：补齐两个核心功能缺失的 OOA 视图，并给出“视图—图—接口/用例”对照，作为编码输入。课程提交件（`5、面向对象分析设计文档.docx`）的完整文字说明在 11/19 前由本文件扩写，不在本次冻结范围。
> 图均为 Mermaid 源，便于评审与修改；如需严格 UML 版，可在提交前用同一模型导出。
> 关联：`docs/spec/api.md` v1.2、`docs/spec/phase2/database_schema.md`、`docs/spec/phase2/AI模块用户需求边界与分析.md`、`docs/spec/phase2/导师库模块用户需求边界与分析.md`。

## 1. 视图覆盖与缺口

| 视图 | F1 AI 对话 | F2/F4 导师库 | 本文件处理 |
|---|---|---|---|
| 用况图 | 原只有边界流程图 | 原图 2 为流程图，自认“不宣称严格 UML 用例图” | 补 F1/F4 用况图（Mermaid 近似） |
| 类图 | 无 | 有领域概念类图 | 补 F1 类图；F4 类图与本文件统一 |
| 顺序图 | 无 | 有审核发布顺序图 | 补 F1 对话生命周期顺序图 |
| 状态图 | 无 | 有业务生命周期状态图 | 补 F1 会话状态图；F4 状态图统一 |
| 包图 | 无 | 无 | 补系统包图（两张共用） |

> “Mermaid 近似”指用 flowchart 表达参与者/用例/系统边界；提交课程文档前可替换为 UML 工具图，模型结论不变。

## 2. F1 用况图

```mermaid
flowchart LR
    V([游客])
    U([注册用户])

    subgraph SYS[AI 对话系统边界]
        UC1([提问并获取回答])
        UC2([多轮追问])
        UC3([查看知识库出处])
        UC4([无结果提示])
        UC5([拒答主观评价])
        UC6([降级回答])
    end

    V --- UC1
    U --- UC1
    UC1 -.-> UC2
    UC1 -.-> UC3
    UC1 -.-> UC4
    UC1 -.-> UC5
    UC1 -.-> UC6
```

- 参与者：游客、注册用户；本期均公开可用。
- `UC2` 依赖后端签发 `session_id`；`UC3` 对应 `references[]`；`UC4` 对应 `no_relevant_info=true`；`UC5` 对应 **AI 边界 C7（拒答主观评价）**；`UC6` 对应 LLM/embedding 不可用时的降级。
- `P1-C1…P1-C6` 是 `docs/spec/phase1/chat.md` 第 6 节的验收用例；`P1-C7`（旧语义：重启后旧会话视为新会话）已被 `api.md` v1.2 §3 的 **410/TTL** 取代，映射到 §6.1 会话状态图，不再作为独立用况。AI 边界分析的 C7（拒答）与本表 `P1-C7` 不是同一个编号，引用时写 `AI-C7`。

## 3. F2/F4 用况图

```mermaid
flowchart LR
    V([游客])
    R([注册用户])
    A([审核管理员])

    subgraph KB[导师库系统边界]
        UC01([浏览、筛选与查看详情])
        UC02([提交导师资料])
        UC03([审核通过或驳回])
        UC04([修改并重新提交（迭代二）])
        UC05([下架与恢复])
    end

    V --- UC01
    R --- UC01
    R --- UC02
    R -.-> UC04
    A --- UC03
    A --- UC05
```

- `UC-01` 对公众只返回 `approved`；`UC-02` 提交后为 `pending`，不公开、不建索引；`UC-03` 只允许 `pending` 审核；`UC-04` 本期不实现（迭代二）；`UC-05` 只允许 `approved` 下架、`withdrawn` 恢复为 `pending`。
- 编号与 `导师库模块用户需求边界与分析.md` 的 UC-01–05 一一对应；“查看详情”并入 `UC-01`，不再单列。
- 本期审核只做 API，不做 `/admin/review` 页面；`UC-03`/`UC-05` 通过脚本演示，`UC-04` 留迭代二。

## 4. 类图

```mermaid
classDiagram
    class Mentor {
        +int id
        +string name
        +string title
        +string college
        +string major
        +string[] researchDirections
        +string[] topics
        +string description
        +string homepageUrl
        +Paper[] papers
        +string[] tags
        +Status status
        +string createdBy
        +string sourceUrl
        +datetime createdAt
        +datetime updatedAt
    }

    class Paper {
        +string title
        +string url
    }

    class ReviewRecord {
        +int id
        +int mentorId
        +Decision decision
        +string reason
        +string reviewer
        +Status previousStatus
        +Status newStatus
        +datetime createdAt
    }

    class MentorEmbedding {
        +int mentorId
        +string embedding
        +string model
        +string[] sourceFields
        +datetime updatedAt
    }

    class Session {
        +UUID sessionId
        +datetime createdAt
        +datetime lastActiveAt
        +datetime expiresAt
    }

    class Message {
        +int id
        +UUID sessionId
        +Role role
        +string content
        +datetime createdAt
    }

    class Citation {
        +int mentorId
        +string field
        +string snippet
        +string reason
    }

    Mentor "1" *-- "0..*" Paper : 收录
    Mentor "1" o-- "0..*" ReviewRecord : 历次审核
    Mentor "1" o-- "0..1" MentorEmbedding : 向量
    Session "1" *-- "0..*" Message : 包含
    Message "1" o-- "0..*" Citation : 引用
    Citation ..> Mentor : 指向
```

- `Mentor` 是单表实体，`status` 四态；`ReviewRecord` 追加式；`MentorEmbedding` 只对 `approved` 存在。
- `Message.citations` 存 `Citation` 数组（JSONB），不建外键，避免引用已下架条目时级联删除历史消息。
- `Session`/`Message` 为服务端持久化；本期不提供读取接口。

## 5. F1 顺序图：一次对话请求的生命周期

```mermaid
sequenceDiagram
    actor U as 用户
    participant API as ChatAPI
    participant S as SessionService
    participant Q as QueryRewriter
    participant E as Embedding
    participant R as Retriever
    participant K as Reranker
    participant G as Generator
    participant DB as PostgreSQL

    U->>API: POST /api/chat {message, session_id?}
    API->>S: loadOrCreate(session_id)
    alt 未传 session_id
        S->>DB: INSERT sessions
    else 已传但不存在/过期
        S-->>API: 410 会话已失效
        API-->>U: 410 信封
    end
    S->>DB: INSERT user message
    API->>Q: 总结多轮上下文
    alt LLM 不可用
        Q-->>API: 原始 message
    end
    API->>E: embed(search_query)
    alt embedding 不可用
        E-->>API: 空向量
    end
    API->>R: retrieve(query, K=10)
    R->>DB: SELECT ... WHERE status='approved'
    DB-->>R: candidates
    API->>K: rerank(candidates)
    alt 重排不可用
        K-->>API: 按距离排序 + 模板 reason
    end
    API->>G: generate(reply, top3)
    G-->>API: reply
    API->>DB: INSERT assistant message + citations
    API-->>U: 200 {session_id, reply, references, no_relevant_info}
```

- 失败分支必须保持响应结构不变；`references` 为空时 `no_relevant_info=true`。
- 生成引用前复核 `Mentor.status="approved"`，防止下架向量残留。

## 6. 状态图

### 6.1 会话状态

```mermaid
stateDiagram-v2
    [*] --> New: 首次请求不带 session_id
    New --> Active: 返回新 session_id
    Active --> Active: 后续请求（续期）
    Active --> Expired: 超过 TTL 7 天
    Expired --> [*]
```

### 6.2 导师条目状态

```mermaid
stateDiagram-v2
    [*] --> Pending: POST /api/mentors
    Pending --> Approved: approve
    Pending --> Rejected: reject（必填理由）
    Approved --> Withdrawn: withdraw（必填理由）
    Withdrawn --> Pending: restore
    Rejected --> Pending: 修改后重提（迭代二）
    note right of Rejected
        本期无重提接口；
        review_records 保留历次记录
    end note
```

- `withdrawn` 不是删除；公开列表/详情/RAG 一律排除。
- `approved` 重复 approve 返回 200，不重复发布；`pending/rejected` 不可 withdraw。

## 7. 包图

```mermaid
flowchart TB
    subgraph FE[frontend]
        Views[views / mentors]
        Components[components]
        ApiClient[api client]
    end

    subgraph BE[backend/app]
        Routers[routers]
        Services[services]
        Models[models]
        Data[data]
        Core[core]
    end

    subgraph EXT[外部依赖]
        PG[(PostgreSQL + pgvector)]
        LLM[DeepSeek API]
        EMB[Embedding API]
    end

    Views --> Components
    Views --> ApiClient
    ApiClient --> Routers
    Routers --> Services
    Services --> Models
    Services --> Data
    Services --> Core
    Services --> PG
    Services --> LLM
    Services --> EMB
```

- 前端：页面/组件/API 客户端；本期无审核页。
- 后端：routers（HTTP/信封）→ services（conversation/query_rewriter/retriever/reranker/generator）→ models/data/core。
- 外部：PostgreSQL+pgvector、LLM、embedding；任一不可用按 RAG 计划降级。

## 8. 视图—图—接口/用例对照

| 视图 | 图 | 覆盖用例 | 接口/落点 |
|---|---|---|---|
| F1 用况图 | §2 | `P1-C1`–`P1-C6`、`AI-C7` | `POST /api/chat` |
| F2/F4 用况图 | §3 | UC-01–05、KB-01–07、T01–T10 | `/api/mentors`、`/api/review/**` |
| 类图 | §4 | 全部 | `api.md` §1.1/§2.7、`database_schema.md` |
| F1 顺序图 | §5 | `P1-C1`–`P1-C6`、`AI-C7` | `api.md` §3、`backend_RAG开发计划.md` §2 |
| 会话状态图 | §6.1 | `P1-C7`（v1.2 410/TTL）、D4 | `api.md` §3 |
| 条目状态图 | §6.2 | KB-04–06、UC-03/UC-05（UC-04 迭代二） | `api.md` §2、`database_schema.md` §4 |
| 包图 | §7 | 全部 | `backend_architecture.md` §2、`frontend_architecture.md` §3 |

## 9. OOD 三部分对应

| OOD 部分 | 内容 | 落点 |
|---|---|---|
| 问题域 | 类图、状态图、领域职责 | 本文件 §4、§6.2 |
| 人机交互 | 页面、状态、页面—接口表 | `frontend_architecture.md` §2 |
| 控制驱动 | 对话顺序图、审核状态机/事务、降级 | 本文件 §5、§6；`backend_RAG开发计划.md`；`database_schema.md` §4 |
| 数据管理 | 表、约束、索引、迁移 | `database_schema.md` |

> 课程 docx 还要求类图/顺序图/状态图/包图的逐项文字描述（类属性表、消息表、状态表、包表）。本文件先锁定模型；11/19 前按模板扩写文字，不改变模型结论。
