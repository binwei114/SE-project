<script setup lang="ts">
import { nextTick, ref, useTemplateRef, watch } from 'vue'
import { useChatSession } from '../composables/useChatSession'
import {
  GUIDANCE_WELCOME_OPTIONS,
  GUIDANCE_WELCOME_TEXT,
  formatSelectedReply,
} from '../api/chatInteraction'
import ChatComposer from './ChatComposer.vue'
import ChatMessage from './ChatMessage.vue'
import ChatReplyOptions from './ChatReplyOptions.vue'
import ChatSidebar from './ChatSidebar.vue'
import InterestSuggestionReview from './InterestSuggestionReview.vue'

const draft = ref('')
const replyResetKey = ref(0)

function resetReplySelection() {
  replyResetKey.value += 1
}
const stickToBottom = ref(true)
const sidebarOpen = ref(false)
const reviewingSuggestionId = ref<string | null>(null)
const scroller = useTemplateRef('scroller')
const menuButton = useTemplateRef<HTMLButtonElement>('menuButton')

const {
  messages,
  title,
  loading,
  sessionId,
  historyLoading,
  historyError,
  historyTargetId,
  historyRetryable,
  openHistory,
  retryHistory,
  send,
  stop,
  startNew,
  retry,
} = useChatSession()

watch(
  () =>
    messages.value
      .map(
        (message) =>
          `${message.content}:${message.references.length}:${message.status}`,
      )
      .join('|'),
  async () => {
    await nextTick()
    if (stickToBottom.value) scrollToBottom()
  },
)

watch(sidebarOpen, async (open) => {
  await nextTick()

  if (sidebarOpen.value !== open) return

  const menu = menuButton.value

  // Desktop has a permanently visible sidebar.
  if (!menu || getComputedStyle(menu).display === 'none') return

  if (open) {
    const newChatButton = menu
      .closest('.workspace')
      ?.querySelector<HTMLButtonElement>('.sidebar .new-chat')

    newChatButton?.focus({ preventScroll: true })
  } else {
    menu.focus({ preventScroll: true })
  }
})

function onScroll() {
  const element = scroller.value
  if (!element) return

  stickToBottom.value =
    element.scrollHeight - element.scrollTop - element.clientHeight < 48
}

function scrollToBottom() {
  const element = scroller.value
  if (!element) return
  element.scrollTop = element.scrollHeight
}

async function jumpToBottom() {
  stickToBottom.value = true
  await nextTick()
  scrollToBottom()
}

async function submit() {
  const text = draft.value

  if (
    !text.trim() ||
    loading.value ||
    historyLoading.value ||
    historyError.value
  ) return

  const assistantId = await send(text, {
    onAccepted() {
      draft.value = ''
      stickToBottom.value = true
      resetReplySelection()
    },
  })

  if (
    !draft.value &&
    assistantId &&
    messages.value.at(-1)?.id === assistantId &&
    messages.value.at(-1)?.status === 'error'
  ) {
    draft.value = text
  }
}

function confirmReply(
  messageId: string | null,
  selected: string[],
) {
  if (loading.value || historyLoading.value || historyError.value) {
    return
  }

  let text: string | undefined

  if (messageId === null) {
    // The welcome message is local UI, not a server message.
    if (messages.value.length !== 0) return

    text = formatSelectedReply(
      GUIDANCE_WELCOME_OPTIONS,
      selected,
      'single',
    )
  } else {
    const message = messages.value.at(-1)

    if (
      !message ||
      message.id !== messageId ||
      message.role !== 'assistant' ||
      message.status !== 'done'
    ) {
      return
    }

    text = formatSelectedReply(
      message.suggestedReplies,
      selected,
      message.replySelectionMode,
    )
  }

  if (!text) return

  void send(text, {
    onAccepted() {
      stickToBottom.value = true
      resetReplySelection()
    },
  })
}

function selectHistory(targetId: string) {
  resetReplySelection()
  draft.value = ''
  reviewingSuggestionId.value = null
  sidebarOpen.value = false
  stickToBottom.value = true

  void openHistory(targetId)
}

