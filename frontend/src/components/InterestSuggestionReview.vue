<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useInterestProfile } from '../composables/useInterestProfile'

const props = defineProps<{ suggestions: string[] }>()
const emit = defineEmits<{ close: [] }>()

const { tags, loading, saving, error, accountChanged, load, save } = useInterestProfile()
const selected = ref<string[]>([])
const confirmed = ref(false)

const available = computed(() => props.suggestions.filter(tag => !tags.value?.includes(tag)))
const finalTags = computed(() => [...new Set([...(tags.value ?? []), ...selected.value])])

watch(available, candidates => {
  selected.value = selected.value.filter(tag => candidates.includes(tag))
})

async function confirm() {
  if (!selected.value.length || confirmed.value) return
  confirmed.value = await save(finalTags.value, { verifySnapshot: true })
}
</script>

<template>
  <section class="suggestion-review" aria-label="确认候选兴趣">
    <p v-if="loading" role="status">正在读取已保存的兴趣…</p>
    <p v-if="error" role="alert">{{ error }}</p>
    <button v-if="!accountChanged && tags === null && error && !loading" type="button" @click="load">
      重试读取
    </button>

    <p v-if="confirmed" role="status">已保存选中的兴趣。</p>
    <form v-else-if="tags !== null" @submit.prevent="confirm">
      <p v-if="!available.length">这些方向已在你的兴趣中。</p>
      <template v-else>
        <fieldset :disabled="saving">
          <legend>选择要添加的兴趣</legend>
          <label v-for="tag in available" :key="tag">
            <input v-model="selected" type="checkbox" :value="tag">
            {{ tag }}
          </label>
        </fieldset>
        <p>保存后的兴趣：{{ finalTags.join('、') || '暂无' }}</p>
        <button type="submit" :disabled="saving || !selected.length">
          {{ saving ? '正在保存…' : '确认保存' }}
        </button>
      </template>
    </form>
    <button type="button" :disabled="saving" @click="emit('close')">
      {{ confirmed ? '关闭' : '取消' }}
    </button>
  </section>
</template>

<style scoped>
.suggestion-review {
  display: grid;
  gap: .6rem;
  justify-items: start;
  padding: .75rem;
  border: 1px solid var(--color-border);
  border-radius: 8px;
}
p { margin: 0; }
form { display: grid; gap: .6rem; justify-items: start; }
fieldset { border: 0; padding: 0; display: flex; flex-wrap: wrap; gap: .35rem .85rem; }
legend { font-weight: 600; margin-bottom: .3rem; }
label { display: flex; align-items: center; gap: .3rem; }
[role="alert"] { color: #a52121; }
</style>
