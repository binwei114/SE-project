import { createRouter, createWebHistory } from 'vue-router'
import HelloView from '../views/HelloView.vue'
import PlaceholderView from '../views/PlaceholderView.vue'
import MentorLibrary from '../../mentors/MentorLibrary.vue'
import MentorDetail from '../../mentors/MentorDetail.vue'

export default createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', component: PlaceholderView, props: { title: 'AI 对话', description: '对话页面将在后续开发中实现。' } },
    { path: '/mentors', component: MentorLibrary },
    { path: '/mentors/:id', component: MentorDetail },
    { path: '/test/hello', component: HelloView },
  ],
})
