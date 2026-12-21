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
      const data = await request<{ colleges: string[] }>('/api/mentors/colleges')
      if (!Array.isArray(data.colleges) || data.colleges.some(name => typeof name !== 'string' || !name.trim())) throw new Error('学院列表格式错误')
      colleges.value = data.colleges
    } catch {
      failed.value = true
    } finally {
      loading.value = false
    }
  }
  onMounted(load)
  return { colleges, failed, loading, load }
}
