# 前端工程

技术栈：Vue 3、TypeScript、Vite、Vue Router、Pinia、Element Plus。
使用 Node.js 22.12+ 的 22.x 版本，或 Node.js 24 LTS。

## 启动

```sh
cd frontend
npm ci
npm run dev
```

访问终端输出的地址（默认 http://localhost:5173），打开 `/test/hello`，
应显示 `hello world`。此页面不依赖后端。

`/` 目前为占位页面。`/mentors` 展示导师库 UI 原型：左侧切换院系，右侧展示对应导师列表，点击导师进入 `/mentors/:id` 详情页。使用本地虚构示例数据，不依赖后端。

## 检查与构建

```sh
npm run type-check
npm run build
npm run preview
```

构建产物位于 `dist/`。部署时需将前端页面路由回退到 `index.html`，
使直接访问 `/test/hello` 等路径正常工作。

## 目录

- `src/api/`：后端接口封装，后续按 `docs/api.md` 实现。
- `src/views/`：路由页面。
- `src/components/`：共享组件。
- `src/router/`：路由定义。
- `src/stores/`：Pinia 状态模块，当前未创建业务 store。
- `src/App.vue`：应用布局。
- `mentors/`：导师目录、详情页、北京大学相关院系目录与虚构示例数据。
