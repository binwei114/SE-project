<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import type { MentorDto } from '../src/api/mentors'
import { fetchMentors } from '../src/api/mentors'
import { colleges, directions, directionGroups } from './data'
import './style.css'

const route = useRoute()
const byDirection = computed(() => route.query.by === 'direction')
const entries = computed(() => byDirection.value ? directionGroups : colleges)
const activeEntry = computed(() => {
  const direct = entries.value.find(entry => route.hash === `#${entry.id}`)
  if (direct || !byDirection.value) return direct ?? colleges[0]!
  return directionGroups.find(group => group.directionIds.includes(route.hash.slice(1))) ?? directionGroups[0]!
})

const mentors = ref<MentorDto[]>([])
const loading = ref(true)
const loadError = ref('')

async function loadMentors() {
  loading.value = true
  loadError.value = ''
  try {
    const result = await fetchMentors({ pageSize: 100 })
    mentors.value = result.items
  } catch (err) {
    loadError.value = err instanceof Error ? err.message : '导师数据加载失败'
  } finally {
    loading.value = false
  }
}
onMounted(loadMentors)

const search = ref('')
const selectedTags = ref<string[]>([])
const title = ref('')
const sort = ref('default')
const tags = computed(() => [...new Set(mentors.value.flatMap(mentor => mentor.tags))])
const titles = computed(() => [...new Set(mentors.value.map(mentor => mentor.title))])
const filtering = computed(() => !!search.value.trim() || selectedTags.value.length > 0 || !!title.value)
const filteredMentors = computed(() => {
  const query = search.value.trim().toLocaleLowerCase()
  const result = mentors.value.filter(mentor => {
    const text = [mentor.name, mentor.college, mentor.description, ...mentor.tags, ...mentor.topics, ...mentor.papers.map(paper => paper.title)].join(' ').toLocaleLowerCase()
    return (!query || text.includes(query)) && (!title.value || mentor.title === title.value)
      && selectedTags.value.every(tag => mentor.tags.includes(tag))
  })
  return sort.value === 'papers' ? [...result].sort((a, b) => b.papers.length - a.papers.length || a.name.localeCompare(b.name, 'zh-CN')) : result
})
function resetFilters() {
  search.value = ''; selectedTags.value = []; title.value = ''; sort.value = 'default'
}
function collegeNameOf(id: string) {
  return colleges.find(college => college.id === id)?.name ?? id
}
function entryCount(id: string) {
  if (!byDirection.value) return filteredMentors.value.filter(mentor => mentor.college === collegeNameOf(id)).length
  const group = directionGroups.find(group => group.id === id)!
  const names = new Set(directions.filter(direction => group.directionIds.includes(direction.id)).map(direction => direction.name))
  return filteredMentors.value.filter(mentor => mentor.research_directions.some(item => names.has(item))).length
}
const sections = computed(() => {
  if (!byDirection.value) return [{ id: activeEntry.value.id, name: activeEntry.value.name, mentors: filteredMentors.value.filter(mentor => mentor.college === activeEntry.value.name) }]
  const group = directionGroups.find(group => group.id === activeEntry.value.id)!
  return group.directionIds.map(id => {
    const direction = directions.find(direction => direction.id === id)!
    return { id, name: direction.name, mentors: filteredMentors.value.filter(mentor => mentor.research_directions.includes(direction.name)) }
  })
})
const mentorCount = computed(() => new Set(sections.value.flatMap(section => section.mentors.map(mentor => mentor.id))).size)
</script>

