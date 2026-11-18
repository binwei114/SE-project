
<script setup lang="ts">
import { computed } from 'vue'
import {
  useRoute,
  useRouter,
  type RouteLocationRaw,
} from 'vue-router'

import { isSampleMode } from './api/mode'
import { useAuth } from './auth/useAuth'
import { useAuthNavigation } from './auth/useAuthNavigation'
import ExploreSidebar from './components/ExploreSidebar.vue'

const route = useRoute()
const router = useRouter()
const auth = useAuth()

// 身份变化时的页面保护和导航
const {
  canRenderRoute,
  routeViewKey,
} = useAuthNavigation(route, router, auth)

// 原有页面布局逻辑
const usingSample = isSampleMode()
const isChat = computed(() => route.name === 'chat')
const isLibrary = computed(
  () => route.name === 'mentors',
)
const isDetail = computed(
  () => route.name === 'mentor-detail',
)

const loginTo = computed<RouteLocationRaw>(() =>
  route.name === 'login'
    ? '/login'
    : {
        path: '/login',
        query: { returnTo: route.fullPath },
      },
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

          <RouterLink :to="loginTo">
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

    <main>
      <ExploreSidebar v-if="isLibrary" />

      <!-- 只有确认允许访问时才渲染页面 -->
      <RouterView
        v-if="canRenderRoute"
        v-slot="{ Component }"
      >
        <component
          :is="Component"
          :key="routeViewKey"
        />
      </RouterView>

      <!-- 身份未确认时隐藏受保护内容 -->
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
</style>
