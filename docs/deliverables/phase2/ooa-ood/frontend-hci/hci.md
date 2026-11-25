# 人机交互部分设计（#42 前端交付稿）

作者与整理：王愉博（前端③）。状态：前端文字与图源已交付，独立评审及验收待完成。
依据：OOD-1 课件“人机交互部分”、项目冻结文档及实现。2026-11-11 代码核对参考 main `a3a62e234f3cd80f6f8ce9f67b82edc8e2bb4465`；课程 docx 模板尚未取得，表格格式待核对。

## 1 人员活动者与交互需求

平台主要面向科研经验较少、尚不熟悉导师与研究方向的本科生，同时兼顾已有明确方向的学生。前者通过自然语言描述兴趣并追问，后者通过学院、方向和标签筛选导师，查看详情与出处。这是设计定位，不代表已经完成用户调查；不提供未经调查的用户比例。

本期公开页面的人员活动者称为“访问者”，可提问、浏览导师及提交客观资料。审核人员使用后端 API，本期不提供审核页面。提交成功表示资料进入待审流程，不表示已公开发布。

冻结 OOA 用况图将提交关联注册用户，而当前公开页面无需登录；此差异须记录并提交团队确认，本章不据此修改冻结模型或宣称实现身份鉴别。

## 2 从用况抽取人机交互过程

按课件方法，从用况中保留输入、输出及其必要控制条件；检索算法、审核事务等内部处理由问题域、控制驱动和数据管理章节说明。

| 交互任务 | 人的输入 | 系统输出与交互分支 |
|---|---|---|
| 提问与追问 | 输入问题，发送；回答后继续输入问题 | 立即显示提问与等待反馈，随后显示回答、出处或无相关信息；失败显示错误 |
| 查看回答出处 | 选择出处卡片或导师入口 | 展示相关导师详情；不存在或未公开时显示统一 404 提示 |
| 浏览导师 | 输入学院条件，选择方向/标签，应用条件或翻页 | 显示加载反馈、结果及总数；无匹配显示空态，失败提供重试 |
| 查看导师详情 | 选择导师，查看主页、论文或来源，返回列表 | 显示客观字段与链接；返回时保留筛选及页码 |
| 提交导师资料 | 填写字段，增删论文行，提交 | 显示字段校验、提交中反馈；成功显示编号与 pending 回执；失败保留当前页面输入 |

## 3 输入输出细化

### 3.1 对话页

输入采用多行文本框。空白问题不可发送；Enter 发送，Shift+Enter 换行，输入法组合输入期间不触发发送。请求进行期间阻止重复发送，显示取消入口。输入区支持继续编辑草稿。

| 状态/命令 | 界面输出及处理 |
|---|---|
| 初始/新对话 | 展示输入入口；前端会话标识为空 |
| 发送 | 添加用户消息及等待中的回答位置；显示“正在检索知识库” |
| 回答成功 | 显示 reply 与 references；保存服务端签发的 session_id，用于后续追问 |
| 无相关信息 | 根据 no_relevant_info 显示“知识库中暂无相关信息” |
| 取消请求 | 中止前端等待，保留提问并显示“已取消本次请求”；不能据此承诺服务端处理或落库被终止 |
| 开始新对话 | 取消当前前端等待，清空本地消息与会话键；不表示删除数据库历史 |
| 410 | 清除本地会话键，提示会话失效并要求重新发送 |
| 429 | 提示请求频繁，不自动重试 |
| 超时 | 提示暂时无法确认结果，不显示假成功 |
| 网络/格式/服务异常 | 显示对应错误；用户可显式重试 |

接口：POST /api/chat；输入为 message 与可选 session_id，输出消费 reply、references、no_relevant_info、session_id。前端不自行生成服务端会话标识。浏览器刷新不恢复数据库历史。

### 3.2 导师库与详情

列表通过 GET /api/mentors 请求服务端筛选及分页结果。学院采用包含匹配，方向与标签支持多选；同维并集、跨维交集由接口处理。URL 保存筛选条件和页码，条件变化重置到第一页。前端不自行筛选公开状态或重新排序。

列表呈现加载骨架、成功列表、空态和错误重试；替换请求时取消旧请求并避免迟到结果覆盖当前条件。候选方向/标签来自已加载数据，不能描述为完整全库词表。