<template>
  <div class="mentor-library">
    <div class="library-heading">
      <div><h1>导师库</h1><p class="description">按学院或研究方向浏览导师，了解研究内容与课题。</p></div>
      <span class="sample-badge">UI 原型 · 虚构示例</span>
    </div>
    <div class="library-meta"><span>北京大学 / EECS 及相关交叉院系</span><span>{{ mentors.length }} 位示例导师 · {{ colleges.length }} 个院系</span></div>
    <section class="library-filters" aria-label="搜索与筛选">
      <div class="filter-controls">
        <label class="search-control">搜索<input v-model="search" type="search" placeholder="姓名、方向、课题或论文" /></label>
        <label>职称<select v-model="title"><option value="">全部职称</option><option v-for="item in titles" :key="item">{{ item }}</option></select></label>
        <label>排序<select v-model="sort"><option value="default">默认顺序</option><option value="papers">论文数量降序</option></select></label>
        <button class="reset-filters" type="button" @click="resetFilters">重置</button>
      </div>
      <details class="tag-filter"><summary>研究标签 <span>{{ selectedTags.length ? `已选 ${selectedTags.length} 项` : '选择标签' }}</span></summary><div class="tag-options"><label v-for="tag in tags" :key="tag" :class="{ checked: selectedTags.includes(tag) }"><input v-model="selectedTags" type="checkbox" :value="tag" />{{ tag }}</label></div></details>
      <p class="filter-note" aria-live="polite">当前条件匹配 {{ filteredMentors.length }} 位示例导师。多标签同时满足；数量按条目计数，非 CSRankings 会议加权排名。</p>
    </section>
    <div class="browse-switch" aria-label="浏览方式">
      <RouterLink :to="{ path: '/mentors', hash: byDirection ? '#computer' : route.hash }" :class="{ selected: !byDirection }" :aria-current="!byDirection ? 'true' : undefined">按学院</RouterLink>
      <RouterLink :to="{ path: '/mentors', query: { by: 'direction' }, hash: byDirection ? route.hash : '#intelligent' }" :class="{ selected: byDirection }" :aria-current="byDirection ? 'true' : undefined">按方向</RouterLink>
    </div>
    <p v-if="loading" class="filter-note" role="status">正在从后端加载导师数据…</p>
    <p v-else-if="loadError" class="filter-error" role="alert">导师数据加载失败：{{ loadError }} <button class="reset-filters" type="button" @click="loadMentors">重试</button></p>
    <div v-else class="directory-layout">
      <aside class="directory-guide">
        <h2>{{ byDirection ? '研究方向' : '院系目录' }}</h2>
        <RouterLink v-for="entry in entries" :key="entry.id" :to="{ path: '/mentors', query: byDirection ? { by: 'direction' } : {}, hash: `#${entry.id}` }" :class="{ 'field-active': activeEntry.id === entry.id }" :aria-current="activeEntry.id === entry.id ? 'true' : undefined"><span>{{ entry.name }}</span><small>{{ entryCount(entry.id) }} 位</small></RouterLink>
        <p>{{ byDirection ? '五组导航为项目归并，二级领域参考 UCB EECS。导师可归属多个方向。' : '选择院系查看导师，研究方向以标签展示。' }}</p>
        <a v-if="!byDirection" class="taxonomy-source" href="https://www.pku.edu.cn/department.html" target="_blank" rel="noopener noreferrer">北大官方院系列表 ↗</a>
        <a v-else class="taxonomy-source" href="https://www2.eecs.berkeley.edu/Research/Areas/" target="_blank" rel="noopener noreferrer">UCB EECS 研究领域 ↗</a>
      </aside>
      <div class="directory">
        <section class="field-group" aria-labelledby="field-title">
          <header class="board-heading"><h2 id="field-title">{{ activeEntry.name }}</h2><span class="branch-count">{{ mentorCount }} 位示例导师</span></header>
          <component :is="byDirection ? 'details' : 'div'" v-for="section in sections" :key="`${activeEntry.id}-${section.id}`" :class="{ 'area-group': byDirection }" :open="byDirection && (section.id === route.hash.slice(1) || (filtering && section.mentors.length > 0))">
            <summary v-if="byDirection"><span class="disclosure" aria-hidden="true">›</span><span>{{ section.name }}</span><span class="branch-count">{{ section.mentors.length }} 位</span></summary>
            <div class="mentor-rows">
            <RouterLink v-for="mentor in section.mentors" :key="mentor.id" :to="`/mentors/${mentor.id}`" class="mentor-row">
              <span class="mentor-identity"><strong>{{ mentor.name }}</strong><small>{{ mentor.title }}<template v-if="byDirection"> · {{ mentor.college }}</template></small></span>
              <span class="mentor-tags"><span v-for="tag in mentor.tags" :key="tag">{{ tag }}</span></span>
              <span class="paper-count"><strong>{{ mentor.papers.length }} 篇示例论文</strong></span>
              <span class="detail-link">查看简介 <span aria-hidden="true">↗</span></span>
            </RouterLink>
          </div>
          <p v-if="!section.mentors.length" class="empty-area">{{ byDirection ? '此方向暂无符合条件的示例导师。' : '此院系暂无符合条件的示例导师。' }}</p>
          </component>
        </section>
        <p class="directory-footnote">所有人物、院系归属、研究内容与论文均为虚构，仅用于界面演示。信息科学技术学院为本科生学院，此处按相关学科学院与研究院展示。</p>
      </div>
    </div>
  </div>
</template>
