<script setup lang="ts">
import { nextTick, ref, useTemplateRef, watch } from 'vue'
import { useChatSession } from '../composables/useChatSession'
import ChatComposer from './ChatComposer.vue'
import ChatMessage from './ChatMessage.vue'
import InterestSuggestionReview from './InterestSuggestionReview.vue'

const suggestions = [
  '帮我寻找导师',
  '按方向找导师',
  '如何联系导师',
]

const draft = ref('')
const stickToBottom = ref(true)
const reviewingSuggestionId = ref<string | null>(null)
const scroller = useTemplateRef('scroller')

const {
  messages,
  title,
  loading,
  historyLoading,
  historyError,
  historyRetryable,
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

// 新建和恢复历史都会先清空消息，连同只属于上一段对话的界面状态一起重置。
watch(messages, (items) => {
  if (items.length) return
  draft.value = ''
  reviewingSuggestionId.value = null
  stickToBottom.value = true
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

  draft.value = ''
  stickToBottom.value = true

  const assistantId = await send(text)

  if (
    !draft.value &&
    assistantId &&
    messages.value.at(-1)?.id === assistantId &&
    messages.value.at(-1)?.status === 'error'
  ) {
    draft.value = text
  }
}

function ask(text: string) {
  if (loading.value || historyLoading.value || historyError.value) return

  stickToBottom.value = true
  void send(text)
}

function confirmSuggestedReply(
  messageId: string,
  text: string,
) {
  if (
    loading.value ||
    historyLoading.value ||
    historyError.value
  ) return

  const message = messages.value.at(-1)

  if (
    !message ||
    message.id !== messageId ||
    message.role !== 'assistant' ||
    message.status !== 'done' ||
    !message.suggestedReplies?.includes(text) ||
    !(
      message.noRelevantInfo ||
      message.answerBasis === 'general' ||
      message.answerBasis === 'clarification'
    )
  ) return

  stickToBottom.value = true
  void send(text)
}
</script>

<template>
  <section class="workspace" aria-labelledby="chat-title">
    <div class="chat-main">
      <div id="chat-title" class="chat-title" hidden>{{ historyLoading ? '加载历史对话' : title }}</div>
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
              @click="startNew"
            >
              开启新对话
            </button>
          </div>
        </div>

        <div v-else-if="messages.length === 0" class="empty">
          <span class="empty-eyebrow">开启探索</span><h1>想从哪里开始探索？</h1>
          <p class="description">说说你的兴趣、课程经历，或想了解的研究领域。</p>
          <div class="suggestions">
            <button v-for="item in suggestions" :key="item" type="button" @click="ask(item)">{{ item }}</button>
          </div>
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
            :suggested-replies="message.suggestedReplies"
            :can-choose-reply="message.role === 'assistant' && message.status === 'done' && index === messages.length - 1 && !loading && !historyLoading && !historyError"
            @confirm-reply="confirmSuggestedReply(message.id, $event)"
            :can-retry="message.status === 'error' && message.retryable !== false && index === messages.length - 1 && !loading"
            @retry="retry"
          >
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

.suggestions {
  display: grid;
  grid-template-columns: 1fr;
  gap: 10px;
  width: min(640px, 100%);
}
.suggestions button {
  text-align: left;
  padding: 12px 14px;
  border-radius: 14px;
  border: 1px solid var(--color-border);
  background: #fff;
  color: inherit;
  cursor: pointer;
  line-height: 1.5;
}
.suggestions button:hover { border-color: var(--color-accent); background: var(--color-background-accent); }
.thread { width: min(768px, 100%); margin: 0 auto; padding: 8px 20px 8px; }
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

.suggestions { grid-template-columns: 1fr 1fr; }
}
@media (max-width: 860px) {
  .thread, .dock-inner { padding-left: 16px; padding-right: 16px; }
}
</style>
