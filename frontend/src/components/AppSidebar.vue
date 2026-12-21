<script setup lang="ts">
import { nextTick, ref, watch } from 'vue'
import { useChatSession } from '../composables/useChatSession'
import { useRoute, useRouter } from 'vue-router'
import { useAccountDisplay } from '../auth/accountDisplay'
import DisplayNameEditor from './DisplayNameEditor.vue'

defineProps<{ signedIn: boolean; chat: boolean }>()
const route = useRoute()
const router = useRouter()
const { startNew } = useChatSession()

function newConversation() {
  startNew()
  void router.push('/')
}

const { name, initial, maskedEmail } = useAccountDisplay()
const open = ref(false)
const menu = ref<HTMLButtonElement>()
const panel = ref<HTMLElement>()

watch(() => route.fullPath, () => { open.value = false })
watch(open, async visible => {
  await nextTick()
  if (visible) panel.value?.querySelector<HTMLElement>('.new-chat, a')?.focus({ preventScroll: true })
  else menu.value?.focus({ preventScroll: true })
})

function containFocus(event: KeyboardEvent) {
  if (!open.value || !panel.value || !menu.value?.offsetWidth) return
  const targets = Array.from(panel.value.querySelectorAll<HTMLElement>('a[href], button:not(:disabled)'))
    .filter(item => item.offsetWidth)
  const first = targets[0]
  const last = targets.at(-1)
  if (!first || !last) return
  if (event.target === (event.shiftKey ? first : last)) {
    event.preventDefault()
    const next = event.shiftKey ? last : first
    next.focus()
  }
}

function handleClick(event: MouseEvent) {
  if ((event.target as Element).closest('a, .new-chat, .history-item, .nav-action')) open.value = false
}
</script>

<template>
  <button ref="menu" type="button" class="menu" aria-label="打开侧边栏"
    aria-controls="app-navigation" :aria-expanded="open" @click="open = true">☰</button>
  <button v-if="open" type="button" class="backdrop" aria-label="关闭侧边栏" @click="open = false" />
  <aside id="app-navigation" ref="panel" class="sidebar" :class="{ 'is-open': open }"
    aria-label="侧边栏" @click="handleClick" @keydown.esc="open = false" @keydown.tab="containFocus">
    <div class="sidebar-top">
      <strong>未名研途</strong>
      <div id="new-chat-target" v-show="signedIn && chat"></div>
      <button v-if="signedIn && !chat" type="button" class="new-chat" aria-label="新对话" @click="newConversation">新对话</button>
      <RouterLink v-if="signedIn" to="/">对话</RouterLink>
    </div>
    <div v-show="signedIn && chat" id="history-target" class="history"></div>
    <nav class="sidebar-nav" aria-label="主导航">
      <small>导师</small>
      <RouterLink to="/mentors" custom v-slot="{ href, navigate }">
        <a :href="href" :aria-current="route.path.startsWith('/mentors') ? 'page' : undefined" @click="navigate">导师探索</a>
      </RouterLink>
      <template v-if="signedIn">
        <RouterLink to="/compare">收藏与对比</RouterLink>
        <small>我的</small>
        <RouterLink to="/interests">我的兴趣</RouterLink>
        <RouterLink to="/my-submissions" custom v-slot="{ href, navigate }">
          <a :href="href" :aria-current="route.path.startsWith('/my-submissions') ? 'page' : undefined" @click="navigate">我的提交</a>
        </RouterLink>
        <RouterLink to="/submit">提交导师资料</RouterLink>
      </template>
    </nav>
    <div class="account">
      <template v-if="signedIn">
        <span class="initial-avatar" aria-hidden="true">{{ initial }}</span>
        <div class="account-text">
          <div class="account-name">{{ name }}</div>
          <div class="account-role">{{ maskedEmail }}</div>
          <div class="account-edit">
            <DisplayNameEditor />
          </div>
        </div>
      </template>
      <slot />
    </div>
  </aside>
</template>

<style scoped>
.sidebar {
  position: fixed; inset: 0 auto 0 0; z-index: 30; width: 252px;
  display: flex; flex-direction: column; overflow-y: auto;
  background: #fafafa; border-right: 1px solid var(--color-border);
}
.sidebar-top, .sidebar-nav { display: grid; gap: 2px; padding: 10px 12px; }
strong { font-size: 19px; margin: 4px 10px 12px; color: var(--color-primary); }
small { padding: 4px 10px; }
a, :deep(.new-chat) {
  display: block; padding: 7px 10px; border-radius: 6px; color: #353535;
  font: inherit; text-align: left; width: 100%; border: 0; cursor: pointer;
}
:deep(.new-chat) { background: #eeeef0; font-weight: 600; }
:deep(.new-chat)::before { content: '＋ '; }
a:hover, a[aria-current], :deep(.new-chat:hover) {
  color: var(--color-primary); background: var(--color-background-accent); text-decoration: none;
}
.history { flex: 1; min-height: 64px; overflow-y: auto; overflow-x: hidden; overscroll-behavior: contain; padding: 0 12px; }
.account { margin-top: auto; padding: 12px; border-top: 1px solid var(--color-border); display: flex; align-items: center; gap: 7px; }
.account-text { min-width: 0; flex: 1; }
.account-name, .account-role { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.account-role { font-size: 11px; color: var(--color-text-secondary); }
.account-edit { margin-top: 4px; }
.menu, .backdrop { display: none; }
.sidebar :deep(:focus-visible), .menu:focus-visible { outline: 2px solid var(--color-primary); outline-offset: -2px; }
@media (max-height: 540px) {
  .sidebar-top, .sidebar-nav { padding: 3px 10px; gap: 0; }
  strong { margin: 0 10px; font-size: 15px; }
  a, small, :deep(.new-chat) { padding: 1px 8px; font-size: 13px; }
  .account { padding: 4px 10px; }
  .account-edit { margin-top: 0; }
}
@media (max-height: 400px) {
  .account { padding: 2px 10px; }
  .account-text { line-height: 1.2; }
}
@media (max-width: 860px) {
  .sidebar { display: none; max-width: 86vw; }
  .is-open { display: flex; }
  .menu { display: block; flex: none; margin: 4px 10px; width: 40px; height: 40px; border: 0; border-radius: 6px; font-size: 20px; background: #f3f3f3; cursor: pointer; }
  .backdrop { display: block; position: fixed; inset: 0; z-index: 29; border: none; background: #0005; }
}
</style>
