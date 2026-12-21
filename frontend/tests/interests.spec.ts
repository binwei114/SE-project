import { test as historyFixtureTest } from '@playwright/test'
import { mockEmptyChatHistory } from './helpers/chatHistoryBrowser'
import { fulfillChat } from './helpers/chatBrowser'
import { expect, test, type Page, type Route } from '@playwright/test'

const FIRST = '人工智能'
const SECOND = '计算机体系结构与工程'
const THIRD = '人机交互'

async function fulfill(route: Route, data: unknown, status = 200, message = 'ok', etag?: string) {
  await route.fulfill({
    status,
    headers: etag ? { ETag: etag } : undefined,
    json: { code: status === 200 ? 0 : status, message, data },
  })
}

async function mockProfile(page: Page, options: { authenticated: boolean, initial?: string[] }) {
  let authenticated = options.authenticated
  let tags = [...(options.initial ?? [])]
  const writes: string[][] = []
  let rejected = false
  const etag = () => '"' + encodeURIComponent(JSON.stringify(tags)) + '"'
  const identity = {
    user: { id: 'profile-test', email: 'profile@stu.pku.edu.cn', display_name: '测试用户' },
    expires_at: new Date(Date.now() + 86_400_000).toISOString(),
  }

  await page.route('**/api/auth/me', route => authenticated
    ? fulfill(route, identity)
    : fulfill(route, {}, 401, '登录已失效，请重新登录'))
  await page.route('**/api/auth/login', route => {
    authenticated = true
    return fulfill(route, identity)
  })
  await page.route('**/api/me/interests', async route => {
    if (route.request().method() === 'PUT') {
      const expected = route.request().headers()['if-match']
      if (expected && expected !== etag()) {
        return fulfill(route, {}, 412, '兴趣已在其他窗口变更，请重新确认')
      }
      const input = route.request().postDataJSON() as { tags: string[] }
      writes.push(input.tags)
      if (rejected) return fulfill(route, {}, 503, '服务暂时不可用，请稍后重试')
      tags = [...input.tags]
    }
    await fulfill(route, { tags }, 200, 'ok', etag())
  })

  return {
    writes,
    replaceFromAnotherWindow: (value: string[]) => { tags = value },
    reject: (value: boolean) => { rejected = value },
  }
}

test('登录回跳并保存、刷新、编辑和清空兴趣', async ({ page }) => {
  const { writes } = await mockProfile(page, { authenticated: false })
  await page.goto('/interests')
  await expect(page).toHaveURL(url =>
    url.pathname === '/login' && url.searchParams.get('returnTo') === '/interests',
  )
  await page.getByLabel('北大邮箱').fill('profile@stu.pku.edu.cn')
  await page.getByLabel('验证码').fill('012345')
  await page.getByRole('button', { name: '登录', exact: true }).click()

  await expect(page).toHaveURL(/\/interests$/)
  await expect(page.getByText('暂无已保存的兴趣。')).toBeVisible()
  await page.getByRole('checkbox', { name: FIRST, exact: true }).check()
  await page.getByRole('button', { name: '保存兴趣' }).click()
  await expect(page.getByText('兴趣已保存')).toBeVisible()
  await page.reload()
  await expect(page.getByRole('checkbox', { name: FIRST, exact: true })).toBeChecked()

  await page.getByRole('checkbox', { name: FIRST, exact: true }).uncheck()
  await page.getByRole('checkbox', { name: SECOND, exact: true }).check()
  await page.getByRole('button', { name: '保存兴趣' }).click()
  await expect(page.getByText('兴趣已保存')).toBeVisible()
  await page.getByRole('button', { name: '清空兴趣' }).click()
  await expect(page.getByText('兴趣已清空')).toBeVisible()
  await page.reload()
  await expect(page.getByText('暂无已保存的兴趣。')).toBeVisible()
  expect(writes).toEqual([[FIRST], [SECOND], []])
})

