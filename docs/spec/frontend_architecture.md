# 前端架构说明

> 当前版本：v0.17（2026-12-21，#147：两个侧栏账号区新增“修改显示名”入口与弹窗表单；校验与后端一致，成功后合并共享认证状态的 `display_name`，所有 `useAccountDisplay` 位置即时更新；不改邮箱/密码/登录方式，不新增昵称存储；样例模式支持同名接口）
> 版本：v0.16（待评审，2026-12-15，P4-12-C / #130：对话引导会话接入、单多选确认、历史恢复与统一选项归一化；待 #128、#129 合并及真实联合验收）
> 版本：v0.15（2026-12-09，P4-12-C / #130 组件部分：新增 ChatReplyOptions，单选/多选确认后才发出所选文字，可选 `label` 作为 legend；收藏对比入口仍用现有 `/compare`。会话接入由 #130 主负责人继续完成）
> 版本：v0.14（2026-12-08，#132；2026-12-09 评审）：增加回复依据、资料不足状态、通用回答与澄清展示、建议问题确认提交及历史兼容。
> 版本：v0.13（2026-12-08，#131 第二部分；2026-12-09 评审）：对话侧栏分组与历史区独立滚动、短视口紧凑布局、移动端抽屉焦点管理。
> 版本：v0.12（2026-12-07，#131 第一部分；2026-12-09 评审与真实联调通过）：统一会话标题规则，兼容历史接口 title 字段，分离标题与末条消息预览。
> 版本：v0.11（2026-12-02，P4-06 / #104 与 P4-08 / #103：注册 `/compare`、`/my-submissions`，详情页收藏，提交表单复用于驳回重提；回跳白名单增加这两条受保护路由；合并 main 后升版）
> 版本：v0.10（2026-12-02，P4-11 / #106，待评审），增加历史会话列表、分页、消息恢复、续聊及身份隔离。
> 版本：v0.9（2026-12-01，P4-04 / #101：§1 数据格式改 SSE；§2 页面表与 §2.1 补流式；§2.2 重写为流式对话行为并新增 §2.2.1 消息状态、§2.2.2 请求取消与会话隔离、§2.2.3 流式模块职责；§3 目录增 `api/stream`；§4 增受保护流式请求；§5.1 流式专项验证；合并 main 后升版）
> 版本：v0.8（2026-11-30：P4-09 最小管理员审核后台——§2 页面表与 §2.1 状态表新增 `/admin/review`、新增 §2.7 管理员审核后台行为、§3 目录增 `api/review.ts` / `auth/useAdminReviewToken.ts` / `views/AdminReviewView.vue`、§4 接口约定与 §5 测试基线更新；依据 Issue #105，合并 main 后升版）
> 版本：v0.7（2026-11-23，P4-01 / #96），增加账号兴趣管理与对话候选确认。
> 版本：v0.6（2026-11-19：P3-F2 登录态与守卫补登——§2 页面表与 §2.1 状态表更新、新增 §2.5 登录态/路由守卫/401 协调与跨标签页方案（含浏览器兼容范围）、§2.4 补 F2 接入点、§3 目录、§4 约定、§5 测试基线更新；实现依据 PR #92。升版记录：`docs/process/phase3/2026-11-19-frontend-arch-v0.6-f2-auth.md`）
> 版本：v0.5（2026-11-18：P3-F1 登录页补登——§2 页面表与新增 §2.4 登录页行为、§2.1 状态表加 `/login`、§3 目录增 `src/auth`、§4 接口约定更新；登录态/路由守卫/401 协调属 P3-F2，随其交付补登。升版记录：`docs/process/phase3/2026-11-18-frontend-arch-v0.5-f1-login.md`）
> 版本：v0.4（2026-10-30：按第二阶段执行基线更新——提交页做、审核页不做、统一 JSON、会话键后端签发；补页面—接口—状态表；提交页先按 §2.3 字段—状态说明实现，视觉稿后补）
> 依据：`docs/spec/api.md` v1.10 §3.2（SSE 事件协议，P4-03 已并入 main）、`docs/process/phase2/2026-10-30-decisions.md`、`docs/spec/phase3/auth_contract.md` §5（登录页行为唯一权威，本文不复制其规则）。
> 范围：覆盖下表中已实现的页面。第三阶段增加登录和身份恢复，第四阶段 P4-01 增加兴趣管理，P4-04 增加流式对话，P4-11 增加服务端历史会话读取与恢复续聊。

## 1. 技术选型

- 框架：Vue 3 + Vite + TypeScript
- 路由 / 状态管理：Vue Router / Pinia
- UI 组件库：Element Plus
- HTTP 请求：**fetch**（沿用现有 `frontend/src/api/*`；不再引 axios）
- 数据格式：普通接口及开流前错误沿用 JSON 信封；对话生成采用 SSE（POST + fetch + ReadableStream）。

## 2. 页面与交互范围

| 页面 | 路由 | 本期 | 功能 |
|---|---|---|---|
| 首页 / AI 对话 | `/` | 做 | 消息列表、输入、增量 Markdown、停止生成、失败重试、出处卡片、无结果提示、错误提示、历史列表及恢复续聊 |
| 导师库浏览 | `/mentors` | 做 | 列表 + 学院/方向/标签筛选 + 分页 |
| 导师详情 | `/mentors/:id` | 做 | 标签、课题、主页与论文链接 |
| 提交条目 | `/submit` | 做 | 手动录入/粘贴来源链接、必填校验、提交后显示待审状态 |
| 管理审核 | `/admin/review` | 做（P4-09） | 管理员内存凭证解锁、待审队列分页、来源与审核记录核验、通过/驳回及索引状态回执（暂不含下架/恢复/批量操作） |
| 收藏与对比 | `/compare` | 做（P4-06） | 收藏列表、取消收藏、并排对比 2–3 位导师；选择只留在页面 |
| 我的提交 | `/my-submissions` | 做（P4-08） | 本人提交列表、驳回理由、原表单回填与重提 |
| 登录 | `/login` | 做（P3-F1 页面 + P3-F2 守卫） | 北大邮箱验证码登录：发送验证码、6 位码登录、冷却倒计时、安全回跳；登录态/守卫/401 协调/退出见 §2.5 |
| 身份异常与恢复 | `/auth-unavailable` | 做（P3-F2） | 认证服务不可用或退出未确认的恢复页：重试退出/重新确认身份，成功后按 returnTo 回跳 |
| 我的兴趣 | `/interests` | 做（P4-01） | 查看、编辑或清空本人兴趣标签 |
| 课程 demo | `/test/hello` | 保留 | 第一阶段要求 |

