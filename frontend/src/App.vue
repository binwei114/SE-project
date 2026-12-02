
<script setup lang="ts">
import {
  computed,
  onMounted,
  onBeforeUnmount,
  ref,
} from 'vue'

import {
  useRoute,
  useRouter,
  type RouteLocationRaw,
} from 'vue-router'

import { isSampleMode } from './api/mode'
import { useAuth } from './auth/useAuth'
import { useAuthNavigation } from './auth/useAuthNavigation'
import { resolveReturnTo } from './auth/returnTo'
import { startAuthSyncLifecycle } from './auth/authSyncLifecycle'

import ExploreSidebar from './components/ExploreSidebar.vue'

// ========================================
// 1. 路由与全局认证状态
// ========================================

const route = useRoute()
const router = useRouter()
const auth = useAuth()

// 当前认证状态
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

// ========================================
// 2. 路由保护与页面实例管理
// ========================================

/**
 * 进入受保护页面前的权限检查由 authGuard 负责。
 *
 * useAuthNavigation 负责：
 * - 身份变化时的页面导航
 * - 判断私有页面是否可以保留
 * - 通过 authRound 区分不同账号的页面实例
 */
const {
  canRenderRoute,
  routeViewKey,
} = useAuthNavigation(route, router, auth)

// ========================================
// 3. 跨标签页身份同步
// ========================================

/**
 * 当前标签页正在重新验证身份。
 *
 * 例如：
 * - 其他标签页登录或退出
 * - 浏览器窗口重新获得焦点
 * - 标签页从后台切回前台
 */
const checkingExternalAuth = ref(false)

/**
 * 用户主动点击“重新确认身份”后的状态。
 */
const retryingIdentity = ref(false)

/**
 * 已有登录身份，但认证服务暂时不可用。
 *
 * 这里仅用于判断是否保留本地页面实例，
 * 不代表当前服务器 Cookie 已经得到重新确认。
 */
const isRetainedIdentityUnavailable = computed(() => {
  return (
    Boolean(route.meta.requiresAuth) &&
    auth.status.value === 'unavailable' &&
    auth.user.value !== null
  )
})

/**
 * 是否需要锁定当前受保护页面。
 *
 * 锁定时：
 * - 不允许用户继续操作私有页面
 * - 临时隐藏页面内容
 * - 尽可能保留现有组件实例和草稿
 *
 * 真正退出或切换账号仍由认证状态、
 * authRound 和路由保护逻辑负责清理。
 */
const privateViewBlocked = computed(() => {
  return (
    Boolean(route.meta.requiresAuth) &&
    (
      checkingExternalAuth.value ||
      retryingIdentity.value ||
      isRetainedIdentityUnavailable.value
    )
  )
})

/**
 * 认证同步监听器的清理函数。
 */
let stopAuthSyncLifecycle: (() => void) | null = null

/**
 * 组件挂载后启动跨标签页身份同步。
 *
 * startAuthSyncLifecycle 内部统一监听：
 * - BroadcastChannel
 * - window focus
 * - document visibilitychange
 *
 * 不再在 App.vue 中重复注册这些监听器。
 */
onMounted(() => {
  stopAuthSyncLifecycle = startAuthSyncLifecycle({
    // 重新向服务器请求 /api/auth/me
    revalidate: () => auth.revalidateAuth(),

    // 退出未得到服务器确认时，禁止恢复旧身份
    isLogoutPending: () =>
      auth.status.value === 'logout_pending',

    // 将检查状态同步到页面
    setChecking: (checking) => {
      checkingExternalAuth.value = checking
    },
  })
})

/**
 * App 卸载时，统一移除身份同步监听器。
 */
onBeforeUnmount(() => {
  stopAuthSyncLifecycle?.()
  stopAuthSyncLifecycle = null

  checkingExternalAuth.value = false
})

// ========================================
// 4. 临时 503 后手动重新验证身份
// ========================================

/**
 * 已登录用户遇到临时认证服务故障时，
 * 可以在不刷新页面的情况下重新验证身份。
 *
 * 同一账号：
 *   恢复原页面，保留原有组件实例。
 *
 * 不同账号：
 *   由 useAuth 更新 authRound 并清理旧账号数据。
 *
 * HTTP 401：
 *   由 useAuth 清除旧身份。
 *
 * 再次 503：
 *   继续保持身份异常状态。
 */
async function retryPrivateIdentity() {
  if (retryingIdentity.value) {
    return
  }

  retryingIdentity.value = true

  try {
    await auth.revalidateAuth()
  } catch {
    // 不将请求异常视为登录成功。
    // 实际认证状态由 useAuth 统一管理。
  } finally {
    retryingIdentity.value = false
  }
}

