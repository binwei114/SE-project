<script setup lang="ts">
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import { collegeName, mentors } from './data'
import './style.css'

const route = useRoute()
const mentor = computed(() => mentors.find(item => item.id === route.params.id))
const isPilot = computed(() => mentor.value?.sourceKind === 'pilot')
</script>

<template>
  <div class="mentor-detail">
    <RouterLink class="back-link" to="/mentors">← 返回导师目录</RouterLink>
    <template v-if="mentor">
      <div class="profile-heading"><div><p class="profile-college">北京大学 · {{ collegeName(mentor.collegeId) }}</p><h1>{{ mentor.name }}<span class="profile-title">{{ mentor.title }}</span></h1></div><span v-if="!isPilot" class="sample-badge">虚构示例导师</span></div>
      <div class="profile-layout">
        <aside class="profile-facts">
          <h2>基本信息</h2>
          <dl><dt>职称</dt><dd>{{ mentor.title }}</dd><dt>所属学院</dt><dd>{{ collegeName(mentor.collegeId) }}</dd><template v-if="isPilot"><dt>所属研究所</dt><dd>{{ mentor.institute || '来源未提供' }}</dd><dt>公开邮箱</dt><dd>{{ mentor.email || '尚未提取到' }}</dd><dt>官网分类</dt><dd v-for="(path, index) in mentor.categoryPaths" :key="index">{{ path.join(' / ') }}</dd></template></dl>
          <h3>{{ isPilot ? '院系个人页' : '学术主页' }}</h3><a v-if="mentor.homepageUrl" :href="mentor.homepageUrl" target="_blank" rel="noopener noreferrer">查看官网原文 ↗</a><p v-else class="sample-link-note">示例导师暂无真实学术主页。</p>
        </aside>
        <div class="profile-content">
          <section><h2>研究简介</h2><p class="profile-intro">{{ mentor.intro }}</p></section>
          <section><h2>研究课题</h2><ol v-if="mentor.topics.length" class="topic-list"><li v-for="topic in mentor.topics" :key="topic">{{ topic }}</li></ol><p v-else>暂无具体课题信息。</p></section>
          <section v-if="isPilot"><h2>公开招生说明</h2><p v-if="!mentor.admissions?.length">暂无招生信息。</p><div v-for="(admission, index) in mentor.admissions" :key="index" class="profile-admission"><p>{{ admission.levels.map(level => level === 'masters' ? '硕士' : '博士').join('、') }} · {{ admission.year || '年份未明确' }}</p><blockquote>{{ admission.quote }}</blockquote><a :href="admission.url" target="_blank" rel="noopener noreferrer">招生原文 ↗</a></div></section>
          <section><h2>论文</h2><p v-if="isPilot && !mentor.papers.length">暂无论文信息。</p><div v-for="(paper, index) in mentor.papers" :key="index" class="paper-row"><span class="paper-year">{{ paper.year ?? '年份未提供' }}</span><div><h3><a v-if="paper.url" :href="paper.url" target="_blank" rel="noopener noreferrer">{{ paper.title }} ↗</a><span v-else>{{ paper.title }}</span></h3><a v-if="paper.source_url" :href="paper.source_url" target="_blank" rel="noopener noreferrer">来源 ↗</a><small v-else-if="!isPilot">虚构论文，暂无原文链接</small></div></div></section>
        </div>
      </div>
    </template>
    <section v-else class="profile-not-found"><h1>未找到该导师</h1><p>请返回导师目录查看现有条目。</p></section>
  </div>
</template>
