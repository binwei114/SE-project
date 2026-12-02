<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, reactive, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { fetchMySubmission, resubmitMySubmission } from '../api/submissions'
import type { MentorStatus, OwnSubmission } from '../api/types'
import SubmissionForm from '../components/SubmissionForm.vue'
import { draftFromSubmission, emptySubmissionDraft, submissionFromDraft, validateSubmission } from '../data/mentorSubmission'

const route = useRoute()
const item = ref<OwnSubmission | null>(null)
const form = reactive(emptySubmissionDraft())
const errors = ref<Record<string, string>>({})
const loading = ref(true)
const missing = ref(false)
const loadError = ref('')
const serverError = ref('')
const submitting = ref(false)
const resubmitted = ref(false)
const formRef = ref<{ focusFirstInvalid: () => void }>()
let active: AbortController | undefined
const labels: Record<MentorStatus, string> = { pending: '待审核', rejected: '已驳回', approved: '已公开', withdrawn: '已下架' }
const canEdit = computed(() => item.value?.status === 'rejected' && !resubmitted.value)

function apply(next: OwnSubmission) {
  item.value = next
  Object.assign(form, draftFromSubmission(next))
  errors.value = {}
  serverError.value = ''
  resubmitted.value = false
}

async function load() {
  active?.abort()
  const controller = new AbortController()
  active = controller
  loading.value = true
  missing.value = false
  loadError.value = ''
  const id = Number(route.params.id)
  if (!Number.isSafeInteger(id) || id < 1) {
    missing.value = true
    loading.value = false
    return
  }
  try {
    const next = await fetchMySubmission(id, controller.signal)
    if (controller.signal.aborted) return
    apply(next)
  } catch (reason) {
    if (controller.signal.aborted) return
    const status = reason instanceof Error && 'status' in reason ? Number(reason.status) : 0
    if (status === 404) missing.value = true
    else loadError.value = reason instanceof Error ? reason.message : '提交详情加载失败'
  } finally {
    if (active === controller) loading.value = false
  }
}

async function resubmit() {
  if (!item.value || !canEdit.value || submitting.value) return
  serverError.value = ''
  const input = submissionFromDraft(form)
  errors.value = validateSubmission(input)
  if (Object.keys(errors.value).length) {
    await nextTick()
    formRef.value?.focusFirstInvalid()
    return
  }
  const controller = new AbortController()
  active = controller
  submitting.value = true
  try {
    const result = await resubmitMySubmission(item.value.id, input, item.value.updated_at, controller.signal)
    if (controller.signal.aborted || !item.value) return
    if (result.status !== 'pending' || result.id !== item.value.id) throw new Error('重提响应不符合约定，请重新打开详情确认状态')
    item.value = { ...item.value, status: 'pending', updated_at: result.updated_at }
    resubmitted.value = true
  } catch (reason) {
    if (controller.signal.aborted) return
    serverError.value = reason instanceof Error ? reason.message : '重新提交失败'
  } finally {
    if (!controller.signal.aborted) submitting.value = false
  }
}

watch(() => route.params.id, () => { void load() }, { immediate: true })
onBeforeUnmount(() => active?.abort())
</script>

<template>
  <section class="detail-page">
    <RouterLink to="/my-submissions">返回我的提交</RouterLink>
    <p v-if="loading" role="status">正在读取提交…</p>
    <p v-else-if="missing">没有找到这条提交，或它不属于当前账号。</p>
    <p v-else-if="loadError" class="detail-error" role="alert">{{ loadError }} <button type="button" @click="load">重试</button></p>
    <template v-else-if="item">
      <h1>{{ item.name }}</h1>
      <p>状态：{{ labels[item.status] || item.status }}</p>
      <p v-if="item.latest_rejection_reason" class="reason" role="status">驳回理由：{{ item.latest_rejection_reason }}</p>
      <p v-if="resubmitted" role="status">已重新提交，当前状态为待审核。刚才的驳回理由仍可回看。</p>
      <p v-else-if="item.status !== 'rejected'">当前状态不能修改重提。只有被驳回的资料可以补正。</p>
      <SubmissionForm
        v-if="canEdit"
        ref="formRef"
        :form="form"
        :errors="errors"
        :submitting="submitting"
        :server-error="serverError"
        submit-label="按驳回理由重新提交"
        pending-label="正在重新提交…"
        @submit="resubmit"
        @clear-errors="errors = {}"
      />
    </template>
  </section>
</template>

<style scoped>
.detail-page { max-width: 760px; }
.reason, .detail-error { padding: 14px 16px; border-radius: 8px; background: var(--color-background-accent); }
button { border: 0; background: transparent; color: var(--color-primary); font: inherit; cursor: pointer; }
</style>
