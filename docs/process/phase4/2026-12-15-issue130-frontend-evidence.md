# Issue #130 对话引导前端验证记录

- 日期：2026-12-15
- 负责人：Sirui-2006
- 分支：feature/chat-guidance-frontend
- 合并基线：d1a5e04
- 状态：前端实现与本地模拟接口验证完成，待评审及联合验收

## 1. 实现与验证范围

基于 PR #137 选项组件完成欢迎引导、单多选确认、发送接受信号、草稿隔离、历史恢复、选中状态及 #132 建议问题 UI 统一。兼容 JSON、SSE、显式 sample 和旧历史；保持兴趣候选独立确认及收藏对比入口。

## 2. 专项场景

| 场景 | 结果 |
|---|---|
| 三个欢迎起点，选中不发请求、确定后发送 | PASS |
| 单选与多选、展示顺序、草稿、320/768/1280px 布局 | PASS |
| 跳过问题、暂时不确定及选择重置 | PASS |
| 已接受选项请求失败后重试原文 | PASS |
| 1 项与 5 项合法选项、异常字段、探索与无结果区分 | PASS |
| 202 条历史消息跨三页恢复并续聊 | PASS |
| 历史末尾为用户时旧选项禁用 | PASS |
| 迟到历史、迟到 SSE、账号切换隔离 | PASS |
| #131/#132 历史、键盘与回复策略回归 | PASS |
| 兴趣候选确认、取消、保存失败及 ETag 冲突 | PASS |

## 3. 本地测试结果

| 项目 | 结果 |
|---|---|
| TypeScript 类型检查 | PASS |
| Vite 生产构建 | PASS |
| Vitest 文件 | 38/38 |
| Vitest 用例 | 422/422 |
| 集中 Playwright 回归 | 70/70 |
| 公共页面超时重试 | 1/1 |

70 项中包含 13 项引导专项、5 项历史专项及 52 项既有回归，不重复计数。浏览器使用 Chrome（PW_CHANNEL=chrome）。单元测试中 favorites-submissions 有一条 `/my-submissions` 路由匹配警告，用例仍通过；未在本任务范围内修改该测试。

## 4. 响应式截图

截图由本地 Playwright 使用模拟接口生成，不是真实数据库或真实模型运行证据。

### 320px

![欢迎引导 320px](evidence/2026-12-15-issue130-chat-guidance/welcome-320.png)

![多选引导 320px](evidence/2026-12-15-issue130-chat-guidance/multiple-320.png)

### 768px

![欢迎引导 768px](evidence/2026-12-15-issue130-chat-guidance/welcome-768.png)

![多选引导 768px](evidence/2026-12-15-issue130-chat-guidance/multiple-768.png)

### 1280px

![欢迎引导 1280px](evidence/2026-12-15-issue130-chat-guidance/welcome-1280.png)

![多选引导 1280px](evidence/2026-12-15-issue130-chat-guidance/multiple-1280.png)

## 5. 复跑命令

在 frontend 目录执行：

```powershell
npm run type-check
npm test
npm run build
$env:PW_CHANNEL = "chrome"
npm run test:e2e -- tests/chat-guidance.spec.ts tests/chat-history.spec.ts tests/chat-markdown.spec.ts tests/chat-multiturn.spec.ts tests/chat-streaming.spec.ts tests/interests.spec.ts tests/favorites.spec.ts tests/chat-reply-strategy.spec.ts
npm run test:e2e -- tests/ui-public-api.spec.ts
```

## 6. 待联合验收

- #128 的正式公共契约及持久化，#129 的真实引导策略与回包。
- 真实 JSON/SSE/历史字段一致性，数据库落库及刷新恢复。
- 真实模型的引导问题相关性、跳过/不确定处理、导师匹配及兴趣独立确认。
- 依赖合并后重新同步 main、核对实际回包并复跑测试。

不修改 2026-12-14 冻结验收标准及证据。当前结论仅覆盖已运行的前端测试范围。

## 7. 联合验收补记（2026-12-21，后端 #149 合并后）

- 本地真实后端（main 含 #149 + 本 PR 前端，独立测试库、无真实 LLM/Mock 降级）联调发现：欢迎页本地选项直接作为首条消息发送时，后端无状态不识别三句选项文案，会走普通决策返回无结果（与先发「你好」再选选项不同）。
- 修复：`backend/app/services/chat_guidance.py` 在无状态时识别 `OPENING_OPTIONS` 三句并分派对应开场分支（放在推荐短路之前）；`backend/tests/test_chat_guidance.py` 新增 `test_welcome_option_texts_trigger_branches_without_state`。
- 复测：后端全量 **291 passed**；前端 Vitest 422/422、type-check/build 通过；集中 Playwright 70/70；真实后端 + 前端 UI 冒烟：欢迎页三个选项均进入对应分支，「你好」开场路径、JSON/SSE/历史字段与库内 `interaction` 正常。
- 边界：本次为无真实 LLM 的本地联调；真实模型引导质量仍待部署环境确认。
