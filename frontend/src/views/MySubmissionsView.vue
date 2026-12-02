<script setup lang="ts">
import { onBeforeUnmount, ref } from 'vue'
import { fetchMySubmissions } from '../api/submissions'
import type { MentorStatus, OwnSubmission } from '../api/types'

const items = ref<OwnSubmission[]>([])
const total = ref(0)
const page = ref(1)
const loading = ref(true)
const error = ref('')
let active: AbortController | undefined
const labels: Record<MentorStatus, string> = { pending: '待审核', rejected: '已驳回', approved: '已公开', withdrawn: '已下架' }

async function load(next = page.value) {
  active?.abort()
  const controller = new AbortController()
  active = controller
  loading.value = true
  error.value = ''
  try {
    const result = await fetchMySubmissions(next, 20, controller.signal)
    if (controller.signal.aborted) return
    items.value = result.items
    total.value = result.total
    page.value = result.page
  } catch (reason) {
    if (controller.signal.aborted) return
    error.value = reason instanceof Error ? reason.message : '提交列表加载失败'
  } finally {
    if (active === controller) loading.value = false
  }
}

void load()
onBeforeUnmount(() => active?.abort())
</script>

<template>
  <section class="mine-page">
    <h1>我的提交</h1>
    <p class="description">这里只显示当前账号提交的资料。驳回后可以按理由修改并重新提交。</p>
    <p v-if="loading" role="status">正在读取提交…</p>
    <p v-else-if="error" class="mine-error" role="alert">{{ error }} <button type="button" @click="load()">重试</button></p>
    <div v-else-if="!items.length" class="mine-empty">
      <p>还没有提交。</p>
      <RouterLink to="/submit">去提交资料</RouterLink>
    </div>
    <template v-else>
      <p>共 {{ total }} 条</p>
      <ul class="mine-list">
        <li v-for="item in items" :key="item.id">
          <div>
            <RouterLink :to="`/my-submissions/${item.id}`">{{ item.name }}</RouterLink>
            <p>{{ item.college }} · {{ labels[item.status] || item.status }}</p>
            <p v-if="item.latest_rejection_reason">驳回理由：{{ item.latest_rejection_reason }}</p>
          </div>
        </li>
      </ul>
      <div class="pager">
        <button type="button" :disabled="page <= 1" @click="load(page - 1)">上一页</button>
        <span>第 {{ page }} 页</span>
        <button type="button" :disabled="page * 20 >= total" @click="load(page + 1)">下一页</button>
      </div>
    </template>
  </section>
</template>

<style scoped>
.mine-page { max-width: 760px; }
.mine-empty, .mine-error { padding: 14px 16px; border-radius: 8px; background: var(--color-background-blue); }
.mine-error { background: var(--color-background-accent); }
.mine-list { list-style: none; padding: 0; display: grid; gap: 10px; }
.mine-list li { padding: 14px 16px; background: #fff; border: 1px solid var(--color-border); border-radius: 8px; }
.mine-list p { margin: 6px 0 0; color: var(--color-text-secondary); }
.pager { display: flex; gap: 12px; align-items: center; }
button { border: 0; background: transparent; color: var(--color-primary); font: inherit; cursor: pointer; }
button:disabled { opacity: 0.45; cursor: not-allowed; }
</style>
