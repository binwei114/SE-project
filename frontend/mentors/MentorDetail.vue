<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { fetchFavoriteState, removeFavorite, saveFavorite } from '../src/api/favorites'
import { ApiError, fetchMentor, type MentorDto } from '../src/api/mentors'
import { resolveReturnTo } from '../src/auth/returnTo'
import { useAuth } from '../src/auth/useAuth'
import { safeWebUrl } from '../src/data/mentorSubmission'
import './style.css'

const route = useRoute()
const router = useRouter()
const auth = useAuth()
const favorite = ref<boolean | null>(null)
const favoriteBusy = ref(false)
const favoriteError = ref('')
const mentor = ref<MentorDto | null>(null)
const loading = ref(true)
const notFound = ref(false)
const loadError = ref('')
const returnTo = computed(() => {
  const target = route.query.returnTo
  return typeof target === 'string' && (target === '/mentors' || target.startsWith('/mentors?')) ? target : '/mentors'
})

interface ParsedDescription {
  bio: string
  academicServices: string[]
  courses: string
  publicFacts: Array<{ label: string; value: string }>
}

const parsedDescription = computed<ParsedDescription>(() => {
  const raw = mentor.value?.description ?? ''
  if (!raw) {
    return { bio: '', academicServices: [], courses: '', publicFacts: [] }
  }
  const blockPattern = /\n*【(学术任职|讲授课程|公开信息)】\s*/g
  const matches = [...raw.matchAll(blockPattern)]
  if (!matches.length) {
    return { bio: raw.trim(), academicServices: [], courses: '', publicFacts: [] }
  }
  const bio = raw.slice(0, matches[0].index ?? 0).trim()
  let academicServices: string[] = []
  let courses = ''
  const publicFacts: Array<{ label: string; value: string }> = []
  for (let i = 0; i < matches.length; i += 1) {
    const tag = matches[i][1]
    const start = (matches[i].index ?? 0) + matches[i][0].length
    const end = i + 1 < matches.length ? (matches[i + 1].index ?? raw.length) : raw.length
    const body = raw.slice(start, end).trim()
    if (tag === '学术任职') {
      academicServices = body.split('\n').map(s => s.trim()).filter(Boolean)
    } else if (tag === '讲授课程') {
      courses = body
    } else if (tag === '公开信息') {
      for (const pair of body.split('；')) {
        const idx = pair.indexOf('：')
        if (idx > 0) {
          const label = pair.slice(0, idx).trim()
          const value = pair.slice(idx + 1).trim()
          if (label && value) publicFacts.push({ label, value })
        }
      }
    }
  }
  return { bio, academicServices, courses, publicFacts }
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
  if (active === controller && mentor.value) void loadFavorite(mentor.value.id)
}
async function loadFavorite(id: number) {
  favorite.value = null
  favoriteError.value = ''
  if (auth.status.value !== 'authenticated') return
  try {
    const result = await fetchFavoriteState(id)
    if (mentor.value?.id === id) favorite.value = result.is_favorite
  } catch (error) {
    if (error instanceof DOMException) return
    if (mentor.value?.id === id) favoriteError.value = error instanceof Error ? error.message : '无法读取收藏状态'
  }
}
async function toggleFavorite() {
  if (!mentor.value || favoriteBusy.value) return
  if (auth.status.value !== 'authenticated') {
    if (auth.status.value === 'guest') {
      await router.push({ name: 'login', query: { returnTo: resolveReturnTo(route.fullPath) } })
      return
    }
    favoriteError.value = '暂时无法确认身份，请稍后重试'
    return
  }
  const id = mentor.value.id
  favoriteBusy.value = true
  favoriteError.value = ''
  try {
    const result = favorite.value ? await removeFavorite(id) : await saveFavorite(id)
    if (mentor.value?.id === id) favorite.value = result.is_favorite
  } catch (error) {
    if (error instanceof DOMException) return
    favoriteError.value = error instanceof Error ? error.message : '收藏操作失败'
  } finally { favoriteBusy.value = false }
}
watch(() => auth.status.value, () => { if (mentor.value) void loadFavorite(mentor.value.id) })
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
          <button type="button" class="favorite-button" :aria-pressed="favorite === true" :disabled="favoriteBusy || auth.status.value === 'initializing'" @click="toggleFavorite">{{ favorite ? '已收藏' : '收藏' }}</button>
          <p v-if="favoriteError" class="favorite-error" role="alert">{{ favoriteError }}</p>
        </aside>
        <div class="profile-content">
          <section><h2>研究方向</h2><p>{{ mentor.research_directions.join('、') || '未提供' }}</p></section>
          <section><h2>关于导师</h2><p>{{ parsedDescription.bio || '未提供' }}</p></section>
          <section><h2>研究课题</h2><ol v-if="mentor.topics.length" class="topic-list"><li v-for="(topic, index) in mentor.topics" :key="index">{{ topic }}</li></ol><p v-else>未提供</p></section>
          <section v-if="parsedDescription.academicServices.length"><h2>学术任职与兼职</h2><ul class="topic-list service-list"><li v-for="(service, index) in parsedDescription.academicServices" :key="index">{{ service }}</li></ul></section>
          <section v-if="parsedDescription.courses"><h2>讲授课程</h2><p>{{ parsedDescription.courses }}</p></section>
          <section><h2>代表研究</h2><div v-for="(paper, index) in mentor.papers" :key="index" class="paper-row"><span class="paper-year">[{{ index + 1 }}]</span><div><h3>{{ paper.title }}</h3><a v-if="safeWebUrl(paper.url)" :href="safeWebUrl(paper.url)" target="_blank" rel="noopener noreferrer">{{ paper.url }}</a><span v-else>{{ paper.url }}</span></div></div><p v-if="!mentor.papers.length">未提供</p></section>
          <section>
            <h2>基本信息与学术主页</h2>
            <p>专业：{{ mentor.major || '未提供' }}</p>
            <p v-for="fact in parsedDescription.publicFacts" :key="fact.label">{{ fact.label }}：{{ fact.value }}</p>
            <p v-if="mentor.tags.length">标签：{{ mentor.tags.join('、') }}</p>
            <a v-if="safeWebUrl(mentor.homepage_url)" :href="safeWebUrl(mentor.homepage_url)" target="_blank" rel="noopener noreferrer">学术主页 ↗</a>
            <p v-else>未提供学术主页</p>
          </section>
          <section class="source-section"><h2>信息来源</h2><a v-if="safeWebUrl(mentor.source_url)" :href="safeWebUrl(mentor.source_url)" target="_blank" rel="noopener noreferrer">{{ mentor.source_url }}</a><p v-else>{{ mentor.source_url || '未提供来源链接' }}</p></section>
        </div>
      </div>
    </template>
  </div>
</template>

<style scoped>
.favorite-button { margin-top: 12px; border: 0; border-radius: 6px; background: var(--color-primary); color: #fff; padding: 8px 14px; font: inherit; cursor: pointer; }
.favorite-button:disabled { opacity: 0.6; cursor: not-allowed; }
.favorite-error { color: var(--color-primary); font-size: 13px; }
</style>
