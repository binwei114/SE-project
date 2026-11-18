
<script setup lang="ts">
import { computed, ref } from 'vue'
import {
  useRoute,
  useRouter,
  type RouteLocationRaw,
} from 'vue-router'

import { isSampleMode } from './api/mode'
import { useAuth } from './auth/useAuth'
import { useAuthNavigation } from './auth/useAuthNavigation'
import { resolveReturnTo } from './auth/returnTo'
import ExploreSidebar from './components/ExploreSidebar.vue'

const route = useRoute()
const router = useRouter()
const auth = useAuth()

const {
  canRenderRoute,
  routeViewKey,
} = useAuthNavigation(route, router, auth)

// 当前身份状态
const authStatus = computed(() => auth.status.value)

// 当前登录用户的显示名称
const currentUserName = computed(() => {
  const user = auth.user.value

  return (
    user?.display_name?.trim() ||
    user?.email ||
    '已登录用户'
  )
})

// 防止退出按钮重复触发
const logoutBusy = ref(false)

// 生成安全的登录回跳地址
const loginTo = computed<RouteLocationRaw>(() => {
  if (route.name === 'login') {
    return '/login'
  }

  const returnTo = resolveReturnTo(
    route.name === 'auth-unavailable'
      ? route.query.returnTo
      : route.fullPath,
  )

  return {
    path: '/login',
    query: { returnTo },
  }
})

// 用户主动退出
async function handleLogout() {
  if (logoutBusy.value) return

  logoutBusy.value = true

  try {
    // 真正通知服务器撤销登录凭证
    await auth.logoutAuth()
  } catch {
    // 退出失败时 useAuth 会保留 logout_pending。
    // 不能假装退出成功，也不能自动清除服务端 Cookie。
    // 页面会显示重试入口。
  } finally {
    logoutBusy.value = false
  }
}

// 原有页面布局逻辑
const usingSample = isSampleMode()
const isChat = computed(() => route.name === 'chat')
const isLibrary = computed(
  () => route.name === 'mentors',
)
const isDetail = computed(
  () => route.name === 'mentor-detail',
)
</script>

<template>
  <div
    class="app-shell"
    :class="{
      'app-shell--chat': isChat,
      'app-shell--library': isLibrary,
      'app-shell--detail': isDetail,
    }"
  >
    <header class="site-header">
      <div class="header-content">
        <RouterLink class="brand" to="/">
          未名研途
        </RouterLink>

        <nav aria-label="主导航">
          <RouterLink
            to="/mentors"
            :class="{
              'router-link-exact-active':
                route.path.startsWith('/mentors'),
            }"
          >
            探索导师
          </RouterLink>

          <RouterLink to="/">
            对话
          </RouterLink>

          <RouterLink to="/submit">
            提交资料
          </RouterLink>

          <!-- 已登录：显示用户身份与退出按钮 -->
          <template v-if="authStatus === 'authenticated'">
            <span class="nav-user" :title="currentUserName">
              {{ currentUserName }}
            </span>

            <button
              type="button"
              class="nav-action"
              :disabled="logoutBusy"
              @click="handleLogout"
            >
              {{ logoutBusy ? '正在退出…' : '退出登录' }}
            </button>
          </template>

          <!-- 退出尚未得到服务器确认 -->
          <template v-else-if="authStatus === 'logout_pending'">
            <span class="nav-warning">
              退出尚未确认
            </span>

            <button
              type="button"
              class="nav-action"
              :disabled="logoutBusy"
              @click="handleLogout"
            >
              {{ logoutBusy ? '正在退出…' : '重试退出' }}
            </button>
          </template>

          <!-- 首次加载：尚未确认身份 -->
          <span
            v-else-if="authStatus === 'initializing'"
            class="nav-muted"
          >
            正在确认身份…
          </span>

          <!-- 认证服务暂时不可用 -->
          <RouterLink
            v-else-if="authStatus === 'unavailable'"
            to="/auth-unavailable"
          >
            身份异常
          </RouterLink>

          <!-- 游客：显示登录入口 -->
          <RouterLink v-else :to="loginTo">
            登录
          </RouterLink>
        </nav>
      </div>
    </header>

    <div
      v-if="usingSample"
      class="sample-banner"
      role="status"
    >
      样例模式 · 全部为虚构示例 · 提交不入库 ·
      不代表真实后端联调
    </div>

    <!-- 退出失败时明确提示 -->
    <div
      v-if="
        authStatus === 'logout_pending' &&
        auth.errorMessage.value
      "
      class="auth-warning"
      role="alert"
    >
      {{ auth.errorMessage.value }}
    </div>

    <main>
      <ExploreSidebar v-if="isLibrary" />

      <RouterView
        v-if="canRenderRoute"
        v-slot="{ Component }"
      >
        <component
          :is="Component"
          :key="routeViewKey"
        />
      </RouterView>

      <div
        v-else
        role="status"
        class="auth-checking"
      >
        正在处理登录状态，受保护内容暂不可显示。
      </div>
    </main>
  </div>
</template>

<style scoped>
.auth-checking {
  padding: 48px 24px;
  text-align: center;
  color: #666;
}

.sample-banner {
  padding: 6px 18px;
  background: #fff3df;
  color: #694709;
  border-bottom: 1px solid #ead5b0;
  font-size: 12px;
  text-align: center;
  flex-shrink: 0;
}

.nav-user {
  max-width: 160px;
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
  font-size: 13px;
}

.nav-action {
  border: 0;
  background: transparent;
  color: inherit;
  font: inherit;
  cursor: pointer;
}

.nav-action:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.nav-warning {
  color: #b45309;
  font-size: 13px;
}

.nav-muted {
  color: #777;
  font-size: 13px;
}

.auth-warning {
  padding: 10px 20px;
  background: #fff3df;
  color: #92400e;
  text-align: center;
  font-size: 13px;
}
</style>
