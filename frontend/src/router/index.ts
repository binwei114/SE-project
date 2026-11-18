
import { createRouter, createWebHistory } from 'vue-router'

import MentorDetail from '../../mentors/MentorDetail.vue'
import MentorLibrary from '../../mentors/MentorLibrary.vue'

import ChatView from '../views/ChatView.vue'
import HelloView from '../views/HelloView.vue'
import SubmitView from '../views/SubmitView.vue'
import LoginView from '../views/LoginView.vue'
import AuthUnavailableView from '../views/AuthUnavailableView.vue'

import { resolveReturnTo } from '../auth/returnTo'
import { useAuth } from '../auth/useAuth'

// 创建路由实例
const router = createRouter({
  history: createWebHistory(),

  routes: [
    {
      path: '/',
      name: 'chat',
      component: ChatView,
      meta: { requiresAuth: true },
    },
    {
      path: '/mentors',
      name: 'mentors',
      component: MentorLibrary,
    },
    {
      path: '/mentors/:id',
      name: 'mentor-detail',
      component: MentorDetail,
    },
    {
      path: '/submit',
      name: 'submit',
      component: SubmitView,
      meta: { requiresAuth: true },
    },
    {
      path: '/login',
      name: 'login',
      component: LoginView,
    },
    {
      path: '/auth-unavailable',
      name: 'auth-unavailable',
      component: AuthUnavailableView,
    },
    {
      path: '/test/hello',
      component: HelloView,
    },
  ],
})

// 所有路由共用同一份认证状态
const auth = useAuth()

/**
 * 全局路由守卫：
 * 受保护页面必须先确认身份，
 * 公开页面不因身份检查失败而被强制重定向。
 */
router.beforeEach(async (to) => {
  // 1. 公开页面
  if (!to.meta.requiresAuth) {
    // 首次访问公开页面时，后台探测当前身份。
    // 不等待 /me，因此游客可以正常浏览。
    if (auth.status.value === 'initializing') {
      void auth.initializeAuth()
    }

    return true
  }

  // 2. 受保护页面：首次进入先等待身份初始化
  if (auth.status.value === 'initializing') {
    await auth.initializeAuth()
  }

  // 3. 已经确认登录：允许进入
  if (auth.status.value === 'authenticated') {
    return true
  }

  // 回跳目标统一经过 P3-F1 的安全解析器
  const returnTo = resolveReturnTo(to.fullPath)

  // 4. 明确是游客：去登录页面
  if (auth.status.value === 'guest') {
    return {
      name: 'login',
      query: { returnTo },
      replace: true,
    }
  }

  // 5. 无法确认身份，或退出尚未确认
  // 不允许渲染受保护页面
  return {
    name: 'auth-unavailable',
    query: { returnTo },
    replace: true,
  }
})

export default router