// ========================================
// 5. 安全登录回跳
// ========================================

/**
 * 用户从受保护页面点击登录时，
 * 记录允许返回的页面地址。
 *
 * resolveReturnTo 对回跳地址进行白名单校验，
 * 防止跳转到不允许的外部地址。
 */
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
    query: {
      returnTo,
    },
  }
})

// ========================================
// 6. 主动退出登录
// ========================================

/**
 * 防止用户连续点击退出按钮。
 */
const logoutBusy = ref(false)

/**
 * 请求服务器撤销当前登录凭证。
 *
 * 退出开始时由 useAuth 清理前端私有状态。
 * 只有服务器确认成功后才进入 guest。
 *
 * 请求失败时保留 logout_pending，
 * 页面提供“重试退出”入口。
 */
async function handleLogout() {
  if (logoutBusy.value) {
    return
  }

  logoutBusy.value = true

  try {
    await auth.logoutAuth()
  } catch {
    // 退出失败不能假装退出成功。
    // useAuth 会保留 logout_pending，
    // 并设置相应的错误提示。
  } finally {
    logoutBusy.value = false
  }
}

// ========================================
// 7. 页面布局状态
// ========================================

// 是否正在使用本地样例模式
const usingSample = isSampleMode()

// 是否为 AI 对话页面
const isChat = computed(
  () => route.name === 'chat',
)

// 是否为导师库列表页面
const isLibrary = computed(
  () => route.name === 'mentors',
)

// 是否为导师详情页面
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
    <!-- ===================================== -->
    <!-- 1. 网站顶部导航栏 -->
    <!-- ===================================== -->

    <header class="site-header">
      <div class="header-content">
        <RouterLink
          class="brand"
          to="/"
        >
          未名研途
        </RouterLink>

        <nav aria-label="主导航">
          <!-- 公开导师库 -->
          <RouterLink
            to="/mentors"
            :class="{
              'router-link-exact-active':
                route.path.startsWith('/mentors'),
            }"
          >
            探索导师
          </RouterLink>

          <!-- AI 对话 -->
          <RouterLink to="/">
            对话
          </RouterLink>

          <!-- 导师资料提交 -->
          <RouterLink to="/submit">
            提交资料
          </RouterLink>

          <!-- ================================= -->
          <!-- 已登录状态 -->
          <!-- ================================= -->

          <template
            v-if="authStatus === 'authenticated'"
          >
            <RouterLink to="/interests">我的兴趣</RouterLink>
            <RouterLink to="/compare">我的收藏</RouterLink>
            <RouterLink to="/my-submissions">我的提交</RouterLink>
            <span
              class="nav-user"
              :title="currentUserName"
            >
              {{ currentUserName }}
            </span>

            <button
              type="button"
              class="nav-action"
              :disabled="logoutBusy"
              @click="handleLogout"
            >
              {{
                logoutBusy
                  ? '正在退出…'
                  : '退出登录'
              }}
            </button>
          </template>

          <!-- ================================= -->
          <!-- 退出尚未得到服务器确认 -->
          <!-- ================================= -->

          <template
            v-else-if="authStatus === 'logout_pending'"
          >
            <span class="nav-warning">
              退出尚未确认
            </span>

            <button
              type="button"
              class="nav-action"
              :disabled="logoutBusy"
              @click="handleLogout"
            >
              {{
                logoutBusy
                  ? '正在退出…'
                  : '重试退出'
              }}
            </button>
          </template>

          <!-- ================================= -->
          <!-- 首次初始化认证状态 -->
          <!-- ================================= -->

          <span
            v-else-if="authStatus === 'initializing'"
            class="nav-muted"
          >
            正在确认身份…
          </span>

          <!-- ================================= -->
          <!-- 认证服务异常 -->
          <!-- ================================= -->

          <RouterLink
            v-else-if="authStatus === 'unavailable'"
            to="/auth-unavailable"
          >
            身份异常
          </RouterLink>

          <!-- ================================= -->
          <!-- 游客登录入口 -->
          <!-- ================================= -->

          <RouterLink
            v-else
            :to="loginTo"
          >
            登录
          </RouterLink>
        </nav>
      </div>
    </header>

    <!-- ===================================== -->
    <!-- 2. 样例模式提示横幅 -->
    <!-- ===================================== -->

    <div
      v-if="usingSample"
      class="sample-banner"
      role="status"
    >
      样例模式 · 全部为虚构示例 · 提交不入库 ·
      不代表真实后端联调
    </div>

    <!-- ===================================== -->
    <!-- 3. 退出失败提示 -->
    <!-- ===================================== -->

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

    <!-- ===================================== -->
    <!-- 4. 主业务区域 -->
    <!-- ===================================== -->

    <main
      :class="{
        'auth-sync-checking': privateViewBlocked,
      }"
      :inert="privateViewBlocked ? true : undefined"
      :aria-hidden="
        privateViewBlocked ? 'true' : undefined
      "
    >
      <!-- 导师库侧边栏 -->
      <ExploreSidebar
        v-if="isLibrary"
      />

      <!--
        正常情况下展示路由页面。

        已登录用户遇到临时 503 时：
        - 保留页面实例
        - 使用 inert 禁止交互
        - 使用 CSS 临时隐藏内容

        同账号恢复后：
        - routeViewKey 不变
        - 页面不需要重新挂载

        切换账号后：
        - authRound 改变
        - routeViewKey 改变
        - 旧账号页面重新创建
      -->

      <RouterView
        v-if="canRenderRoute"
        v-slot="{ Component }"
      >
        <component
          :is="Component"
          :key="routeViewKey"
        />
      </RouterView>

      <!-- 不允许渲染受保护内容时的提示 -->
      <div
        v-else
        class="auth-checking"
        role="status"
      >
        正在处理登录状态，受保护内容暂不可显示。
      </div>
    </main>

    <!-- ===================================== -->
    <!-- 5. 跨标签页身份同步与 503 提示 -->
    <!-- ===================================== -->

    <!--
      提示框必须放在 main 外面。

      因为 main 设置了 inert 后，
      里面的按钮也会失去交互能力。
    -->

    <div
      v-if="privateViewBlocked"
      class="auth-sync-notice"
      role="status"
      aria-live="polite"
    >
      <!-- 已有身份，但认证服务暂时不可用 -->

      <template
        v-if="isRetainedIdentityUnavailable"
      >
        <p>
          身份服务暂时无法确认，当前页面已暂停操作。
        </p>

        <p>
          页面内容暂时保留，重新确认身份后即可继续。
        </p>

        <button
          type="button"
          :disabled="retryingIdentity"
          @click="retryPrivateIdentity"
        >
          {{
            retryingIdentity
              ? '正在重试…'
              : '重新确认身份'
          }}
        </button>
      </template>

      <!-- 正在进行普通身份重新验证 -->

      <template v-else>
        正在重新确认登录身份…
      </template>
    </div>

  </div>
