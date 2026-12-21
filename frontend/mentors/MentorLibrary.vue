<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { fetchMentors, type MentorDto } from '../src/api/mentors'
import FilterChevron from './FilterChevron.vue'
import './style.css'

import { useColleges } from '../src/api/useColleges'

const { colleges, failed, loading: collegesLoading, load } = useColleges()
const route = useRoute()
const router = useRouter()
const values = (value: unknown): string[] => (Array.isArray(value) ? value : [value]).filter((x): x is string => typeof x === 'string' && !!x)
const page = computed(() => { const n = Number(route.query.page); return Number.isSafeInteger(n) && n > 0 ? n : 1 })
const college = ref('')
const selectedDirections = ref<string[]>([])
const selectedTags = ref<string[]>([])
const tagInput = ref('')
const directions = ref<string[]>([])
const tags = ref<string[]>([])
const mentors = ref<MentorDto[]>([])
const total = ref(0)
const loading = ref(false)
const loadError = ref('')
const pageSize = 20
let active: AbortController | undefined
const merge = (a: string[], b: string[]) => [...new Set([...a, ...b])]

async function loadMentors() {
  active?.abort()
  const controller = new AbortController()
  active = controller
  loading.value = true
  loadError.value = ''
  mentors.value = []
  try {
    const result = await fetchMentors({ page: page.value, pageSize, college: values(route.query.college)[0], researchDirection: values(route.query.research_direction), tag: values(route.query.tag) }, controller.signal)
    if (active !== controller) return
    mentors.value = result.items
    total.value = result.total
    directions.value = merge(directions.value, result.items.flatMap(item => item.research_directions))
    tags.value = merge(tags.value, result.items.flatMap(item => item.tags))
  } catch (error) {
    if (!controller.signal.aborted) loadError.value = error instanceof Error ? error.message : '导师数据加载失败'
  } finally {
    if (active === controller) loading.value = false
  }
}
watch(() => route.query, () => {
  college.value = values(route.query.college)[0] ?? ''
  selectedDirections.value = values(route.query.research_direction)
  selectedTags.value = values(route.query.tag)
  void loadMentors()
}, { immediate: true })
onBeforeUnmount(() => active?.abort())
function applyFilters() {
  void router.push({ path: '/mentors', query: {
    ...(college.value.trim() ? { college: college.value.trim() } : {}),
    research_direction: selectedDirections.value, tag: selectedTags.value, page: '1',
  } })
}
function addTag() {
  if (!tagInput.value.trim()) return
  selectedTags.value = merge(selectedTags.value, [tagInput.value.trim()])
  tagInput.value = ''
  applyFilters()
}
function changePage(next: number) { void router.push({ query: { ...route.query, page: String(next) } }) }
</script>

<template>
  <div class="mentor-library">
    <div class="library-heading"><div><span class="page-eyebrow">FACULTY DIRECTORY</span><h1>探索导师</h1><p class="description">从研究兴趣出发，认识可能与你同行的人。</p></div><RouterLink class="reset-filters" to="/submit">提交导师资料</RouterLink></div>
    <section class="library-filters" aria-label="导师筛选">
      <details class="filter-group college-filter"><summary><span class="filter-summary-label">{{ college || '全部院系' }}</span><FilterChevron /></summary><form class="filter-controls" @submit.prevent="applyFilters">
        <label class="search-control">学院<select v-model="college" aria-label="学院" :disabled="collegesLoading" @change="applyFilters">
          <option value="">全部院系</option>
          <option v-if="college && !colleges.includes(college)" :value="college">{{ college }}</option>
          <option v-for="name in colleges" :key="name" :value="name">{{ name }}</option>
        </select></label>
        <button v-if="failed" type="button" @click="load">学院加载失败，重试</button>
        <button class="reset-filters" type="button" @click="router.push('/mentors')">重置筛选</button>
      </form></details>
      <details class="filter-group"><summary><span class="filter-summary-label">研究方向</span><FilterChevron /></summary>
        <div class="tag-options"><label v-for="direction in merge(directions, selectedDirections)" :key="direction"><input v-model="selectedDirections" type="checkbox" :value="direction" @change="applyFilters" />{{ direction }}</label></div>
        <p v-if="!directions.length" class="filter-note">当前尚无可选方向；成功加载导师后显示。</p>
      </details>
      <details class="filter-group"><summary><span class="filter-summary-label">标签</span><FilterChevron /></summary>
        <div class="tag-options"><label v-for="tag in merge(tags, selectedTags)" :key="tag"><input v-model="selectedTags" type="checkbox" :value="tag" @change="applyFilters" />{{ tag }}</label></div>
        <form class="filter-controls" @submit.prevent="addTag"><label>其他标签<input v-model="tagInput" placeholder="输入完整标签" /></label><button type="submit" class="reset-filters">添加标签筛选</button></form>
      </details>
      <details class="filter-help"><summary><span class="filter-summary-label">筛选说明</span><FilterChevron /></summary><p class="filter-note">同一维度多选满足任一项，不同维度需同时满足。候选方向与标签来自本次浏览已加载条目，不代表完整词表。</p></details>
    </section>
    <section :aria-busy="loading" aria-live="polite">
      <div v-if="loading" class="mentor-skeleton" role="status">正在加载导师列表…<div v-for="n in 3" :key="n" /></div>
      <div v-else-if="loadError" class="profile-not-found" role="alert"><p>{{ loadError }}</p><button class="reset-filters" @click="loadMentors">重试</button></div>
      <template v-else>
        <div class="board-heading"><h2>导师条目</h2><span>共 {{ total }} 条</span></div>
        <div class="mentor-rows">
          <RouterLink v-for="mentor in mentors" :key="mentor.id" :to="{ path: `/mentors/${mentor.id}`, query: { returnTo: route.fullPath } }" class="mentor-row">
            <span class="mentor-monogram" aria-hidden="true">{{ mentor.name.slice(0, 1) }}</span><span class="mentor-identity"><strong>{{ mentor.name }}</strong><small>{{ mentor.college }} · {{ mentor.title }}</small></span>
            <span class="mentor-tags"><span v-for="direction in mentor.research_directions" :key="direction">{{ direction }}</span></span>
            <span class="detail-link">查看档案 ↗</span>
          </RouterLink>
          <p v-if="!mentors.length" class="empty-area">没有符合条件的导师<template v-if="total > 0">，当前页已无条目，请返回上一页或重置筛选</template>。</p>
        </div>
        <nav class="mentor-pagination" aria-label="导师分页">
          <button class="reset-filters" :disabled="page <= 1" @click="changePage(page - 1)">上一页</button>
          <span>第 {{ page }} 页 / 共 {{ Math.max(1, Math.ceil(total / pageSize)) }} 页</span>
          <button class="reset-filters" :disabled="page * pageSize >= total" @click="changePage(page + 1)">下一页</button>
        </nav>
      </template>
    </section>
  </div>
</template>
