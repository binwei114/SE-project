import { createRouter, createWebHistory } from 'vue-router'
import MentorDetail from '../../mentors/MentorDetail.vue'
import MentorLibrary from '../../mentors/MentorLibrary.vue'
import ChatView from '../views/ChatView.vue'
import HelloView from '../views/HelloView.vue'
import SubmitView from '../views/SubmitView.vue'

export default createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'chat', component: ChatView },
    { path: '/mentors', name: 'mentors', component: MentorLibrary },
    { path: '/mentors/:id', name: 'mentor-detail', component: MentorDetail },
    { path: '/submit', name: 'submit', component: SubmitView },
    { path: '/test/hello', component: HelloView },
  ],
})
