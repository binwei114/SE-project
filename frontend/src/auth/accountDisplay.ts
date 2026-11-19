import { computed } from 'vue'

import type { AuthUser } from '../api/types'

import { useAuth } from './useAuth'

/** 可展示用户信息的最小结构；`null` 表示未登录。 */
type DisplayableUser = Pick<AuthUser, 'email' | 'display_name'> | null | undefined

/**
 * 显示名：优先 `display_name`，为空时回退邮箱。
 *
 * `display_name` 由后端按「北大用户 + 邮箱末四位」生成，可能撞名，
 * 因此界面另有脱敏邮箱作为区分（见 `maskEmail`）。
 */
export function displayNameOf(user: DisplayableUser): string {
  if (!user) {
    return ''
  }

  const name = (user.display_name ?? '').trim()
  if (name) {
    return name
  }

  return (user.email ?? '').trim()
}

/** 首字母头像文案；无名称时用占位符，避免出现空白头像。 */
export function initialOf(name: string): string {
  const value = (name ?? '').trim()
  return value ? value.slice(0, 1).toUpperCase() : '?'
}

/** 邮箱脱敏：保留本地部分首字符与末两位，例如 2***78@stu.pku.edu.cn。 */
export function maskEmail(email: string | null | undefined): string {
  const value = (email ?? '').trim()
  if (!value) {
    return ''
  }

  const at = value.indexOf('@')
  if (at <= 0) {
    return value
  }

  const local = value.slice(0, at)
  const domain = value.slice(at + 1)
  const head = local.slice(0, 1)
  const tail = local.length > 3 ? local.slice(-2) : ''

  return `${head}***${tail}@${domain}`
}

/**
 * 账号展示的唯一来源：侧栏、消息气泡与顶部栏共用同一份认证状态，
 * 不再各自引用写死的示例身份。
 */
export function useAccountDisplay() {
  const auth = useAuth()

  const user = computed(() => auth.user.value ?? null)
  const name = computed(() => displayNameOf(user.value))

  return {
    user,
    name,
    initial: computed(() => initialOf(name.value)),
    maskedEmail: computed(() => maskEmail(user.value?.email)),
    isAuthenticated: auth.isAuthenticated,
  }
}
