<script setup lang="ts">
import { computed, onBeforeUnmount, useTemplateRef, watch } from 'vue'
import { useRoute, useRouter, type RouteLocationRaw } from 'vue-router'
import { useAccountDisplay } from '../auth/accountDisplay'
import { useAuth } from '../auth/useAuth'
import { useChatSession } from '../composables/useChatSession'
import ChatSidebar from './ChatSidebar.vue'
import DisplayNameEditor from './DisplayNameEditor.vue'

const props = defineProps<{
  loginTo: RouteLocationRaw
  logoutBusy: boolean
  blocked: boolean
}>()
const emit = defineEmits<{ logout: [] }>()
const open = defineModel<boolean>('open', { required: true })
const route = useRoute()
const router = useRouter()
const { status } = useAuth()
const { name, initial, maskedEmail, isAuthenticated } = useAccountDisplay()
const { startNew } = useChatSession()

const navigation = {
  chat: { name: 'chat', label: '对话' },
  links: [
    { group: '导师', name: 'mentors', detail: 'mentor-detail', label: '导师探索', public: true },
    { name: 'compare', label: '收藏与对比' },
    { group: '我的', name: 'interests', label: '我的兴趣' },
    { name: 'my-submissions', detail: 'my-submission', label: '我的提交' },
    { name: 'submit', label: '提交导师资料' },
  ],
}
const links = computed(() => navigation.links.filter(link => link.public || isAuthenticated.value))
const isChat = computed(() => route.name === navigation.chat.name)

const menu = useTemplateRef('menu')
const sidebar = useTemplateRef('sidebar')
const mobile = window.matchMedia('(width < 860px)')

function close() {
  open.value = false
}

function newChat() {
  startNew()
  close()
  if (!isChat.value) void router.push({ name: navigation.chat.name })
}

mobile.addEventListener('change', close)
onBeforeUnmount(() => mobile.removeEventListener('change', close))
watch([() => route.fullPath, status, () => props.blocked], close)
watch(open, (visible) => {
  if (!mobile.matches) return
  const target = visible ? sidebar.value?.querySelector<HTMLElement>('button:enabled, a') : menu.value
  target?.focus({ preventScroll: true })
}, { flush: 'post' })
</script>

<template>
  <button
    ref="menu"
    type="button"
    class="menu"
    aria-label="打开侧边栏"
    aria-controls="app-sidebar"
    :aria-expanded="open"
    :tabindex="open ? -1 : 0"
    @click="open = true"
  >
    <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true">
      <path d="M4 7h16M4 12h16M4 17h16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" />
    </svg>
  </button>
  <button v-if="open" class="backdrop" type="button" aria-label="关闭侧边栏" @click="close" @keydown.esc="close" />
  <aside
    id="app-sidebar"
    ref="sidebar"
    class="sidebar"
    :class="{ 'is-open': open }"
    aria-label="侧边栏"
    @keydown.esc="close"
  >
    <div class="sidebar-top">
      <div class="brand">未名研途</div>
      <button v-if="isAuthenticated" type="button" class="new-chat" :disabled="blocked" @click="newChat">
        <svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true">
          <path d="M12 5v14M5 12h14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" />
        </svg>
        新对话
      </button>
      <RouterLink
        v-if="isAuthenticated"
        class="nav-link"
        :to="{ name: navigation.chat.name }"
        @click="close"
      >{{ navigation.chat.label }}</RouterLink>
    </div>

    <ChatSidebar
      v-if="isAuthenticated && isChat"
      v-show="!blocked"
      @close="close"
    />

    <nav class="sidebar-nav" aria-label="主导航">
      <template v-for="link in links" :key="link.name">
        <h2 v-if="link.group">{{ link.group }}</h2>
        <RouterLink
          class="nav-link"
          :to="{ name: link.name }"
          :aria-current="route.name === link.name || (link.detail && route.name === link.detail) ? 'page' : undefined"
          @click="close"
        >{{ link.label }}</RouterLink>
      </template>
    </nav>

    <div class="account">
      <template v-if="isAuthenticated">
        <span class="initial-avatar" aria-hidden="true">{{ initial }}</span>
        <div class="account-text">
          <div class="account-name" :title="name">{{ name || '已登录用户' }}</div>
          <div class="account-role">{{ maskedEmail }}</div>
        </div>
      </template>
      <span v-else-if="status === 'logout_pending'" class="nav-warning">退出尚未确认</span>
      <span v-else-if="status === 'initializing'">正在确认身份…</span>
      <RouterLink v-else-if="status === 'unavailable'" to="/auth-unavailable" @click="close">身份异常</RouterLink>
      <RouterLink v-else :to="loginTo" @click="close">登录</RouterLink>
      <div v-if="isAuthenticated || status === 'logout_pending'" class="account-actions">
        <DisplayNameEditor v-if="isAuthenticated" />
        <button type="button" :disabled="logoutBusy" @click="emit('logout')">
          {{ logoutBusy ? '正在退出…' : isAuthenticated ? '退出登录' : '重试退出' }}
        </button>
      </div>
    </div>
  </aside>
