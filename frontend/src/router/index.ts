import { createRouter, createWebHistory } from 'vue-router'
import HelloView from '../views/HelloView.vue'
import PlaceholderView from '../views/PlaceholderView.vue'

export default createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', component: PlaceholderView, props: { title: 'AI 对话', description: '对话页面将在后续开发中实现。' } },
    { path: '/mentors', component: PlaceholderView, props: { title: '导师库', description: '导师列表将在后续开发中实现。' } },
    { path: '/mentors/:id', component: PlaceholderView, props: { title: '导师详情', description: '导师条目详情将在后续开发中实现。' } },
    { path: '/test/hello', component: HelloView },
  ],
})
