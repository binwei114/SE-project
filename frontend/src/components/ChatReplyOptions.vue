<script setup lang="ts">
import { computed, ref, useId, watch } from 'vue'

const props = withDefaults(defineProps<{
  options: string[]
  mode: 'single' | 'multiple'
  disabled?: boolean
  resetKey?: string | number
  label?: string
}>(), {
  disabled: false,
  resetKey: 0,
  label: '请选择',
})

const emit = defineEmits<{
  confirm: [selected: string[]]
}>()

const groupName = useId()
const hintId = useId()
const selected = ref<string[]>([])
const modeText = computed(() => props.mode === 'single'
  ? '单选一项。确定前可以改选，也可以清空。'
  : '可以同时选择多项。确定前可以改选。')

watch(
  [() => props.mode, () => props.resetKey, () => JSON.stringify(props.options)],
  () => { selected.value = [] },
)

function chooseSingle(option: string) {
  selected.value = [option]
}

function toggleMultiple(option: string) {
  selected.value = selected.value.includes(option)
    ? selected.value.filter(item => item !== option)
    : [...selected.value, option]
}

function clearSelection() {
  selected.value = []
}

function confirm() {
  if (props.disabled || selected.value.length === 0) return
  emit('confirm', props.options.filter(option => selected.value.includes(option)))
}
</script>

<template>
  <fieldset
    v-if="options.length"
    class="reply-options"
    :disabled="disabled"
    :aria-describedby="hintId"
  >
    <legend>{{ label }}</legend>
    <p :id="hintId" class="hint">{{ modeText }}</p>
    <label
      v-for="option in options"
      :key="option"
      class="choice reply-option"
      :class="{ 'is-selected': selected.includes(option) }"
    >
      <input
        v-if="mode === 'single'"
        type="radio"
        :name="groupName"
        :value="option"
        :checked="selected[0] === option"
        @change="chooseSingle(option)"
      />
      <input
        v-else
        type="checkbox"
        :value="option"
        :checked="selected.includes(option)"
        @change="toggleMultiple(option)"
      />
      <span>{{ option }}</span>
    </label>
    <div class="actions">
      <button v-if="mode === 'single'" type="button" :disabled="disabled || selected.length === 0" @click="clearSelection">清空选择</button>
      <button class="confirm reply-confirm" type="button" :disabled="disabled || selected.length === 0" @click="confirm">确定</button>
    </div>
  </fieldset>
</template>

<style scoped>
.reply-options { margin: 12px 0 0; min-width: 0; padding: 12px 14px; border: 1px solid var(--color-border); border-radius: 10px; background: #fff; }
.reply-options legend { padding: 0 4px; font-weight: 650; }
.hint { margin: 4px 0 8px; color: var(--color-text-secondary); font-size: 13px; }
.choice { display: flex; gap: 8px; align-items: flex-start; min-width: 0; margin: 8px 0; padding: 6px 8px; border: 1px solid var(--color-border); border-radius: 8px; overflow-wrap: anywhere; cursor: pointer; }
.choice input { flex: 0 0 auto; margin-top: 3px; accent-color: var(--color-primary); }
.choice span { min-width: 0; }
.choice.is-selected { border-color: var(--color-primary); background: var(--color-background-accent); }
.choice:focus-within { outline: 2px solid var(--color-accent); outline-offset: 1px; }
.reply-options:disabled .choice { opacity: 0.6; cursor: default; }
.actions { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 8px; }
button { min-height: 40px; padding: 0 14px; border: 1px solid var(--color-border); border-radius: 8px; background: #fff; color: inherit; font: inherit; cursor: pointer; }
.confirm { border-color: transparent; background: var(--color-primary); color: #fff; }
button:disabled { opacity: 0.55; cursor: not-allowed; }
button:focus-visible, input:focus-visible { outline: 2px solid var(--color-accent); outline-offset: 2px; }
</style>
