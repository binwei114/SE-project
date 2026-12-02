
import { createRouter, createWebHistory } from 'vue-router'

// 导师库相关页面
import MentorDetail from '../../mentors/MentorDetail.vue'
import MentorLibrary from '../../mentors/MentorLibrary.vue'

// 现有业务页面
import ChatView from '../views/ChatView.vue'
import HelloView from '../views/HelloView.vue'
import SubmitView from '../views/SubmitView.vue'
import LoginView from '../views/LoginView.vue'
import AdminReviewView from '../views/AdminReviewView.vue'
import InterestsView from '../views/InterestsView.vue'
import CompareView from '../views/CompareView.vue'
import MySubmissionsView from '../views/MySubmissionsView.vue'
import MySubmissionDetailView from '../views/MySubmissionDetailView.vue'

// P3-F2 新增：身份异常及恢复页面
import AuthUnavailableView from '../views/AuthUnavailableView.vue'

// P3-F2 新增：统一登录状态与路由守卫
import { useAuth } from '../auth/useAuth'
import { checkAuthRoute } from './authGuard'

// 创建 Vue Router 实例
const router = createRouter({
  history: createWebHistory(),

  routes: [
    // AI 多轮对话：必须登录
    {
      path: '/',
      name: 'chat',
      component: ChatView,
      meta: { requiresAuth: true },
    },

    // 导师库：允许游客访问
    {
      path: '/mentors',
      name: 'mentors',
      component: MentorLibrary,
    },

    // 导师详情：允许游客访问
    {
      path: '/mentors/:id',
      name: 'mentor-detail',
      component: MentorDetail,
    },

    // 提交导师资料：必须登录
    {
      path: '/submit',
      name: 'submit',
      component: SubmitView,
      meta: { requiresAuth: true },
    },

    {
      path: '/interests',
      name: 'interests',
      component: InterestsView,
      meta: { requiresAuth: true },
    },

    {
      path: '/compare',
      name: 'compare',
      component: CompareView,
      meta: { requiresAuth: true },
    },

    {
      path: '/my-submissions',
      name: 'my-submissions',
      component: MySubmissionsView,
      meta: { requiresAuth: true },
    },

    {
      path: '/my-submissions/:id',
      name: 'my-submission',
      component: MySubmissionDetailView,
      meta: { requiresAuth: true },
    },

    // 管理员审核后台：必须登录（页内再校验 X-Admin-Token）
    {
      path: '/admin/review',
      name: 'admin-review',
      component: AdminReviewView,
      meta: { requiresAuth: true },
    },

    // 邮箱验证码登录：公开页面
    {
      path: '/login',
      name: 'login',
      component: LoginView,
    },

    // 身份确认失败或退出尚未确认：公开恢复页面
    {
      path: '/auth-unavailable',
      name: 'auth-unavailable',
      component: AuthUnavailableView,
    },

    // 原有测试页面：保持不变
    {
      path: '/test/hello',
      component: HelloView,
    },
  ],
})

// 所有路由使用同一份全局认证状态
const auth = useAuth()

// 注册全局路由守卫
// 具体判断逻辑位于 router/authGuard.ts
router.beforeEach((to) => checkAuthRoute(to, auth))

// 导出路由实例，供 main.ts 使用
export default router
