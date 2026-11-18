<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

type Proof = {
  url: string
  snippet?: string
  method?: string
  image_artifacts?: string[]
  recognition?: { text?: string; uncertain?: boolean; artifact?: string }[]
}
type Person = {
  id: string; name: string; title: string | null; affiliations: string[]
  homepage_url: string; email: string | null; email_status: string
  description_kind?: string; summary_status?: string; supplementary_sources?: string[]
  institute: string | null; research_directions: string[]; description: string | null; topics: string[]
  directories: { url: string; unit: string; category_path: string[] }[]
  evidence: Record<string, Proof[]>
  admissions: { levels: string[]; quote: string; url: string; year: number | null; status: string; hosting_unit: string | null }[]
  papers: { title: string; year: number | null; url: string | null; source_url: string }[]
}
type Batch = {
  batch: { id: string; collected_at: string; collector: string; review: { status: string } }
  people: Person[]
  failures: { url: string; status: string }[]
}
const data = ref<Batch | null>(null)
const error = ref(false)
const search = ref('')
const base = `${import.meta.env.BASE_URL}pilot/`
const people = computed(() => {
  const query = search.value.trim().toLocaleLowerCase()
  return (data.value?.people ?? []).filter(person => [person.name, person.title, ...person.affiliations, ...person.research_directions].join(' ').toLocaleLowerCase().includes(query))
})
const collected = computed(() => data.value ? new Intl.DateTimeFormat('zh-CN', { timeZone: 'Asia/Shanghai', dateStyle: 'medium', timeStyle: 'short' }).format(new Date(data.value.batch.collected_at)) : '')
const categories = computed(() => [...new Set(data.value?.people.flatMap(p => p.directories.map(d => `${d.unit} / ${d.category_path.join(' / ')}`)) ?? [])])
function images(person: Person) {
  return [...new Set(Object.values(person.evidence).flatMap(proofs => proofs.flatMap(proof => proof.image_artifacts ?? [])))]
}
function proofList(person: Person) {
  const labels: Record<string, string> = { name: '姓名', title: '职称', affiliations: '任职单位', research_directions: '研究方向', institute: '所属研究所', email: '邮箱', description: '简介', topics: '课题' }
  return Object.entries(person.evidence).filter(([key]) => key in labels).flatMap(([key, proofs]) => proofs.map(proof => ({ ...proof, label: labels[key] })))
}
function status(value: string) {
  return ({ robots_unavailable: 'robots 规则读取失败，待人工处理', javascript_required: '需要 JavaScript，待浏览器读取' } as Record<string, string>)[value] ?? value
}
async function load() {
  error.value = false
  try {
    const response = await fetch(`${base}candidates.json`)
    if (!response.ok) throw new Error('batch unavailable')
    data.value = await response.json() as Batch
  } catch {
    error.value = true
  }
}
onMounted(load)
</script>

