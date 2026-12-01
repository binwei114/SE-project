import { computed, ref, watch } from 'vue'
import { useAuth } from './useAuth'

interface AdminTokenEntry {
  token: string
  authRound: number
}

// 仅保存在页面内存中，严禁写入 localStorage / sessionStorage / Cookie / URL。
const tokenState = ref<AdminTokenEntry | null>(null)
let watcherRegistered = false

export function clearAdminReviewToken(): void {
  tokenState.value = null
}

function ensureAuthWatcher(): void {
  if (watcherRegistered) return
  watcherRegistered = true
  const auth = useAuth()
  watch(
    [() => auth.status.value, () => auth.authRound.value],
    ([status, round]) => {
      if (status !== 'authenticated') {
        tokenState.value = null
        return
      }
      if (tokenState.value && tokenState.value.authRound !== round) {
        tokenState.value = null
      }
    },
    { flush: 'sync' },
  )
}

export function useAdminReviewToken() {
  ensureAuthWatcher()
  const auth = useAuth()

  const token = computed(() => {
    if (auth.status.value !== 'authenticated') return ''
    if (!tokenState.value || tokenState.value.authRound !== auth.authRound.value) return ''
    return tokenState.value.token
  })

  const hasToken = computed(() => Boolean(token.value))

  function setToken(raw: string): boolean {
    const trimmed = raw.trim()
    if (!trimmed || auth.status.value !== 'authenticated') {
      tokenState.value = null
      return false
    }
    tokenState.value = {
      token: trimmed,
      authRound: auth.authRound.value,
    }
    return true
  }

  return {
    token,
    hasToken,
    setToken,
    clearToken: clearAdminReviewToken,
  }
}
