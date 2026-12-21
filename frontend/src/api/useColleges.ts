import { onMounted, ref } from 'vue'
import { request } from './request'

export function useColleges() {
  const colleges = ref<string[]>([])
  const failed = ref(false)
  const loading = ref(true)
  async function load() {
    loading.value = true
    failed.value = false
    try {
      const { items } = await request<{ items: { name: string; count?: number }[] }>('/api/mentors/colleges')
      if (!Array.isArray(items) || items.some(item => typeof item?.name !== 'string' || !item.name.trim())) {
        throw new Error('学院列表格式错误')
      }
      colleges.value = items.map(item => item.name)
    } catch {
      failed.value = true
    } finally {
      loading.value = false
    }
  }
  onMounted(load)
  return { colleges, failed, loading, load }
}
