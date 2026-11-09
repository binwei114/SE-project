<script setup lang="ts">
import { currentUser } from '../data/profile'

defineProps<{
  open: boolean
}>()

const emit = defineEmits<{
  close: []
  new: []
}>()

function createNewChat() {
  emit('new')
  emit('close')
}
</script>

<template>
  <aside
    class="sidebar"
    :class="{ 'is-open': open }"
    aria-label="对话侧边栏"
  >
    <div class="sidebar-top">
      <button
        class="new-chat"
        type="button"
        @click="createNewChat"
      >
        <svg
          viewBox="0 0 24 24"
          width="16"
          height="16"
          aria-hidden="true"
        >
          <path
            d="M12 5v14M5 12h14"
            fill="none"
            stroke="currentColor"
            stroke-width="2"
            stroke-linecap="round"
          />
        </svg>

        新对话
      </button>

      <RouterLink
        class="nav-link"
        to="/mentors"
        @click="emit('close')"
      >
        导师探索
      </RouterLink>
    </div>

    <div class="history">
      <RouterLink
        class="nav-link"
        :to="{
          path: '/mentors',
          query: {
            research_direction: '自然语言处理',
            page: '1',
          },
        }"
        @click="emit('close')"
      >
        大模型与教育应用
      </RouterLink>

      <span class="nav-link future-feature">
        收藏（后续迭代）
      </span>
    </div>

    <div class="account">
      <span class="initial-avatar">
        {{ currentUser.name.slice(0, 1) }}
      </span>

      <div class="account-text">
        <div class="account-name">
          {{ currentUser.name }}
        </div>

        <div class="account-role">
          示例账号
        </div>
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

.sidebar-top {
  padding: 16px 14px 8px;
  display: grid;
  gap: 8px;
}

.new-chat,
.nav-link {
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

.new-chat:hover {
  background: var(--color-background-accent);
  border-color: var(--color-accent);
}

.nav-link {
  display: block;
  padding: 8px 12px;
  border-radius: 10px;
  color: var(--color-text);
  text-decoration: none;
}

.nav-link:hover {
  background: rgba(255, 255, 255, 0.7);
  text-decoration: none;
  color: var(--color-primary);
}

.future-feature {
  color: var(--color-text-secondary);
  cursor: default;
}

.future-feature:hover {
  background: transparent;
  color: var(--color-text-secondary);
}

.history {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: 8px 10px 12px;
}

.account {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 14px 16px;
  border-top: 1px solid var(--color-border);
  background: #e7eaee;
}

.initial-avatar {
  width: 36px;
  height: 36px;
  flex: 0 0 auto;
  display: grid;
  place-items: center;
  border-radius: 50%;
  background: #fff;
  color: var(--color-primary);
  font-size: 14px;
  font-weight: 700;
}

.account-text {
  min-width: 0;
}

.account-name {
  font-size: 14px;
  font-weight: 600;
  line-height: 1.3;
}

.account-role {
  font-size: 12px;
  color: var(--color-text-secondary);
}

@media (max-width: 860px) {
  .sidebar {
    position: absolute;
    z-index: 30;
    inset: 0 auto 0 0;
    transform: translateX(-105%);
    transition: transform 0.2s ease;
  }

  .sidebar.is-open {
    transform: none;
    box-shadow: 12px 0 32px rgba(32, 36, 42, 0.16);
  }
}

@media (prefers-reduced-motion: reduce) {
  .sidebar {
    transition: none;
  }
}
</style>