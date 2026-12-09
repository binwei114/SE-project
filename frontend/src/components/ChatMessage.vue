<script setup lang="ts">
import { computed, ref, useId, watch } from 'vue'
import type { AnswerBasis } from '../api/types'
import type { ChatReference } from '../api/chat'
import { useAccountDisplay } from '../auth/accountDisplay'
import { assistantProfile } from '../data/profile'
import { renderMarkdown } from '../utils/markdown'

const props = defineProps<{
  role: 'user' | 'assistant'
  content: string
  loading: boolean
  stopped: boolean
  error: string
  references: ChatReference[]
  noRelevantInfo: boolean
  answerBasis?: AnswerBasis
  suggestedReplies?: string[]
  canChooseReply?: boolean
  canRetry: boolean
}>()

const emit = defineEmits<{
  retry: []
  confirmReply: [text: string]
}>()

const selectedReply = ref('')
const replyGroupId = useId()

const completedAssistant = computed(() =>
  props.role === 'assistant' &&
  !props.loading &&
  !props.stopped &&
  !props.error,
)

const legacyNoResultText = '知识库中暂无相关信息'

const showFallback = computed(() =>
  completedAssistant.value &&
  props.noRelevantInfo &&
  !props.content.trim(),
)

const showRetrievalNotice = computed(() =>
  completedAssistant.value &&
  props.noRelevantInfo &&
  Boolean(props.content.trim()) &&
  props.content.trim() !== legacyNoResultText,
)

const showMentorLink = computed(() =>
  completedAssistant.value &&
  (props.noRelevantInfo || props.answerBasis === 'general'),
)

const showSuggestedReplies = computed(() =>
  completedAssistant.value &&
  Boolean(props.suggestedReplies?.length) &&
  (
    props.noRelevantInfo ||
    props.answerBasis === 'general' ||
    props.answerBasis === 'clarification'
  ),
)

watch(
  () => props.canChooseReply,
  enabled => {
    if (!enabled) selectedReply.value = ''
  },
)

watch(
  () => props.suggestedReplies,
  () => {
    selectedReply.value = ''
  },
)

function confirmSuggestedReply() {
  const text = selectedReply.value

  if (
    !props.canChooseReply ||
    !showSuggestedReplies.value ||
    !text ||
    !props.suggestedReplies?.includes(text)
  ) return

  selectedReply.value = ''
  emit('confirmReply', text)
}

const renderedAnswer = computed(() => props.role === 'assistant' ? renderMarkdown(props.content) : '')

// 用户侧身份来自认证状态，不再使用阶段一写死的原型身份
const { name: userName, initial: userInitial } = useAccountDisplay()
const userLabel = computed(() => userName.value || '已登录用户')
</script>

<template>
  <article
    class="turn"
    :class="role"
    :aria-busy="loading ? 'true' : 'false'"
  >
    <img
      v-if="role === 'assistant'"
      class="portrait"
      :src="assistantProfile.avatar"
      :alt="assistantProfile.name"
    />
    <span
      v-else
      class="portrait portrait-initial"
      role="img"
      :aria-label="userLabel"
    >
      {{ userInitial }}
    </span>

    <div class="stack">
      <div
        v-if="role === 'assistant'"
        class="who"
      >
        未名科研 · 建议
      </div>

      <div class="bubble">
        <div
          v-if="completedAssistant && (answerBasis === 'general' || answerBasis === 'mixed')"
          class="answer-basis"
        >
          {{ answerBasis === 'general'
            ? '通用建议（非知识库内容）'
            : '知识库 + 通用建议' }}
        </div>

        <p
          v-if="showRetrievalNotice"
          class="notice retrieval-notice"
        >
          知识库未覆盖该问题
        </p>

        <p
          v-if="showFallback"
          class="notice legacy-fallback"
        >
          知识库中暂无相关信息
        </p>

        <p
          v-if="loading && !content"
          class="thinking"
        >
          正在生成回复<span
            class="dots"
            aria-hidden="true"
          ></span>
        </p>

        <div
          v-else-if="content && role === 'assistant'"
          class="markdown-body"
          v-html="renderedAnswer"
        ></div>

        <p
          v-else-if="content"
          class="text"
        >
          {{ content }}
        </p>

        <p
          v-if="stopped"
          class="meta"
        >
          已取消本次请求
        </p>

        <p
          v-if="error"
          class="error"
        >
          {{ error }}
        </p>

        <button
          v-if="canRetry"
          class="retry"
          type="button"
          @click="emit('retry')"
        >
          重试
        </button>
      </div>

      <div
        v-if="references.length"
        class="refs"
      >
        <div class="refs-label">
          知识库出处
        </div>

        <RouterLink
          v-for="item in references"
          :key="`${item.mentor_id}-${item.field}`"
          class="ref"
          :to="`/mentors/${item.mentor_id}`"
        >
          <span class="ref-copy">
            <span class="ref-name">
              {{ item.mentor_name }}
            </span>

            <span class="ref-snippet">
              {{ item.snippet }}
            </span>

            <span
              v-if="item.reason"
              class="ref-reason"
            >
              推荐理由：{{ item.reason }}
            </span>
          </span>

          <span class="ref-go">
            查看简介 →
          </span>
        </RouterLink>
      </div>
      <fieldset
        v-if="showSuggestedReplies"
        class="reply-options"
        :disabled="!canChooseReply"
      >
        <legend>你可以继续询问</legend>

        <label
          v-for="item in suggestedReplies"
          :key="item"
          class="reply-option"
          :class="{ 'is-selected': selectedReply === item }"
        >
          <input
            v-model="selectedReply"
            type="radio"
            :name="replyGroupId"
            :value="item"
          />
          <span>{{ item }}</span>
        </label>

        <button
          class="reply-confirm"
          type="button"
          :disabled="!canChooseReply || !selectedReply"
          @click="confirmSuggestedReply"
        >
          确定
        </button>
      </fieldset>

      <RouterLink
        v-if="showMentorLink"
        class="mentor-library-link"
        to="/mentors"
      >
        去导师库看看 →
      </RouterLink>

      <slot name="interest-suggestions" />
    </div>
  </article>
