import { computed, onMounted, onUnmounted, ref } from 'vue'
import { requestInterests, saveInterests } from '../api/interests'
import { ApiError } from '../api/request'
import { useAuth } from '../auth/useAuth'

export function useInterestProfile() {
  const { authRound } = useAuth()
  const round = authRound.value
  const accountChanged = computed(() => authRound.value !== round)
  const accountChangedMessage = '账号已切换，请重新进入页面'
  const profile = ref<Awaited<ReturnType<typeof requestInterests>> | null>(null)
  const tags = computed(() => accountChanged.value ? null : profile.value?.tags ?? null)
  const loading = ref(false)
  const saving = ref(false)
  const failure = ref('')
  const error = computed(() => accountChanged.value ? accountChangedMessage : failure.value)

  const controller = new AbortController()
  onUnmounted(() => controller.abort())
  const isActive = () => !controller.signal.aborted && !accountChanged.value

  function reportError(cause: unknown, fallback: string) {
    if (isActive()) failure.value = cause instanceof Error ? cause.message : fallback
  }

  async function refreshProfile() {
    const result = await requestInterests(controller.signal)
    if (isActive()) profile.value = result
  }

  async function load() {
    if (!isActive() || loading.value || saving.value) return
    failure.value = ''
    loading.value = true
    try {
      await refreshProfile()
    } catch (cause) {
      reportError(cause, '读取兴趣失败，请稍后重试')
    } finally {
      loading.value = false
    }
  }

  async function save(nextTags: string[], options: { verifySnapshot?: boolean } = {}) {
    if (!isActive() || !profile.value || loading.value || saving.value) return false
    failure.value = ''
    const etag = options.verifySnapshot ? profile.value.etag : undefined
    if (etag === null) {
      failure.value = '无法确认当前兴趣版本，请重试读取'
      profile.value = null
      return false
    }

    saving.value = true
    try {
      const result = await saveInterests(nextTags, controller.signal, etag)
      if (!isActive()) return false
      profile.value = result
      return true
    } catch (cause) {
      reportError(cause, '保存兴趣失败，请稍后重试')
      if (isActive() && options.verifySnapshot && cause instanceof ApiError && cause.status === 412) {
        try {
          await refreshProfile()
        } catch {
          if (isActive()) profile.value = null
        }
      }
      return false
    } finally {
      saving.value = false
    }
  }

  onMounted(load)

  return { tags, loading, saving, error, accountChanged, load, save }
}
