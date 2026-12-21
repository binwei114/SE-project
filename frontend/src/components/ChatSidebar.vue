<script setup lang="ts">
import { computed } from 'vue'
import { useChatSession } from '../composables/useChatSession'
import { useChatHistory } from '../composables/useChatHistory'
import type { ChatSessionSummary } from '../api/chatHistory'
import { normalizeHistoryTitle } from '../utils/sessionTitle'

const { historyTargetId, sessionId, openHistory } = useChatSession()
const activeSessionId = computed(() => historyTargetId.value || sessionId.value)
const emit = defineEmits<{ close: [] }>()

const {
  sessions,
  loading,
  error,
  hasMore,
  sampleMode,
  refresh,
  loadMore,
} = useChatHistory()

function selectHistory(targetId: string) {
  void openHistory(targetId)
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
</script>

<template>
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
</template>

<style scoped>
.history {
  flex: 1;
  min-height: 64px;
  min-width: 0;
  overflow-y: auto;
  overflow-x: hidden;
  overscroll-behavior-y: contain;
  padding: 0 12px 6px;
}

.history > section {
  min-width: 0;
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
</style>
