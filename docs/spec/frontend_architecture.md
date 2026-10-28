# 前端架构说明

> 版本：v0.3（2026-10-28：第 1 节技术选型去【暂定】（组会定案）；补记目录现状。其余标注【暂定】处待组内确认）

## 1. 技术选型

- 框架：Vue 3 + Vite + TypeScript（课程建议：无前端基础选 Vue）
- 路由 / 状态管理：Vue Router / Pinia
- UI 组件库：Element Plus（已确定）
- HTTP 请求：fetch 或 axios（未定，实现时按项目约定选定）

## 2. 页面规划【暂定】

| 页面 | 路由 | 功能 |
|---|---|---|
| 首页 / AI 对话 | `/` | AI 对话窗口（主功能入口），含回答出处展示 |
| 导师库浏览 | `/mentors` | 列表 + 筛选（学院、方向、标签） |
| 导师详情 | `/mentors/:id` | 标签、课题、主页与论文链接（可跳转） |
| 上传条目 | `/submit` | 提交导师信息或外部链接，查看审核状态 |
| 收藏与对比 | `/compare` | 收藏列表，并排对比 2~3 位导师（迭代二） |
| 登录/注册 | `/login` | 【暂定】 |
| 管理审核 | `/admin/review` | 审核管理员专用（不在主导航暴露） |
| 课程 demo | `/test/hello` | 第一阶段要求：显示 hello world |

## 3. 目录结构【暂定】

```
frontend/
├── src/
│   ├── api/        # 接口封装（与 docs/spec/api.md 对齐）
│   ├── views/      # 页面
│   ├── components/ # 组件（对话窗口、导师卡片、筛选器等）
│   ├── router/     # 路由
│   ├── stores/     # Pinia 状态
│   └── App.vue
├── package.json
└── vite.config.ts
```

> **目录现状（2026-10-28）**：导师库与详情页实际位于 `frontend/mentors/`（`MentorLibrary.vue`、`MentorDetail.vue`、`data.ts`、`style.css`），由 `frontend/src/router/index.ts` 跨目录引入，与上述 `src/views`、`src/components` 约定不一致。本阶段不改前端代码，迭代一迁移或在此固化，二者择一。

## 4. 约定

- 接口数据以 `docs/spec/api.md` 为准；后端未完成时可先用 mock 数据开发。
- 组件化：对话窗口、导师卡片、标签筛选器等封装为可复用组件。
- 代码规范：ESLint + Prettier（脚手架自带）【暂定】。

## 5. 测试【暂定】

Vitest 单元测试 + Testing Library 组件测试；端到端测试（Playwright）视进度取舍。

## 6. UI 视觉约定

- 参考 https://www.guidrs.ai/browse 的导航、留白与信息浏览布局，整体保持专业、简洁。
- 使用统一字体栈：Inter、PingFang SC、Microsoft YaHei、system-ui、sans-serif；不额外混用装饰字体。
- 背景 `#F7F8FA`，主文字 `#20242A`，次级文字 `#6B7280`，主色 `#94070A`（主按钮、顶栏品牌与导航选中态），悬停强调色 `#B44A4D`，浅红选中背景 `#FAEEEE`，浅蓝背景 `#EEF3F7`，边框 `#E2E6EA`。
- 正文 14px / 1.6，导航 14px，小字 12px，页面标题 28px / 600，章节标题 18px / 600，卡片标题 16px / 600，按钮 14px / 500。
- 页面以内容与操作为中心，使用清晰的信息层级、浅色分区及轻量边框；不使用无意义口号、装饰性字距、渐变大背景和夸张动效。
- 第一阶段不因参考页面增加筛选、登录等范围外功能。
