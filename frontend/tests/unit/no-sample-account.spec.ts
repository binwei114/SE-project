import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { expect, test } from 'vitest'

const SRC = fileURLToPath(new URL('../../src/', import.meta.url))

function read(relativePath: string): string {
  return readFileSync(SRC + relativePath, 'utf8')
}

// 阶段一原型的写死身份曾在演示时露到侧栏，这里守住三类回归：
// 1. 文案不再出现；2. 组件不再直接引用写死身份；3. 侧栏改用统一认证来源。
test('侧栏与消息气泡不再出现写死的示例身份文案', () => {
  for (const file of [
    'components/ChatSidebar.vue',
    'components/AppSidebar.vue',
    'components/ChatMessage.vue',
    'data/profile.ts',
  ]) {
    const source = read(file)

    expect(source, file).not.toMatch(/Jimmy Wang/)
    expect(source, file).not.toMatch(/示例账号/)
  }
})

test('profile.ts 不再导出写死的 currentUser', () => {
  expect(read('data/profile.ts')).not.toMatch(/currentUser/)
})

test('消息气泡不再引用写死的当前用户', () => {
  expect(read('components/ChatMessage.vue')).not.toMatch(/currentUser/)
})

test('统一侧栏从认证来源派生账号展示，历史列表不包含账号入口', () => {
  expect(read('components/AppSidebar.vue')).toMatch(/useAccountDisplay/)
  expect(read('components/ChatSidebar.vue')).not.toMatch(/useAccountDisplay|RouterLink/)
})