### 2.1 页面—接口—状态表

| 页面 | 主要接口 | 加载态 | 空态 | 错误态 |
|---|---|---|---|---|
| `/` 对话 | `POST /api/chat/stream` | 首个正文增量前显示“正在检索知识库…”；生成中持续更新正文，允许停止，禁用重复发送 | 无消息时显示引导问题 | 400 输入超长、410 会话失效、429 频控、500 服务异常；410 清除失效会话键，提示重新发送；未登录被导 `/login?returnTo=当前路径`；认证服务不可用时进 `/auth-unavailable`（已登录则锁定页面、保留草稿） |
| `/mentors` | `GET /api/mentors` | 列表 skeleton | 无匹配显示“没有符合条件的导师” | 网络错误/500 显示重试 |
| `/mentors/:id` | `GET /api/mentors/{id}`、`GET/PUT/DELETE /api/me/favorites/{id}` | 详情 skeleton；收藏请求中禁用按钮 | — | 404 显示“条目不存在或未公开”；游客点收藏进入 `/login`；身份未确认时不把故障当成未登录 |
| `/compare` | `GET /api/me/favorites`、`DELETE /api/me/favorites/{id}` | 读取中显示状态 | 没有公开收藏时引导去导师库 | 失败可重试；下架导师从名单消失；超过 3 人不能再选；登录与恢复沿用路由守卫 |
| `/my-submissions` | `GET /api/me/submissions`、`GET /api/me/submissions/{id}`、`POST /api/me/submissions/{id}/resubmit` | 读取和重提中显示状态 | 没有提交时引导去提交页 | 校验失败不发请求；409 保留已填内容；换号后页面按身份轮次重建 |
| `/submit` | `POST /api/mentors` | 提交中禁用按钮 | — | 400 字段错误逐项提示；429 提示稍后再试；503 提示服务不可用；未登录被导 `/login`；认证服务不可用时进 `/auth-unavailable` |
| `/admin/review` | `GET /api/review/pending`、`GET /api/review/{id}`、`POST /api/review/{id}/approve`、`POST /api/review/{id}/reject` | 解锁/队列/详情/提交中禁用对应按钮 | 无待审条目时显示空队列提示 | 401 清除登录态回登录页；403 区分凭证无权限（清空内存凭证回解锁面板）与本人限制（保留凭证）；409 自动刷新详情与队列；503 提示审核服务不可用；通过但 `embedding_status=failed` 显示警示横幅 |
| `/login` | `POST /api/auth/email-code`、`POST /api/auth/login` | 发送中/验证中禁用按钮，冷却倒计时 | — | 400 邮箱/码格式与码错误（直显后端文案）；429 限流进入冷却（秒数取 `data.retry_after_seconds`）；503 含"已受理但发送失败"按等待秒数冷却 |
| `/interests` | `GET /api/me/interests`、`PUT /api/me/interests` | 读取及保存中显示状态 | 暂无已保存的兴趣 | 支持重试读取，保存失败保留选择；登录与恢复沿用路由守卫 |
| `/auth-unavailable` | （重确认时调用 `GET /api/auth/me`、`POST /api/auth/logout`） | 重试中禁用按钮 | — | 网络/服务故障显示重试；退出未确认显示“重试退出”；状态与文案见 §2.5 |

### 2.2 对话页行为（P4-04）

- 真实模式使用 `POST /api/chat/stream`，沿用原对话请求体及同源 Cookie；原 `POST /api/chat` 保留兼容用途，失败时不自动回退或重复发送。
- 首次请求不传 `session_id`；收到合法 `meta` 后保存后端签发的会话键，后续请求继续回传。
- SSE 以 UTF-8 增量解码，跨网络块缓存，按完整事件帧解析；不假设一个网络块对应一个事件或一个完整字符。
- 正文由 `delta.text` 依次追加，复用已有安全 Markdown 渲染器；不使用定时器模拟打字效果。
- 合法 `done` 确认生成完成，更新最终 `references`、`no_relevant_info`、可选 `interest_suggestions` 及回复引导元数据，不等待连接自然关闭。
- 引用卡片显示导师名、`snippet`、`reason`，点击跳转 `/mentors/{id}`；最终引用仅在成功完成后展示。
- `no_relevant_info=true` 时显示“知识库中暂无相关信息”，不展示伪造引用。
- 缺少 `done` 的 EOF、非法事件顺序、会话键不一致或非法载荷均作为协议错误处理。
- 明确区分开流前 HTTP/JSON 错误、流内 `error`、网络错误、超时与主动取消。
- 当前对话状态保存在内存中，不将消息历史写入 localStorage；刷新后可通过 P4-11 侧栏重新读取服务端有效历史。新建对话只清理当前界面，不删除服务端历史。
- 显式 sample 模式复用既有离线 JSON 样例；真实模式失败不自动降级为 sample。

#### 2.2.1 消息状态

