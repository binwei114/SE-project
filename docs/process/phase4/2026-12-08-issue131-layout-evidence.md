# Issue #131 侧栏布局修复验证记录（第二部分）

- 日期：2026-12-08
- 负责人：Sirui-2006
- 关联任务：#131 / #125
- 分支：feature/issue-131-sidebar-layout
- 开发基线：d08125a
- 状态：前端实现及自动化验证完成，待评审

## 1. 修复范围

本次处理 #131 第二部分的侧栏布局问题。

原侧栏将新建对话、导师探索、历史对话和我的收藏交错排列，
部分功能导航与历史列表共享滚动容器。

调整后按照以下顺序排列：

1. 新对话
2. 历史对话
3. 导师探索
4. 我的收藏
5. 账号信息

导师探索与我的收藏组成独立导航组。
历史区域独立滚动，新建、功能导航和账号区域保持在滚动区外。

不修改顶部全局导航、后端接口及历史会话业务逻辑。

## 2. 实现内容

### ChatSidebar.vue

- 调整 DOM 顺序及导航分组。
- 明确各区域的 Flex 收缩行为。
- 限制历史区域横向溢出。
- 在历史区和账号区之间设置独立导航组及分隔线。
- 压缩短视口下的固定区域留白。
- 保留现有移动端抽屉及自动收起行为。
- 关闭状态下禁止侧栏元素获得键盘焦点。

### ChatWindow.vue

- 增加侧栏打开按钮的模板引用及 aria-expanded 状态。
- 移动端打开侧栏时聚焦新对话按钮。
- 关闭侧栏后将焦点返回打开按钮。
- 使用 preventScroll 避免焦点切换造成额外滚动。

## 3. 开发过程与问题修复

首次布局专项测试：4/6 通过。

320×360 短视口下，账号区域底部与侧栏底部坐标相差
约 3.98px，超过测试允许的 2px。

移动端键盘测试中，打开侧栏后新对话按钮未获得焦点。

针对上述问题：

- 调整短视口下固定区域的留白和历史区域盒模型。
- 分离 visibility 切换与 transform 动画。
- 改善移动端焦点设置。
- 增加尺寸诊断信息及异步加载完成检查。

修复后两项失败用例复跑 2/2 通过，
连续重复三轮共 6/6 通过。

随后为导师列表和收藏列表补充空分页模拟回包，
解决模拟测试跳转页面时的后端代理连接错误。

键盘测试进一步覆盖从新对话开始的连续 Tab 导航。

## 4. 响应式专项验证

| 视口 | 分组顺序 | 独立滚动 | 无横向溢出 | 固定区域 |
|---|---|---|---|---|
| 320×640 | PASS | PASS | PASS | PASS |
| 768×600 | PASS | PASS | PASS | PASS |
| 1280×800 | PASS | PASS | PASS | PASS |
| 320×360 | PASS | PASS | PASS | PASS |

测试使用 21 个模拟历史会话，第一页 20 项。

滚动前后比较新建区域、导航组及账号区的位置，
并验证加载更多后各固定入口仍然位于视口内。

## 5. 键盘操作验证

| 操作 | 320px | 1280px |
|---|---|---|
| 键盘操作新建对话 | PASS | PASS |
| 刷新与历史选择焦点顺序 | PASS | PASS |
| 恢复历史消息 | PASS | PASS |
| 连续 Tab 进入功能导航 | PASS | PASS |
| Shift+Tab 反向导航 | PASS | PASS |
| 导师探索跳转 | PASS | PASS |
| 我的收藏跳转 | PASS | PASS |
| 抽屉自动收起及焦点恢复 | PASS | 不适用 |

键盘操作使用真实浏览器事件，
导航目标页面接口采用模拟分页响应。

## 6. 最终自动化验证

| 检查项目 | 结果 |
|---|---|
| 全量单元测试 | 279/279 |
| 单元测试文件 | 35/35 |
| 布局专项 Playwright | 6/6 |
| 历史会话浏览器回归 | 21/21 |
| 集中浏览器回归 | 36/36 |
| TypeScript 类型检查 | PASS |
| Vite 生产构建 | PASS |

集中浏览器回归包含历史会话、流式生成、Markdown、
多轮对话、兴趣候选和超时重试。

最终浏览器日志未出现此前的导师及收藏接口代理连接错误。
原有收藏提交单元测试的 Vue Router 警告仍然存在，
不影响本次验证结果。

## 7. 截图证据

截图由 Playwright 在对应视口下实际生成，
使用模拟账号及虚构历史会话，不包含真实用户会话内容。

截图文件及像素尺寸已通过本地文件检查。

### 320×640

![320px 移动端](evidence/2026-12-08-issue131-sidebar-layout/sidebar-320x640.png)

### 768×600

![768px 平板](evidence/2026-12-08-issue131-sidebar-layout/sidebar-768x600.png)

### 1280×800

![1280px 桌面](evidence/2026-12-08-issue131-sidebar-layout/sidebar-1280x800.png)

### 320×360

![短视口边界](evidence/2026-12-08-issue131-sidebar-layout/sidebar-320x360.png)

## 8. 复跑命令

在 frontend 目录执行：

    npm.cmd run type-check
    npm.cmd run test
    npm.cmd run build

    $env:PW_CHANNEL = "msedge"

    npx.cmd playwright test tests/chat-history.spec.ts --grep "issue 131 layout" --reporter=list

    npx.cmd playwright test tests/chat-history.spec.ts tests/chat-streaming.spec.ts tests/chat-markdown.spec.ts tests/chat-multiturn.spec.ts tests/interests.spec.ts tests/ui-public-api.spec.ts --reporter=list

## 9. 验收边界

本记录证明前端布局及模拟接口回归通过。

未修改后端代码、数据库结构及 API 契约。
后端标题批量查询及真实回包由协作负责人实现和验证。
最终前后端联合验收及组内评审仍需单独完成。

不将模拟接口测试等同于真实部署环境验收。
