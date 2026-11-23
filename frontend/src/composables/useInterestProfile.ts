import { onMounted, onUnmounted, ref } from 'vue'
import { requestInterests, saveInterests } from '../api/interests'

export function useInterestProfile() {
  const tags = ref<string[] | null>(null)
  const loading = ref(false)
  const saving = ref(false)
  const error = ref('')

  const controller = new AbortController()
  onUnmounted(() => controller.abort())

  function reportError(cause: unknown, fallback: string) {
    if (controller.signal.aborted || (cause instanceof Error && cause.name === 'AbortError')) return
    error.value = cause instanceof Error ? cause.message : fallback
  }

  async function load() {
    if (loading.value || saving.value) return
    error.value = ''
    loading.value = true
    try {
      const result = await requestInterests(controller.signal)
      if (!controller.signal.aborted) tags.value = result.tags
    } catch (cause) {
      reportError(cause, '读取兴趣失败，请稍后重试')
    } finally {
      loading.value = false
    }
  }

  async function save(nextTags: string[]) {
    if (tags.value === null || loading.value || saving.value) return false
    error.value = ''
    saving.value = true
    try {
      const result = await saveInterests(nextTags, controller.signal)
      if (controller.signal.aborted) return false
      tags.value = result.tags
      return true
    } catch (cause) {
      reportError(cause, '保存兴趣失败，请稍后重试')
      return false
    } finally {
      saving.value = false
    }
  }

  onMounted(load)

  return { tags, loading, saving, error, load, save }
}
