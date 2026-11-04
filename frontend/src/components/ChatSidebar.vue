<script setup lang="ts">
import { currentUser } from '../data/profile'
import type { Conversation } from '../composables/useChatSession'

defineProps<{
  open: boolean
  threads: Conversation[]
  activeId: string
}>()

const emit = defineEmits<{
  close: []
  new: []
  open: [id: string]
  remove: [id: string]
}>()

function openThread(id: string) {
  emit('open', id)
  emit('close')
}
</script>

<template>
  <aside class="sidebar" :class="{ 'is-open': open }" aria-label="对话侧边栏">
    <div class="sidebar-top">
      <button class="new-chat" type="button" @click="emit('new'); emit('close')">
        <svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true">
          <path d="M12 5v14M5 12h14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" />
        </svg>
        新对话
      </button>
      <RouterLink class="nav-link" to="/mentors" @click="emit('close')">导师探索</RouterLink>
    </div>
    <div class="history">
      <RouterLink class="nav-link" :to="{ path: '/mentors', query: { research_direction: '自然语言处理', page: '1' } }">大模型与教育应用</RouterLink><span class="nav-link future-feature">收藏（后续迭代）</span><div v-if="threads.length" class="history-label">历史对话</div>

      <div
        v-for="thread in threads"
        :key="thread.id"
        class="history-item"
        :class="{ active: thread.id === activeId }"
        role="button"
        tabindex="0"
        :aria-current="thread.id === activeId ? 'true' : undefined"
        @click="openThread(thread.id)"
        @keydown.enter="openThread(thread.id)"
      >
        <span class="title">{{ thread.title }}</span>
        <button class="delete" type="button" aria-label="删除这条对话" @click.stop="emit('remove', thread.id)">
          <svg viewBox="0 0 24 24" width="14" height="14" aria-hidden="true">
            <path d="M6 6l12 12M18 6L6 18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" />
          </svg>
        </button>
      </div>
    </div>
    <div class="account">
      <span class="initial-avatar">{{ currentUser.name.slice(0, 1) }}</span>
      <div class="account-text">
        <div class="account-name">{{ currentUser.name }}</div>
        <div class="account-role">示例账号</div>
      </div>
    </div>
  </aside>
</template>

<style scoped>
.sidebar {
  width: 280px;
  flex: 0 0 280px;
  display: flex;
  flex-direction: column;
  min-height: 0;
  background: #eceef1;
  border-right: 1px solid var(--color-border);
}
.sidebar-top { padding: 16px 14px 8px; display: grid; gap: 8px; }
.new-chat, .nav-link, .history-item, .delete {
  font: inherit;
  color: inherit;
  text-align: left;
}
.new-chat {
  display: flex;
  align-items: center;
  gap: 8px;
  width: 100%;
  padding: 10px 12px;
  border-radius: 12px;
  border: 1px solid #eacdce;
  background: #fff;
  color: var(--color-primary);
  cursor: pointer;
  font-weight: 600;
}
.new-chat:hover { background: var(--color-background-accent); border-color: var(--color-accent); }
.nav-link {
  display: block;
  padding: 8px 12px;
  border-radius: 10px;
  color: var(--color-text);
  text-decoration: none;
}
.nav-link:hover { background: rgba(255, 255, 255, 0.7); text-decoration: none; color: var(--color-primary); }
.history { flex: 1; min-height: 0; overflow-y: auto; padding: 8px 10px 12px; }
.history-label { padding: 8px 8px 6px; font-size: 12px; color: var(--color-text-secondary); }
.history-empty { margin: 4px 8px; color: var(--color-text-secondary); font-size: 13px; }
.history-item {
  width: 100%;
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 9px 8px 9px 10px;
  border: 0;
  border-radius: 10px;
  background: transparent;
  cursor: pointer;
}
.history-item:hover { background: #fff; }
.history-item.active { background: #fff; box-shadow: inset 3px 0 0 var(--color-primary); }
.title {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.delete {
  flex: 0 0 auto;
  width: 22px;
  height: 22px;
  display: grid;
  place-items: center;
  padding: 0;
  border: 0;
  border-radius: 6px;
  background: transparent;
  color: var(--color-text-secondary);
  cursor: pointer;
  opacity: 0;
}
.history-item:hover .delete, .history-item:focus-within .delete { opacity: 1; }
.delete:hover { background: var(--color-background-accent); color: var(--color-primary); }
.account {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 14px 16px;
  border-top: 1px solid var(--color-border);
  background: #e7eaee;
}
.account-avatar {
  width: 36px;
  height: 36px;
  border-radius: 50%;
  object-fit: cover;
  background: #fff;
}
.account-name { font-size: 14px; font-weight: 600; line-height: 1.3; }
.account-role { font-size: 12px; color: var(--color-text-secondary); }
@media (max-width: 860px) {
  .sidebar {
    position: absolute;
    z-index: 30;
    inset: 0 auto 0 0;
    transform: translateX(-105%);
    transition: transform 0.2s ease;
  }
  .sidebar.is-open { transform: none; box-shadow: 12px 0 32px rgba(32, 36, 42, 0.16); }
  .delete { opacity: 1; }
}
@media (prefers-reduced-motion: reduce) {
  .sidebar { transition: none; }
}
</style>
