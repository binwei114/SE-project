<script setup lang="ts">
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import ExploreSidebar from './components/ExploreSidebar.vue'
const route = useRoute()
const isChat = computed(() => route.name === 'chat')
const isLibrary = computed(() => route.name === 'mentors')
const isDetail = computed(() => route.name === 'mentor-detail')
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
          <span class="account-pending" title="校园账号功能将在后续迭代提供">账号</span>
        </nav>
      </div>
    </header>
    <main>
      <ExploreSidebar v-if="isLibrary" />
      <RouterView />
    </main>
  </div>
</template>
