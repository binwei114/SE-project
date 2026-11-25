<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { ApiError, fetchMentor, type MentorDto } from '../src/api/mentors'
import { safeWebUrl } from '../src/data/mentorSubmission'
import './style.css'

const route = useRoute()
const mentor = ref<MentorDto | null>(null)
const loading = ref(true)
const notFound = ref(false)
const loadError = ref('')
const returnTo = computed(() => {
  const target = route.query.returnTo
  return typeof target === 'string' && (target === '/mentors' || target.startsWith('/mentors?')) ? target : '/mentors'
})
let active: AbortController | undefined
async function loadMentor() {
  active?.abort()
  const controller = new AbortController()
  active = controller
  loading.value = true
  notFound.value = false
  loadError.value = ''
  mentor.value = null
  const id = String(route.params.id)
  if (!/^\d+$/.test(id) || !Number.isSafeInteger(Number(id)) || Number(id) < 1) {
    notFound.value = true; loading.value = false; return
  }
  try {
    const result = await fetchMentor(id, controller.signal)
    if (active === controller) mentor.value = result
  } catch (error) {
    if (controller.signal.aborted) return
    if (error instanceof ApiError && error.status === 404) notFound.value = true
    else loadError.value = error instanceof Error ? error.message : '导师详情加载失败'
  } finally { if (active === controller) loading.value = false }
}
watch(() => route.params.id, loadMentor, { immediate: true })
onBeforeUnmount(() => active?.abort())
</script>

<template>
  <div class="mentor-detail" :aria-busy="loading">
    <RouterLink class="back-link" :to="returnTo">← 返回导师库</RouterLink>
    <div v-if="loading" class="mentor-skeleton" role="status">正在加载导师详情…<div v-for="n in 3" :key="n" /></div>
    <section v-else-if="notFound" class="profile-not-found"><h1>条目不存在或未公开</h1><p>请返回导师目录查看公开条目。</p></section>
    <section v-else-if="loadError" class="profile-not-found" role="alert"><h1>加载失败</h1><p>{{ loadError }}</p><button class="reset-filters" @click="loadMentor">重试</button></section>
    <template v-else-if="mentor">
      <div class="profile-layout">
        <aside class="profile-facts">
          <div class="faculty-monogram" aria-hidden="true">{{ mentor.name.slice(0, 1) }}</div>
          <p class="faculty-eyebrow">导师档案 / FACULTY</p>
          <h1>{{ mentor.name }}</h1>
          <p>{{ mentor.college }} · {{ mentor.title }}</p>
          <p class="future-feature">收藏（后续迭代）</p>
        </aside>
        <div class="profile-content">
          <section><h2>研究方向</h2><p>{{ mentor.research_directions.join('、') || '未提供' }}</p></section><section><h2>关于导师</h2><p>{{ mentor.description || '未提供' }}</p></section>
          <section><h2>研究课题</h2><ol v-if="mentor.topics.length" class="topic-list"><li v-for="(topic, index) in mentor.topics" :key="index">{{ topic }}</li></ol><p v-else>未提供</p></section>
          <section><h2>代表研究</h2><div v-for="(paper, index) in mentor.papers" :key="index" class="paper-row"><div><h3>{{ paper.title }}</h3><a v-if="safeWebUrl(paper.url)" :href="safeWebUrl(paper.url)" target="_blank" rel="noopener noreferrer">{{ paper.url }}</a><span v-else>{{ paper.url }}</span></div></div><p v-if="!mentor.papers.length">未提供</p></section>
          <section><h2>基本信息与学术主页</h2><p>专业：{{ mentor.major || '未提供' }}</p><p v-if="mentor.tags.length">标签：{{ mentor.tags.join('、') }}</p><a v-if="safeWebUrl(mentor.homepage_url)" :href="safeWebUrl(mentor.homepage_url)" target="_blank" rel="noopener noreferrer">学术主页 ↗</a><p v-else>未提供学术主页</p></section><section class="source-section"><h2>信息来源</h2><a v-if="safeWebUrl(mentor.source_url)" :href="safeWebUrl(mentor.source_url)" target="_blank" rel="noopener noreferrer">{{ mentor.source_url }}</a><p v-else>{{ mentor.source_url || '未提供来源链接' }}</p></section>
        </div>
      </div>
    </template>
  </div>
</template>
