# 前端架构说明

> 版本：v0.5（2026-11-18：P3-F1 登录页补登——§2 页面表与新增 §2.4 登录页行为、§2.1 状态表加 `/login`、§3 目录增 `src/auth`、§4 接口约定更新；登录态/路由守卫/401 协调属 P3-F2，随其交付补登。升版记录：`docs/process/phase3/2026-11-18-frontend-arch-v0.5-f1-login.md`）
> 版本：v0.4（2026-10-30：按第二阶段执行基线更新——提交页做、审核页不做、统一 JSON、会话键后端签发；补页面—接口—状态表；提交页先按 §2.3 字段—状态说明实现，视觉稿后补）
> 依据：`docs/spec/api.md` v1.4、`docs/process/phase2/2026-10-30-decisions.md`、`docs/spec/phase3/auth_contract.md` §5（登录页行为唯一权威，本文不复制其规则）。
> 范围：本期（11/12 前）只覆盖 AI 对话、导师库、导师详情、提交页；审核页、登录页、收藏对比不在本期。

## 1. 技术选型

- 框架：Vue 3 + Vite + TypeScript
- 路由 / 状态管理：Vue Router / Pinia
- UI 组件库：Element Plus
- HTTP 请求：**fetch**（沿用现有 `frontend/src/api/*`；不再引 axios）
- 数据格式：JSON 信封；**不做 SSE 流式**

## 2. 页面与交互范围

| 页面 | 路由 | 本期 | 功能 |
|---|---|---|---|
| 首页 / AI 对话 | `/` | 做 | 消息列表、输入、加载态、出处卡片、无结果提示、错误提示 |
| 导师库浏览 | `/mentors` | 做 | 列表 + 学院/方向/标签筛选 + 分页 |
| 导师详情 | `/mentors/:id` | 做 | 标签、课题、主页与论文链接 |
| 提交条目 | `/submit` | 做 | 手动录入/粘贴来源链接、必填校验、提交后显示待审状态 |
| 管理审核 | `/admin/review` | **不做页面** | 审核只做 API，用脚本/curl 演示 |
| 收藏与对比 | `/compare` | 迭代二 | 收藏列表、并排对比 2–3 位导师 |
| 登录/注册 | `/login` | 做（P3-F1 页面） | 北大邮箱验证码登录：发送验证码、6 位码登录、冷却倒计时、安全回跳；登录态与路由守卫 P3-F2 待补 |
| 课程 demo | `/test/hello` | 保留 | 第一阶段要求 |

### 2.1 页面—接口—状态表

| 页面 | 主要接口 | 加载态 | 空态 | 错误态 |
|---|---|---|---|---|
| `/` 对话 | `POST /api/chat` | 等待回答时显示“正在检索知识库…”；禁用重复发送 | 无消息时显示引导问题 | 400 输入超长、410 会话失效、429 频控、500 服务异常；410 自动开新会话 |
| `/mentors` | `GET /api/mentors` | 列表 skeleton | 无匹配显示“没有符合条件的导师” | 网络错误/500 显示重试 |
| `/mentors/:id` | `GET /api/mentors/{id}` | 详情 skeleton | — | 404 显示“条目不存在或未公开” |
| `/submit` | `POST /api/mentors` | 提交中禁用按钮 | — | 400 字段错误逐项提示；429 提示稍后再试；503 提示服务不可用 |
| `/login` | `POST /api/auth/email-code`、`POST /api/auth/login` | 发送中/验证中禁用按钮，冷却倒计时 | — | 400 邮箱/码格式与码错误（直显后端文案）；429 限流进入冷却（秒数取 `data.retry_after_seconds`）；503 含"已受理但发送失败"按等待秒数冷却 |

### 2.2 对话页行为

