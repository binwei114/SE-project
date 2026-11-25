<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ApiError } from '../api/request'
import { isSampleMode } from '../api/mode'
import { publishAuthChange } from '../auth/authSyncChannel'
import { loginWithCode, maskCampusEmail, normalizeCampusEmail, resolveReturnTo, retryAfterSeconds, sendEmailCode } from '../auth'
import {
  acceptVerifiedLogin,
  useAuth,
} from '../auth/useAuth'
import { withAuthMutationLock } from '../auth/authMutationLock'
const route = useRoute()
const router = useRouter()
const auth = useAuth()
const sample = isSampleMode()
const email = ref('')
const code = ref('')
const error = ref('')
const notice = ref('')
const recipient = ref('')
const sending = ref(false)
const verifying = ref(false)
const cooldown = ref(0)
let generation = 0
let sendController: AbortController | undefined
let loginController: AbortController | undefined
let cooldownTimer = 0

const busy = computed(() => sending.value || verifying.value)
const sendLabel = computed(() => {
  if (sending.value) return '正在发送'
  if (cooldown.value > 0) return `${cooldown.value} 秒后可重新获取`
  return notice.value ? '重新获取验证码' : '获取验证码'
})

function stopCooldown() {
  window.clearInterval(cooldownTimer)
  cooldownTimer = 0
  cooldown.value = 0
}

function startCooldown(seconds: number) {
  stopCooldown()
  cooldown.value = seconds
  if (seconds <= 0) return
  cooldownTimer = window.setInterval(() => {
    cooldown.value = Math.max(0, cooldown.value - 1)
    if (cooldown.value === 0) stopCooldown()
  }, 1000)
}

function cancelRequests() {
  sendController?.abort()
  loginController?.abort()
  sendController = undefined
  loginController = undefined
}

watch(email, (value, previous) => {
  if (value.trim().toLowerCase() === (previous ?? '').trim().toLowerCase()) return
  generation += 1
  cancelRequests()
  sending.value = false
  verifying.value = false
  code.value = ''
  error.value = ''
  notice.value = ''
  recipient.value = ''
  stopCooldown()
})

function describe(reason: unknown): string {
  if (reason instanceof ApiError) return reason.message
  if (reason instanceof DOMException && reason.name === 'AbortError') return ''
  return '网络连接失败，请检查连接后重试'
}

async function sendCode() {
  if (busy.value || cooldown.value > 0) return
  const normalized = normalizeCampusEmail(email.value)
  if (!normalized) {
    error.value = '请输入有效的北大邮箱'
    notice.value = ''
    recipient.value = ''
    return
  }
  const snapshot = generation
  const controller = new AbortController()
  sendController = controller
  sending.value = true
  error.value = ''
  notice.value = ''
  recipient.value = ''
  try {
    const sent = await sendEmailCode(normalized, controller.signal)
    if (snapshot !== generation) return
    startCooldown(sent.retry_after_seconds)
    notice.value = '验证码已发送，请查收；重新获取后旧码失效'
    recipient.value = maskCampusEmail(normalized)
  } catch (reason) {
    if (snapshot !== generation) return
    const message = describe(reason)
    if (!message) return
    notice.value = ''
    recipient.value = ''
    error.value = message
    const wait = retryAfterSeconds(reason)
    if (wait != null) startCooldown(wait)
  } finally {
    if (snapshot === generation) sending.value = false
  }
}


async function login() {
  if (busy.value) return

  // 退出尚未确认时禁止开始新的登录
  if (auth.status.value === 'logout_pending') {
    error.value =
      '上一次退出登录尚未得到服务器确认，请先重试退出'
    return
  }

  const normalized = normalizeCampusEmail(email.value)
  const entered = code.value.trim()

  if (!normalized) {
    error.value = '请输入有效的北大邮箱'
    return
  }

  if (!/^[0-9]{6}$/.test(entered)) {
    error.value = '验证码须为6位数字'
    return
  }

  const snapshot = generation
  const controller = new AbortController()

  loginController = controller
  verifying.value = true
  error.value = ''

  try {
    // 锁同时覆盖请求、身份核对和本地身份接管
    await withAuthMutationLock(
      async () => {
        // 排队等待锁时，用户可能已经修改邮箱
        if (
          snapshot !== generation ||
          controller.signal.aborted
        ) {
          throw new DOMException(
            '登录操作已取消',
            'AbortError',
          )
        }

        // 获得锁后再次检查退出状态
        if (auth.status.value === 'logout_pending') {
          throw new ApiError(
            0,
            '退出登录尚未得到服务器确认，请先重试退出',
            'business',
          )
        }

        // 真正发送登录请求
        const identity = await loginWithCode(
          normalized,
          entered,
          controller.signal,
        )

        // 请求返回后再次检查是否已经取消
        if (
          snapshot !== generation ||
          controller.signal.aborted
        ) {
          throw new DOMException(
            '登录操作已取消',
            'AbortError',
          )
        }

        // 核对后端确认的邮箱
        if (identity.user.email !== normalized) {
          throw new ApiError(
            0,
            '本次登录未完成，请先退出当前账号后再试',
            'business',
          )
        }

        // 在释放锁之前接管全局身份
        const accepted = acceptVerifiedLogin(identity)

        if (!accepted) {
          throw new ApiError(
            0,
            '退出登录尚未完成，请先重试退出',
            'business',
          )
        }
      },
      controller.signal,
    )
        // 登录已由服务器确认，且新身份已成功接管
        // 通知其他标签页重新检查 /me
        publishAuthChange()
    if (
      snapshot !== generation ||
      controller.signal.aborted
    ) {
      return
    }

    // 成功登录后清除验证码，安全回跳
    code.value = ''

    await router.replace(
      resolveReturnTo(route.query.returnTo),
    )
  } catch (reason) {
    if (snapshot !== generation) return

    const message = describe(reason)

    if (message) {
      error.value = message
    }
  } finally {
    if (snapshot === generation) {
      verifying.value = false
    }
  }
}

