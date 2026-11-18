import { createRouter, createWebHistory } from 'vue-router'
import MentorDetail from '../../mentors/MentorDetail.vue'
import MentorLibrary from '../../mentors/MentorLibrary.vue'
import ChatView from '../views/ChatView.vue'
import HelloView from '../views/HelloView.vue'
import CollectionPilotView from '../views/CollectionPilotView.vue'

export default createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'chat', component: ChatView },
    { path: '/mentors', name: 'mentors', component: MentorLibrary },
    { path: '/mentors/:id', name: 'mentor-detail', component: MentorDetail },
    { path: '/collection-pilot', name: 'collection-pilot', component: CollectionPilotView },
    { path: '/test/hello', component: HelloView },
  ],
})
