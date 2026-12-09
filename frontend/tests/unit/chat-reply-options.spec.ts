/** @vitest-environment jsdom */

import { afterEach, beforeEach, expect, test } from 'vitest'
import { createApp, nextTick, type App } from 'vue'
import ChatReplyOptions from '../../src/components/ChatReplyOptions.vue'

let root: HTMLElement
let app: App | undefined
const confirmed: string[][] = []

function mount(props: Record<string, unknown>) {
  app = createApp(ChatReplyOptions, {
    ...props,
    onConfirm: (selected: string[]) => { confirmed.push(selected) },
  })
  app.mount(root)
}

function input(label: string) {
  const match = [...root.querySelectorAll('label')].find(item => item.textContent?.includes(label))
  const control = match?.querySelector('input')
  if (!control) throw new Error(`找不到选项 ${label}`)
  return control
}

function button(label: string) {
  const match = [...root.querySelectorAll('button')].find(item => item.textContent?.trim() === label)
  if (!match) throw new Error(`找不到按钮 ${label}`)
  return match
}

beforeEach(() => {
  confirmed.length = 0
  root = document.createElement('div')
  document.body.append(root)
})

afterEach(() => {
  app?.unmount()
  app = undefined
  root.remove()
})

test('single choice replaces the previous option and can be cleared before confirm', async () => {
  mount({ options: ['人工智能', '计算机图形学'], mode: 'single' })
  expect(button('确定').disabled).toBe(true)
  input('人工智能').click()
  await nextTick()
  input('计算机图形学').click()
  await nextTick()
  expect(input('人工智能').checked).toBe(false)
  expect(input('计算机图形学').checked).toBe(true)
  button('清空选择').click()
  await nextTick()
  expect(input('计算机图形学').checked).toBe(false)
  expect(button('确定').disabled).toBe(true)
  input('人工智能').click()
  await nextTick()
  button('确定').click()
  expect(confirmed).toEqual([['人工智能']])
  expect(root.querySelector('form')).toBeNull()
  expect(button('确定').getAttribute('type')).toBe('button')
})

test('multiple confirmation keeps display order and one or five options stay usable', async () => {
  mount({ options: ['选项一', '选项二', '选项三', '选项四', '选项五'], mode: 'multiple' })
  input('选项五').click()
  input('选项一').click()
  input('选项三').click()
  await nextTick()
  input('选项三').click()
  await nextTick()
  button('确定').click()
  expect(confirmed).toEqual([['选项一', '选项五']])
  expect(root.querySelector('button')?.textContent).not.toContain('清空选择')

  app?.unmount()
  mount({ options: ['只有一项'], mode: 'single' })
  input('只有一项').click()
  await nextTick()
  button('确定').click()
  expect(confirmed[1]).toEqual(['只有一项'])
})

test('disabled keeps the current choice, while resetKey, options, and mode clear it', async () => {
  const state = { options: ['甲', '乙'], mode: 'multiple' as 'multiple' | 'single', disabled: false, resetKey: 1 }
  app = createApp({
    components: { ChatReplyOptions },
    data: () => ({ state }),
    template: '<ChatReplyOptions v-bind="state" />',
  })
  const vm = app.mount(root) as unknown as { state: typeof state }
  input('乙').click()
  await nextTick()
  vm.state.disabled = true
  await nextTick()
  expect(input('乙').checked).toBe(true)
  expect(button('确定').disabled).toBe(true)
  vm.state.disabled = false
  await nextTick()
  expect(input('乙').checked).toBe(true)
  vm.state.resetKey = 2
  await nextTick()
  expect(input('乙').checked).toBe(false)
  input('甲').click()
  await nextTick()
  vm.state.options = ['丙', '甲']
  await nextTick()
  expect(input('甲').checked).toBe(false)
  input('丙').click()
  await nextTick()
  vm.state.mode = 'single'
  await nextTick()
  expect(input('丙').checked).toBe(false)
})

test('separate messages use separate radio groups', () => {
  app = createApp({
    components: { ChatReplyOptions },
    template: `<div>
      <ChatReplyOptions :options="['甲']" mode="single" />
      <ChatReplyOptions :options="['乙']" mode="single" />
    </div>`,
  })
  app.mount(root)
  const names = [...root.querySelectorAll('input')].map(item => item.name)
  expect(names).toHaveLength(2)
  expect(names[0]).not.toBe(names[1])
})

test('legend shows the default or caller-provided label', async () => {
  mount({ options: ['甲'], mode: 'single' })
  expect(root.querySelector('legend')?.textContent?.trim()).toBe('请选择')

  app?.unmount()
  mount({ options: ['甲'], mode: 'single', label: '你可以继续询问' })
  expect(root.querySelector('legend')?.textContent?.trim()).toBe('你可以继续询问')
})

test('disabled blocks confirm without emitting and empty options render nothing', async () => {
  const state = { options: ['甲', '乙'], mode: 'single' as const, disabled: false, resetKey: 0 }
  app = createApp({
    components: { ChatReplyOptions },
    data: () => ({ state }),
    methods: {
      onConfirm(selected: string[]) { confirmed.push(selected) },
    },
    template: '<ChatReplyOptions v-bind="state" @confirm="onConfirm" />',
  })
  const vm = app.mount(root) as unknown as { state: typeof state }
  input('甲').click()
  await nextTick()
  vm.state.disabled = true
  await nextTick()
  expect(button('确定').disabled).toBe(true)
  button('确定').click()
  await nextTick()
  expect(confirmed).toEqual([])
  expect(input('甲').checked).toBe(true)
  vm.state.disabled = false
  await nextTick()
  button('确定').click()
  expect(confirmed).toEqual([['甲']])

  app?.unmount()
  mount({ options: [], mode: 'single' })
  expect(root.querySelector('fieldset')).toBeNull()
})