</template>

<style scoped>
.sidebar {
  flex: 0 0 248px;
  display: flex;
  flex-direction: column;
  min-width: 0;
  overflow-y: auto;
  overscroll-behavior: contain;
  background: #fafafa;
  border-right: 1px solid var(--color-border);
}
.sidebar-top { padding: 18px 12px 0; }
.brand { padding: 0 12px 14px; color: var(--color-primary); font-size: 18px; font-weight: 650; }
button { border: 0; background: transparent; color: inherit; cursor: pointer; }
button:disabled { opacity: .6; cursor: not-allowed; }
.new-chat, .nav-link {
  display: flex;
  align-items: center;
  gap: 8px;
  border-radius: 6px;
  padding: 8px 12px;
  color: var(--color-text);
  line-height: 1.5;
}
.new-chat { margin-bottom: 6px; width: 100%; background: #eeeef0; font-weight: 600; }
.sidebar-nav { padding: 0 12px 12px; }
.sidebar-nav h2 { margin: 12px 12px 4px; color: #666; font-size: 12px; }
.new-chat:hover, .nav-link:hover { background: #eeeef0; color: var(--color-primary); text-decoration: none; }
.nav-link[aria-current] { background: var(--color-background-accent); color: var(--color-primary); font-weight: 600; }
.account {
  margin-top: auto;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 14px 16px;
  border-top: 1px solid var(--color-border);
}
.account-text { min-width: 0; flex: 1; }
.account-name, .account-role { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.account-name { font-size: 13px; font-weight: 600; }
.account-role { font-size: 11px; color: #666; }
.account-actions { flex: none; display: grid; gap: 2px; }
.account-actions button { padding: 0; font-size: 12px; line-height: 1.5; color: var(--color-primary); }
.nav-warning { color: #92400e; }
.menu, .backdrop { display: none; }
.sidebar :deep(:focus-visible), .menu:focus-visible, .backdrop:focus-visible {
  outline: 2px solid var(--color-primary);
  outline-offset: -2px;
}
@media (height < 540px) {
  .sidebar-top { padding: 4px 12px 0; }
  .new-chat { margin-bottom: 2px; }
  .sidebar-nav { padding-bottom: 4px; }
  .brand { padding-bottom: 2px; font-size: 15px; }
  .new-chat, .nav-link { padding-block: 2px; font-size: 13px; }
  .sidebar-nav h2 { margin-block: 2px 0; }
  .account { padding-block: 4px; }
}
@media (width < 860px) {
  .menu {
    display: grid;
    place-items: center;
    position: absolute;
    top: 4px;
    left: 10px;
    width: 40px;
    height: 40px;
    border-radius: 6px;
  }
  .backdrop { display: block; position: fixed; inset: 0; z-index: 20; background: rgba(32, 36, 42, .28); }
  .sidebar {
    position: fixed;
    inset: 0 auto 0 0;
    width: min(280px, 88vw);
    z-index: 30;
    visibility: hidden;
    transform: translateX(-100%);
    transition: transform .2s ease;
  }
  .sidebar.is-open { visibility: visible; transform: none; box-shadow: 12px 0 32px #20242a29; }
}
@media (prefers-reduced-motion: reduce) {
  .sidebar { transition: none; }
}
</style>
