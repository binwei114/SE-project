<script setup lang="ts">
import type { ChatReference } from '../api/chat'
import { assistantProfile, currentUser } from '../data/profile'

const props = defineProps<{
  role: 'user' | 'assistant'
  content: string
  loading: boolean
  stopped: boolean
  error: string
  references: ChatReference[]
  noRelevantInfo: boolean
  canRetry: boolean
}>()

const emit = defineEmits<{
  retry: []
}>()

const portrait =
  props.role === 'user'
    ? currentUser.avatar
    : assistantProfile.avatar

const portraitAlt =
  props.role === 'user'
    ? currentUser.name
    : assistantProfile.name
</script>

<template>
  <article
    class="turn"
    :class="role"
    :aria-busy="loading ? 'true' : 'false'"
  >
    <img
      class="portrait"
      :src="portrait"
      :alt="portraitAlt"
    />

    <div class="stack">
      <div
        v-if="role === 'assistant'"
        class="who"
      >
        未名科研 · 建议
      </div>

      <div class="bubble">
        <p
          v-if="noRelevantInfo"
          class="notice"
        >
          知识库中暂无相关信息
        </p>

        <p
          v-if="loading && !content"
          class="thinking"
        >
          正在检索知识库<span
            class="dots"
            aria-hidden="true"
          ></span>
        </p>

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

.notice {
  color: #8a5a16;
  font-size: 13px;
  margin-bottom: 6px;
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