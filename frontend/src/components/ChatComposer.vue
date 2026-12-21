<script setup lang="ts">
import { computed, nextTick, onMounted, useTemplateRef, watch } from 'vue'

const text = defineModel<string>({ required: true })

const props = defineProps<{
  loading: boolean
  disabled?: boolean
}>()

const emit = defineEmits<{
  submit: []
  stop: []
}>()

const field = useTemplateRef<HTMLTextAreaElement>('field')

const canSend = computed(() => !props.disabled && text.value.trim().length > 0)

onMounted(() => {
  resize()
  field.value?.focus()
})

watch(text, async () => {
  await nextTick()
  resize()
})

function resize() {
  const element = field.value
  if (!element) return

  element.style.height = 'auto'
  element.style.height = `${Math.min(element.scrollHeight, 160)}px`
}

function onKeydown(event: KeyboardEvent) {
  if (
    event.key !== 'Enter' ||
    event.shiftKey ||
    event.isComposing
  ) {
    return
  }

  event.preventDefault()

  if (!props.loading && canSend.value) {
    emit('submit')
  }
}

function onSubmit() {
  if (props.loading || !canSend.value) return
  emit('submit')
}
</script>

<template>
  <form class="composer" @submit.prevent="onSubmit">
    <label class="sr-only" for="chat-input">
      输入问题
    </label>

    <textarea
      id="chat-input"
      ref="field"
      v-model="text"
      :disabled="disabled"
      rows="1"
      placeholder="继续提问，或者描述你的研究兴趣…"
      enterkeyhint="send"
      @keydown="onKeydown"
    ></textarea>

    <button
      v-if="loading"
      class="action"
      type="button"
      aria-label="取消请求"
      @click="emit('stop')"
    >
      <svg
        viewBox="0 0 24 24"
        width="16"
        height="16"
        aria-hidden="true"
      >
        <rect
          x="7"
          y="7"
          width="10"
          height="10"
          rx="1.5"
          fill="currentColor"
        />
      </svg>
    </button>

    <button
      v-else
      class="action"
      type="submit"
      aria-label="发送"
      :disabled="!canSend"
    >
      <svg
        viewBox="0 0 24 24"
        width="18"
        height="18"
        aria-hidden="true"
      >
        <path
          d="M12 19V5M6 11l6-6 6 6"
          fill="none"
          stroke="currentColor"
          stroke-width="2"
          stroke-linecap="round"
          stroke-linejoin="round"
        />
      </svg>
    </button>
  </form>
</template>

<style scoped>
.composer {
  display: flex;
  align-items: flex-end;
  gap: 8px;
  padding: 8px 8px 8px 16px;
  background: #fff;
  border: 1px solid var(--color-border);
  border-radius: 26px;
  box-shadow: 0 8px 28px rgba(32, 36, 42, 0.06);
}

textarea {
  flex: 1;
  min-width: 0;
  border: 0;
  resize: none;
  outline: none;
  padding: 8px 0;
  max-height: 160px;
  background: transparent;
  color: inherit;
  font: inherit;
  line-height: 1.6;
}

textarea::placeholder {
  color: var(--color-text-secondary);
}

.action {
  flex: 0 0 auto;
  width: 36px;
  height: 36px;
  margin-bottom: 2px;
  border: 0;
  border-radius: 50%;
  display: grid;
  place-items: center;
  background: var(--color-primary);
  color: #fff;
  cursor: pointer;
  padding: 0;
  box-sizing: border-box;
}

.action:disabled {
  background: var(--color-border);
  color: var(--color-text-secondary);
  cursor: not-allowed;
}

.action:not(:disabled):hover {
  background: var(--color-accent);
}

.sr-only {
  position: absolute;
  width: 1px;
  height: 1px;
  padding: 0;
  margin: -1px;
  overflow: hidden;
  clip: rect(0, 0, 0, 0);
  border: 0;
}
</style>