test('收到候选、打开和取消不写入，确认前预览且保存失败保留选中项', async ({ page }) => {
  const { writes, reject } = await mockProfile(page, { authenticated: true, initial: [FIRST] })
  await page.route('**/api/chat/stream', route => fulfillChat(route, {
    session_id: 'candidate-review',
    reply: '这里是测试用回答。',
    references: [],
    no_relevant_info: false,
    interest_suggestions: [SECOND, THIRD, SECOND, '非法候选'],
  }))
  await page.goto('/')
  const guidanceWelcomeFirst = page.getByRole('group', { name: '请选择', exact: true })
  await guidanceWelcomeFirst.getByRole('radio', { name: '已有感兴趣的方向，想找导师', exact: true }).check()
  await guidanceWelcomeFirst.getByRole('button', { name: '确定', exact: true }).click()
  const open = page.getByRole('button', { name: '查看候选兴趣' })
  await expect(open).toBeVisible()
  expect(writes).toEqual([])

  await open.click()
  const review = page.getByRole('region', { name: '确认候选兴趣' })
  await expect(review.getByRole('checkbox')).toHaveCount(2)
  await expect(review.getByRole('button', { name: '确认保存' })).toBeDisabled()
  await review.getByRole('checkbox', { name: THIRD }).check()
  await review.getByRole('button', { name: '取消' }).click()
  expect(writes).toEqual([])

  await open.click()
  await review.getByRole('checkbox', { name: SECOND }).check()
  await expect(review.getByText(`保存后的兴趣：${FIRST}、${SECOND}`)).toBeVisible()
  reject(true)
  await review.getByRole('button', { name: '确认保存' }).click()
  await expect(review.getByRole('alert')).toHaveText('服务暂时不可用，请稍后重试')
  await expect(review.getByRole('checkbox', { name: SECOND })).toBeChecked()

  reject(false)
  await review.getByRole('button', { name: '确认保存' }).click()
  await expect(review.getByText('已保存选中的兴趣。')).toBeVisible()
  expect(writes).toEqual([[FIRST, SECOND], [FIRST, SECOND]])
  await page.getByRole('link', { name: '我的兴趣' }).click()
  await expect(page.getByRole('checkbox', { name: FIRST, exact: true })).toBeChecked()
  await expect(page.getByRole('checkbox', { name: SECOND, exact: true })).toBeChecked()
  await expect(page.getByRole('checkbox', { name: THIRD, exact: true })).not.toBeChecked()
})


test('候选快照过期后显示新画像，再确认才保存', async ({ page }) => {
  const { writes, replaceFromAnotherWindow } = await mockProfile(page, {
    authenticated: true,
    initial: [FIRST],
  })
  await page.route('**/api/chat/stream', route => fulfillChat(route, {
    session_id: 'stale-profile',
    reply: '测试用回答。',
    references: [],
    no_relevant_info: false,
    interest_suggestions: [SECOND],
  }))
  await page.goto('/')
  const guidanceWelcomeSecond = page.getByRole('group', { name: '请选择', exact: true })
  await guidanceWelcomeSecond.getByRole('radio', { name: '已有感兴趣的方向，想找导师', exact: true }).check()
  await guidanceWelcomeSecond.getByRole('button', { name: '确定', exact: true }).click()
  await page.getByRole('button', { name: '查看候选兴趣' }).click()
  const review = page.getByRole('region', { name: '确认候选兴趣' })
  await review.getByRole('checkbox', { name: SECOND }).check()
  replaceFromAnotherWindow([THIRD])
  await review.getByRole('button', { name: '确认保存' }).click()
  await expect(review.getByRole('alert')).toHaveText('兴趣已在其他窗口变更，请重新确认')
  await expect(review.getByText(`保存后的兴趣：${THIRD}、${SECOND}`)).toBeVisible()
  expect(writes).toEqual([])
  await review.getByRole('button', { name: '确认保存' }).click()
  await expect(review.getByText('已保存选中的兴趣。')).toBeVisible()
  expect(writes).toEqual([[THIRD, SECOND]])
})

historyFixtureTest.beforeEach(async ({ page }) => {
  await mockEmptyChatHistory(page)
})
