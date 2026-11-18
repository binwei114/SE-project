
<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { resolveReturnTo } from '../auth/returnTo'
import { useAuth } from '../auth/useAuth'

const route = useRoute()
const router = useRouter()
const auth = useAuth()

const retrying = ref(false)
const localError = ref('')

// 回跳地址必须通过 P3-F1 已实现的白名单校验
const returnTo = computed(() =>
  resolveReturnTo(route.query.returnTo),
)

const isLogoutPending = computed(
  () => auth.status.value === 'logout_pending',
)

const title = computed(() =>
  isLogoutPending.value
    ? '退出登录尚未确认'
    : '暂时无法确认登录身份',
)

const description = computed(() =>
  isLogoutPending.value
    ? '当前账号的页面数据已隐藏，但服务器尚未确认撤销登录凭证。请重试退出。'
    : '网络或认证服务暂时不可用。为保护账号数据，当前无法进入需要登录的页面。',
)

async function retry() {
  if (retrying.value) return

  retrying.value = true
  localError.value = ''

  try {
    // 退出请求失败：只能继续确认退出，
    // 不得直接宣称已经退出成功。
    if (auth.status.value === 'logout_pending') {
      await auth.logoutAuth()

      await router.replace({
        path: '/login',
        query: { returnTo: returnTo.value },
      })
      return
    }

    // 重新确认登录身份
    if (auth.status.value !== 'authenticated') {
      await auth.initializeAuth()
    }

    if (auth.status.value === 'authenticated') {
      await router.replace(returnTo.value)
      return
    }

    if (auth.status.value === 'guest') {
      await router.replace({
        path: '/login',
        query: { returnTo: returnTo.value },
      })
      return
    }

    localError.value =
      auth.errorMessage.value ||
      '仍然无法确认登录身份，请稍后重试。'
  } catch {
    localError.value =
      auth.errorMessage.value ||
      '请求失败，请检查网络连接后重试。'
  } finally {
    retrying.value = false
  }
}
</script>

<template>
  <section class="auth-unavailable">
    <div class="auth-card">
      <h1>{{ title }}</h1>

      <p class="description">
        {{ description }}
      </p>

      <p
        v-if="localError"
        class="error"
        role="alert"
      >
        {{ localError }}
      </p>

      <button
        type="button"
        :disabled="retrying"
        @click="retry"
      >
        {{
          retrying
            ? '正在处理...'
            : isLogoutPending
              ? '重试退出'
              : '重新确认身份'
        }}
      </button>

      <RouterLink to="/mentors" class="browse-link">
        返回公开导师库
      </RouterLink>
    </div>
  </section>
</template>

<style scoped>
.auth-unavailable {
  display: flex;
  justify-content: center;
  align-items: center;
  min-height: 65vh;
  padding: 32px 20px;
}

.auth-card {
  width: 100%;
  max-width: 460px;
  padding: 32px;
  background: #fff;
  border: 1px solid #e5e7eb;
  border-radius: 16px;
  text-align: center;
}

.auth-card h1 {
  margin-bottom: 16px;
  font-size: 24px;
}

.description {
  line-height: 1.8;
  color: #555;
}

.error {
  margin-top: 16px;
  color: #b91c1c;
}

button {
  display: block;
  width: 100%;
  margin-top: 24px;
  padding: 12px;
  border: none;
  border-radius: 8px;
  background: #8c2330;
  color: white;
  font-size: 15px;
  cursor: pointer;
}

button:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.browse-link {
  display: inline-block;
  margin-top: 20px;
  text-decoration: underline;
}
</style>