| 状态 | 正文与界面行为 |
|---|---|
| `loading` | 请求已发出；首段正文前显示检索提示，收到 delta 后增量显示 Markdown，允许停止 |
| `done` | 已收到合法完成事件；展示最终引用、无相关信息提示及可选候选兴趣 |
| `stopped` | 主动取消或请求中止；保留已收到的草稿，不展示成功引用，不将其视为服务端已持久化的完整回答 |
| `error` | HTTP、网络、超时、协议或流内失败；展示错误，可重试时提供重试入口；引用可见性变化时清除相关草稿 |

重试是一次新的发送尝试，而非恢复旧连接。前端替换末尾失败消息及对应用户消息，已有有效会话键继续使用；410 后清空会话键。后端用户消息可能已经提交，因此不承诺服务端历史去重。

#### 2.2.2 请求取消与会话隔离

- `useChatSession.ts` 使用 `runId` 区分发送轮次，使用 `AbortController` 取消旧请求。
- 停止或新建对话时，先使旧轮次失效，再取消请求；旧回调、完成结果和 finally 不得写入新轮次。
- `protectedStreamRequest` 复用身份轮次 `authRound`，发起请求前、交付事件前和请求完成时均核对当前身份；身份变化时主动取消。
- 当前身份的 HTTP 401 沿用 P3-F2 认证失效协调；旧身份的迟到响应不能清理新账号。
- 退出、失效、换号复用现有 `startNew()` 清理聊天状态；不允许旧账号的正文或引用进入新账号页面。
- P4-11 的 openHistory() 复用 startNew()，先使旧生成及历史读取轮次失效，再读取目标会话。历史读取结果须通过 runId、authRound 和取消状态校验，完整读取成功后统一恢复消息与会话键。

#### 2.2.3 流式模块职责

| 模块 | 职责 |
|---|---|
| `src/api/stream/utf8Decoder.ts` | 增量 UTF-8 解码 |
| `src/api/stream/chatSseParser.ts` | 完整 SSE 帧重组及 JSON 解析 |
| `src/api/stream/requestSse.ts` | fetch 流读取、HTTP 错误、超时与取消 |
| `src/api/stream/chatStreamProtocol.ts` | 事件顺序、载荷及完成态校验 |
| `src/auth/protectedRequest.ts` | 受保护流式请求及身份轮次隔离 |
| `src/api/chat.ts` | 流式对话业务 API 与显式样例兼容 |
| `src/composables/useChatSession.ts` | 正文增量更新、会话键、停止、重试及状态隔离 |
| `src/components/ChatWindow.vue` | 对话交互、输入恢复与重试入口 |


#### 2.2.4 回复策略与建议问题交互（#132）

前端不负责回复意图判断，不根据标点、关键词或输入长度选择回复路径。
用户输入通过现有对话接口发送，服务端决定检索、通用回答或澄清。

回复状态独立保存：

| 前端字段 | 职责 |
|---|---|
| content | 完整正文 |
| references | 知识库引用 |
| answerBasis | 回答依据 |
| noRelevantInfo | 导师检索无相关资料状态 |
| suggestedReplies | 可选后续问题 |
| replySelectionMode | 单选或多选，默认 single |
| interestSuggestions | 兴趣画像候选 |

JSON、SSE 与历史恢复共用 `chatInteraction.ts` 归一化选项、选择模式及无结果状态；`replyMetadata.ts` 保留回复依据与引用的一致性校验。
空引用不自动推导资料不足状态。
显式回复依据与引用冲突时按协议异常处理。

- knowledge_base：正文及知识库引用。
- general：正文及通用建议（非知识库内容）标识。
- mixed：正文、知识库引用及混合回答标识。
- clarification：完整澄清正文及可选建议问题。
- no_relevant_info 为 true 时保留正文，并展示轻量资料不足状态。
- 旧固定提示作为正文时不重复展示；仅在无结果且正文为空时使用固定文案兜底。
- 旧回包缺少回复依据时，有引用降级为知识库回答，无引用保留普通正文。
- 通用及无结果回答提供导师库入口。
- 生成期间使用通用生成提示，不预设一定执行检索。

建议问题与 #130 对话引导统一采用 `ChatReplyOptions.vue`，默认单选并支持显式多选（详见 §2.10）：

1. 用户选中建议问题。
2. 选中操作不发送请求。
3. 点击确定后作为普通用户消息发送。
4. 加载期间禁用选项及确定按钮。
5. 请求失败沿用普通消息重试流程。
6. 仅当前最后一条已完成助手消息可确认发送，旧建议保留展示但不可操作。
7. 历史恢复、切换会话和账号变化不得沿用旧选择状态。

建议问题确认与兴趣画像候选确认是独立功能，
前者发送普通对话消息，后者沿用现有兴趣保存接口。

历史恢复兼容可选 `answer_basis`、`suggested_replies`、`reply_selection_mode` 和 `no_relevant_info` 字段。
缺失字段不影响正文、引用和会话标识恢复。
#132 的既有行为仍兼容旧接口；#130 的完整引导字段持久化及真实联合验收依赖 #128、#129。本前端分支不修改数据库。

服务失败使用现有错误与重试状态，不与资料不足混淆。
保留 SSE 取消、停止、引用安全校验及请求隔离机制。

上述产品边界扩展及正式 API 契约仍需组内评审确认。


### 2.3 提交页行为

- 字段与 `api.md` §1.4 一致：`name`、`title`、`college`、`major`、`research_directions`、`topics`、`description`、`homepage_url`、`papers`、`tags`、`source_url`；
- `research_directions` 用受控词表下拉多选；`tags` 自由输入；
- 成功后展示“已提交，等待审核”和返回的 `id`；不跳转到公开详情（因为还是 pending）；
- 明确提示“提交不等于发布；审核通过后才公开”；
- 链接导入首版为“粘贴来源链接 + 人工整理”，不做网页解析。

### 2.4 登录页行为（P3-F1）

> 行为唯一权威为 `docs/spec/phase3/auth_contract.md` §5.1–5.3，本节只列实现锚点，不复制其规则。

