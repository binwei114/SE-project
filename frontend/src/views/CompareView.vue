<script setup lang="ts">
import { computed, onBeforeUnmount, ref } from 'vue'
import { fetchFavorites, removeFavorite } from '../api/favorites'
import type { MentorDto } from '../api/types'
import { safeWebUrl } from '../data/mentorSubmission'

const items = ref<MentorDto[]>([])
const total = ref(0)
const selected = ref<MentorDto[]>([])
const loading = ref(true)
const busyId = ref(0)
const error = ref('')
const notice = ref('')
let active: AbortController | undefined

const compared = computed(() => selected.value.slice(0, 3))

/** 对比页提示：公开收藏不足 2 位时优先如实说明，否则按已选人数给出下一步。 */
function compareHint(selectedCount: number, favoriteCount: number): string {
  if (favoriteCount < 2) return '当前收藏不足 2 位，至少需要 2 位导师才能开始对比。'
  if (selectedCount <= 0) return '已选 0 位。请选择 2–3 位导师开始并排对比。'
  if (selectedCount === 1) return '已选 1 位。再选择 1 位即可开始对比。'
  if (selectedCount === 2) return '已选 2 位。可以再选 1 位，或直接查看下方对比。'
  return '已选 3 位。已到 3 人上限。'
}

const hint = computed(() => compareHint(selected.value.length, items.value.length))

function shown(values?: string[]) {
  const text = (values ?? []).map(item => item.trim()).filter(Boolean).join('、')
  return text || '未提供'
}

async function load() {
  active?.abort()
  const controller = new AbortController()
  active = controller
  loading.value = true
  error.value = ''
  try {
    const first = await fetchFavorites(1, 100, controller.signal)
    const collected = [...first.items]
    const pages = Math.ceil(first.total / Math.max(first.page_size, 1))
    for (let page = 2; page <= pages && page <= 5; page += 1) {
      const next = await fetchFavorites(page, 100, controller.signal)
      collected.push(...next.items)
    }
    if (controller.signal.aborted) return
    const visible = new Set(collected.map(item => item.id))
    const dropped = selected.value.filter(item => !visible.has(item.id))
    items.value = collected
    total.value = first.total
    selected.value = selected.value.filter(item => visible.has(item.id))
    notice.value = dropped.length ? '有已选导师不再公开，已从本次对比中移除。' : ''
  } catch (reason) {
    if (controller.signal.aborted) return
    error.value = reason instanceof Error ? reason.message : '收藏列表加载失败'
  } finally {
    if (active === controller) loading.value = false
  }
}

function toggle(item: MentorDto) {
  const exists = selected.value.some(current => current.id === item.id)
  if (exists) {
    selected.value = selected.value.filter(current => current.id !== item.id)
    return
  }
  if (selected.value.length >= 3) return
  selected.value = [...selected.value, item]
}

async function cancel(item: MentorDto) {
  busyId.value = item.id
  error.value = ''
  try {
    await removeFavorite(item.id)
    items.value = items.value.filter(current => current.id !== item.id)
    selected.value = selected.value.filter(current => current.id !== item.id)
    total.value = Math.max(0, total.value - 1)
  } catch (reason) {
    if (reason instanceof DOMException) return
    error.value = reason instanceof Error ? reason.message : '取消收藏失败'
  } finally {
    busyId.value = 0
  }
}

void load()
onBeforeUnmount(() => active?.abort())
</script>

<template>
  <section class="compare-page">
    <h1>收藏与对比</h1>
    <p class="description">从收藏中选择 2 或 3 位导师并排查看。选择只留在当前页面，刷新后需要重新选择。</p>
    <button type="button" class="refresh" @click="load">刷新收藏</button>
    <p v-if="notice" class="compare-notice" role="status">{{ notice }}</p>
    <p v-if="error" class="compare-error" role="alert">{{ error }} <button type="button" @click="load">重试</button></p>
    <p v-if="loading" role="status">正在读取收藏…</p>
    <div v-else-if="!items.length" class="compare-empty">
      <p>还没有可对比的公开收藏。</p>
      <RouterLink to="/mentors">去导师库看看</RouterLink>
    </div>
    <template v-else>
      <ul class="favorite-list">
        <li v-for="item in items" :key="item.id">
          <label>
            <input
              type="checkbox"
              :checked="selected.some(current => current.id === item.id)"
              :disabled="busyId === item.id || (!selected.some(current => current.id === item.id) && selected.length >= 3)"
              @change="toggle(item)"
            />
            {{ item.name }}
          </label>
          <span>{{ item.college }} · {{ item.title }}</span>
          <button type="button" :disabled="busyId === item.id" @click="cancel(item)">取消收藏</button>
        </li>
      </ul>
      <p class="description">{{ hint }}</p>
      <div v-if="compared.length >= 2" class="compare-grid" :style="{ gridTemplateColumns: `repeat(${compared.length}, minmax(0, 1fr))` }">
        <article v-for="item in compared" :key="item.id">
          <h2><RouterLink :to="`/mentors/${item.id}`">{{ item.name }}</RouterLink></h2>
          <p>{{ item.college || '未提供' }} · {{ item.title || '未提供' }}</p>
          <h3>研究方向</h3>
          <p>{{ shown(item.research_directions) }}</p>
          <h3>研究课题</h3>
          <p>{{ shown(item.topics) }}</p>
          <h3>近期论文</h3>
          <ul v-if="item.papers.length">
            <li v-for="(paper, index) in item.papers" :key="index">
              {{ paper.title || '未提供标题' }}
              <a v-if="safeWebUrl(paper.url)" :href="safeWebUrl(paper.url)" target="_blank" rel="noopener noreferrer">打开链接</a>
              <span v-else>链接不可用</span>
            </li>
          </ul>
          <p v-else>未提供</p>
          <h3>标签</h3>
          <p>{{ shown(item.tags) }}</p>
        </article>
      </div>
    </template>
  </section>
</template>

<style scoped>
.compare-page { max-width: 1120px; }
.refresh { margin-bottom: 12px; border: 0; background: transparent; color: var(--color-primary); font: inherit; cursor: pointer; }
.compare-notice, .compare-empty, .compare-error { padding: 14px 16px; border-radius: 8px; background: var(--color-background-blue); }
.compare-error { background: var(--color-background-accent); }
.favorite-list { list-style: none; padding: 0; display: grid; gap: 10px; }
.favorite-list li { display: flex; flex-wrap: wrap; gap: 12px; align-items: center; padding: 12px 14px; background: #fff; border: 1px solid var(--color-border); border-radius: 8px; }
.favorite-list button, .compare-error button { border: 0; background: transparent; color: var(--color-primary); font: inherit; cursor: pointer; }
.compare-grid { display: grid; gap: 16px; margin-top: 20px; }
.compare-grid article { background: #fff; border: 1px solid var(--color-border); border-radius: 10px; padding: 16px; min-width: 0; }
.compare-grid h2, .compare-grid h3 { margin: 0 0 8px; }
.compare-grid h3 { margin-top: 16px; font-size: 14px; }
.compare-grid a { overflow-wrap: anywhere; }
@media (max-width: 800px) { .compare-grid { grid-template-columns: 1fr !important; } }
</style>