function newChat() {
  startNew()
  resetReplySelection()
  draft.value = ''
  reviewingSuggestionId.value = null
  sidebarOpen.value = false
  stickToBottom.value = true
}
</script>

<template>
  <section class="workspace">
    <ChatSidebar
      :open="sidebarOpen"
      :active-session-id="historyTargetId || sessionId"
      @close="sidebarOpen = false"
      @new="newChat"
      @select="selectHistory"
    />
    <button v-if="sidebarOpen" class="backdrop" type="button" aria-label="关闭侧边栏" @click="sidebarOpen = false"></button>
    <div class="chat-main">
      <header class="chat-top">
        <button ref="menuButton" class="menu" type="button" aria-label="打开侧边栏" :aria-expanded="sidebarOpen" @click="sidebarOpen = true">
          <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true">
            <path d="M4 7h16M4 12h16M4 17h16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" />
          </svg>
        </button>
        <div class="chat-title">
          {{ historyLoading ? '加载历史对话' : title }}
        </div>
      </header>
      <div ref="scroller" class="scroller" @scroll="onScroll">
        <div
          v-if="historyLoading"
          class="empty"
          role="status"
        >
          正在恢复历史对话…
        </div>

        <div
          v-else-if="historyError"
          class="empty history-failure"
          role="alert"
        >
          <p>{{ historyError }}</p>

          <div class="history-actions">
            <button
              v-if="historyRetryable"
              type="button"
              @click="retryHistory"
            >
              重试加载历史
            </button>

            <button
              type="button"
              @click="newChat"
            >
              开启新对话
            </button>
          </div>
        </div>

        <div v-else-if="messages.length === 0" class="thread welcome">
          <ChatMessage
            key="guidance-welcome"
            role="assistant"
            :content="GUIDANCE_WELCOME_TEXT"
            :loading="false"
            :stopped="false"
            error=""
            :references="[]"
            :no-relevant-info="false"
            :can-retry="false"
          >
            <template #reply-options>
              <ChatReplyOptions
                key="guidance-welcome-options"
                :options="[...GUIDANCE_WELCOME_OPTIONS]"
                mode="single"
                label="请选择"
                :disabled="loading || historyLoading || Boolean(historyError)"
                :reset-key="replyResetKey"
                @confirm="confirmReply(null, $event)"
              />
              <p class="guidance-hint">也可以直接输入你的想法。</p>
              <p class="guidance-hint">可以直接输入“跳过这个问题”或“暂时不确定”。</p>
            </template>
          </ChatMessage>
        </div>
        <div v-else class="thread" role="log" aria-label="对话记录">
          <ChatMessage
            v-for="(message, index) in messages"
            :key="message.id"
            :role="message.role"
            :content="message.content"
            :loading="message.status === 'loading'"
            :stopped="message.stopped"
            :error="message.error"
            :references="message.references"
            :no-relevant-info="message.noRelevantInfo"
            :answer-basis="message.answerBasis"
            :can-retry="message.status === 'error' && message.retryable !== false && index === messages.length - 1 && !loading"
            @retry="retry"
          >
            <template
              v-if="message.role === 'assistant' && message.status === 'done' && message.suggestedReplies.length"
              #reply-options
            >
              <ChatReplyOptions
                :key="message.id"
                :options="message.suggestedReplies"
                :mode="message.replySelectionMode"
                :disabled="index !== messages.length - 1 || loading || historyLoading || Boolean(historyError)"
                :reset-key="replyResetKey"
                label="你可以继续询问"
                @confirm="confirmReply(message.id, $event)"
              />
              <p v-if="index === messages.length - 1 && !loading" class="guidance-hint">
                可以直接输入“跳过这个问题”或“暂时不确定”。
              </p>
            </template>
            <template v-if="message.interestSuggestions?.length" #interest-suggestions>
              <InterestSuggestionReview
                v-if="reviewingSuggestionId === message.id"
                :suggestions="message.interestSuggestions"
                @close="reviewingSuggestionId = null"
              />
              <button
                v-else
                class="interest-suggestions"
                type="button"
                :disabled="reviewingSuggestionId !== null"
                @click="reviewingSuggestionId = message.id"
              >
                查看候选兴趣
              </button>
            </template>
          </ChatMessage>
        </div>
      </div>
      <div class="dock">
        <button v-if="!stickToBottom && messages.length > 0" class="jump" type="button" @click="jumpToBottom">回到底部</button>
        <div class="dock-inner">
          <ChatComposer
            v-model="draft"
            :loading="loading"
            :disabled="historyLoading || Boolean(historyError)"
            @submit="submit"
            @stop="stop"
          />
          <p class="hint">
            导师信息以知识库为依据，通用建议另行标注。可从侧栏恢复有效历史对话。
            Enter 发送，Shift+Enter 换行。
          </p>
        </div>
      </div>
    </div>
  </section>