- 邮箱规范化仅接受 `@stu.pku.edu.cn` / `@pku.edu.cn`（前端前置校验严于后端，服务端为权威）；验证码为 6 位数字文本输入，保留前导零；
- 发送/登录互斥防重复；成功文案与冷却秒数均取服务端响应（`data.retry_after_seconds`）；失败响应绝不显示为发送成功；
- 修改邮箱清空验证码、提示与冷却，并取消旧请求；迟到响应按请求序号丢弃；冷却状态不本地持久化，"刷新绕过服务端冷却"由服务端限流保证；
- 回跳使用统一解析器 `src/auth/returnTo.ts`（白名单 `/`、`/submit`、`/interests`、`/admin/review`、`/compare`、`/my-submissions`、合法 `/my-submissions/:id`、`/mentors`、合法 `/mentors/:id`，查询键白名单重建），不另写回跳算法；
- 登录成功仅当响应邮箱等于本次提交的规范化邮箱才导航，不匹配提示"先退出当前账号"；成功后不另调 `/me`（契约 §5.1 允许）；
- 样例模式（`npm run dev:sample`）明示固定验证码 246810，仅限离线样例与组件测试；真实请求失败不自动降级为样例。

- 登录动作经 `withAuthMutationLock` 串行（锁覆盖请求、邮箱核对与身份接管全程），等待锁期间用户修改邮箱可取消本次登录；
- 登录成功经服务端确认后 `publishAuthChange()` 通知同源其他标签页重新 `/me`；`logout_pending` 状态在表单入口与锁内双重拦截新登录。

### 2.5 登录态、路由守卫与 401 协调（P3-F2）

> 行为唯一权威仍为 `docs/spec/phase3/auth_contract.md` §5.1–5.3 与 U05–U07，本节只列实现锚点，不复制其规则。

- 统一状态机（`src/auth/useAuth.ts`，模块级共享、对外只读）：`initializing`（/me 未完成）/ `authenticated` / `guest`（明确无有效登录）/ `unavailable`（网络或服务故障，不伪装游客）/ `logout_pending`（退出未确认）；身份轮次 `authRound` 标识每一轮身份，旧轮次的成功、401、403、410 均不写入新账号状态。
- 路由守卫（`src/router/authGuard.ts`，`router/index.ts` 注册全局 `beforeEach`）：`/`、`/submit`、`/interests`、`/compare` 和 `/my-submissions` 标 `meta.requiresAuth`；受保护页先 `await` 初始化再分流——已登录放行、游客 `replace /login?returnTo=当前路径`、不可用或退出未确认 `replace /auth-unavailable?returnTo=…`；公开页不等待初始化（后台触发 `/me`），公开页探测 401 不跳登录。
- 受保护请求（`src/auth/protectedRequest.ts`）：仅 `authenticated` 可发请求；仅“当前轮次的 HTTP 401”触发身份失效并合并为一次清理/导航；旧账号迟到的成功响应抛 AbortError；403 只提示不跳登录；410 保留对话失效语义、不清除有效登录态；登录/退出/发码//me 不走该封装。
- 退出（`useAuth.logoutAuth`）：服务端确认才进入 `guest`；失败保持 `logout_pending`、清理页面账号数据并允许重试，绝不假称成功；退出/失效/换号均调用 `useChatSession().startNew()`，受保护页组件以含 `authRound` 的路由 key 重建，旧账号聊天与未提交草稿随组件销毁丢弃。
- 临时故障（503/断网）期间：已登录用户的受保护页面实例与草稿保留，页面以 `inert`+`aria-hidden` 锁定并提示“身份服务暂时无法确认”，恢复后重验证为同一账号即解锁（`useAuthNavigation.ts` + `App.vue`）。
- 跨标签页：`authMutationLock.ts` 用 Web Locks 对登录/退出等改 Cookie 操作同源串行（锁覆盖至响应处理完成；不支持时降级为实例内 Promise 队列）；`authSyncChannel.ts` 用 BroadcastChannel 只发事件类型（不含任何凭证/身份资料），接收方一律重新 `/me` 实测；窗口 `focus` 与 `visibilitychange` 亦触发重验证（`authSyncLifecycle.ts`）。
- 浏览器兼容范围：Web Locks 需 Chrome 69+ / Edge 79+ / Safari 15.4+ / Firefox 96+；BroadcastChannel 需 Chrome 54+ / Edge 79+ / Safari 15.4+ / Firefox 38+。不满足时自动降级（实例内队列 + focus/可见性兜底），协调语义与安全行为不变；课程演示与验收目标浏览器（Edge/Chrome 最新版）均满足。
- 样例模式：`sampleIdentity` 为模块级内存态，刷新即重置回游客（样例语义，页面可解释）；真实模式失败不自动降级为样例。
- 回跳：守卫、页面内导航、恢复页与顶栏登录入口全部复用 `src/auth/returnTo.ts`，不另写回跳算法。

### 2.6 兴趣管理与对话候选（P4-01）

- 顶栏账号区进入 `/interests`。页面以服务端 GET/PUT 回包为准，多选项复用提交页研究方向词表，已保存兴趣归账号所有。
- 可选的聊天候选字段见接口契约 §4.4。单条回复可打开候选面板，读取当前兴趣，预览勾选后的最终标签，再确认保存。候选仅随当前聊天保存在内存，忽略重复或词表外值。
- 管理页与确认面板共用 `useInterestProfile`、`api/interests.ts` 和 `protectedRequest`。组件卸载时取消正在等待的请求；账号变更时由原有守卫切换受保护页面实例。
- 离线样例的兴趣按模拟账号在内存中保存，刷新遵循样例登录态的重置规则。

### 2.7 管理员审核后台行为（P4-09）

