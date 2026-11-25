<script setup lang="ts">
import { nextTick, onUnmounted, reactive, ref } from 'vue'
import { submitMentor, type MentorPaper, type MentorSubmission, type SubmissionResult } from '../api/mentors'
import { lines, researchDirections, validateSubmission } from '../data/mentorSubmission'
import '../../mentors/style.css'

const form = reactive({ name: '', title: '', college: '', major: '', research_directions: [] as string[], topics: '', description: '', homepage_url: '', tags: '', source_url: '', papers: [] as MentorPaper[] })
const fields = [
  { key: 'name', label: '姓名', required: true, hint: '必填，最多 100 字' },
  { key: 'title', label: '职称', required: true, hint: '必填，最多 50 字' },
  { key: 'college', label: '学院', required: true, hint: '必填，最多 100 字' },
  { key: 'major', label: '专业', required: false, hint: '选填，最多 100 字' },
] as const
const errors = ref<Record<string, string>>({})
const submitting = ref(false)
const serverError = ref('')
const success = ref<SubmissionResult | null>(null)
const formElement = ref<HTMLFormElement>()
const resultElement = ref<HTMLElement>()

let submitController: AbortController | null = null

// 页面卸载时取消当前账号尚未完成的请求
onUnmounted(() => {
  submitController?.abort()
  submitController = null
})

const optionalFields = [
  { key: 'topics', label: '课题内容', hint: '选填，每行一项，每项最多 200 字', multiline: true },
  { key: 'description', label: '导师 / 课题组简介', hint: '选填，最多 2000 字。仅填写客观、可核实信息，不填写主观评价。', multiline: true },
  { key: 'homepage_url', label: '学术主页', hint: '选填，完整 http:// 或 https:// 链接', multiline: false },
  { key: 'tags', label: '标签', hint: '选填，自由输入，每行一项，每项最多 50 字', multiline: true },
  { key: 'source_url', label: '来源链接', hint: '选填，粘贴来源链接后仍需人工整理资料；系统只保存链接，不抓取网页。', multiline: false },
] as const

