<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { colleges, mentors } from './data'
import entranceData from './entrances.json'
import './style.css'

const route = useRoute()
const search = ref('')
const page = ref(1)
const pageSize = 40
const activeCollege = computed(() => colleges.some(college => college.id === route.hash.slice(1)) ? route.hash.slice(1) : 'all')
const title = computed(() => colleges.find(college => college.id === activeCollege.value)?.name ?? '全部院系')
const entries = entranceData.entries
const withProfile = entries.filter(entry => entry.profile_urls.length).length
const filtered = computed(() => {
  const query = search.value.trim().toLocaleLowerCase()
  return entries.filter(entry => (activeCollege.value === 'all' || entry.college_id === activeCollege.value)
    && (!query || [entry.name, entry.unit, ...entry.directories.flatMap(directory => directory.category_path)].join(' ').toLocaleLowerCase().includes(query)))
    .sort((a, b) => a.name.localeCompare(b.name, 'zh-CN') || a.unit.localeCompare(b.unit, 'zh-CN'))
})
const pageCount = computed(() => Math.max(1, Math.ceil(filtered.value.length / pageSize)))
const visible = computed(() => filtered.value.slice((page.value - 1) * pageSize, page.value * pageSize))
watch([activeCollege, search], () => { page.value = 1 })
function count(id: string) { return entries.filter(entry => entry.college_id === id).length }
function categories(entry: typeof entries[number]) {
  return [...new Set(entry.directories.map(directory => directory.category_path.join(' / ')))].join('；')
}
function detailId(entry: typeof entries[number]) {
  return mentors.find(mentor => mentor.sourceKind && entry.profile_urls.includes(mentor.homepageUrl ?? ''))?.id
}
</script>

<template>
  <div class="mentor-library">
    <div class="library-heading"><div><h1>导师库</h1><p class="description">按院系查找教师，直接访问官方个人主页。</p></div></div>
    <div class="library-meta"><span>北京大学 · 八个院系</span><span>{{ entries.length }} 条目录记录 · {{ withProfile }} 条已关联个人主页</span></div>
    <section class="entrance-search" aria-label="查找教师">
      <label>搜索教师<input v-model="search" type="search" placeholder="姓名、院系或官方分类" /></label>
      <span aria-live="polite">找到 {{ filtered.length }} 条记录</span>
    </section>
    <div class="directory-layout">
      <aside class="directory-guide">
        <h2>院系目录</h2>
        <RouterLink :to="{ path: '/mentors' }" :class="{ 'field-active': activeCollege === 'all' }"><span>全部院系</span><small>{{ entries.length }} 条</small></RouterLink>
        <RouterLink v-for="college in colleges" :key="college.id" :to="{ path: '/mentors', hash: `#${college.id}` }" :class="{ 'field-active': activeCollege === college.id }"><span>{{ college.name }}</span><small>{{ count(college.id) }} 条</small></RouterLink>
      </aside>
      <section class="field-group entrance-board" aria-labelledby="field-title">
        <header class="board-heading"><h2 id="field-title">{{ title }}</h2><span class="branch-count">{{ filtered.length }} 条记录</span></header>
        <div v-if="!visible.length" class="entrance-empty">没有找到匹配的教师。</div>
        <div v-for="entry in visible" :key="entry.id" class="entrance-row">
          <div class="entrance-person"><strong>{{ entry.name }}</strong><small>{{ entry.unit }}</small></div>
          <div class="entrance-category">{{ categories(entry) }}</div>
          <div class="entrance-links">
            <template v-if="entry.profile_urls.length"><a v-for="(url, index) in entry.profile_urls" :key="url" :href="url" target="_blank" rel="noopener noreferrer">{{ entry.profile_urls.length === 1 ? '教师主页' : `主页 ${index + 1}` }} ↗</a></template>
            <a v-else :href="entry.directories[0]?.url" target="_blank" rel="noopener noreferrer">官网目录 ↗</a>
            <RouterLink v-if="detailId(entry)" :to="`/mentors/${detailId(entry)}`" class="entrance-detail">查看资料</RouterLink>
          </div>
        </div>
        <footer class="entrance-pagination">
          <span>第 {{ page }} / {{ pageCount }} 页</span>
          <button type="button" :disabled="page <= 1" @click="page--">上一页</button>
          <button type="button" :disabled="page >= pageCount" @click="page++">下一页</button>
        </footer>
      </section>
    </div>
  </div>
</template>

<style scoped>
.entrance-search { display: flex; align-items: end; justify-content: space-between; gap: 20px; margin: 20px 0 28px; }
.entrance-search label { display: flex; flex-direction: column; gap: 8px; width: min(480px, 100%); font-size: 12px; color: var(--color-text-secondary); }
.entrance-search input { padding: 12px 14px; border: 1px solid var(--color-border); border-radius: 5px; font: inherit; font-size: 14px; background: white; color: var(--color-text); }
.entrance-search input:focus-visible { outline: 2px solid var(--color-accent); outline-offset: 2px; }
.entrance-search > span { font-size: 12px; color: var(--color-text-secondary); padding-bottom: 12px; white-space: nowrap; }
.entrance-row { display: grid; grid-template-columns: 140px minmax(120px, 1fr) minmax(110px, 180px); align-items: center; gap: 20px; padding: 20px; border-top: 1px solid var(--color-border); }
.entrance-row:hover { background: #fcf7f7; }
.entrance-person { display: flex; flex-direction: column; gap: 5px; }
.entrance-person strong { font-size: 16px; }
.entrance-category { font-size: 12px; color: var(--color-text-secondary); line-height: 1.9; }
.entrance-links { display: flex; justify-content: flex-end; flex-wrap: wrap; gap: 10px 14px; font-size: 12px; }
.entrance-detail { color: var(--color-text-secondary); }
.entrance-pagination { display: flex; justify-content: flex-end; align-items: center; gap: 10px; padding: 20px; border-top: 1px solid var(--color-border); font-size: 12px; }
.entrance-pagination span { margin-right: auto; color: var(--color-text-secondary); }
.entrance-pagination button { border: 1px solid var(--color-border); border-radius: 4px; background: white; color: var(--color-primary); padding: 7px 12px; cursor: pointer; }
.entrance-pagination button:disabled { opacity: .4; cursor: default; }
.entrance-empty { padding: 40px; text-align: center; color: var(--color-text-secondary); }
@media (max-width: 640px) { .entrance-row { grid-template-columns: minmax(0, 1fr) auto; gap: 10px 16px; } .entrance-category { grid-row: 2; grid-column: 1 / -1; } .entrance-links { max-width: 160px; } .entrance-search { align-items: stretch; flex-direction: column; gap: 10px; } }
</style>
