# Issue #131 会话标题修复验证记录

- 日期：2026-12-07
- 关联任务：#131 / #125
- 负责人：Sirui-2006
- 分支：feature/issue-131-history-title
- 基线：63f1e7f
- 状态：前端第一部分实现完成，待评审及真实接口联合验证

## 1. 修复内容

原历史列表将 last_message 直接作为会话标题，
导致多个会话以相同兜底回复结束时难以区分。

本次统一首条有效用户消息标题规则，按 Unicode 码点截断至
30 字，跳过纯标点、纯空白及无有效文字的消息。

历史列表兼容可选 title 字段，标题与末条消息预览分离。
无标题时显示新对话及创建时间，不额外请求历史详情。

标题、预览及元数据采用单行省略与可收缩网格布局。

## 2. 新旧回包样例

以下为模拟测试字段样例，不作为真实 HTTP 响应证据。

新接口：

    {
      "title": "你是谁",
      "last_message": "知识库中暂无相关信息"
    }

旧接口：

    {
      "last_message": "知识库中暂无相关信息"
    }

旧回包缺少 title 时降级为新对话及创建时间。
null 与非字符串 title 使用相同降级方式。

## 3. 单元测试

| 项目 | 结果 |
|---|---|
| 原始测试基线 | 247/247 |
| 共享标题规则新增测试 | 21/21 |
| 当前会话标题新增测试 | 5/5 |
| 历史接口兼容新增测试 | 6/6 |
| 全量单元测试 | 279/279 |

全量测试涉及 35 个测试文件。

## 4. 浏览器测试

| 场景 | 结果 |
|---|---|
| 相同末条回复、不同会话标题 | PASS |
| 旧接口及异常字段降级 | PASS |
| 长标题与预览不撑开侧栏 | PASS |
| 恢复、续聊及刷新后标题稳定 | PASS |
| 跳过纯标点及纯 emoji 首问 | PASS |

标题专项：5/5。
历史专项回归：15/15。
集中浏览器回归：30/30。

前两项专项测试检查无额外详情请求。

## 5. 静态检查

TypeScript 类型检查、Vite 生产构建及 Git diff 检查通过。

未修改后端代码及数据库表结构。
原有 Vue Router 警告及 npm 高危依赖警告不在本次修复范围。

## 6. 复跑命令

    npm.cmd run type-check
    npm.cmd run test
    npm.cmd run build

    $env:PW_CHANNEL = "msedge"
    npx.cmd playwright test tests/chat-history.spec.ts --reporter=list

    npx.cmd playwright test tests/chat-history.spec.ts tests/chat-streaming.spec.ts tests/chat-markdown.spec.ts tests/chat-multiturn.spec.ts tests/interests.spec.ts tests/ui-public-api.spec.ts --reporter=list

## 7. 待完成事项

- 后端 title 字段及批量查询由协作负责人实现。
- 待真实接口联合验证首问规则与历史回包。
- 侧栏导航分组、独立滚动、三种宽度截图及键盘验证另行提交。

当前结论仅为前端标题修复及模拟接口验证通过，
不代表 #131 整体验收完成。
