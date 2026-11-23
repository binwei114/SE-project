<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useInterestProfile } from '../composables/useInterestProfile'
import { researchDirections } from '../data/mentorSubmission'

const { tags, loading, saving, error, accountChanged, load, save } = useInterestProfile()
const draft = ref<string[]>([])
const feedback = ref('')

watch(tags, current => {
  draft.value = current ? [...current] : []
})

const changed = computed(() => tags.value !== null && (
  draft.value.length !== tags.value.length ||
  !tags.value.every(tag => draft.value.includes(tag))
))

function reloadPage() {
  window.location.reload()
}

async function persist(nextTags: string[], message: string) {
  feedback.value = ''
  if (await save(nextTags)) feedback.value = message
}
</script>

<template>
  <section class="interests-page" aria-labelledby="interests-heading">
    <h1 id="interests-heading">我的兴趣</h1>
    <p>选择感兴趣的研究方向，保存到你的账号。</p>

    <p v-if="loading" role="status">正在读取兴趣…</p>
    <p v-if="error" role="alert">{{ error }}</p>
    <button v-if="accountChanged" type="button" @click="reloadPage">重新进入页面</button>
    <button v-else-if="tags === null && error && !loading" type="button" @click="load">
      重试读取
    </button>

    <form v-if="tags !== null" @submit.prevent="persist(draft, '兴趣已保存')">
      <p v-if="!tags.length">暂无已保存的兴趣。</p>
      <fieldset :disabled="saving">
        <legend>研究方向</legend>
        <div class="direction-options">
          <label v-for="direction in researchDirections" :key="direction">
            <input v-model="draft" type="checkbox" :value="direction" @change="feedback = ''">
            {{ direction }}
          </label>
        </div>
      </fieldset>

      <div class="actions">
        <button type="submit" class="primary" :disabled="saving || !changed">
          {{ saving ? '正在保存…' : '保存兴趣' }}
        </button>
        <button type="button" :disabled="saving || !tags.length" @click="persist([], '兴趣已清空')">
          清空兴趣
        </button>
      </div>
    </form>

    <p v-if="feedback" role="status">{{ feedback }}</p>
  </section>
</template>

<style scoped>
.interests-page {
  width: min(100%, 48rem);
  margin: 0 auto;
  padding: 2rem 1.25rem;
}

h1 { margin: 0; }
fieldset { border: 1px solid var(--color-border); border-radius: 8px; padding: 1rem; }
legend { font-weight: 600; }
.direction-options { display: grid; grid-template-columns: repeat(auto-fit, minmax(14rem, 1fr)); gap: .75rem 1rem; }
label { display: flex; align-items: baseline; gap: .5rem; }
.actions { display: flex; flex-wrap: wrap; gap: .75rem; margin-top: 1rem; }
button { padding: .5rem .875rem; border: 1px solid var(--color-border); border-radius: 8px; background: #fff; cursor: pointer; font: inherit; }
button.primary { background: var(--color-text); color: #fff; }
button:disabled { opacity: .5; cursor: default; }
[role="alert"] { color: #a52121; }
</style>
