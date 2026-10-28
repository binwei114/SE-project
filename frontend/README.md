# 前端工程

技术栈：Vue 3、TypeScript、Vite、Vue Router、Pinia、Element Plus。
使用 Node.js 22.12+ 的 22.x 版本，或 Node.js 24 LTS。

## 启动

```sh
cd frontend
npm ci
npm run dev
```

访问终端输出的地址（默认 http://localhost:5173）。首页 `/` 是 AI 对话，
支持多轮输入，回答逐段流出。左侧可以查看并继续历史对话，记录保存在本机浏览器。
开发模式下默认使用虚构示例，不依赖后端。`/test/hello` 显示 `hello world`。
`/mentors`、`/mentors/:id` 使用导师库原型：按学院或方向浏览，对话里的出处会跳到对应详情。

连接真实接口时，复制 `.env.example` 为 `.env`，设置 `VITE_CHAT_MOCK=false`。
后端若返回 `text/event-stream`，按增量渲染；若返回现有 JSON，前端会把完整回答逐段显示。

## 检查与构建

```sh
npm run type-check
npm run build
npm run preview
```

构建产物位于 `dist/`。部署时需将前端页面路由回退到 `index.html`，
使直接访问 `/test/hello` 等路径正常工作。

## 目录

- `src/api/`：后端接口封装，后续按 `docs/spec/api.md` 实现。
- `src/views/`：路由页面。
- `src/components/`：共享组件。
- `src/router/`：路由定义。
- `src/stores/`：Pinia 状态模块，当前未创建业务 store。
- `src/App.vue`：应用布局。
- `mentors/`：导师目录、详情页、北京大学相关院系目录与虚构示例数据。
