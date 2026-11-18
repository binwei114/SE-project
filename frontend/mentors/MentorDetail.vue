<script setup lang="ts">
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import { collegeName, mentors } from './data'
import './style.css'

const route = useRoute()
const mentor = computed(() => mentors.find(item => item.id === route.params.id))
</script>

<template>
  <div class="mentor-detail">
    <RouterLink class="back-link" to="/mentors">← 返回导师目录</RouterLink>
    <template v-if="mentor">
      <div class="profile-heading"><div><p class="profile-college">北京大学 · {{ collegeName(mentor.collegeId) }}</p><h1>{{ mentor.name }}<span class="profile-title">{{ mentor.title }}</span></h1></div><span class="sample-badge">虚构示例导师</span></div>
      <div class="profile-layout">
        <aside class="profile-facts">
          <h2>基本信息</h2>
          <dl><dt>职称</dt><dd>{{ mentor.title }}</dd><dt>所属学院</dt><dd>{{ collegeName(mentor.collegeId) }}</dd></dl>
          <h3>方向标签</h3><div class="mentor-tags"><span v-for="tag in mentor.tags" :key="tag">{{ tag }}</span></div>
          <h3>学术主页</h3><p class="sample-link-note">示例导师暂无真实学术主页。</p>
        </aside>
        <div class="profile-content">
          <section><h2>研究简介</h2><p>{{ mentor.intro }}</p></section>
          <section><h2>研究课题</h2><ol class="topic-list"><li v-for="topic in mentor.topics" :key="topic">{{ topic }}</li></ol></section>
          <section><h2>论文</h2><div v-for="paper in mentor.papers" :key="paper.title" class="paper-row"><span class="paper-year">{{ paper.year }}</span><div><h3>{{ paper.title }}</h3><small>虚构论文，暂无原文链接</small></div></div></section>
          <section class="source-section"><h2>信息来源</h2><p>本页为 UI 设计示例，人物、简介、课题与论文均为虚构。正式条目将在此展示经核验的来源链接。</p></section>
        </div>
      </div>
    </template>
    <section v-else class="profile-not-found"><h1>未找到该导师</h1><p>请返回导师目录查看现有示例条目。</p></section>
  </div>
</template>
