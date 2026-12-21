# [#144](https://github.com/binwei114/SE-project/issues/144) 全站左侧栏开发与验证

2026-12-20 · `feature/issue-144-unified-sidebar` · 基线 `origin/main@d1a5e04` · 待人工评审

## 改动与复核

- Codex 辅助核对 Issue 与现有路由，合并顶部导航、对话快捷导航和导师库侧栏。登录后从侧栏进入资料提交页，导师列表移除重复入口。
- 对话页沿用共享的 `useChatSession` 和原有历史分页逻辑。复核了新建、历史恢复、过期、账号切换和旧请求取消场景。未修改接口、鉴权守卫或对比逻辑。
- 在真实 Chrome 中检查布局截图。三档宽度均覆盖路由切换和横向溢出检测。另测 320×360 短屏的独立滚动与分页，以及从抽屉切换到 860px 桌面布局后的交互恢复。
- 退出重试测试曾过早注册成功回包，首个请求可能直接成功。改为按次返回失败与成功，并验证警告。离线样例原有用例以游客直达受保护表单，现通过登录、回跳导师详情和侧栏进入提交页，仍断言没有后端请求。

## 复跑

在 `frontend/` 下执行。项目默认浏览器未安装时，可用本机 Chrome。

| 命令 | 结果 |
|---|---|
| `npm run build` | 包含 `npm run type-check`，类型检查及生产构建通过 |
| `npm test` | 37 个文件，354 项通过 |
| `PW_CHANNEL=chrome npm run test:e2e` | 80 项通过 |
| `PW_CHANNEL=chrome npm run test:live -- --project=explicit-sample` | 1 项通过 |

本轮为前端验证。浏览器回归使用模拟接口和虚构数据。运行时本机 8000 端口无后端服务，部分旧用例未拦截的身份和历史请求出现代理连接失败日志。未运行写入真实数据库的 `real-http-and-db` 项目。

## 布局截图

| 页面 | 手机 | 平板 | 桌面 |
|---|---|---|---|
| 对话与历史 | [320×640](../../process/phase5/evidence/2026-12-20-issue144-sidebar/sidebar-320x640.png) · [320×360](../../process/phase5/evidence/2026-12-20-issue144-sidebar/sidebar-320x360.png) | [768×600](../../process/phase5/evidence/2026-12-20-issue144-sidebar/sidebar-768x600.png) | [1280×800](../../process/phase5/evidence/2026-12-20-issue144-sidebar/sidebar-1280x800.png) |
| 导师详情 | [320×800](../../process/phase5/evidence/2026-12-20-issue144-sidebar/detail-320.png) | [768×800](../../process/phase5/evidence/2026-12-20-issue144-sidebar/detail-768.png) | [1280×800](../../process/phase5/evidence/2026-12-20-issue144-sidebar/detail-1280.png) |