- 路由与可见性：`/admin/review` 标记 `meta.requiresAuth: true` 并纳入 `src/auth/returnTo.ts` 白名单；不在普通学生侧栏或顶栏露出入口，通过地址直达访问；
- 双凭证与内存态（`src/auth/useAdminReviewToken.ts`）：页面进入后先校验内存中的 `X-Admin-Token`，未解锁时通过 `GET /api/review/pending` 验证；凭证仅保存在与 `authRound` 绑定的响应式内存中，绝不写入 `localStorage`、`sessionStorage`、Cookie 或 URL；刷新页面、手动锁定、退出登录、换号、401 失效及跨标签页退出均立即清零；
- 核验与自审拦截：桌面端左右双栏展示待审队列与导师详情（含研究方向、课题、简介、`source_url` / `homepage_url` / `papers` 外链、`review_records` 与 `embedding_status`）；前端识别 `created_by === 'user:' + user.id` 标注“本人提交”并禁用操作按钮；错误处理严格区分“本人限制 403”（不清空内存凭证）与“无审核权限 403”（清空并退回解锁面板）；
- 状态冲突与结果回执：`approve` / `reject` 请求体携带当前详情的 `expected_updated_at`（`reject` 同时校验 1–500 字理由）；收到 HTTP `409` 时在详情顶部提示冲突并自动重新拉取最新详情与队列，提示不随审核面板消失；`expected_updated_at` 版本比对已随 P4-07 / #99 落地，过期版本返回 409；审核完成后队列移除该条目，右侧保留最新回执（当 `approve` 返回 `embedding_status === 'failed'` 时显示显眼警示横幅）；
- 样例模式与配置前提：离线样例模式（`npm run dev:sample`）不伪造审核响应，页面明确提示不支持管理审核；真实联调需在后端 `.env` 配置非空 `ADMIN_TOKEN`（见 `backend/.env.example`）。

### 2.8 历史会话列表与恢复续聊（P4-11）

#### 2.8.1 接口及数据来源

历史读取遵循 api.md §3.1，复用 P4-10 已冻结契约。

| 接口 | 用途 |
|---|---|
| GET /api/chat/sessions | 本人有效会话列表 |
| GET /api/chat/sessions/{session_id} | 指定会话的完整历史消息 |
| POST /api/chat/stream | 使用恢复后的原会话键继续对话 |

历史读取接口不创建新会话、不续期、不触发 RAG、不修改消息。
真实模式不在浏览器中保存历史副本，也不自动降级为样例。

#### 2.8.2 侧栏列表行为

- 登录成功后读取本人有效会话。
- 采用服务端最近活动排序，每页 20 项，支持加载更多。
- 历史会话主标题优先使用服务端返回的 title。
- title 缺失、null 或非字符串时统一归一为空字符串。
- 无有效标题时显示“新对话 · 创建时间”，采用北京时间。
- last_message 保持最后一条消息预览语义，与标题分开显示；为空时显示“空对话”。
- 标题、预览及元数据均采用可收缩的单行省略布局。
- 不为补充标题额外请求历史详情。
- 显示最近活动时间、消息数量及当前会话选中状态。
- 提供加载、空列表、失败重试及手动刷新入口。
- 分页合并时按 session_id 去重。
- 生成结束、停止及部分异常状态变化后重新查询列表。
- 显式 sample 模式不伪造服务器历史。
- 重命名、删除、搜索及历史导出不在本期范围。

#### 2.8.2.1 会话标题规则（#131）

通过 src/utils/sessionTitle.ts 统一会话标题处理。

- 取首条有效用户提问，助手回答不参与标题计算。
- 连续空白归一为单个空格，移除首尾空白。
- 有效提问至少包含一个 Unicode 字母或数字。
- 跳过纯标点、纯空白及无有效文字的纯符号消息。
- 按 Unicode 码点截断至 30 字，超长追加省略号。
- 服务端已经截断的标题不重复执行原始问题有效性判断。
- 续聊、重试和历史恢复保持首问标题稳定。
- 不新增浏览器持久化存储，不改变请求隔离机制。

列表 title 契约见 `docs/spec/api.md` v1.12 §3.1.1；后端 #133 已实现，2026-12-09 完成真实联调。
侧栏导航分组与独立滚动属于 #131 第二部分。

#### 2.8.3 历史恢复与续聊

1. 用户选择目标会话。
2. 使旧生成轮次及历史读取轮次失效，取消相关请求。
3. 进入历史加载状态，禁用发送操作。
4. 通过详情接口按每页 100 条读取消息，直至取得首次读取确定的消息总数。
5. 校验会话键、分页元数据、消息顺序及当前身份轮次。
6. 完整读取成功后，将服务端消息转换为现有 ChatMessage 状态。
7. 恢复用户及助手正文、已保存引用、可选回复引导元数据和原 session_id；选中状态不持久化。
8. 后续发送请求继续携带该 session_id。

恢复后的消息使用既有 Markdown 渲染器及引用卡片组件。
历史接口未返回的生成状态及兴趣候选不自行构造。旧历史的引导选项、模式及无结果标志分别归一为空数组、single、false。

#### 2.8.4 状态及错误处理

| 状态 | 界面行为 |
|---|---|
| 历史列表加载 | 显示加载提示 |
| 历史列表为空 | 显示暂无历史对话 |
| 历史列表失败 | 提供重新读取入口 |
| 历史详情加载 | 禁用发送，允许切换其他会话 |
| 历史详情成功 | 恢复完整正文及引用，允许续聊 |
| 历史详情暂时失败 | 保留目标会话键，提供读取重试 |
| 历史详情 403 | 提示无权访问，不恢复旧消息 |
| 历史详情 410 | 提示会话失效，不重试无效会话 |
| 续聊 410 | 清除失效会话键及此前历史，仅保留失败当前轮次 |

历史读取加载态与流式生成加载态独立，读取历史时不显示停止生成按钮。
401 沿用统一认证失效协调，不由历史模块自行跳转登录页。

