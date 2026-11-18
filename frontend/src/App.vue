<script setup lang="ts">
import { computed } from 'vue'
import { useRoute, type RouteLocationRaw } from 'vue-router'
import { isSampleMode } from './api/mode'
import ExploreSidebar from './components/ExploreSidebar.vue'
const route = useRoute()
const usingSample = isSampleMode()
const isChat = computed(() => route.name === 'chat')
const isLibrary = computed(() => route.name === 'mentors')
const isDetail = computed(() => route.name === 'mentor-detail')
const loginTo = computed<RouteLocationRaw>(() => route.name === 'login'
  ? '/login'
  : { path: '/login', query: { returnTo: route.fullPath } })
</script>

<template>
  <div class="app-shell" :class="{ 'app-shell--chat': isChat, 'app-shell--library': isLibrary, 'app-shell--detail': isDetail }">
    <header class="site-header">
      <div class="header-content">
        <RouterLink class="brand" to="/">未名研途</RouterLink>
        <nav aria-label="主导航">
          <RouterLink to="/mentors" :class="{ 'router-link-exact-active': route.path.startsWith('/mentors') }">探索导师</RouterLink>
          <RouterLink to="/">对话</RouterLink>
          <RouterLink to="/submit">提交资料</RouterLink>
          <RouterLink :to="loginTo">登录</RouterLink>
        </nav>
      </div>
    </header>
    <div v-if="usingSample" class="sample-banner" role="status">样例模式 · 全部为虚构示例 · 提交不入库 · 不代表真实后端联调</div>
    <main>
      <ExploreSidebar v-if="isLibrary" />
      <RouterView />
    </main>
  </div>
</template>

<style scoped>
.sample-banner { padding: 6px 18px; background: #fff3df; color: #694709; border-bottom: 1px solid #ead5b0; font-size: 12px; text-align: center; flex-shrink: 0; }
</style>