- 首次进入不传 `session_id`；后端返回后存在内存（Pinia/组件状态），后续请求回传；
- 刷新页面即新会话；**不把消息历史写入 localStorage**；
- 回答下方展示 `references`：导师名 + `snippet` + `reason`，点击跳 `/mentors/{id}`；
- `no_relevant_info=true` 时显示“知识库中暂无相关信息”，不展示伪造引用；
- 本期不做流式打字效果，整段返回后渲染；
- 错误提示直接使用后端信封的 `message`。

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
- 回跳使用统一解析器 `src/auth/returnTo.ts`（白名单 `/`、`/submit`、`/mentors`、合法 `/mentors/:id`，查询键白名单重建），P3-F2 复用该实现，不另写回跳算法；
- 登录成功仅当响应邮箱等于本次提交的规范化邮箱才导航，不匹配提示"先退出当前账号"；成功后不另调 `/me`（契约 §5.1 允许）；
- 样例模式（`npm run dev:sample`）明示固定验证码 246810，仅限离线样例与组件测试；真实请求失败不自动降级为样例。

## 3. 目录结构

```text
frontend/
├── src/
│   ├── api/          # 接口封装（对齐 docs/spec/api.md）
│   ├── auth/         # 认证调用入口：email.ts 邮箱规范化/掩码、index.ts 发送与登录、returnTo.ts 统一回跳解析器（身份状态/守卫归 P3-F2，同模块扩展）
│   ├── views/        # ChatView、HelloView、SubmitView 等
│   ├── components/   # ChatWindow、ChatMessage、ChatComposer 等
│   ├── router/       # 路由
│   ├── stores/       # Pinia 状态（本期可先不引入复杂 store）
│   └── App.vue
├── mentors/          # 现有导师库/详情页（暂不迁移）
├── package.json
└── vite.config.ts
```

> 目录现状（2026-10-30）：导师库与详情页仍在 `frontend/mentors/`，由 `src/router/index.ts` 跨目录引入；提交页新增在 `src/views/SubmitView.vue`（或 `src/views/submit/`）。本期不强制迁移，迭代一再统一到 `src/views`、`src/components`。

## 4. 接口与状态约定

- 所有接口按 `docs/spec/api.md` v1.2 的统一信封解析；`code !== 0` 时把 `message` 展示给用户；
- 公开列表/详情只接受 `approved`；前端不自行过滤状态；
- 不在前端保存对话历史；只保留当前页面内存态；
- 审核页不实现，前端路由不注册 `/admin/review`；
- 收藏/对比不实现，`/compare` 不注册；
- `/login` 已注册为公开路由（P3-F1，无守卫；路由守卫/401 协调随 P3-F2 补）；认证请求携带同源 `credentials`；
- `ApiError` 携带可选 `data`（保留 `data.retry_after_seconds`）；公共 `request.ts` 只做传输/解析/超时/取消，不导入路由、不跳页、不维护 auth 状态。

## 5. 测试

- `npm run type-check` 必须通过；
- `npm run test`（vitest，含 `tests/unit/auth.spec.ts`）与 `npm run test:e2e`（playwright，含 `tests/login.spec.ts`）为回归基线，改动后全量通过；
- 手工验收：对话单轮/多轮、无结果、410 重开、导师库筛选、详情 404、提交成功/字段错误/429、登录页发送/登录/冷却/失败恢复/回跳。

## 6. UI 视觉约定

- 参考 Figma：`https://www.figma.com/design/QocfcNwAt5nUiUHsVQITWw/简洁`（首页、AI 对话、导师库、导师详情、出处卡片；**提交页/审核页尚未出稿**）。提交页本期先按 §2.3 的字段—状态说明实现，视觉稿后补；审核页本期不做。
- 使用统一字体栈：Inter、PingFang SC、Microsoft YaHei、system-ui、sans-serif。
- 背景 `#F7F8FA`，主文字 `#20242A`，次级文字 `#6B7280`，主色 `#94070A`，悬停 `#B44A4D`，浅红选中 `#FAEEEE`，浅蓝背景 `#EEF3F7`，边框 `#E2E6EA`。
- 正文 14px / 1.6，导航 14px，小字 12px，页面标题 28px / 600，章节标题 18px / 600，卡片标题 16px / 600，按钮 14px / 500。
- 提交页沿用同一风格：单列表单、分组标题、必填星号、错误信息在字段下方；不做花哨动效。
- 不因参考页面增加筛选、登录等范围外功能。