<template>
  <div class="pilot-page">
    <div class="pilot-heading">
      <div><p class="pilot-eyebrow">导师信息采集 / 首批样本</p><h1>真实导师 · 试采预览</h1><p class="pilot-subtitle">从院系官网采集，按原始目录呈现，逐项保留来源。</p></div>
      <span class="pilot-badge">待独立复核</span>
    </div>
    <p v-if="error" class="pilot-notice" role="alert">暂时无法加载试采批次。请确认已导出数据。<button type="button" @click="load">重新加载</button></p>
    <p v-else-if="!data" role="status">正在读取试采结果…</p>
    <template v-if="data">
      <div class="pilot-notice"><strong>这是采集候选，不代表已审核发布。</strong> 邮箱识别和缺失字段仍需人工核对；未查到招生信息不等于不招生。</div>
      <dl class="pilot-metrics">
        <div><dt>本批教师</dt><dd>{{ data.people.length }} <small>位真实人物</small></dd></div>
        <div><dt>独立复核通过</dt><dd>0 <small>位</small></dd></div>
        <div><dt>待处理来源</dt><dd>{{ data.failures.length }} <small>项</small></dd></div>
        <div><dt>采集时间 · 北京时间</dt><dd class="pilot-date">{{ collected }}<small>采集人 {{ data.batch.collector }}</small></dd></div>
      </dl>
      <div class="pilot-layout">
        <aside class="pilot-sidebar">
          <h2>院系官网分类</h2>
          <p v-for="category in categories" :key="category">{{ category }}</p>
          <span class="pilot-sidebar-count">{{ data.people.length }} 位 · 当前试采范围</span>
          <p class="pilot-muted">其他院系尚未采入本批。研究方向仅作为标签，不改变官网分类。</p>
          <RouterLink to="/mentors">查看原演示导师库 ↗</RouterLink>
          <a :href="`${base}candidates.json`" download="mentor-pilot.json">下载候选数据 ↓</a>
        </aside>
        <section aria-label="试采教师列表">
          <div class="pilot-list-heading"><h2>计算机学院 <small>{{ people.length }} 位</small></h2><label><span class="pilot-sr-only">搜索教师、职称或研究方向</span><input v-model="search" type="search" placeholder="搜索姓名、职称或方向" /></label></div>
          <p v-if="!people.length" class="pilot-empty" role="status">没有匹配的试采教师，请调整搜索条件。</p>
          <article v-for="person in people" :key="person.id" class="pilot-person" :aria-labelledby="`name-${person.id}`">
            <header><div><p class="pilot-unit">{{ person.affiliations.join(' · ') }}</p><h2 :id="`name-${person.id}`">{{ person.name }} <span>{{ person.title || '职称未提供' }}</span></h2></div><a :href="person.homepage_url" target="_blank" rel="noopener noreferrer">院系原文 ↗</a></header>
            <div class="pilot-tags"><span v-for="direction in person.research_directions" :key="direction">{{ direction }}</span><span v-if="!person.research_directions.length">研究方向未提供</span></div>
            <dl class="pilot-facts">
              <div><dt>公开邮箱</dt><dd>{{ person.email || '本批尚无可用邮箱候选' }}<small>候选联系方式 · 待人工核对</small></dd></div>
              <div><dt>所属研究所</dt><dd>{{ person.institute || '来源未提供' }}</dd></div>
              <div><dt>研究简介<small v-if="person.description_kind === 'model_summary'" class="pilot-summary-label">AI 总结 · 待核实</small></dt><dd>{{ person.description || '本批未提取到完整简介，请查看院系原文。' }}<div v-if="person.evidence.description?.length" class="pilot-summary-sources"><a v-for="(proof, i) in person.evidence.description" :key="i" :href="proof.url" target="_blank" rel="noopener noreferrer">[依据 {{ i + 1 }}] ↗</a></div></dd></div>
              <div><dt>研究课题</dt><dd>{{ person.topics.join('；') || '本批未提取到' }}</dd></div>
            </dl>
            <section class="pilot-admissions"><h3>公开招生说明</h3><p v-if="!person.admissions.length">未查到公开招生信息<span>不据此判断招生资格或当前名额。</span></p><div v-for="(admission, i) in person.admissions" :key="i"><p>{{ admission.levels.map(level => level === 'masters' ? '硕士' : '博士').join('、') }} · {{ admission.year || '年份未明确' }} · 当前名额未核实</p><blockquote>{{ admission.quote }}</blockquote><a :href="admission.url" target="_blank" rel="noopener noreferrer">招生原文 ↗</a></div></section>
            <details class="pilot-evidence"><summary>字段来源与图片证据 <span>{{ proofList(person).length }} 条字段依据</span></summary><div class="pilot-evidence-body"><ul><li v-for="(proof, i) in proofList(person)" :key="i"><strong>{{ proof.label }}</strong><span><small v-if="proof.method === 'model_summary'">模型整理依据 · </small>{{ proof.snippet || '见来源原文' }}</span><a :href="proof.url" target="_blank" rel="noopener noreferrer">来源 ↗</a></li></ul><figure v-for="image in images(person)" :key="image"><img :src="`${base}${image}`" alt="邮箱中以图片表示的字符，须结合原文核对" /><figcaption>原始字符图片 · 仅作识别依据，须结合官网上下文核对</figcaption></figure></div></details>
            <details class="pilot-evidence"><summary>论文采集范围 <span>{{ person.papers.length }} 条已提取记录</span></summary><div class="pilot-evidence-body"><p>仅主页及其直接链接的论文页，不代表完整发表数量。</p><p v-if="!person.papers.length">本批未提取到论文条目，请查看官网与外部主页；不能据此判断发表数量。</p><p v-for="(paper, i) in person.papers" :key="i"><a v-if="paper.url" :href="paper.url" target="_blank" rel="noopener noreferrer">{{ paper.title }} ↗</a><span v-else>{{ paper.title }}（原文未提供论文直达链接）</span> · {{ paper.year || '年份未提供' }} · <a :href="paper.source_url" target="_blank" rel="noopener noreferrer">来源 ↗</a></p></div></details>
          </article>
        </section>
      </div>
      <section class="pilot-failures"><h2>待处理来源 <small>{{ data.failures.length }} 项</small></h2><p class="pilot-muted">这些页面未成功读取，相关信息可能尚未采全。</p><div v-for="failure in data.failures" :key="failure.url"><span>{{ status(failure.status) }}</span><a :href="failure.url" target="_blank" rel="noopener noreferrer">{{ failure.url }} ↗</a></div></section>
      <footer class="pilot-footer">批次 {{ data.batch.id }} · 尚未完成 20 人验收 · 独立复核后再决定正式入库</footer>
    </template>
  </div>
