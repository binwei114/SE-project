<script setup lang="ts">
import { useChatSession } from '../composables/useChatSession'
const { startNew } = useChatSession()
</script>
<template>
  <aside class="explore-sidebar" aria-label="探索导航">
    <RouterLink class="explore-new" to="/" @click="startNew">＋ 新对话</RouterLink>
    <RouterLink to="/mentors" aria-current="page">导师探索</RouterLink>
    <RouterLink :to="{ path: '/mentors', query: { research_direction: '自然语言处理', page: '1' } }">大模型与教育应用</RouterLink>
    <span class="future-feature">收藏（后续迭代）</span>
    <div class="explore-account"><span class="initial-avatar">J</span><div>Jimmy Wang<small>示例账号</small></div></div>
  </aside>
</template>