async function submit() {
  if (submitting.value || success.value) return

  serverError.value = ''

  const input: MentorSubmission = {
    name: form.name.trim(),
    title: form.title.trim(),
    college: form.college.trim(),
    major: form.major.trim(),
    research_directions: [...form.research_directions],
    topics: lines(form.topics),
    description: form.description.trim(),
    tags: lines(form.tags),
    papers: form.papers.map((paper) => ({
      title: paper.title.trim(),
      url: paper.url.trim(),
    })),
    ...(form.homepage_url.trim()
      ? { homepage_url: form.homepage_url.trim() }
      : {}),
    ...(form.source_url.trim()
      ? { source_url: form.source_url.trim() }
      : {}),
  }

  errors.value = validateSubmission(input)

  if (Object.keys(errors.value).length) {
    await nextTick()

    formElement.value
      ?.querySelector<HTMLElement>('[aria-invalid="true"]')
      ?.focus()

    return
  }

  // 为本次提交建立独立的取消控制器
  const controller = new AbortController()
  submitController = controller
  submitting.value = true
  try {
    const result = await submitMentor(
      input,
      controller.signal,
    )

    // 账号切换或页面销毁后，不再处理旧响应
    if (controller.signal.aborted) return

    if (
      !Number.isSafeInteger(result?.id) ||
      result.id < 1 ||
      result.status !== 'pending'
    ) {
      throw new Error(
        '提交响应不符合约定，请联系维护人员确认结果，避免重复提交',
      )
    }

    success.value = result
    await nextTick()

    if (!controller.signal.aborted) {
      resultElement.value?.focus()
    }
  } catch (error) {
    // 主动取消不是提交失败，不显示旧账号的错误信息
    if (controller.signal.aborted) return

    serverError.value =
      error instanceof Error
        ? error.message
        : '提交失败，请稍后再试'
  } finally {
    if (submitController === controller) {
      submitController = null
      submitting.value = false
    }
  }
}
function startAnother() {
  Object.assign(form, { name: '', title: '', college: '', major: '', research_directions: [], topics: '', description: '', homepage_url: '', tags: '', source_url: '', papers: [] })
  success.value = null; errors.value = {}; serverError.value = ''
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
    <form v-else ref="formElement" class="submit-form" novalidate @submit.prevent="submit">
      <fieldset :disabled="submitting">
        <legend>基本信息</legend>
        <div v-for="field in fields" :key="field.key" class="submit-field">
          <label :for="field.key">{{ field.label }} <span v-if="field.required" aria-hidden="true">*</span></label>
          <input :id="field.key" v-model="form[field.key]" :required="field.required" :aria-invalid="!!errors[field.key]" :aria-describedby="`${field.key}-hint ${field.key}-error`" />
          <small :id="`${field.key}-hint`">{{ field.hint }}</small><p :id="`${field.key}-error`" class="field-error">{{ errors[field.key] }}</p>
        </div>
        <div class="submit-field"><label for="research_directions">研究方向 <span aria-hidden="true">*</span></label>
          <select id="research_directions" v-model="form.research_directions" multiple size="7" required :aria-invalid="!!errors.research_directions" aria-describedby="directions-hint directions-error"><option v-for="direction in researchDirections" :key="direction" :value="direction">{{ direction }}</option></select>
          <small id="directions-hint">至少选择一项；按住 Ctrl / Command 可多选，键盘可使用 Shift 连选。</small><p id="directions-error" class="field-error">{{ errors.research_directions }}</p>
        </div>
      </fieldset>
      <fieldset :disabled="submitting"><legend>研究内容与来源</legend>
        <div v-for="field in optionalFields" :key="field.key" class="submit-field">
          <label :for="field.key">{{ field.label }}</label>
          <textarea v-if="field.multiline" :id="field.key" v-model="form[field.key]" rows="3" :aria-invalid="!!errors[field.key]" :aria-describedby="`${field.key}-hint ${field.key}-error`" />
          <input v-else :id="field.key" v-model="form[field.key]" type="url" :aria-invalid="!!errors[field.key]" :aria-describedby="`${field.key}-hint ${field.key}-error`" />
          <small :id="`${field.key}-hint`">{{ field.hint }}</small><p :id="`${field.key}-error`" class="field-error">{{ errors[field.key] }}</p>
        </div>
      </fieldset>
      <fieldset :disabled="submitting"><legend>论文（选填）</legend>
        <p class="filter-note">每篇论文需同时填写标题和链接；没有论文时无需添加。</p>
        <div v-for="(paper, index) in form.papers" :key="index" class="paper-input">
          <div class="submit-field"><label :for="`paper-title-${index}`">论文 {{ index + 1 }} 标题 *</label><input :id="`paper-title-${index}`" v-model="paper.title" required :aria-invalid="!!errors[`papers.${index}.title`]" :aria-describedby="`paper-title-error-${index}`" /><p :id="`paper-title-error-${index}`" class="field-error">{{ errors[`papers.${index}.title`] }}</p></div>
          <div class="submit-field"><label :for="`paper-url-${index}`">论文 {{ index + 1 }} 链接 *</label><input :id="`paper-url-${index}`" v-model="paper.url" type="url" required :aria-invalid="!!errors[`papers.${index}.url`]" :aria-describedby="`paper-url-error-${index}`" /><p :id="`paper-url-error-${index}`" class="field-error">{{ errors[`papers.${index}.url`] }}</p></div>
          <button type="button" class="reset-filters" @click="form.papers.splice(index, 1); errors = {}">移除论文 {{ index + 1 }}</button>
        </div>
        <button type="button" class="reset-filters" @click="form.papers.push({ title: '', url: '' })">添加论文</button>
      </fieldset>
      <div v-if="serverError" class="submit-error" role="alert"><p>{{ serverError }}</p><small>填写内容已保留。若网络中断导致结果不确定，请先联系维护人员核实，避免重复提交。</small></div>
      <p v-if="Object.keys(errors).length" role="alert" class="field-error">请检查标红字段后重新提交。</p>
      <button type="submit" class="submit-button" :disabled="submitting">{{ submitting ? '正在提交…' : '提交并等待审核' }}</button>
    </form>
  </div>
</template>

<style scoped>
.submit-page { max-width: 760px; margin: 0 auto; }
.submit-notice { padding: 16px; background: var(--color-background-blue); border-radius: 6px; }
.submit-form { padding: 24px; background: #fff; border: 1px solid var(--color-border); border-radius: 6px; }
.submit-form fieldset { border: 0; padding: 0; margin: 0 0 28px; min-width: 0; }
.submit-form legend { font-size: 18px; font-weight: 600; margin-bottom: 20px; }
.submit-field { display: flex; flex-direction: column; gap: 6px; margin-bottom: 18px; }
.submit-field label { font-weight: 500; }
.submit-field label span, .field-error { color: var(--color-primary); }
.submit-field input, .submit-field textarea, .submit-field select { font: inherit; color: inherit; background: #fff; padding: 10px; border: 1px solid var(--color-border); border-radius: 4px; width: 100%; box-sizing: border-box; }
.submit-field textarea { resize: vertical; }
.submit-field [aria-invalid="true"] { border-color: var(--color-primary); }
.submit-field small { color: var(--color-text-secondary); }
.field-error { margin: 0; font-size: 12px; }
.field-error:empty { display: none; }
.paper-input { padding: 16px; border: 1px solid var(--color-border); margin: 16px 0; border-radius: 4px; }
.submit-button { background: var(--color-primary); color: white; border: 0; border-radius: 4px; padding: 12px 24px; font: inherit; cursor: pointer; }
.submit-button:disabled { opacity: .6; cursor: wait; }
.submit-result, .submit-error { background: var(--color-background-blue); padding: 20px; border-radius: 6px; margin-bottom: 20px; overflow-wrap: anywhere; }
.submit-error { background: var(--color-background-accent); }
:focus-visible { outline: 2px solid var(--color-primary); outline-offset: 3px; }
</style>