详情通过 GET /api/mentors/{id} 展示姓名、职称、学院、专业、方向、简介、课题、标签、主页、论文及来源。不存在与未公开条目统一显示 404，不泄漏审核状态。返回入口仅接受本站导师列表地址，并恢复列表条件。

### 3.3 提交页

| 字段 | 输入形式与校验 |
|---|---|
| name | 姓名文本；必填，去空白非空，最多100字 |
| title | 职称文本；必填，最多50字 |
| college | 学院文本；必填，最多100字 |
| major | 专业文本；选填，最多100字 |
| research_directions | 受控方向多选；至少一项，遵循冻结词表 |
| topics | 多行文本，每行一项；每项最多200字 |
| description | 简介多行文本；最多2000字，提示客观可核实 |
| homepage_url | 选填 HTTP(S) 完整网址 |
| papers | 可增删论文行；每行填写标题与 HTTP(S) 网址 |
| tags | 自由标签，每行一项；每项最多50字 |
| source_url | 选填 HTTP(S) 完整网址，仅提供链接，不宣称自动抓取 |

字段规则据前端②交付表整理，最终以冻结接口与当前实现复核。前端校验用于帮助修正输入；服务端负责最终校验、审核与发布决定。

校验失败在字段附近显示错误，并聚焦首个错误项。提交期间禁用表单与按钮，防止重复点击。POST /api/mentors 返回 200/201 时展示服务端 id、pending 和 message，保留在提交页，不跳到公开详情。成功回执还须满足正安全整数 id 且 status=pending，否则按响应异常显示提示。成功后焦点移至回执区域。仅在用户选择“提交另一条”后清空表单。

400/422、429、503 显示服务端中文消息并保留输入，不自动重试。网络或响应格式错误时，提示结果不确定，避免宣称提交失败且未落库；本期没有本人提交查询页面，不虚构自助查询能力。

## 4 命令组织与设计准则

公共导航按当前实现提供“探索导师、对话、提交资料”入口；品牌链接返回对话页，“账号”为后续功能占位。对话包含发送、取消、重试与开始新对话；导师浏览包含筛选、翻页、打开详情和返回；提交包含填写、论文行增删、提交及提交另一条。

- 及时反馈：对话等待提示、列表加载反馈及提交中状态。
- 减少重复输入：筛选条件保存在 URL；提交异常保留输入。
- 一致性：复用导航、请求适配及中文错误处理，明确提示信息、处理结果与等待反馈。
- 容错与引导：字段校验、防重复提交、空态、重试和统一 404；已取消请求给出可见反馈。

这些准则用于解释已存在的设计，不因课件列举某准则而增加冻结范围之外的功能。

## 5 界面支持系统、对象及关系

实际工程使用 Vue 3、TypeScript、Vue Router 与 Vite；依赖中有 Element Plus，不能据此声称所有控件均来自该库。界面以页面、组件、组合式函数及 API 模块实现。

| 实现对象/模块 | 种类 | 主要职责与状态/操作 |
|---|---|---|
| App.vue、router/index.ts | 应用外壳与路由模块 | 公共结构；按 URL 选择页面 |
| ChatView.vue、ChatWindow.vue | 页面/组件 | 组织对话展示与输入组件，连接会话状态 |
| ChatComposer.vue | 组件 | 文本输入、可发送判断；触发 submit、stop |
| ChatMessage.vue | 组件 | 显示文本、等待、取消、错误、出处；触发 retry |
| useChatSession.ts | 组合式函数 | messages/sessionId/loading；send、stop、startNew、retry |
| MentorLibrary.vue | 页面组件 | 筛选条件、列表、分页与请求状态 |
| MentorDetail.vue | 页面组件 | 路由编号、详情、404、返回列表 |
| SubmitView.vue | 页面组件 | 表单、字段错误、提交状态与待审回执 |
| api/chat.ts、api/mentors.ts | API适配模块 | 页面数据与冻结接口之间的适配 |
| api/request.ts | 公共请求模块 | 信封解析、HTTP/业务/网络/格式错误、取消和超时 |

组件关系图须标注“Vue 模块关系”，以包含与依赖表达现有结构，不虚构 TypeScript 类或继承关系。模块关系图源为 frontend-modules.mmd；对话与提交交互顺序图源分别为 chat-interaction.mmd、submit-interaction.mmd。箭头表示包含或依赖，不表示继承；三张图已成功渲染并目视检查，文字与分支无明显遮挡。

## 6 与问题域的接口及责任边界

