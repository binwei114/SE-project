<script setup lang="ts">
import { computed } from 'vue'
import { useRoute } from 'vue-router'

import { useAccountDisplay } from '../auth/accountDisplay'
import { resolveReturnTo } from '../auth/returnTo'
import { useChatSession } from '../composables/useChatSession'
import DisplayNameEditor from './DisplayNameEditor.vue'

const { startNew } = useChatSession()
const route = useRoute()

const { name, initial, maskedEmail, isAuthenticated } = useAccountDisplay()

// 游客点击登录后回到当前页；目标地址统一交给安全解析器，不手工拼接。
const loginHref = computed(() => {
  const target = resolveReturnTo(route.fullPath)
  return `/login?returnTo=${encodeURIComponent(target)}`
})
</script>
<template>
  <aside class="explore-sidebar" aria-label="探索导航">
    <RouterLink class="explore-new" to="/" @click="startNew">＋ 新对话</RouterLink>
    <RouterLink to="/mentors" aria-current="page">导师探索</RouterLink>
    <RouterLink to="/compare">我的收藏</RouterLink>
    <div class="explore-account">
      <template v-if="isAuthenticated">
        <span class="initial-avatar">{{ initial }}</span>
        <div class="explore-account-text">
          <div>{{ name }}<small>{{ maskedEmail }}</small></div>
          <DisplayNameEditor />
        </div>
      </template>
      <RouterLink v-else class="explore-login" :to="loginHref">
        未登录 · 去登录
      </RouterLink>
    </div>
  </aside>
</template>

<style scoped>
.explore-account-text {
  min-width: 0;
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 2px;
}
</style>
