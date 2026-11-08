<script setup lang="ts">
import { computed } from 'vue'
import { useRoute } from 'vue-router'

const route = useRoute()
const isChat = computed(() => route.name === 'chat')
</script>

<template>
  <div class="app-shell" :class="{ 'app-shell--chat': isChat }">
    <header class="site-header">
      <div class="header-content">
        <RouterLink class="brand" to="/">科研方向与导师规划</RouterLink>
        <nav aria-label="主导航">
          <RouterLink to="/">AI 对话</RouterLink>
          <RouterLink to="/mentors" :class="{ 'router-link-exact-active': route.path.startsWith('/mentors') }">导师库</RouterLink>
          <RouterLink to="/submit">提交资料</RouterLink>
          <RouterLink to="/test/hello">Hello demo</RouterLink>
        </nav>
      </div>
    </header>
    <main>
      <RouterView />
    </main>
  </div>
</template>
