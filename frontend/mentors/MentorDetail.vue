<script setup lang="ts">
import { ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import type { MentorDto } from '../src/api/mentors'
import { ApiError, fetchMentor } from '../src/api/mentors'
import './style.css'

const route = useRoute()
const mentor = ref<MentorDto | null>(null)
const loading = ref(true)
const notFound = ref(false)
const loadError = ref('')

async function loadMentor(id: unknown) {
  loading.value = true
  notFound.value = false
  loadError.value = ''
  mentor.value = null
  try {
    mentor.value = await fetchMentor(String(id))
  } catch (err) {
    if (err instanceof ApiError && err.status === 404) notFound.value = true
    else loadError.value = err instanceof Error ? err.message : '导师详情加载失败'
  } finally {
    loading.value = false
  }
}

watch(() => route.params.id, id => { void loadMentor(id) }, { immediate: true })
</script>

<template>
  <div class="mentor-detail">
    <RouterLink class="back-link" to="/mentors">← 返回导师目录</RouterLink>
    <p v-if="loading" role="status">正在加载导师详情…</p>
    <section v-else-if="notFound" class="profile-not-found"><h1>未找到该导师</h1><p>请返回导师目录查看现有示例条目。</p></section>
    <section v-else-if="loadError" class="profile-not-found"><h1>加载失败</h1><p>{{ loadError }}</p><button class="reset-filters" type="button" @click="loadMentor(route.params.id)">重试</button></section>
    <template v-else-if="mentor">
      <div class="profile-heading"><div><p class="profile-college">北京大学 · {{ mentor.college }}</p><h1>{{ mentor.name }}<span class="profile-title">{{ mentor.title }}</span></h1></div><span class="sample-badge">虚构示例导师</span></div>
      <div class="profile-layout">
        <aside class="profile-facts">
          <h2>基本信息</h2>
          <dl><dt>职称</dt><dd>{{ mentor.title }}</dd><dt>所属学院</dt><dd>{{ mentor.college }}</dd><template v-if="mentor.major"><dt>专业</dt><dd>{{ mentor.major }}</dd></template></dl>
          <h3>研究方向</h3><div class="mentor-tags"><span v-for="item in mentor.research_directions" :key="item">{{ item }}</span></div>
          <h3>方向标签</h3><div class="mentor-tags"><span v-for="tag in mentor.tags" :key="tag">{{ tag }}</span></div>
          <h3>学术主页</h3><p><a :href="mentor.homepage_url" target="_blank" rel="noopener noreferrer">{{ mentor.homepage_url }}</a></p><p class="sample-link-note">示例链接使用 example.com 保留域名，非真实主页。</p>
        </aside>
        <div class="profile-content">
          <section><h2>研究简介</h2><p>{{ mentor.description }}</p></section>
          <section><h2>研究课题</h2><ol class="topic-list"><li v-for="topic in mentor.topics" :key="topic">{{ topic }}</li></ol></section>
          <section><h2>论文</h2><div v-for="paper in mentor.papers" :key="paper.title" class="paper-row"><div><h3>{{ paper.title }}</h3><a :href="paper.url" target="_blank" rel="noopener noreferrer"><small>{{ paper.url }}</small></a></div></div></section>
          <section class="source-section"><h2>信息来源</h2><p>本页人物、简介、课题与论文均为虚构示例，链接使用 example.com 保留域名。正式条目将在此展示经核验的来源链接。</p></section>
        </div>
      </div>
    </template>
  </div>
</template>
