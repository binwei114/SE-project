# Issue #132 前端回复策略验证记录

- 日期：2026-12-08
- 负责人：Sirui-2006
- 关联任务：#132 / #125
- 分支：feature/issue-132-reply-strategy-frontend
- 开发基线：63f1e7f
- 状态：前端实现与模拟接口验证完成，待评审及联合验收

## 1. 问题来源

试用反馈中出现无结果回复直接终止、短输入重复推荐等问题。

原有前端在 no_relevant_info 为 true 时清空助手正文，
并使用固定提示替代实际回答。

旧协议没有独立的回复依据及建议问题字段，
无法准确展示通用回答、混合回答与澄清回复。

## 2. 实现范围

- 扩展 JSON、SSE done 及历史消息可选协议字段。
- 新增统一回复元数据处理工具 replyMetadata.ts。
- 保留完整助手正文，独立保存引用、回复依据及资料不足状态。
- 兼容旧接口和旧历史消息。
- 新增通用建议及混合回答标识。
- 新增轻量资料不足提示及导师库入口。
- 新增建议问题单选与确认发送。
- 保留原有普通消息发送、停止、重试及账号隔离机制。
- 保留原有兴趣候选确认与保存行为。

本次不修改后端决策、检索、生成逻辑及数据库结构。

## 3. 协议验证

| answer_basis | no_relevant_info | references | 结果 |
|---|---|---|---|
| knowledge_base | false | 非空 | PASS |
| mixed | false | 非空 | PASS |
| general | false | 空 | PASS |
| general | true | 空 | PASS |
| clarification | false | 空 | PASS |
| clarification | true | 空 | PASS |
| 旧回包无依据字段 | false | 空 | PASS |

显式回复依据与引用矛盾时按协议异常处理。
旧回包缺少新增字段时不阻断正常显示。
建议问题去除空白及重复项，不强制要求 2 至 4 项。

## 4. 代表性模拟协议样例

以下是测试契约样例，不是真实后端运行记录。

### JSON 通用回答

    {
      "code": 0,
      "message": "ok",
      "data": {
        "session_id": "issue-132-session",
        "reply": "建议先准备个人简历和套磁邮件。",
        "answer_basis": "general",
        "no_relevant_info": false,
        "references": [],
        "suggested_replies": [
          "帮我写邮件",
          "如何介绍科研经历"
        ]
      }
    }

### SSE 检索无相关资料后继续澄清

    event: meta
    data: {"session_id":"issue-132-session"}

    event: delta
    data: {"text":"暂未找到相关资料。你想了解哪个研究方向？"}

    event: done
    data: {"session_id":"issue-132-session","answer_basis":"clarification","no_relevant_info":true,"references":[],"degraded":[],"suggested_replies":["继续了解","换个方向"]}

### 开流前服务失败

    {
      "code": 503,
      "message": "暂时无法理解你的问题，请换个说法或重试",
      "data": {}
    }

前端展示失败原因及重试入口，不将服务失败展示为知识库资料不足。

## 5. 浏览器专项验证

| 场景 | 数量 | 结果 |
|---|---:|---|
| 通用回答及澄清状态组合 | 4 | PASS |
| 混合回答及引用 | 1 | PASS |
| 旧无结果协议兼容 | 2 | PASS |
| 旧空引用普通正文 | 1 | PASS |
| 建议问题单选及确认 | 1 | PASS |
| 生成期间禁用及失败重试 | 1 | PASS |
| 多轮短输入及方向修正 | 1 | PASS |
| 新会话纯标点输入 | 1 | PASS |
| 历史恢复及确认续聊 | 1 | PASS |
| 导师库实际跳转 | 1 | PASS |
| 响应式及键盘交互 | 2 | PASS |
| 合计 | 16 | PASS |

短输入测试验证前端不会进行字符类型判断，
不会自行替换用户问题，并保持原会话标识。

固定模拟回包用于验证前端行为，
不作为模型语义理解与推荐相关性的证明。

## 6. 回归过程

开发基线：

- 单元测试：247/247。
- 集中浏览器回归：25/25。

第一阶段新增 59 项单元测试，达到 306 项。
第二阶段新增 10 项 JSON/SSE 集成测试，达到 316 项。

页面展示专项测试首先通过 9 项，
随后增加失败重试、短输入、历史恢复、导师库跳转及键盘测试。

回归中发现旧测试仍然断言原加载提示及固定服务失败文案。
同步更新断言，使其与新的通用生成提示、
服务端错误信封展示语义一致。

不删除原有停止、超时重试、会话标识和引用验证断言。

## 7. 最终结果

| 项目 | 结果 |
|---|---|
| 全量单元测试 | 316/316 |
| 新增单元测试 | 69 |
| 集中浏览器回归 | 41/41 |
| 新增浏览器专项测试 | 16/16 |
| TypeScript 类型检查 | PASS |
| Vite 生产构建 | PASS |

## 8. 截图

### 移动端 320px

![移动端建议问题](evidence/2026-12-08-issue132-reply-strategy/issue132-suggestions-320.png)

### 桌面端 1280px

![桌面端建议问题](evidence/2026-12-08-issue132-reply-strategy/issue132-suggestions-1280.png)

截图使用虚构测试账号与模拟回答。

## 9. 需求边界变更待评审

本 Issue 将产品从仅知识库回答扩展为：

- 有依据的知识库事实及推荐。
- 明确标识的通用建议。
- 根据当前问题和上下文生成的澄清。

导师事实、招生信息、指导方式及推荐理由仍以知识库为依据。
缺少资料时说明未知，不生成虚构导师信息。
用户提供文本可用于润色、总结与分析，但不视为知识库事实。
混合回答需要区分知识库依据与通用建议。

正式合并前应由产品或需求负责人确认，并协调更新：

- docs/spec/requirements.md 的 F1 与 N3。
- docs/spec/api.md 的第 3 节及 SSE 契约。
- docs/spec/phase2/AI模块用户需求边界与分析.md 的 A2/A4/C7。

本前端 PR 不单方面升版冻结的 API 与需求契约。

## 10. 尚待联合验收

- 后端 JSON 与 SSE 共用决策入口。
- 真实模型通用回答及澄清能力。
- 不同上下文中的短输入理解。
- 检索相关性验证及避免重复推荐。
- 真实回复正文、引用与历史落库一致性。
- done 事件发送与 assistant 落库顺序。
- 决策失败及模型不可用时的安全降级。
- 各场景真实模型调用次数及耗时。

上述内容不在本次前端模拟验收结论内。

## 11. 复跑命令

在 frontend 目录执行：

    npm.cmd run type-check
    npm.cmd run test
    npm.cmd run build

    $env:PW_CHANNEL = "msedge"

    npx.cmd playwright test tests/chat-reply-strategy.spec.ts --reporter=list

    npx.cmd playwright test tests/chat-reply-strategy.spec.ts tests/chat-history.spec.ts tests/chat-streaming.spec.ts tests/chat-markdown.spec.ts tests/chat-multiturn.spec.ts tests/interests.spec.ts tests/ui-public-api.spec.ts --reporter=list
