# 前端架构说明

> 版本：v0.1（第一阶段草稿，标注【暂定】处待组内确认）

## 1. 技术选型【暂定】

- 框架：Vue 3 + Vite + TypeScript（课程建议：无前端基础选 Vue）
- 路由 / 状态管理：Vue Router / Pinia
- UI 组件库：Element Plus【暂定】
- HTTP 请求：fetch 或 axios【暂定】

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
│   ├── api/        # 接口封装（与 docs/api.md 对齐）
│   ├── views/      # 页面
│   ├── components/ # 组件（对话窗口、导师卡片、筛选器等）
│   ├── router/     # 路由
│   ├── stores/     # Pinia 状态
│   └── App.vue
├── package.json
└── vite.config.ts
```

## 4. 约定

- 接口数据以 `docs/api.md` 为准；后端未完成时可先用 mock 数据开发。
- 组件化：对话窗口、导师卡片、标签筛选器等封装为可复用组件。
- 代码规范：ESLint + Prettier（脚手架自带）【暂定】。

## 5. 测试【暂定】

Vitest 单元测试 + Testing Library 组件测试；端到端测试（Playwright）视进度取舍。