</template>

<style scoped>
/* ========================================
   1. 路由身份提示
======================================== */

.auth-checking {
  padding: 48px 24px;
  text-align: center;
  color: #666;
}

/* ========================================
   2. 身份检查期间锁定私有页面
======================================== */

main.auth-sync-checking {
  visibility: hidden;
}

/*
 * 主页面锁定由 inert 属性负责。
 *
 * 身份恢复后：
 * privateViewBlocked = false
 * inert 被移除
 * 页面恢复正常交互
 */

/* ========================================
   3. 跨标签页身份确认与 503 提示框
======================================== */

.auth-sync-notice {
  position: fixed;
  top: 30%;
  left: 50%;
  transform: translateX(-50%);
  z-index: 1000;

  width: min(440px, calc(100vw - 32px));
  padding: 24px;

  background: #fff;
  border: 1px solid #e5e7eb;
  border-radius: 12px;
  box-shadow: 0 12px 36px rgba(0, 0, 0, 0.12);

  color: #374151;
  text-align: center;
  font-size: 14px;
  line-height: 1.6;
}

.auth-sync-notice p {
  margin: 0 0 12px;
}

.auth-sync-notice button {
  margin-top: 8px;
  padding: 10px 18px;

  border: 0;
  border-radius: 8px;

  background: var(--color-primary);
  color: #fff;
  font: inherit;

  cursor: pointer;
}

.auth-sync-notice button:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

/* ========================================
   4. 样例模式横幅
======================================== */

.sample-banner {
  padding: 6px 18px;
  background: #fff3df;
  color: #694709;
  border-bottom: 1px solid #ead5b0;
  font-size: 12px;
  text-align: center;
  flex-shrink: 0;
}

/* ========================================
   5. 导航栏中的用户信息
======================================== */

.nav-user {
  max-width: 160px;
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
  font-size: 13px;
}

/* ========================================
   6. 登录退出按钮
======================================== */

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

/* ========================================
   7. 导航栏认证状态
======================================== */

.nav-warning {
  color: #b45309;
  font-size: 13px;
}

.nav-muted {
  color: #777;
  font-size: 13px;
}

/* ========================================
   8. 退出失败警告
======================================== */

.auth-warning {
  padding: 10px 20px;
  background: #fff3df;
  color: #92400e;
  text-align: center;
  font-size: 13px;
}
</style>
