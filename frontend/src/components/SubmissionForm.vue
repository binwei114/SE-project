<script setup lang="ts">
import { useColleges } from '../api/useColleges'
import { computed, ref } from 'vue'
import { researchDirections, type SubmissionDraft } from '../data/mentorSubmission'

const props = defineProps<{
  form: SubmissionDraft
  errors: Record<string, string>
  submitting: boolean
  serverError: string
  submitLabel: string
  pendingLabel: string
}>()
const emit = defineEmits<{ submit: []; clearErrors: [] }>()
const formElement = ref<HTMLFormElement>()
const { colleges, failed, loading } = useColleges()
const manual = ref(false)
const other = Symbol('manual')
const selection = computed({
  get: () => manual.value || (props.form.college && !colleges.value.includes(props.form.college))
    ? other : props.form.college,
  set(value: string | symbol) {
    manual.value = value === other
    props.form.college = typeof value === 'string' ? value : ''
  },
})
const fields = [
  { key: 'name', label: '姓名', required: true, hint: '必填，最多 100 字' },
  { key: 'title', label: '职称', required: true, hint: '必填，最多 50 字' },
  { key: 'major', label: '专业', required: false, hint: '选填，最多 100 字' },
] as const
const optionalFields = [
  { key: 'topics', label: '课题内容', hint: '选填，每行一项，每项最多 200 字', multiline: true },
  { key: 'description', label: '导师 / 课题组简介', hint: '选填，最多 2000 字。仅填写客观、可核实信息，不填写主观评价。', multiline: true },
  { key: 'homepage_url', label: '学术主页', hint: '选填，完整 http:// 或 https:// 链接', multiline: false },
  { key: 'tags', label: '标签', hint: '选填，自由输入，每行一项，每项最多 50 字', multiline: true },
  { key: 'source_url', label: '来源链接', hint: '选填，粘贴来源链接后仍需人工整理资料；系统只保存链接，不抓取网页。', multiline: false },
] as const

function focusFirstInvalid() {
  formElement.value?.querySelector<HTMLElement>('[aria-invalid="true"]')?.focus()
}
defineExpose({ focusFirstInvalid })
</script>

<template>
  <form ref="formElement" class="submit-form" novalidate @submit.prevent="emit('submit')">
    <fieldset :disabled="submitting">
      <legend>基本信息</legend>
      <div v-for="field in fields" :key="field.key" class="submit-field">
        <label :for="field.key">{{ field.label }} <span v-if="field.required" aria-hidden="true">*</span></label>
        <input :id="field.key" v-model="form[field.key]" :required="field.required" :aria-invalid="!!errors[field.key]" :aria-describedby="`${field.key}-hint ${field.key}-error`" />
        <small :id="`${field.key}-hint`">{{ field.hint }}</small><p :id="`${field.key}-error`" class="field-error">{{ errors[field.key] }}</p>
      </div>
      <div class="submit-field">
        <label for="college">学院 *</label>
        <select v-if="!failed" id="college" v-model="selection" :disabled="loading" required
          :aria-invalid="selection !== other && !!errors.college" aria-describedby="college-error">
          <option value="" disabled>请选择学院</option>
          <option v-for="name in colleges" :key="name" :value="name">{{ name }}</option>
          <option :value="other">其他（手动填写）</option>
        </select>
        <small v-if="failed" role="status">学院列表加载失败，请手动填写</small>
        <template v-if="failed || (!loading && selection === other)">
          <label v-if="!failed" for="manual-college">手动填写学院</label>
          <input :id="failed ? 'college' : 'manual-college'" v-model="form.college" required
            :aria-invalid="!!errors.college" aria-describedby="college-error" />
        </template>
        <small>必填，最多 100 字</small><p id="college-error" class="field-error">{{ errors.college }}</p>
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
        <button type="button" class="reset-filters" @click="form.papers.splice(index, 1); emit('clearErrors')">移除论文 {{ index + 1 }}</button>
      </div>
      <button type="button" class="reset-filters" @click="form.papers.push({ title: '', url: '' })">添加论文</button>
    </fieldset>
    <div v-if="serverError" class="submit-error" role="alert"><p>{{ serverError }}</p><small>填写内容已保留。若网络中断导致结果不确定，请先联系维护人员核实，避免重复提交。</small></div>
    <p v-if="Object.keys(errors).length" role="alert" class="field-error">请检查标红字段后重新提交。</p>
    <button type="submit" class="submit-button" :disabled="submitting">{{ submitting ? pendingLabel : submitLabel }}</button>
  </form>
</template>

<style scoped>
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
.submit-error { background: var(--color-background-accent); padding: 20px; border-radius: 6px; margin-bottom: 20px; overflow-wrap: anywhere; }
:focus-visible { outline: 2px solid var(--color-primary); outline-offset: 3px; }
</style>
