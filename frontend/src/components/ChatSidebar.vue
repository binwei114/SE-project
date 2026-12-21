<script setup lang="ts">
import { useAccountDisplay } from '../auth/accountDisplay'
import { useChatHistory } from '../composables/useChatHistory'
import type { ChatSessionSummary } from '../api/chatHistory'
import { normalizeHistoryTitle } from '../utils/sessionTitle'
import DisplayNameEditor from './DisplayNameEditor.vue'

const { name, initial, maskedEmail } = useAccountDisplay()

defineProps<{
  open: boolean
  activeSessionId?: string
}>()

const emit = defineEmits<{
  close: []
  new: []
  select: [sessionId: string]
}>()

const {
  sessions,
  loading,
  error,
  hasMore,
  sampleMode,
  refresh,
  loadMore,
} = useChatHistory()

function selectHistory(sessionId: string) {
  emit('select', sessionId)
  emit('close')
}

const dateFormatter = new Intl.DateTimeFormat('zh-CN', {
  timeZone: 'Asia/Shanghai',
  month: '2-digit',
  day: '2-digit',
  hour: '2-digit',
  minute: '2-digit',
  hourCycle: 'h23',
})

function formatTime(value: string) {
  const date = new Date(value)

  return Number.isNaN(date.getTime())
    ? ''
    : dateFormatter.format(date)
}

function historyTitle(session: ChatSessionSummary): string {
  const title = normalizeHistoryTitle(session.title)

  if (title) return title

  const created = formatTime(session.created_at)

  return created
    ? `新对话 · ${created}`
    : '新对话'
}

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


    </div>

    <div class="history">
      <section aria-label="历史对话列表">
        <div class="history-heading">
          <h2>历史对话</h2>

          <button
            v-if="!sampleMode"
            class="history-control"
            type="button"
            :disabled="loading"
            @click="refresh"
          >
            刷新
          </button>
        </div>

        <p v-if="sampleMode" class="history-status">
          示例模式不提供服务器历史。
        </p>

        <p
          v-if="loading && !sessions.length"
          class="history-status"
          role="status"
        >
          正在加载历史对话…
        </p>

        <div
          v-if="error"
          class="history-status history-error"
          role="alert"
        >
          {{ error }}

          <button
            class="history-control"
            type="button"
            @click="refresh"
          >
            重试加载列表
          </button>
        </div>

        <p
          v-if="!sampleMode && !loading && !error && !sessions.length"
          class="history-status"
        >
          暂无历史对话
        </p>

        <ul class="history-list">
          <li
            v-for="session in sessions"
            :key="session.session_id"
          >
            <button
              class="history-item"
              :class="{
                'is-active': activeSessionId === session.session_id,
              }"
              :aria-current="
                activeSessionId === session.session_id
                  ? 'true'
                  : undefined
              "
              type="button"
              @click="selectHistory(session.session_id)"
            >
              <span
                class="history-title"
                :title="historyTitle(session)"
              >
                {{ historyTitle(session) }}
              </span>

              <span
                class="history-preview"
                :title="session.last_message || '空对话'"
              >
                {{ session.last_message || '空对话' }}
              </span>

              <span class="history-meta">
                {{ formatTime(session.last_active_at) }}
                · {{ session.message_count }} 条消息
              </span>
            </button>
          </li>
        </ul>

        <button
          v-if="hasMore"
          class="history-more"
          type="button"
          :disabled="loading"
          @click="loadMore"
        >
          {{ loading ? '正在加载…' : '加载更多' }}
        </button>
      </section>
    </div>

    <nav class="sidebar-nav" aria-label="对话页快捷导航">
      <RouterLink
        class="nav-link"
        to="/mentors"
        @click="emit('close')"
      >
        导师探索
      </RouterLink>

      <RouterLink
        class="nav-link"
        to="/compare"
        @click="emit('close')"
      >
        我的收藏
      </RouterLink>
    </nav>

    <div class="account">
      <span class="initial-avatar">
        {{ initial }}
      </span>

      <div class="account-text">
        <div class="account-name">
          {{ name }}
        </div>

        <div class="account-role">
          {{ maskedEmail }}
        </div>

        <div class="account-edit">
          <DisplayNameEditor />
        </div>
      </div>
    </div>
  </aside>