#### 2.8.5 请求隔离

- 详情读取复用 useChatSession 的 runId，使用独立 AbortController 取消历史请求。
- 列表读取使用 requestId、AbortController 与 authRound 校验。
- 连续切换以最后一次有效选择为准。
- 退出、换号及身份失效时清理旧账号列表与聊天消息。
- 旧请求迟到的成功、失败及完成回调均不得污染当前会话。
- 组件销毁时取消列表读取；身份变更时沿用认证层清理机制。
- 取消前端请求不等于撤销服务端已经提交的消息。

#### 2.8.6 模块职责

| 文件 | 职责 |
|---|---|
| src/api/chatHistory.ts | 历史列表、详情、分页读取及响应校验 |
| src/composables/useChatHistory.ts | 列表分页、加载、刷新、失败处理及账号隔离 |
| src/composables/useChatSession.ts | 历史恢复、原会话续聊及统一请求取消 |
| src/components/ChatSidebar.vue | 历史列表及选择交互 |
| src/components/ChatWindow.vue | 历史恢复入口、加载及错误反馈 |
| src/components/ChatComposer.vue | 历史恢复期间的独立输入禁用状态 |

### 2.9 侧栏布局与独立滚动（#131 第二部分）

- 侧栏 DOM 顺序固定为：新建对话（`.sidebar-top`）→ 历史对话（`.history`）→ 快捷导航（`.sidebar-nav`：导师探索、我的收藏）→ 账号信息（`.account`）。桌面端与移动端共用同一顺序。
- 历史区是唯一滚动容器：`flex: 1; min-height: 0; overflow-y: auto; overflow-x: hidden; overscroll-behavior-y: contain`。其余三块 `flex: 0 0 auto`，滚动历史不影响固定区域。
- 侧栏与各区块设 `min-width: 0`；长标题、长预览、账号名单行省略，侧栏保持 280px，窄屏下 `max-width: 100%`，不产生横向溢出。
- `@media (max-height: 480px)` 压缩新建区、导航与账号区间距；历史区保留 `min-height: 64px`，账号区仍贴侧栏底部。
- `@media (max-width: 860px)` 为抽屉布局：关闭态 `visibility: hidden`，移出键盘顺序；打开态恢复可见。打开时聚焦“新对话”按钮，关闭（含点击遮罩）时焦点回到菜单按钮，均使用 `preventScroll`；菜单按钮带 `aria-expanded`。
- 已知限制：未实现 Esc 关闭与焦点陷阱，抽屉打开时 Tab 仍可进入页面主体；更极端高度（低于 320px）未纳入断言。

### 2.10 对话引导与选项组件（P4-12-C / #130）

`ChatReplyOptions.vue` 只负责一组选项的选择和确认，不发送消息。调用方传入 `options`、`mode`（`single` 或 `multiple`）、`disabled`、`resetKey` 和可选的 `label`。`label` 作为 legend 显示，默认“请选择”，调用方应传一句短标签（如“你可以继续询问”），不要传整段回答。确认时按选项展示顺序发出已选文字；零选择时不能确定。单选提供“清空选择”。`disabled` 只禁止操作，不清空已选内容。选项内容、模式或 `resetKey` 变化时清空选择。组件使用 fieldset、legend 和原生单选/复选框，不放进会自动提交的表单。不同实例使用不同单选组名称。

选中项增加 `.is-selected` 视觉状态，原生单选、复选框及键盘行为保留。

#### 2.10.1 欢迎消息与确认提交

空会话且无历史加载或错误时展示本地欢迎消息，不计入服务端消息，不在确认前发送 chat 请求。固定三个起点分别为“还不知道自己喜欢什么”“已有感兴趣的方向，想找导师”“已有候选导师，想进一步了解”。用户仍可自由输入，包括“跳过这个问题”和“暂时不确定”。

三句选项文案也会作为首条用户消息发送；后端在无状态时同样按对应开场分支处理，保证本地欢迎页与后端引导状态一致。

单选确认发送选项原文；多选按展示顺序拼接为 `我选择：选项一；选项二`。确认发送保留独立输入草稿。`useChatSession.send(rawText, { onAccepted })` 在通过入口检查、追加消息并同步取得生成锁之后、首次异步请求之前通知调用方一次。被拒绝的发送不触发回调；被接受的发送重置选择，网络失败沿用普通消息重试，不恢复已确认的选择。手工输入被接受时同样清空选择，保留原有草稿失败恢复机制。

#### 2.10.2 协议、历史及隔离

- JSON、SSE 成功完成事件、历史消息及显式 sample 复用引导字段；旧接口缺字段时按空数组、single、false 处理。
- 缺失模式按 single；非法模式停用整组选项。数组含非字符串或空白项时停用整组选项；合法字符串去首尾空白、按首次出现顺序去重，不限制合法选项为 2–4 项。
- 空引用不等同于无结果；`no_relevant_info` 与 `answer_basis`、引用、正文分别处理，既有协议完整性与引用安全校验保留。
- 成功完成的助手消息保留选项展示，只有最后一条成功助手消息且没有生成或历史加载/错误时可确认；生成失败、停止或最后一条为用户消息时旧组选项不可操作。
- 历史详情完整分页读取后恢复，重新打开时没有预选项；新建、切换、退出和换号沿用 `runId`、`AbortController`、`authRound` 隔离旧消息及选项。
- 普通引导确认只发送聊天消息，不直接写入长期兴趣。兴趣候选仍走独立确认及保存流程。收藏和对比继续使用已有 `/compare` 入口。

本节是前端实现记录，依照 #128 的待合并公共契约开发，不单方面升版冻结的 API、需求或验收标准；实际后端引导、持久化及数据库联合验证仍待依赖完成。

### 2.11 账号显示名修改（#147）

