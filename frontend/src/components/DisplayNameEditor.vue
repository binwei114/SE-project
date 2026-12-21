<script setup lang="ts">
import {
  computed,
  nextTick,
  onBeforeUnmount,
  onMounted,
  ref,
  useId,
  watch,
} from 'vue'

import { updateDisplayName } from '../api/account'
import { useAccountDisplay } from '../auth/accountDisplay'
import { validateDisplayName } from '../auth/displayName'
import { useAuth } from '../auth/useAuth'

const auth = useAuth()
const { user, name, isAuthenticated } = useAccountDisplay()

const titleId = useId()
const inputId = useId()
const hintId = useId()

const open = ref(false)
const draft = ref('')
const attempted = ref(false)
const serverError = ref('')
const saving = ref(false)
const inputElement = ref<HTMLInputElement | null>(null)

const controller = new AbortController()

const currentName = computed(() => user.value?.display_name?.trim() || name.value)

const visibleError = computed(() => {
  if (!attempted.value) {
    return serverError.value
  }

  const validation = validateDisplayName(draft.value)
  return validation.ok ? serverError.value : validation.message
})

function startEditing() {
  if (!isAuthenticated.value || saving.value) {
    return
  }

  draft.value = currentName.value
  attempted.value = false
  serverError.value = ''
  open.value = true
}

function close() {
  if (saving.value) {
    return
  }

  open.value = false
  attempted.value = false
  serverError.value = ''
}

function onDraftInput() {
  attempted.value = true
  serverError.value = ''
}

async function save() {
  if (saving.value) {
    return
  }

  attempted.value = true
  serverError.value = ''

  const validation = validateDisplayName(draft.value)
  if (!validation.ok) {
    return
  }

  const round = auth.authRound.value
  saving.value = true

  try {
    const updated = await updateDisplayName(validation.value, controller.signal)
    if (controller.signal.aborted) {
      return
    }

    if (auth.applyDisplayNameUpdate(updated, round)) {
      open.value = false
      attempted.value = false
    } else {
      serverError.value = '账号身份已变化，请刷新页面后重试'
    }
  } catch (cause) {
    if (controller.signal.aborted) {
      return
    }

    serverError.value = cause instanceof Error && cause.message
      ? cause.message
      : '修改显示名失败，请稍后重试'
    attempted.value = false
  } finally {
    if (!controller.signal.aborted) {
      saving.value = false
    }
  }
}

function onKeydown(event: KeyboardEvent) {
  if (event.key === 'Escape' && open.value) {
    event.preventDefault()
    close()
  }
}

watch(open, async (value) => {
  if (!value) {
    return
  }

  await nextTick()
  inputElement.value?.focus()
})

onMounted(() => {
  window.addEventListener('keydown', onKeydown)
})

onBeforeUnmount(() => {
  controller.abort()
  window.removeEventListener('keydown', onKeydown)
})
</script>

<template>
  <button
    v-if="isAuthenticated"
    class="display-name-trigger"
    type="button"
    aria-haspopup="dialog"
    :disabled="saving"
    @click="startEditing"
  >
    修改显示名
  </button>

  <Teleport to="body">
    <div
      v-if="open"
      class="display-name-overlay"
      @click.self="close"
    >
      <div
        class="display-name-dialog"
        role="dialog"
        aria-modal="true"
        :aria-labelledby="titleId"
        :aria-describedby="hintId"
      >
        <h2 :id="titleId">
          修改显示名
        </h2>

        <p class="display-name-current">
          当前显示名：<strong>{{ currentName }}</strong>
        </p>

        <form @submit.prevent="save">
          <div class="display-name-field">
            <label :for="inputId">显示名</label>
            <input
              :id="inputId"
              ref="inputElement"
              v-model="draft"
              type="text"
              name="display_name"
              autocomplete="off"
              :disabled="saving"
              :aria-invalid="visibleError ? 'true' : undefined"
              :aria-describedby="hintId"
              @input="onDraftInput"
            >
          </div>

          <p :id="hintId" class="display-name-hint">
            1–20 个字符，可使用中英文、数字、空格和常用标点。
          </p>

          <p
            v-if="visibleError"
            class="display-name-error"
            role="alert"
          >
            {{ visibleError }}
          </p>

          <div class="display-name-actions">
            <button
              type="button"
              :disabled="saving"
              @click="close"
            >
              取消
            </button>
            <button
              type="submit"
              :disabled="saving"
            >
              {{ saving ? '保存中…' : '保存' }}
            </button>
          </div>
        </form>
      </div>
    </div>
  </Teleport>
</template>

<style scoped>
.display-name-trigger {
  padding: 0;
  border: 0;
  background: transparent;
  color: var(--color-primary, #8b1d1f);
  font: inherit;
  font-size: 11px;
  cursor: pointer;
  text-decoration: underline;
  text-underline-offset: 2px;
}

.display-name-trigger:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.display-name-overlay {
  position: fixed;
  z-index: 1100;
  inset: 0;
  display: grid;
  place-items: center;
  padding: 16px;
  background: rgba(17, 24, 39, 0.45);
}

.display-name-dialog {
  box-sizing: border-box;
  width: min(420px, 100%);
  padding: 22px;
  border-radius: 14px;
  background: #fff;
  color: #1f2937;
  font-size: 14px;
  line-height: 1.5;
  box-shadow: 0 20px 60px rgba(0, 0, 0, 0.22);
}

.display-name-dialog h2 {
  margin: 0 0 10px;
  font-size: 18px;
}

.display-name-current {
  margin: 0 0 14px;
  color: #4b5563;
}

.display-name-field {
  display: grid;
  gap: 6px;
  margin-bottom: 8px;
}

.display-name-field label {
  font-weight: 600;
}

.display-name-field input {
  box-sizing: border-box;
  width: 100%;
  padding: 9px 10px;
  border: 1px solid #d1d5db;
  border-radius: 8px;
  font: inherit;
}

.display-name-field input:focus {
  outline: 2px solid var(--color-primary, #8b1d1f);
  outline-offset: 1px;
}

.display-name-hint {
  margin: 0;
  color: #6b7280;
  font-size: 12px;
}

.display-name-error {
  margin: 8px 0 0;
  color: #b91c1c;
  font-size: 12px;
}

.display-name-actions {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  margin-top: 18px;
}

.display-name-actions button {
  padding: 8px 14px;
  border: 1px solid #d1d5db;
  border-radius: 8px;
  background: #fff;
  color: inherit;
  font: inherit;
  cursor: pointer;
}

.display-name-actions button[type='submit'] {
  border-color: var(--color-primary, #8b1d1f);
  background: var(--color-primary, #8b1d1f);
  color: #fff;
}

.display-name-actions button:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}
</style>
