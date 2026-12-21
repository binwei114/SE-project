/** @vitest-environment jsdom */

import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { createApp, nextTick, type App } from 'vue'

vi.mock('../../src/api/account', () => ({
  updateDisplayName: vi.fn(),
}))

import { updateDisplayName } from '../../src/api/account'
import { ApiError } from '../../src/api/request'
import type { AuthUser } from '../../src/api/types'
import { useAccountDisplay } from '../../src/auth/accountDisplay'
import { acceptVerifiedLogin, useAuth } from '../../src/auth/useAuth'
import DisplayNameEditor from '../../src/components/DisplayNameEditor.vue'

const updateMock = vi.mocked(updateDisplayName)

const identity = {
  user: {
    id: 'user-147',
    email: '2400012978@stu.pku.edu.cn',
    display_name: '北大用户2978',
  },
  expires_at: '2027-01-01T00:00:00Z',
}

let root: HTMLElement
let app: App | undefined

function mount() {
  app = createApp(DisplayNameEditor)
  app.mount(root)
}

function button(label: string, within: ParentNode = document): HTMLButtonElement {
  const match = [...within.querySelectorAll('button')]
    .find(item => item.textContent?.trim() === label)
  if (!match) throw new Error(`找不到按钮 ${label}`)
  return match
}

function input(within: ParentNode = document): HTMLInputElement {
  const element = within.querySelector<HTMLInputElement>('input[name="display_name"]')
  if (!element) throw new Error('找不到显示名输入框')
  return element
}

async function type(value: string) {
  const element = input()
  element.value = value
  element.dispatchEvent(new Event('input'))
  await nextTick()
}

async function openDialog() {
  button('修改显示名', root).click()
  await nextTick()
}

beforeEach(() => {
  updateMock.mockReset()
  acceptVerifiedLogin(identity)
  root = document.createElement('div')
  document.body.append(root)
  mount()
})

afterEach(() => {
  app?.unmount()
  app = undefined
  root.remove()
  document.body.innerHTML = ''
})

test('opens from the account area with the current name and validation hint', async () => {
  await openDialog()

  const dialog = document.querySelector('[role="dialog"]')
  expect(dialog).not.toBeNull()
  expect(dialog?.textContent).toContain('当前显示名')
  expect(dialog?.textContent).toContain('北大用户2978')
  expect(dialog?.textContent).toContain('1–20 个字符')
  expect(input().value).toBe('北大用户2978')
})

test('rejects empty and overlong names without calling the API or changing state', async () => {
  await openDialog()

  await type('   ')
  button('保存', document).click()
  await nextTick()
  expect(document.querySelector('[role="alert"]')?.textContent).toContain('显示名不能为空')

  await type('张'.repeat(21))
  button('保存', document).click()
  await nextTick()
  expect(document.querySelector('[role="alert"]')?.textContent).toContain('不能超过 20 个字符')

  expect(updateMock).not.toHaveBeenCalled()
  expect(useAuth().user.value?.display_name).toBe('北大用户2978')
})

test('trims the name and updates the shared account display after saving', async () => {
  const updated: AuthUser = { ...identity.user, display_name: '新显示名' }
  updateMock.mockResolvedValueOnce(updated)

  await openDialog()
  await type('  新显示名  ')
  button('保存', document).click()

  await vi.waitFor(() => {
    expect(updateMock).toHaveBeenCalledWith('新显示名', expect.any(AbortSignal))
  })
  await vi.waitFor(() => {
    expect(document.querySelector('[role="dialog"]')).toBeNull()
  })

  expect(useAuth().user.value?.display_name).toBe('新显示名')
  expect(useAccountDisplay().name.value).toBe('新显示名')
})

test('disables the form while saving and shows the failure message without losing the old name', async () => {
  let finish!: (user: AuthUser) => void
  updateMock.mockReturnValueOnce(new Promise<AuthUser>((resolve) => {
    finish = resolve
  }))

  await openDialog()
  await type('新显示名')
  button('保存', document).click()
  await nextTick()

  const saving = button('保存中…', document)
  expect(saving.disabled).toBe(true)
  expect(input().disabled).toBe(true)

  finish({ ...identity.user, display_name: '新显示名' })
  await vi.waitFor(() => {
    expect(document.querySelector('[role="dialog"]')).toBeNull()
  })

  // 失败时仍停留在弹窗内提示，并保留原显示名。
  await openDialog()
  updateMock.mockRejectedValueOnce(new ApiError(400, '显示名包含不支持的字符'))
  await type('新显示名')
  button('保存', document).click()

  await vi.waitFor(() => {
    expect(document.querySelector('[role="alert"]')?.textContent).toContain('显示名包含不支持的字符')
  })
  expect(useAuth().user.value?.display_name).toBe('新显示名')
  expect(document.querySelector('[role="dialog"]')).not.toBeNull()
})

test('cancel closes the dialog without sending a request', async () => {
  await openDialog()
  button('取消', document).click()
  await nextTick()

  expect(document.querySelector('[role="dialog"]')).toBeNull()
  expect(updateMock).not.toHaveBeenCalled()
})