- 入口：`ChatSidebar.vue` 与 `ExploreSidebar.vue` 的底部账号区均挂载 `DisplayNameEditor.vue`；仅已登录时显示“修改显示名”按钮。
- 交互：弹窗展示当前显示名、输入框、规则提示、错误提示与保存中禁用状态；保存失败保留原显示名，校验失败不发送请求；支持取消、点击遮罩与 Esc 关闭。
- 校验：`auth/displayName.ts` 与后端同规则——先拒绝控制字符/换行，再去掉首尾空白，按 Unicode 码点长度 1–20，允许中英文（拉丁字母与汉字）、数字、空格与常用标点；界面只用文本插值，不使用 `v-html`。
- 请求：`api/account.ts` 的 `updateDisplayName` 经 `protectedRequest` 发 `PATCH /api/me`，请求体仅 `{display_name}`；401 沿用既有认证失效处理，400/403/422/503 直接展示服务端 `message`。
- 状态：成功后以 `useAuth.applyDisplayNameUpdate(updated, round)` 在 `authRound` 未变化且账号一致时合并 `identity.user.display_name`，保留 `expires_at`、聊天与草稿；不新增第二份昵称存储；所有 `useAccountDisplay` 消费方与顶栏随即刷新，无需重新登录或刷新页面；跨标签页只广播事件让其他标签重新 `/me`。
- 范围：只改显示名，不改邮箱、密码、头像、账号注销、登录方式、对话标题，也不在审核/提交历史保存名字快照；未修改用户继续使用默认“北大用户XXXX”。
- 样例模式：`api/sample.ts` 实现同一 `PATCH /api/me`（含 401/422/400 与同名校验），并在样例会话内保留修改后的显示名。
- 测试：`tests/unit/display-name.spec.ts`（校验）、`account-api.spec.ts`（请求封装）、`auth-state.spec.ts`（状态合并与旧轮次隔离）、`display-name-editor.spec.ts`（入口、校验、保存中禁用、失败提示与即时刷新）、`sample-auth.spec.ts`（样例接口）。

## 3. 目录结构

```text
frontend/
├── src/
│   ├── api/          # 接口封装（对齐 docs/spec/api.md，含 account.ts 账号显示名、review.ts 审核接口、stream/ 流式解析与协议）
│   ├── auth/         # 统一认证层：useAuth.ts 状态机与轮次、useAdminReviewToken.ts 管理员内存凭证、index.ts 四接口调用、email.ts 规范化/掩码、displayName.ts 显示名校验、returnTo.ts 统一回跳、protectedRequest.ts 受保护请求、authMutationLock.ts/authSyncChannel.ts/authSyncLifecycle.ts 跨标签协调、useAuthNavigation.ts 导航
│   ├── views/        # ChatView、HelloView、SubmitView、AdminReviewView、LoginView、AuthUnavailableView 等
│   ├── components/   # ChatWindow、ChatMessage、ChatComposer、ChatReplyOptions、DisplayNameEditor 等
│   ├── router/       # 路由（index.ts 注册全局守卫；authGuard.ts 守卫判断）
│   ├── stores/       # Pinia 状态（本期可先不引入复杂 store）
│   └── App.vue
├── mentors/          # 现有导师库/详情页（暂不迁移）
├── package.json
└── vite.config.ts
```

> 目录现状（2026-10-30）：导师库与详情页仍在 `frontend/mentors/`，由 `src/router/index.ts` 跨目录引入；提交页新增在 `src/views/SubmitView.vue`（或 `src/views/submit/`）。本期不强制迁移，迭代一再统一到 `src/views`、`src/components`。

## 4. 接口与状态约定

- 普通 JSON 接口与 SSE 开流前错误按统一信封解析；SSE 正常响应按 P4-03 事件契约处理；`code !== 0` 时把 `message` 展示给用户；
- 公开列表/详情只接受 `approved`；前端不自行过滤状态；
- 不在浏览器持久化对话消息；服务端是历史数据唯一权威来源。P4-10 提供历史读取接口，P4-11 实现侧栏列表及完整消息恢复；
- 审核页 `/admin/review` 受保护（`meta.requiresAuth`），需在登录态基础上额外在页面内存持有 `X-Admin-Token`；
- `/compare` 与 `/my-submissions` 受保护；收藏写入和重提走 `protectedRequest`，对比人选只留在页面状态；
- `/login` 与 `/auth-unavailable` 为公开路由；`/`、`/submit`、`/interests`、`/compare`、`/my-submissions` 与 `/admin/review` 受保护（`meta.requiresAuth`），全局守卫见 §2.5；认证请求携带同源 `credentials`；
- `ApiError` 携带可选 `data`（保留 `data.retry_after_seconds`）；公共 `request.ts` 只做传输/解析/超时/取消，不导入路由、不跳页、不维护 auth 状态；
- 受保护 JSON 请求经 `protectedRequest`，受保护 SSE 请求经 `protectedStreamRequest`（仅 `authenticated` 可发、当前轮次 401 协调、旧轮次响应隔离）；chat POST 与 mentors POST 受保护，GET 导师保持公开；
- 账号显示名修改经 `protectedRequest` 发 `PATCH /api/me`，成功后只合并共享认证状态的 `display_name`（§2.11），不新增昵称存储；
- 退出/失效/换号清理对话与草稿；403 只提示不跳登录、410 保留对话失效语义且不清有效登录态（§2.5）；

## 5. 测试

- `npm run type-check` 必须通过；
- `npm run test`（vitest，含 auth 系列 spec 与 `tests/unit/admin-review.spec.ts`）与 `npm run test:e2e`（playwright，含 `tests/login.spec.ts` 与 `tests/admin-review.spec.ts`）为回归基线，改动后全量通过；既有业务 e2e 需可用后端基座（A9 遗留，第三阶段验收期补齐，见分支合并记录 §4 L1）；
- 手工验收：对话单轮/多轮、无结果、410 重开、导师库筛选、详情 404、提交成功/字段错误/429、登录页发送/登录/冷却/失败恢复/回跳；登录后守卫直达、游客导登录带合法 returnTo、退出与重试、换号清理、双标签同步（验收期人工）。