</template>

<style scoped>
.turn {
  display: flex;
  gap: 10px;
  align-items: flex-start;
  margin: 0 0 18px;
}

.user {
  flex-direction: row-reverse;
}

.portrait {
  width: 40px;
  height: 40px;
  flex: 0 0 auto;
  border-radius: 8px;
  object-fit: cover;
  background: #fff;
}

.portrait-initial {
  display: grid;
  place-items: center;
  background: var(--color-primary, #94070a);
  color: #fff;
  font-size: 16px;
  font-weight: 700;
}

.stack {
  min-width: 0;
  max-width: min(78%, 560px);
  display: grid;
  gap: 6px;
}

.who {
  font-size: 12px;
  color: var(--color-text-secondary);
  padding-left: 2px;
}

.bubble {
  min-width: 0;
  padding: 10px 12px;
}

.assistant .bubble {
  background: #fff;
  border: 1px solid #e6e8eb;
  border-radius: 4px 16px 16px 16px;
  box-shadow: 0 1px 2px rgba(32, 36, 42, 0.04);
}

.user .bubble {
  background: #95ec69;
  border-radius: 16px 4px 16px 16px;
}

.text,
.thinking,
.notice,
.meta,
.error {
  margin: 0;
  white-space: pre-wrap;
  word-break: break-word;
}

.markdown-body {
  min-width: 0;
  overflow-wrap: anywhere;
  line-height: 1.7;
}

.markdown-body :deep(> :first-child) { margin-top: 0; }
.markdown-body :deep(> :last-child) { margin-bottom: 0; }
.markdown-body :deep(p),
.markdown-body :deep(ul),
.markdown-body :deep(ol),
.markdown-body :deep(blockquote),
.markdown-body :deep(.markdown-scroll) { margin: 0.75em 0; }
.markdown-body :deep(h1),
.markdown-body :deep(h2) { font-size: 18px; }
.markdown-body :deep(h3),
.markdown-body :deep(h4),
.markdown-body :deep(h5),
.markdown-body :deep(h6) { font-size: 16px; }
.markdown-body :deep(:is(h1, h2, h3, h4, h5, h6)) {
  margin: 1em 0 0.5em;
  line-height: 1.4;
}
.markdown-body :deep(ul),
.markdown-body :deep(ol) { padding-left: 1.6em; }
.markdown-body :deep(li + li) { margin-top: 0.25em; }
.markdown-body :deep(blockquote) {
  padding-left: 12px;
  border-left: 3px solid var(--color-border);
  color: var(--color-text-secondary);
}
.markdown-body :deep(blockquote > :first-child) { margin-top: 0; }
.markdown-body :deep(blockquote > :last-child) { margin-bottom: 0; }
.markdown-body :deep(a) { text-decoration: underline; text-underline-offset: 3px; }
.markdown-body :deep(code) {
  font-family: ui-monospace, SFMono-Regular, Consolas, monospace;
  font-size: 0.9em;
  padding: 0.1em 0.3em;
  border-radius: 3px;
  background: var(--color-background-blue);
}
.markdown-body :deep(.markdown-scroll) {
  max-width: 100%;
  overflow-x: auto;
  border: 1px solid var(--color-border);
  border-radius: 6px;
  scrollbar-width: thin;
  scrollbar-color: var(--color-text-secondary) var(--color-background);
}
.markdown-body :deep(.markdown-scroll:focus-visible) {
  outline: 2px solid var(--color-accent);
  outline-offset: 2px;
}
.markdown-body :deep(pre) { margin: 0; padding: 12px; background: var(--color-background); }
.markdown-body :deep(pre code) {
  display: block;
  min-width: max-content;
  padding: 0;
  background: transparent;
  white-space: pre;
  overflow-wrap: normal;
}
.markdown-body :deep(table) { width: 100%; border-collapse: collapse; }
.markdown-body :deep(th),
.markdown-body :deep(td) {
  padding: 8px 12px;
  border: 1px solid var(--color-border);
  white-space: nowrap;
}
.markdown-body :deep(th) { background: var(--color-background); text-align: left; }
.markdown-body :deep(hr) { border: 0; border-top: 1px solid var(--color-border); margin: 1em 0; }

.notice {
  color: #8a5a16;
  font-size: 13px;
  margin-bottom: 6px;
}

.answer-basis {
  font-size: 12px;
  font-weight: 600;
  color: var(--color-text-secondary);
  margin-bottom: 8px;
  overflow-wrap: anywhere;
}

.retrieval-notice {
  font-size: 12px;
  padding-left: 8px;
  border-left: 2px solid #d8b478;
  margin-bottom: 8px;
}

.reply-options {
  min-width: 0;
  display: grid;
  gap: 8px;
  margin: 4px 0 0;
  padding: 10px;
  border: 1px solid var(--color-border);
  border-radius: 10px;
  background: #fff;
}

.reply-options legend {
  padding: 0 4px;
  color: var(--color-text-secondary);
  font-size: 12px;
}

.reply-option {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  min-width: 0;
  padding: 8px 10px;
  border: 1px solid var(--color-border);
  border-radius: 8px;
  cursor: pointer;
  font-size: 13px;
}

.reply-option input {
  flex: 0 0 auto;
  margin: 3px 0 0;
  accent-color: var(--color-primary);
}

.reply-option span {
  min-width: 0;
  overflow-wrap: anywhere;
}

.reply-option.is-selected {
  border-color: var(--color-primary);
  background: var(--color-background-accent);
}

.reply-option:focus-within {
  outline: 2px solid var(--color-primary);
  outline-offset: 1px;
}

.reply-confirm {
  justify-self: end;
  padding: 6px 14px;
  border: 1px solid var(--color-primary);
  border-radius: 8px;
  background: var(--color-primary);
  color: #fff;
  font: inherit;
  font-size: 13px;
  cursor: pointer;
}

.reply-confirm:disabled {
  opacity: .45;
  cursor: default;
}

.reply-options:disabled .reply-option {
  opacity: .6;
  cursor: default;
}

.reply-confirm:focus-visible,
.mentor-library-link:focus-visible {
  outline: 2px solid var(--color-primary);
  outline-offset: 2px;
}

.mentor-library-link {
  justify-self: start;
  font-size: 13px;
  color: var(--color-primary);
  overflow-wrap: anywhere;
}

.thinking {
  color: var(--color-text-secondary);
}

.dots::after {
  content: '';
  animation: chat-dots 1.2s steps(4, end) infinite;
}

@keyframes chat-dots {
  0% {
    content: '';
  }

  25% {
    content: '.';
  }

  50% {
    content: '..';
  }

  75% {
    content: '...';
  }
}

.meta,
.error {
  margin-top: 8px;
  font-size: 12px;
  color: var(--color-text-secondary);
}

.error {
  color: var(--color-primary);
}

.retry {
  margin-top: 8px;
  border: 1px solid var(--color-border);
  background: #fff;
  color: var(--color-primary);
  border-radius: 8px;
  padding: 4px 10px;
  cursor: pointer;
}

.refs {
  display: grid;
  gap: 8px;
}

.refs-label {
  font-size: 12px;
  color: var(--color-text-secondary);
}

.ref {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 12px 14px;
  border: 1px solid var(--color-border);
  border-radius: 6px;
  background: #fff;
  color: inherit;
  text-decoration: none;
}

.ref:hover {
  border-color: var(--color-accent);
  background: #fcf7f7;
  color: inherit;
  text-decoration: none;
}

.ref-copy {
  display: grid;
  gap: 4px;
  min-width: 0;
  flex: 1;
}

.ref-name {
  font-weight: 600;
}

.ref-snippet {
  color: var(--color-text-secondary);
  font-size: 12px;
}

.ref-reason {
  color: var(--color-text-secondary);
  font-size: 12px;
  line-height: 1.5;
}

.ref-go {
  flex: 0 0 auto;
  font-size: 12px;
  color: var(--color-primary);
  white-space: nowrap;
}

@media (prefers-reduced-motion: reduce) {
  .dots::after {
    animation: none;
  }
}
</style>