| 页面 | 接口 | 服务端责任 | 关联数据（由后端核对） |
|---|---|---|---|
| 对话 | POST /api/chat | 会话解析、上下文、RAG及引用复核 | Session、Message、内嵌 Citation；公开 Mentor及向量 |
| 导师库 | GET /api/mentors | 公开过滤、筛选与分页 | Mentor |
| 详情 | GET /api/mentors/{id} | 公开可见性与详情读取 | Mentor |
| 提交 | POST /api/mentors | 校验、创建待审条目 | Mentor；审核记录在后续审核操作产生 |

界面负责输入输出及显示状态，通过接口发出问题域请求。前端不决定审核状态、不生成推荐结论、不直接访问数据库。取消、前端清空与开始新对话不等于服务端事务回滚或历史删除。

## 7 分析到设计的细化及来源

| 分析依据 | OOD细化 | 原因/来源 |
|---|---|---|
| 提问与获取回答 | 输入组件、消息组件、会话状态及API适配分工 | 适应Vue实现，隔离显示与网络；useChatSession.ts等 |
| 查看出处 | 回答出处入口连接导师详情 | 使推荐可核实；ChatMessage.vue、详情路由 |
| 浏览与筛选 | URL条件、分页、空态及错误恢复 | 支持刷新与返回；issues-37-38/README.md |
| 提交资料 | 11字段、输入校验、待审回执及异常保留 | 细化输入输出并区分接收与发布；同上 |
| 公开交互与身份 | 本期访问者可用；原注册用户关联待确认 | 实现与分析模型差异，须团队确认 |

主要来源：docs/spec/phase2/analysis_models.md、docs/spec/frontend_architecture.md、docs/deliverables/phase2/issues-37-38/README.md、docs/deliverables/phase2/issue-30/implementation.md及上述前端代码。保留原供稿贡献；本文由前端③整理。

## 8 交接缺口

- 正式整合时复核本文代码参考提交与冻结契约的差异。
- 图源已随稿提供；统一至03-ood.md时补全局图号与页面交互稿引用编号。
- 补当前真实页面截图，标明环境、日期及证据类型；既有契约截图不充当真实联调证据。
- 身份关联差异交团队确认；取消后服务端行为由后端核对。
- 补作者自查记录；独立评审/验收保持待完成，不预填人员日期。
- 取得课程docx模板后核对格式，不将本初稿描述为已满足全部模板要求。

## 9 课堂讲解主线

主流程：访问者描述科研兴趣→系统显示等待反馈及有出处的回答→访问者补充条件追问→点击出处→查看导师详情及来源。追问使用后端返回的会话标识；前端不自行生成。

重点分支：后端返回 no_relevant_info=true 时，前端显示“知识库中暂无相关信息”，不显示出处卡片。它是无相关结果时的正常反馈，与网络错误、超时或模型服务降级分别描述。演示前必须用当前知识库验证具体提问，不将预设话术当成已成功复现的证据。

图源：chat-interaction.mmd（与本草稿同目录）。其他异常保留在页面状态表中。

## 10 提交页代码核对补充

已通过 GitHub API 读取当前 SubmitView.vue 与 mentorSubmission.ts 核对上述字段规则。方向为14项受控词表，长度按Unicode码点计算；多行课题与标签去空行，网址仅允许HTTP(S)。

“保留输入”仅指当前页面内存中的表单状态；没有证据支持刷新恢复、离开页面自动保存或浏览器草稿持久化，不作此承诺。按钮防重复点击也不等于服务端幂等。

图源：submit-interaction.mmd。提交交互图止于待审回执，后续审核、发布与索引处理引用后端章节，不增加审核页面。代码核对不等同于浏览器运行验证或独立验收。

## 11 导师库、详情与公共结构代码核对补充

已通过GitHub API读取当前 MentorLibrary.vue、MentorDetail.vue、App.vue：

- 导师列表每页20项。学院点击应用；方向/标签勾选即时应用；额外标签按完整值输入。条件与页码存于URL，切换筛选重置page=1。
- 打开详情时附returnTo；详情仅接受/mentors或/mentors?开头的返回路径。聊天出处未带列表条件时返回默认导师库。
- 非法导师编号在前端直接显示不存在或未公开；服务端404使用同一展示。其他错误保留重试入口。
- 主页、论文与来源仅在HTTP(S)网址校验通过时作为外链，使用新标签页及noopener noreferrer；缺省信息显示未提供。
- “收藏（后续迭代）”为提示文本，“账号”为占位，不计入已实现交互命令。
- 样例模式有显式横幅，说明数据虚构、提交不入库、不代表真实后端联调；正文与截图必须标明运行模式。