### 5.1 P4-04 流式专项验证

- 单元测试覆盖 UTF-8 分片、SSE 帧解析、协议状态机、HTTP 与流内异常、完成态、停止、重试及旧请求隔离。
- 浏览器测试覆盖完成前增量 Markdown、最终引用、停止后保留草稿、失败重试、新建会话及换号清理。
- 既有 Markdown 安全性、多轮会话、引用跳转、兴趣候选和超时测试继续保留。
- 模拟认证与可控 ReadableStream 测试仅验证前端行为，不替代真实 HTTP、数据库、模型及部署环境联调。
- 实际运行结果与待验证事项另见第四阶段 P4-04 过程记录。

### 5.2 P4-11 历史会话专项验证

- 历史 API 单元测试覆盖分页、空历史、异常响应及取消。
- 会话恢复单元测试覆盖正文、引用、原会话键、403、410、重试和迟到响应。
- 列表状态单元测试覆盖分页、刷新、空列表、失败及身份隔离。
- Playwright 覆盖刷新后恢复、续聊、引用、连续切换、生成中切换、换号和分页。
- 测试环境为非历史专项用例提供空历史列表 fixture，避免请求未启动的真实后端。
- 模拟接口验证与真实数据库联调分别记录。
- 运行证据见 docs/process/phase4/2026-11-29-p4-11-history-evidence.md。
- 真实 SSE 续聊与联合复验已于 2026-12-02 完成：真后端 18/18、真浏览器 9/9；记录见 `docs/process/phase4/2026-12-02-p4-11-review-and-joint-verification.md`。

### 5.3 #131 会话标题专项验证

- 新增标题规则、会话集成及历史接口兼容单元测试。
- 浏览器测试覆盖相同末条回复、旧接口降级、长文本收缩、续聊及刷新恢复。
- 检查列表加载不产生额外的逐会话详情请求。
- 新增 32 项单元测试及 5 项浏览器测试。
- 模拟接口验证不替代真实后端标题字段及批量查询联合验收。

### 5.4 #131 侧栏布局专项验证

- Playwright 新增 6 例：320×640、768×600、1280×800、320×360 四档检查侧栏子元素顺序、历史区独立滚动、无横向溢出、固定区贴底及“加载更多”；320/1280 两档检查 Tab 顺序、抽屉打开/关闭、焦点恢复与导航跳转。
- 反向验证三组：改坏历史区 flex、把导航组移回历史区、去掉窄屏 `visibility`，对应用例均按预期变红。
- 使用真实后端与 21 条历史会话复核：桌面端顺序与省略正常，列表加载不产生逐会话详情请求；移动端打开聚焦“新对话”、关闭回焦菜单按钮。
- 运行证据见 `docs/process/phase4/2026-12-08-issue131-layout-evidence.md`；评审与联合验证见 `docs/process/phase4/2026-12-09-issue131-sidebar-review.md`。

### 5.5 #132 回复策略前端专项验证

- 新增 69 项单元测试及 16 项浏览器测试。
- 覆盖 JSON/SSE 回复字段一致性、旧协议兼容及异常组合处理。
- 覆盖无结果正文保留、通用与混合回答、澄清回复及历史恢复。
- 覆盖建议问题单选确认、生成期间禁用、失败重试及原会话续聊。
- 覆盖纯标点、短输入及方向修正的前端请求传递。
- 覆盖导师库跳转及 320px、1280px 键盘交互。
- 全量单元测试 316/316，集中浏览器回归 41/41。
- 模拟回包不代表真实模型意图判断和回复相关性已经验收。

详细记录见 docs/process/phase4/2026-12-08-issue132-frontend-evidence.md。

### 5.6 #130 对话引导前端专项验证

- 单元测试覆盖归一化、JSON/SSE 一致性、发送接受信号、同步锁、历史恢复、失败重试及显式 sample。
- 浏览器测试新增 13 项引导用例及 5 项历史专项用例，覆盖三个欢迎起点、单多选确认、草稿、自由输入、异常字段、无结果状态、三页历史及迟到响应隔离。
- 320/768/1280px 验证无横向溢出，保留 #131/#132 键盘、侧栏和建议问题回归。
- 2026-12-15：类型检查及构建通过；全量单元测试 422/422；集中浏览器回归 70/70；公共页面超时用例 1/1。上述为本地前端验证，不代表全部 E2E 或真实数据库验收。
- 证据见 `docs/process/phase4/2026-12-15-issue130-frontend-evidence.md`。

## 6. UI 视觉约定

- 参考 Figma：`https://www.figma.com/design/QocfcNwAt5nUiUHsVQITWw/简洁`（首页、AI 对话、导师库、导师详情、出处卡片；**提交页/审核页尚未出稿**）。提交页本期先按 §2.3 的字段—状态说明实现，视觉稿后补；审核页本期不做。
- 使用统一字体栈：Inter、PingFang SC、Microsoft YaHei、system-ui、sans-serif。
- 背景 `#F7F8FA`，主文字 `#20242A`，次级文字 `#6B7280`，主色 `#94070A`，悬停 `#B44A4D`，浅红选中 `#FAEEEE`，浅蓝背景 `#EEF3F7`，边框 `#E2E6EA`。
- 正文 14px / 1.6，导航 14px，小字 12px，页面标题 28px / 600，章节标题 18px / 600，卡片标题 16px / 600，按钮 14px / 500。
- 提交页沿用同一风格：单列表单、分组标题、必填星号、错误信息在字段下方；不做花哨动效。
- 不因参考页面增加筛选、登录等范围外功能。
