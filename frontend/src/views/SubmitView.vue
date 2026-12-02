<script setup lang="ts">
import { nextTick, onUnmounted, reactive, ref } from 'vue'
import { submitMentor, type SubmissionResult } from '../api/mentors'
import SubmissionForm from '../components/SubmissionForm.vue'
import { emptySubmissionDraft, submissionFromDraft, validateSubmission } from '../data/mentorSubmission'
import '../../mentors/style.css'

const form = reactive(emptySubmissionDraft())
const errors = ref<Record<string, string>>({})
const submitting = ref(false)
const serverError = ref('')
const success = ref<SubmissionResult | null>(null)
const resultElement = ref<HTMLElement>()
const formRef = ref<{ focusFirstInvalid: () => void }>()
let submitController: AbortController | null = null

onUnmounted(() => {
  submitController?.abort()
  submitController = null
})

async function submit() {
  if (submitting.value || success.value) return
  serverError.value = ''
  const input = submissionFromDraft(form)
  errors.value = validateSubmission(input)
  if (Object.keys(errors.value).length) {
    await nextTick()
    formRef.value?.focusFirstInvalid()
    return
  }
  const controller = new AbortController()
  submitController = controller
  submitting.value = true
  try {
    const result = await submitMentor(input, controller.signal)
    if (controller.signal.aborted) return
    if (!Number.isSafeInteger(result?.id) || result.id < 1 || result.status !== 'pending') {
      throw new Error('提交响应不符合约定，请联系维护人员确认结果，避免重复提交')
    }
    success.value = result
    await nextTick()
    if (!controller.signal.aborted) resultElement.value?.focus()
  } catch (error) {
    if (controller.signal.aborted) return
    serverError.value = error instanceof Error ? error.message : '提交失败，请稍后再试'
  } finally {
    if (submitController === controller) {
      submitController = null
      submitting.value = false
    }
  }
}

function startAnother() {
  Object.assign(form, emptySubmissionDraft())
  success.value = null
  errors.value = {}
  serverError.value = ''
}
</script>

<template>
  <div class="submit-page">
    <h1>提交导师资料</h1>
    <p class="submit-notice">提交不等于发布；审核通过后才会公开。请依据可靠来源填写客观、可核实的信息。</p>
    <section v-if="success" ref="resultElement" class="submit-result" tabindex="-1" role="status">
      <h2>已提交，等待审核</h2><p>条目编号：{{ success.id }}</p><p>状态：待审核（{{ success.status }}）</p><p>{{ success.message }}</p>
      <p>该条目尚未公开，请勿将公开详情页作为提交结果查询入口。</p>
      <button class="reset-filters" @click="startAnother">提交另一条资料</button> <RouterLink to="/mentors">返回导师库</RouterLink>
    </section>
    <SubmissionForm
      v-else
      ref="formRef"
      :form="form"
      :errors="errors"
      :submitting="submitting"
      :server-error="serverError"
      submit-label="提交并等待审核"
      pending-label="正在提交…"
      @submit="submit"
      @clear-errors="errors = {}"
    />
  </div>
</template>

<style scoped>
.submit-page { max-width: 760px; margin: 0 auto; }
.submit-notice { padding: 16px; background: var(--color-background-blue); border-radius: 6px; }
.submit-result { background: var(--color-background-blue); padding: 20px; border-radius: 6px; margin-bottom: 20px; overflow-wrap: anywhere; }
:focus-visible { outline: 2px solid var(--color-primary); outline-offset: 3px; }
</style>