</template>

<style scoped>
.pilot-page { --line: #e5e1dd; --muted: #77716a; }
.pilot-heading { display: flex; justify-content: space-between; align-items: center; gap: 20px; margin-bottom: 28px; }
.pilot-eyebrow { font-size: 12px; letter-spacing: .12em; color: var(--color-primary); margin: 0 0 12px; }
.pilot-heading h1 { font-family: 'Songti SC', 'STSong', serif; font-size: 34px; letter-spacing: .03em; }
.pilot-subtitle { color: var(--muted); margin: 8px 0 0; }
.pilot-badge { border: 1px solid #d9c0a1; color: #805d32; background: #fcf5e9; padding: 6px 13px; border-radius: 4px; white-space: nowrap; }
.pilot-notice { padding: 15px 18px; border-left: 3px solid #a78655; color: #705d43; background: #f7f1e8; font-size: 13px; }
.pilot-notice strong { margin-right: 8px; }
.pilot-notice button { margin-left: 10px; cursor: pointer; }
.pilot-metrics { display: grid; grid-template-columns: 1fr 1fr 1fr 1.7fr; border-top: 1px solid var(--line); border-bottom: 1px solid var(--line); margin: 28px 0 36px; padding: 22px 0; gap: 18px; }
.pilot-metrics dt { color: var(--muted); font-size: 12px; margin-bottom: 8px; }
.pilot-metrics dd { margin: 0; font-size: 28px; line-height: 1.4; font-variant-numeric: tabular-nums; }
.pilot-metrics small { font-size: 12px; color: var(--muted); }
.pilot-metrics .pilot-date { font-size: 16px; padding-top: 5px; }
.pilot-date small { display: block; padding-top: 5px; }
.pilot-layout { display: grid; grid-template-columns: 220px minmax(0, 1fr); gap: 36px; align-items: start; }
.pilot-sidebar { position: sticky; top: 24px; border-left: 2px solid var(--color-primary); padding: 0 20px; }
.pilot-sidebar h2 { font-size: 14px; margin: 0 0 16px; }
.pilot-sidebar p { font-size: 13px; line-height: 1.9; }
.pilot-sidebar-count { font-size: 12px; color: var(--color-primary); }
.pilot-muted { color: var(--muted); font-size: 12px; }
.pilot-sidebar a { display: block; margin-top: 20px; font-size: 12px; }
.pilot-list-heading { display: flex; justify-content: space-between; align-items: center; gap: 16px; margin-bottom: 18px; }
.pilot-list-heading h2 { margin: 0; font-size: 17px; }
.pilot-list-heading small { font-weight: 400; margin-left: 8px; }
.pilot-list-heading input { width: 220px; max-width: 100%; padding: 9px 12px; border: 1px solid var(--line); background: white; border-radius: 4px; font: inherit; font-size: 12px; }
.pilot-list-heading input:focus-visible { outline: 2px solid var(--color-accent); outline-offset: 2px; }
.pilot-person { border: 1px solid var(--line); background: #fff; margin-bottom: 22px; padding: 25px 28px 0; border-radius: 5px; overflow: hidden; }
.pilot-person header { display: flex; justify-content: space-between; align-items: center; gap: 16px; }
.pilot-person header a { font-size: 12px; white-space: nowrap; }
.pilot-unit { color: var(--muted); font-size: 12px; margin: 0 0 4px; }
.pilot-person h2 { margin: 0; font-size: 25px; font-family: 'Songti SC', 'STSong', serif; }
.pilot-person h2 span { font-size: 13px; font-weight: 400; color: var(--muted); margin-left: 10px; font-family: 'PingFang SC', sans-serif; }
.pilot-tags { display: flex; flex-wrap: wrap; gap: 8px; margin: 20px 0; }
.pilot-tags span { font-size: 12px; padding: 3px 10px; border-radius: 3px; color: #805253; background: #f8f0ef; }
.pilot-facts { margin: 0 0 22px; }
.pilot-facts > div { display: grid; grid-template-columns: 92px minmax(0, 1fr); gap: 12px; padding: 8px 0; }
.pilot-facts dt { color: var(--muted); font-size: 12px; padding-top: 2px; }
.pilot-facts dd { margin: 0; font-size: 13px; overflow-wrap: anywhere; }
.pilot-summary-sources { display: flex; flex-wrap: wrap; gap: 10px; margin-top: 8px; font-size: 11px; }
.pilot-facts dt .pilot-summary-label { font-size: 10px; color: #805d32; }
.pilot-facts small { display: block; color: #95764f; font-size: 11px; margin-top: 3px; }
.pilot-admissions { border-top: 1px solid var(--line); padding: 15px 0 20px; }
.pilot-admissions h3 { font-size: 13px; margin: 0 0 7px; }
.pilot-admissions p { margin: 0; font-size: 13px; }
.pilot-admissions p span { display: block; color: var(--muted); font-size: 12px; margin-top: 4px; }
.pilot-evidence { margin: 0 -28px; border-top: 1px solid var(--line); font-size: 12px; }
.pilot-evidence summary { cursor: pointer; padding: 13px 28px; background: #fcfbfa; }
.pilot-evidence summary span { float: right; color: var(--muted); }
.pilot-evidence-body { padding: 6px 28px 20px; }
.pilot-evidence ul { list-style: none; padding: 0; }
.pilot-evidence li { display: grid; grid-template-columns: 64px minmax(0, 1fr) auto; gap: 12px; border-bottom: 1px solid #f0eeeb; padding: 9px 0; }
.pilot-evidence li span { overflow-wrap: anywhere; }
.pilot-evidence figure { margin: 16px 0 0; padding: 15px; background: #f7f5f1; }
.pilot-evidence img { display: block; max-width: 100%; min-height: 20px; }
.pilot-evidence figcaption { color: var(--muted); margin-top: 8px; font-size: 11px; }
.pilot-failures { border-top: 1px solid var(--line); padding-top: 15px; margin-top: 20px; }
.pilot-failures h2 { font-size: 16px; }
.pilot-failures > div { display: flex; gap: 20px; justify-content: space-between; padding: 12px 0; border-bottom: 1px solid var(--line); font-size: 12px; }
.pilot-failures a { overflow-wrap: anywhere; }
.pilot-footer { font-size: 11px; color: var(--muted); margin-top: 28px; overflow-wrap: anywhere; }
.pilot-empty { padding: 36px; text-align: center; border: 1px solid var(--line); color: var(--muted); }
.pilot-sr-only { position: absolute; width: 1px; height: 1px; padding: 0; overflow: hidden; clip-path: inset(50%); }
@media (max-width: 760px) { .pilot-layout { grid-template-columns: 1fr; gap: 24px; } .pilot-sidebar { position: static; } .pilot-metrics { grid-template-columns: 1fr 1fr; } .pilot-heading h1 { font-size: 27px; } .pilot-heading { align-items: flex-start; } .pilot-list-heading { flex-wrap: wrap; } .pilot-person { padding: 20px 18px 0; } .pilot-evidence { margin: 0 -18px; } .pilot-evidence summary { padding: 13px 18px; } .pilot-evidence-body { padding: 6px 18px 20px; } .pilot-failures > div { flex-direction: column; gap: 5px; } }
</style>
