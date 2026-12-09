# #130 对话选项组件（PR #137）评审与联合验证记录

> 日期：2026-12-09
> 范围：PR [#137](https://github.com/binwei114/SE-project/pull/137)，`feature/chat-reply-options` → `main`
> 依据：Issue #130 组件契约、`docs/spec/frontend_architecture.md` v0.15、`AGENTS.md`

## 结论

同意合并。组件契约与 #130 一致，单测、类型检查、构建、合并复跑与浏览器实测均通过；新增可选 `label` 作为 legend，默认“请选择”。

## 验证

- 单测：main 348/348；PR 原始 251/251；加 `label` 后 253/253；合并 main 后 354/354。
- 类型检查与构建：PR 分支与合并树均通过。
- 浏览器（Edge）：320/768/1280 无横向溢出；legend 自定义/默认正确；方向键、Space、Enter 可用；多选按展示顺序；双击“确定”emit 2 次。
- 反向验证：展示顺序、`resetKey` 清空、零选择按钮禁用三组均精确变红；`confirm()` 的零选择守卫为冗余第二道防线。

## 文档

- `frontend_architecture.md` 新增 §2.10，版本记 v0.15。
- `docs/README.md` 同步 v0.15。
- 详细报告：`docs/tmp/phase4/pr137-review-report.md`、`pr137-test-report-draft.md`、`pr137-merge-suggestion.md`。

## 遗留（记入 #130 接入检查项）

1. 选中项无 `.is-selected` 视觉标记，不完全满足“标记、样式和文字表达选择状态”。
2. 双击/连续确认由组件多次 emit，需会话层按契约同步锁定，`onAccepted` 每次发送只调用一次。
3. 与 #132 在 `ChatMessage.vue` 内的建议问题 UI 重复，接入时应统一到 `ChatReplyOptions`。

## 后续

- Issue #130 保持 OPEN，剩余：`send` 扩展、欢迎消息、历史恢复、协议字段、页面接入与页面级验收。
- 本次合并不改变产品范围，`api.md`、`requirements.md` 无需改动。