</template>

<style scoped>
.workspace {
  flex: 1;
  min-height: 0;
  display: flex;
  position: relative;
  background: var(--color-background);
}
.interest-suggestions {
  justify-self: start;
  padding: .35rem .65rem;
  font: inherit;
  color: inherit;
  border: 1px solid var(--color-border);
  border-radius: 8px;
  background: #fff;
  cursor: pointer;
}
.interest-suggestions:disabled { opacity: .5; cursor: default; }
.chat-main { flex: 1; min-width: 0; min-height: 0; display: flex; flex-direction: column; }
.chat-top {
  height: 56px;
  flex: 0 0 auto;
  display: flex;
  align-items: center;
  justify-content: center;
  position: relative;
  padding: 0 16px;
}
.menu {
  position: absolute;
  left: 12px;
  width: 36px;
  height: 36px;
  display: none;
  place-items: center;
  border: 0;
  border-radius: 8px;
  background: transparent;
  color: var(--color-text);
  cursor: pointer;
}
.menu:hover { background: #fff; }
.chat-title {
  max-width: min(520px, calc(100% - 88px));
  text-align: center;
  font-size: 14px;
  font-weight: 600;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.backdrop {
  display: none;
  position: absolute;
  inset: 0;
  z-index: 20;
  border: 0;
  padding: 0;
  background: rgba(32, 36, 42, 0.28);
}
.scroller { flex: 1; min-height: 0; overflow-y: auto; display: flex; flex-direction: column; }
.empty {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  text-align: center;
  padding: 32px 20px 12px;
}
.history-failure {
  color: var(--color-text-secondary);
}

.history-actions {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: 8px;
}

.history-actions button {
  padding: 8px 14px;
  border: 1px solid var(--color-border);
  border-radius: 8px;
  background: #fff;
  color: var(--color-primary);
  font: inherit;
  cursor: pointer;
}

.thread { width: min(768px, 100%); margin: 0 auto; padding: 8px 20px 8px; }
.welcome { padding-top: 24px; }
.guidance-hint { margin: 2px 0 0; font-size: 12px; color: var(--color-text-secondary); overflow-wrap: anywhere; }
.dock { position: relative; padding: 8px 0 16px; }
.dock-inner { width: min(768px, 100%); margin: 0 auto; padding: 0 20px; }
.jump {
  position: absolute;
  top: -36px;
  left: 50%;
  transform: translateX(-50%);
  border: 1px solid var(--color-border);
  background: #fff;
  color: var(--color-text);
  border-radius: 999px;
  padding: 4px 12px;
  cursor: pointer;
  box-shadow: 0 4px 16px rgba(32, 36, 42, 0.08);
}
.hint { margin: 8px 4px 0; text-align: center; color: var(--color-text-secondary); font-size: 12px; }
@media (min-width: 720px) {
  .history-failure {
  color: var(--color-text-secondary);
}

.history-actions {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: 8px;
}

.history-actions button {
  padding: 8px 14px;
  border: 1px solid var(--color-border);
  border-radius: 8px;
  background: #fff;
  color: var(--color-primary);
  font: inherit;
  cursor: pointer;
}

}
@media (max-width: 860px) {
  .menu { display: grid; }
  .backdrop { display: block; }
  .thread, .dock-inner { padding-left: 16px; padding-right: 16px; }
}
</style>