function submit() {
  if (/^[0-9]{6}$/.test(code.value.trim())) void login()
  else void sendCode()
}

function onCodeInput(event: Event) {
  const target = event.target as HTMLInputElement
  code.value = target.value.replace(/\D/g, '').slice(0, 6)
}

onBeforeUnmount(() => {
  generation += 1
  cancelRequests()
  stopCooldown()
})
</script>

<template>
  <section class="login-card">
    <p class="eyebrow">北京大学邮箱</p>
    <h1>登录</h1>
    <p class="description">使用 @stu.pku.edu.cn 或 @pku.edu.cn。首次登录会自动创建账号。</p>
    <p v-if="sample" class="sample-note">样例演示不会发送真实邮件。本地演示验证码是 246810，重新获取后旧码失效。</p>
    <form @submit.prevent="submit">
      <label for="login-email">北大邮箱</label>
      <input
        id="login-email"
        v-model="email"
        name="email"
        type="email"
        inputmode="email"
        autocomplete="email"
        autocapitalize="none"
        spellcheck="false"
        enterkeyhint="send"
        placeholder="name@stu.pku.edu.cn"
        :aria-invalid="Boolean(error)"
        aria-describedby="login-feedback"
      />
      <button class="secondary" type="button" :disabled="busy || cooldown > 0" @click="sendCode">{{ sendLabel }}</button>

      <label for="login-code">验证码</label>
      <input
        id="login-code"
        :value="code"
        name="code"
        type="text"
        inputmode="numeric"
        autocomplete="one-time-code"
        maxlength="6"
        enterkeyhint="done"
        placeholder="6 位数字"
        :aria-invalid="Boolean(error)"
        aria-describedby="login-feedback"
        @input="onCodeInput"
      />
      <button class="primary" type="submit" :disabled="busy">{{ verifying ? '正在登录' : '登录' }}</button>
      <p id="login-feedback" class="feedback" :class="{ 'feedback--error': error }" role="alert" aria-live="polite">
        <template v-if="error">{{ error }}</template>
        <template v-else-if="notice">{{ notice }}<span v-if="recipient">收件邮箱 {{ recipient }}。</span></template>
      </p>
    </form>
    <RouterLink class="browse" to="/mentors">先浏览导师库</RouterLink>
  </section>
</template>

<style scoped>
.login-card { max-width: 440px; margin: 0 auto; background: #fff; border: 1px solid var(--color-border); border-radius: 16px; padding: 28px 24px 22px; }
.eyebrow { margin: 0 0 8px; color: var(--color-primary); font-size: 12px; font-weight: 700; letter-spacing: 0.08em; }
.login-card h1 { font-size: 28px; }
.sample-note, .description { margin-bottom: 8px; }
.sample-note { color: #694709; font-size: 13px; }
label { display: block; margin: 16px 0 6px; font-size: 13px; font-weight: 650; }
input { width: 100%; min-height: 48px; padding: 10px 12px; border: 1px solid var(--color-border); border-radius: 10px; background: #fff; color: inherit; font: inherit; font-size: 16px; }
input:focus-visible, button:focus-visible { outline: 2px solid var(--color-accent); outline-offset: 2px; }
button { width: 100%; min-height: 48px; margin-top: 10px; border: 0; border-radius: 10px; font: inherit; font-size: 15px; font-weight: 650; cursor: pointer; }
button:disabled { opacity: 0.55; cursor: not-allowed; }
.primary { background: var(--color-primary); color: #fff; }
.secondary { background: var(--color-background-accent); color: var(--color-primary); }
.feedback { min-height: 1.4em; margin: 14px 0 0; color: var(--color-text-secondary); font-size: 14px; line-height: 1.5; }
.feedback--error { color: var(--color-primary); }
.browse { display: inline-block; margin-top: 18px; font-size: 14px; }
</style>
