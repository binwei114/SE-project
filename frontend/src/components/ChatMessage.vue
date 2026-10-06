<script setup lang="ts">
import type { ChatReference } from '../api/chat'
import { assistantProfile, currentUser } from '../data/profile'

const props = defineProps<{
  role: 'user' | 'assistant'
  content: string
  streaming: boolean
  stopped: boolean
  error: string
  references: ChatReference[]
  noRelevantInfo: boolean
  canRetry: boolean
}>()

const emit = defineEmits<{
  retry: []
}>()

const portrait = props.role === 'user' ? currentUser.avatar : assistantProfile.avatar
const portraitAlt = props.role === 'user' ? currentUser.name : assistantProfile.name

function isInternal(url: string) {
  return url.startsWith('/')
}
</script>

<template>
  <article class="turn" :class="role" :aria-busy="streaming ? 'true' : 'false'">
    <img class="portrait" :src="portrait" :alt="portraitAlt" />
    <div class="stack">
      <div v-if="role === 'assistant'" class="who">{{ assistantProfile.name }}</div>
      <div class="bubble">
        <p v-if="noRelevantInfo" class="notice">未在知识库中找到相关条目</p>
        <p v-if="streaming && !content" class="thinking">正在检索知识库<span class="dots" aria-hidden="true"></span></p>
        <p v-else-if="content" class="text">
          {{ content }}<span v-if="streaming" class="caret" aria-hidden="true"></span>
        </p>
        <p v-if="stopped" class="meta">已停止生成</p>
        <p v-if="error" class="error">{{ error }}</p>
        <button v-if="canRetry" class="retry" type="button" @click="emit('retry')">重试</button>
      </div>
      <div v-if="references.length" class="refs">
        <div class="refs-label">知识库出处</div>
        <template v-for="item in references" :key="`${item.mentor_id}-${item.field}`">
          <RouterLink v-if="isInternal(item.url)" class="ref" :to="item.url">
            <span class="ref-copy">
              <span class="ref-name">{{ item.mentor_name }}</span>
              <span class="ref-snippet">{{ item.snippet }}</span>
            </span>
            <span class="ref-go">查看简介</span>
          </RouterLink>
          <a v-else class="ref" :href="item.url" target="_blank" rel="noopener noreferrer">
            <span class="ref-copy">
              <span class="ref-name">{{ item.mentor_name }}</span>
              <span class="ref-snippet">{{ item.snippet }}</span>
            </span>
            <span class="ref-go">查看简介</span>
          </a>
        </template>
      </div>
    </div>
  </article>
</template>

<style scoped>
.turn { display: flex; gap: 10px; align-items: flex-start; margin: 0 0 18px; }
.user { flex-direction: row-reverse; }
.portrait {
  width: 40px;
  height: 40px;
  flex: 0 0 auto;
  border-radius: 8px;
  object-fit: cover;
  background: #fff;
}
.stack { min-width: 0; max-width: min(78%, 560px); display: grid; gap: 6px; }
.who { font-size: 12px; color: var(--color-text-secondary); padding-left: 2px; }
.bubble { padding: 10px 12px; }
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
.text, .thinking, .notice, .meta, .error { margin: 0; white-space: pre-wrap; word-break: break-word; }
.notice { color: #8a5a16; font-size: 13px; margin-bottom: 6px; }
.thinking { color: var(--color-text-secondary); }
.dots::after { content: ''; animation: chat-dots 1.2s steps(4, end) infinite; }
@keyframes chat-dots { 0% { content: ''; } 25% { content: '.'; } 50% { content: '..'; } 75% { content: '...'; } }
.caret {
  display: inline-block;
  width: 7px;
  height: 1.05em;
  margin-left: 2px;
  vertical-align: text-bottom;
  background: var(--color-primary);
  border-radius: 1px;
  animation: chat-caret 1s steps(1) infinite;
}
@keyframes chat-caret { 50% { opacity: 0; } }
.meta, .error { margin-top: 8px; font-size: 12px; color: var(--color-text-secondary); }
.error { color: var(--color-primary); }
.retry {
  margin-top: 8px;
  border: 1px solid var(--color-border);
  background: #fff;
  color: var(--color-primary);
  border-radius: 8px;
  padding: 4px 10px;
  cursor: pointer;
}
.refs { display: grid; gap: 8px; }
.refs-label { font-size: 12px; color: var(--color-text-secondary); }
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
.ref-copy { display: grid; gap: 2px; min-width: 0; flex: 1; }
.ref:hover { border-color: var(--color-accent); background: #fcf7f7; color: inherit; text-decoration: none; }
.ref-name { font-weight: 600; }
.ref-snippet { color: var(--color-text-secondary); font-size: 12px; }
.ref-go { flex: 0 0 auto; font-size: 12px; color: var(--color-primary); white-space: nowrap; }
@media (prefers-reduced-motion: reduce) {
  .caret, .dots::after { animation: none; }
}
</style>