源文件已读取核对，未在本次运行页面或重新执行测试，不能将此轮整理写成运行验收通过。

## 12 图源与图示

以下图均为人机交互设计视图，后端以HTTP API边界表示，不代替控制驱动的进程/线程模型。

### 图 HCI-1 前端模块包含与依赖

![设计图](figures/frontend-modules.png)

[可编辑图源](figures/frontend-modules.mmd)

```mermaid
flowchart TD
    App["App.vue：公共外壳与导航"] --> Router["Vue Router / RouterView"]
    App --> Side["ExploreSidebar：导师库侧栏"]
    Router --> Chat["ChatView / ChatWindow"]
    Router --> List["MentorLibrary"]
    Router --> Detail["MentorDetail"]
    Router --> Submit["SubmitView"]
    Chat --> Composer["ChatComposer：输入与命令"]
    Chat --> Message["ChatMessage：回答与出处"]
    Chat --> State["useChatSession：消息与会话状态"]
    State --> ChatAPI["api/chat.ts"]
    List --> MentorAPI["api/mentors.ts"]
    Detail --> MentorAPI
    Submit --> MentorAPI
    Submit --> Validator["mentorSubmission：词表与输入校验"]
    Detail --> Validator
    ChatAPI --> Request["api/request.ts：传输与错误解析"]
    MentorAPI --> Request
    Request --> Backend["后端 HTTP API 边界"]
```

### 图 HCI-2 对话与出处交互

![设计图](figures/chat-interaction.png)

[可编辑图源](figures/chat-interaction.mmd)

```mermaid
sequenceDiagram
    actor V as 访问者
    participant UI as 对话界面
    participant S as 前端会话状态
    participant API as 后端API边界
    participant D as 导师详情界面
    V->>UI: 输入科研兴趣并发送
    UI->>S: send(message)
    S-->>UI: 显示提问与等待反馈
    S->>API: POST /api/chat（首次无session_id）
    API-->>S: reply、references、session_id
    S-->>UI: 更新回答与出处
    V->>UI: 输入补充条件并追问
    UI->>S: send(followUp)
    S->>API: POST /api/chat（携带session_id）
    alt 存在相关知识
        API-->>S: reply、references、session_id
        S-->>UI: 显示追问结果与出处
    else 无相关知识
        API-->>S: no_relevant_info=true、references=[]
        S-->>UI: 显示“知识库中暂无相关信息”，不展示出处卡片
    end
    Note over V,D: 以下详情跳转发生在存在出处时
    V->>UI: 点击出处卡片
    UI->>D: 路由跳转 /mentors/{mentor_id}
    D->>API: GET /api/mentors/{id}
    alt 条目公开且存在
        API-->>D: 导师客观信息
        D-->>V: 展示详情及来源链接
    else 不存在或未公开
        API-->>D: 404
        D-->>V: 展示统一不可见提示
    end
```

### 图 HCI-3 提交与待审回执交互

![设计图](figures/submit-interaction.png)

[可编辑图源](figures/submit-interaction.mmd)

```mermaid
sequenceDiagram
    actor V as 访问者
    participant UI as SubmitView
    participant VAL as validateSubmission
    participant API as 后端API边界
    V->>UI: 填写资料，点击提交并等待审核
    UI->>VAL: 校验必填、长度、方向词表、网址、论文行
    VAL-->>UI: 字段错误集合
    alt 校验不通过
        UI-->>V: 标记错误并聚焦首个错误字段，保留输入
    else 校验通过
        UI-->>V: 显示正在提交，禁用表单与提交按钮
        UI->>API: POST /api/mentors
        alt 返回有效正整数id且status为pending
            API-->>UI: id、status、message
            UI-->>V: 显示待审回执并将焦点移至回执
            opt 用户选择提交另一条资料
                V->>UI: 提交另一条资料
                UI-->>V: 清空表单及旧回执
            end
        else 请求异常或回执不符合约定
            API-->>UI: 错误或无效回执
            UI-->>V: 显示错误、恢复操作、保留本页输入
            Note over V,UI: 结果不确定时先核实，避免重复提交
        end
    end
```
