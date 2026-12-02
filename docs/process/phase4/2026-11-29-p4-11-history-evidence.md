# P4-11 对话侧栏历史列表与恢复续聊验证记录

> 日期：2026-11-29
> 对应任务：P4-11 / Issue #106
> 性质：开发过程及验证证据
> 状态：前端实现完成，待评审及联合验收

## 1. 任务范围

实现本人有效历史会话列表、历史详情读取、正文与引用恢复、
原会话续聊、过期及失败反馈、会话和账号隔离。

重命名、删除、搜索及导出留后续迭代。

## 2. 开发基线

- 开发分支：feature/p4-11-chat-history
- 功能实现提交：d2936cb
- P4-04 依赖基线：6139ace（PR #120）
- main 历史接口基线：de065e9
- P4-10：Issue #97 / PR #109
- 接口依据：docs/spec/api.md v1.6 §3.1

本次功能提交涉及 17 个文件，全部为前端实现及测试。
未修改后端业务代码、数据库模型及接口契约。

## 3. 实现说明

### 3.1 历史列表

使用 GET /api/chat/sessions 读取服务器历史，
每页 20 项，支持加载更多、刷新及失败重试。

列表展示最后一条消息摘要、最近活动时间及消息数量。
身份变化时立即清理旧账号列表。

### 3.2 历史恢复

使用 GET /api/chat/sessions/{session_id}
分页读取完整历史，每页 100 条。

恢复正文、消息角色、已保存引用和原 session_id。
不将历史消息持久化到浏览器。

全部历史读取成功后统一更新聊天状态，
读取期间禁止发送，避免使用错误的会话键。

### 3.3 续聊及请求隔离

复用 P4-04 的 SSE 发送、取消及会话轮次机制。
历史恢复后，发送请求继续携带原 session_id。

通过 AbortController、runId、requestId、authRound
隔离会话切换、列表刷新、身份变更及迟到响应。

403 和 410 提供明确反馈。
续聊遇到 410 时清理失效会话键及此前历史。

## 4. 自动化验证

### 4.1 单元测试

| 测试文件 | 结果 |
|---|---|
| chat-history-api.spec.ts | 8/8 |
| chat-history-session.spec.ts | 11/11 |
| chat-history-list-api.spec.ts | 6/6 |
| chat-history-list.spec.ts | 9/9 |
| P4-11 新增单元测试 | 34/34 |
| 全量单元测试 | 237/237 |

全量测试涉及 31 个测试文件。
新增用例已包含在全量测试结果中，不重复累计。

### 4.2 浏览器专项测试

| 场景 | 结果 |
|---|---|
| 空历史列表 | PASS |
| 历史列表失败与重试 | PASS |
| 刷新后恢复正文、Markdown、引用及原会话续聊 | PASS |
| 历史详情失败与重试 | PASS |
| 历史详情过期 410 | PASS |
| 历史详情无权限 403 | PASS |
| 连续切换及迟到响应 | PASS |
| 生成中切换历史及取消旧流 | PASS |
| 换号清理旧列表、消息与草稿 | PASS |
| 历史列表分页 | PASS |

P4-11 专项浏览器测试：10/10。

### 4.3 集中浏览器回归

使用 Microsoft Edge 与 Playwright 执行以下六个测试文件：

- tests/chat-history.spec.ts
- tests/chat-streaming.spec.ts
- tests/chat-markdown.spec.ts
- tests/chat-multiturn.spec.ts
- tests/interests.spec.ts
- tests/ui-public-api.spec.ts

结果：25/25 通过。

补充空历史列表 fixture 后重新执行，
25 项全部通过，未再观察到历史列表 Vite 代理连接错误。

浏览器测试使用模拟认证、历史接口与 SSE 响应，
不代表真实后端模型生成及数据库落库已经通过验证。

### 4.4 静态检查与生产构建

| 检查 | 结果 |
|---|---|
| npm run type-check | PASS |
| npm run build | PASS |
| git diff --cached --check | PASS |

生产构建成功生成 Vite 产物。
Windows LF/CRLF 转换提示不属于 diff 检查失败。

## 5. 真实接口联调

### 5.1 环境

使用独立工作树 SE-project-p4-history-integration，
后端基于 main de065e9，前端基于 P4-11 开发分支。

- FastAPI / Uvicorn
- PostgreSQL 16 / pgvector
- Python 3.12.10
- 本地模拟模型环境
- Microsoft Edge / Vite

已取得数据库正常接受连接、Python 依赖检查通过、
两个历史读取路由存在及工作树干净的终端证据。

### 5.2 开发者手工验证

开发者反馈本地真实历史读取流程正常。

该轮使用既有 JSON 对话接口建立真实历史，
再通过 P4-11 前端读取和恢复。

当前记录尚未附完整 HTTP 响应及页面截图，
因此不将开发者反馈视为 Q1 独立验收证据。

真实双账号归属隔离的 HTTP 403 及列表结果，
仍需补充原始输出或由 Q1 独立复跑。

### 5.3 联合验收限制

P4-04 前端依赖 PR #120。
真实 SSE 生成依赖 P4-03 后端 PR #115。

此前真实 SSE 联调出现 DetachedInstanceError，
本任务不修改其他负责人负责的后端实现。

待依赖修复及合并后，复验以下完整链路：

1. 真实登录。
2. SSE 生成并保存回答及引用。
3. 刷新页面并从侧栏恢复历史。
4. 在原 session_id 中继续发送。
5. 再次读取历史并核对新增消息及引用。
6. 双账号归属隔离与会话过期。
7. 目标部署环境联合回归。

## 6. 复跑命令

在 frontend 目录执行：

    npm run type-check
    npm run test
    npm run build

Windows PowerShell 浏览器回归：

    $env:PW_CHANNEL = "msedge"
    npx.cmd playwright test tests/chat-history.spec.ts tests/chat-streaming.spec.ts tests/chat-markdown.spec.ts tests/chat-multiturn.spec.ts tests/interests.spec.ts tests/ui-public-api.spec.ts --reporter=list

## 7. 当前结论

P4-11 前端功能实现、专项单元测试、集中浏览器回归
及生产构建已完成，可进入代码评审。

正式合并、真实 SSE 联调、双账号原始证据补充
及 Q1 独立验收不在当前通过结论之内。

## 8. 2026-12-02 联合复验补记

P4-03、P4-04 均已合并进 main 后，本次在独立测试库上补做联合复验：

- 真后端 18/18：列表字段与排序、详情顺序与引用、读取不续期、403/410、105 条消息分页、列表分页、续聊沿用原会话键、双账号隔离。
- 真浏览器 9/9：刷新后打开历史、正文与引用恢复、引用跳转、原会话续聊、刷新后仍在、连续切换、换号清空、控制台无报错。
- 历史专项 E2E 10/10；对话相关 E2E 15/15；前端全量单测 33 文件 / 242 项；类型检查与构建通过。

第 7 节中“真实 SSE 联调、双账号原始证据不在结论内”的限制，已由本节覆盖；完整命令、证据与遗留事项见 `docs/process/phase4/2026-12-02-p4-11-review-and-joint-verification.md`。

2026-12-02