</template>

<style scoped>
.sidebar {
  width: 280px;
  max-width: 100%;
  min-width: 0;
  box-sizing: border-box;
  flex: 0 0 280px;
  display: flex;
  flex-direction: column;
  min-height: 0;
  background: #eceef1;
  border-right: 1px solid var(--color-border);
}

.sidebar-top {
  flex: 0 0 auto;
  min-width: 0;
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
  min-width: 0;
  overflow-y: auto;
  overflow-x: hidden;
  overscroll-behavior-y: contain;
  padding: 8px 10px 12px;
}

.history > section {
  min-width: 0;
}

.sidebar-nav {
  flex: 0 0 auto;
  min-width: 0;
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 2px;
  padding: 8px 10px;
  border-top: 1px solid var(--color-border);
}

.sidebar-nav .nav-link {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.history-heading {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 6px 8px;
}

.history-heading h2 {
  margin: 0;
  font-size: 13px;
  font-weight: 600;
  color: var(--color-text-secondary);
}

.history-list {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  min-width: 0;
  gap: 4px;
  margin: 6px 0 12px;
  padding: 0;
  list-style: none;
}

.history-list > li {
  min-width: 0;
}

.history-item {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  box-sizing: border-box;
  gap: 5px;
  width: 100%;
  min-width: 0;
  padding: 10px;
  text-align: left;
  font: inherit;
  color: var(--color-text);
  border: 1px solid transparent;
  border-radius: 10px;
  background: transparent;
  cursor: pointer;
}

.history-item:hover {
  background: rgba(255, 255, 255, .7);
}

.history-item.is-active {
  border-color: var(--color-border);
  background: #fff;
}

.history-title,
.history-preview,
.history-meta {
  display: block;
  min-width: 0;
  max-width: 100%;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.history-title {
  font-size: 13px;
  font-weight: 600;
  color: var(--color-text);
}

.history-preview {
  font-size: 12px;
  color: var(--color-text-secondary);
}

.history-meta {
  color: var(--color-text-secondary);
  font-size: 11px;
}

.history-status {
  padding: 8px;
  margin: 4px 0;
  font-size: 12px;
  color: var(--color-text-secondary);
}

.history-error {
  color: var(--color-primary);
}

.history-control,
.history-more {
  border: 0;
  background: transparent;
  color: var(--color-primary);
  font: inherit;
  font-size: 12px;
  cursor: pointer;
}

.history-control:disabled,
.history-more:disabled {
  opacity: .5;
  cursor: default;
}

.history-more {
  width: 100%;
  padding: 8px;
}

.account {
  flex: 0 0 auto;
  min-width: 0;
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
  flex: 1;
  min-width: 0;
}

.account-name,
.account-role {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.sidebar button:focus-visible,
.sidebar a:focus-visible {
  outline: 2px solid var(--color-primary);
  outline-offset: -2px;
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

.account-edit {
  margin-top: 4px;
}

@media (max-height: 480px) {
  .sidebar-top {
    padding: 4px 10px;
  }

  .new-chat {
    padding: 6px 10px;
  }

  .history {
    box-sizing: border-box;
    min-height: 64px;
    padding-top: 4px;
    padding-bottom: 4px;
  }

  .sidebar-nav {
    padding: 3px 10px;
    gap: 0;
  }

  .sidebar-nav .nav-link {
    padding: 3px 10px;
  }

  .sidebar .account {
    padding: 4px 10px;
  }

  .account-edit {
    margin-top: 0;
  }

  .initial-avatar {
    width: 30px;
    height: 30px;
  }
}

@media (max-width: 860px) {
  .sidebar {
    position: absolute;
    z-index: 30;
    inset: 0 auto 0 0;
    visibility: hidden;
    transform: translateX(-105%);
    transition: transform 0.2s ease;
  }

  .sidebar.is-open {
    visibility: visible;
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