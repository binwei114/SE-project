import { expect, test, type Page, type Route, type Locator } from '@playwright/test'
import { mockChatIdentity } from './helpers/chatBrowser'
import { mockEmptyChatHistory } from './helpers/chatHistoryBrowser'
import { chatSseBody } from './helpers/chatSse'

const welcomeOptions = [
  '还不知道自己喜欢什么',
  '已有感兴趣的方向，想找导师',
  '已有候选导师，想进一步了解',
]
const choices = ['编程实现一个功能', '理解数学原理', '分析数据或实验现象']
const nextChoices = ['想先了解具体研究问题', '看看这个方向的导师', '换个方向']
const selection = `我选择：${choices[0]}；${choices[2]}`
const session = 'guidance-test-session'
type ChatInput = { message: string; session_id?: string }
type Fixture = Parameters<typeof chatSseBody>[0]

const welcome = (page: Page) => page.getByRole('group', { name: '请选择', exact: true })
const log = (page: Page) => page.getByRole('log', { name: '对话记录' })
const assistant = (page: Page) => log(page).locator('.turn.assistant').last()
const group = (page: Page) => assistant(page).getByRole('group', { name: '你可以继续询问' })
const composer = (page: Page) => page.getByRole('textbox', { name: '输入问题' })
const confirm = (container: Locator) => container.getByRole('button', { name: '确定', exact: true })

function response(reply: string, extra: Partial<Fixture> = {}): Fixture {
  return { session_id: session, reply, references: [], no_relevant_info: false, ...extra }
}

async function fulfill(route: Route, data: Fixture) {
  await route.fulfill({ status: 200, contentType: 'text/event-stream; charset=utf-8', body: chatSseBody(data) })
}

async function setup(page: Page, handler: (route: Route, input: ChatInput, count: number) => Promise<void>) {
  const requests: ChatInput[] = []
  const interestWrites: string[] = []
  await mockChatIdentity(page)
  await mockEmptyChatHistory(page)
  page.on('request', request => {
    if (request.method() === 'PUT' && new URL(request.url()).pathname === '/api/me/interests') {
      interestWrites.push(request.postData() ?? '')
    }
  })
  await page.route('**/api/chat/stream', async route => {
    const input = route.request().postDataJSON() as ChatInput
    requests.push(input)
    await handler(route, input, requests.length)
  })
  await page.goto('/')
  await expect(welcome(page)).toBeVisible()
  return { requests, interestWrites }
}

async function start(page: Page, option = welcomeOptions[0]!) {
  await welcome(page).getByRole('radio', { name: option, exact: true }).check()
  await confirm(welcome(page)).click()
}

async function typeSend(page: Page, text: string) {
  await composer(page).fill(text)
  await page.getByRole('button', { name: '发送', exact: true }).click()
}

for (const option of welcomeOptions) {
  test(`welcome sends only the confirmed option: ${option}`, async ({ page }) => {
    const { requests, interestWrites } = await setup(page, route => fulfill(route, response('欢迎确认成功')))
    const box = welcome(page)
    await expect(box.getByRole('radio')).toHaveCount(3)
    await expect(confirm(box)).toBeDisabled()
    await expect(log(page)).toHaveCount(0)
    expect(requests).toEqual([])
    await box.getByRole('radio', { name: option, exact: true }).check()
    await expect(confirm(box)).toBeEnabled()
    await box.getByRole('button', { name: '清空选择' }).click()
    await expect(box.getByRole('radio', { checked: true })).toHaveCount(0)
    await expect(confirm(box)).toBeDisabled()
    expect(requests).toEqual([])
    await box.getByRole('radio', { name: option, exact: true }).check()
    await confirm(box).click()
    await expect(assistant(page)).toContainText('欢迎确认成功')
    expect(requests).toEqual([{ message: option }])
    expect(interestWrites).toEqual([])
  })
}

for (const width of [320, 768, 1280]) {
  test(`guidance single and multiple choice, draft and layout at ${width}px`, async ({ page }, testInfo) => {
    await page.setViewportSize({ width, height: 800 })
    const { requests, interestWrites } = await setup(page, (route, _input, count) => fulfill(route,
      count === 1 ? response('哪些体验让你更想继续探索？', {
        suggested_replies: choices, reply_selection_mode: 'multiple',
      }) : count === 2 ? response('可以继续了解以下方向。', {
        suggested_replies: nextChoices, reply_selection_mode: 'single',
      }) : response('继续探索成功'),
    ))
    await page.screenshot({ path: testInfo.outputPath(`welcome-${width}.png`) })
    await composer(page).fill('尚未发送的草稿')
    await start(page)
    await expect(composer(page)).toHaveValue('尚未发送的草稿')
    const first = log(page).getByRole('group', { name: '你可以继续询问' }).first()
    await expect(first.getByRole('checkbox')).toHaveCount(3)
    await expect(assistant(page)).toContainText('哪些体验让你更想继续探索？')
    await expect(assistant(page)).not.toContainText('知识库中暂无相关信息')
    await expect(confirm(first)).toBeDisabled()
    await first.getByRole('checkbox', { name: choices[2]!, exact: true }).check()
    await first.getByRole('checkbox', { name: choices[0]!, exact: true }).check()
    await expect(first.locator('.is-selected')).toHaveCount(2)
    expect(requests).toHaveLength(1)
    const overflow = await page.evaluate(() => ({
      page: document.documentElement.scrollWidth - document.documentElement.clientWidth,
      options: [...document.querySelectorAll('.reply-options')].map(element => element.scrollWidth - element.clientWidth),
    }))
    expect(overflow.page).toBeLessThanOrEqual(1)
    expect(overflow.options.every(value => value <= 1)).toBe(true)
    await page.screenshot({ path: testInfo.outputPath(`multiple-${width}.png`) })
    // A same-tick repeated confirmation must still produce only one request.
    await confirm(first).evaluate((element) => { const button = element as HTMLButtonElement; button.click(); button.click() })
    await expect(group(page).getByRole('radio')).toHaveCount(3)
    await expect(first.getByRole('checkbox', { checked: true })).toHaveCount(0)
    await expect(first.getByRole('checkbox').first()).toBeDisabled()
    await expect(composer(page)).toHaveValue('尚未发送的草稿')
    expect(requests).toEqual([{ message: welcomeOptions[0] }, { message: selection, session_id: session }])
    const current = group(page)
    await current.getByRole('radio', { name: nextChoices[0]!, exact: true }).check()
    await current.getByRole('radio', { name: nextChoices[1]!, exact: true }).check()
    await expect(current.getByRole('radio', { checked: true })).toHaveCount(1)
    await confirm(current).click()
    await expect(assistant(page)).toContainText('继续探索成功')
    expect(requests[2]).toEqual({ message: nextChoices[1], session_id: session })
    expect(requests).toHaveLength(3)
    expect(interestWrites).toEqual([])
  })
}

for (const text of ['跳过这个问题', '暂时不确定']) {
  test(`free input resets choices: ${text}`, async ({ page }) => {
    const { requests, interestWrites } = await setup(page, (route, _input, count) => fulfill(route,
      count === 1 ? response('请选择体验', { suggested_replies: choices, reply_selection_mode: 'multiple' }) : response('已经收到你的想法'),
    ))
    await start(page)
    const previous = log(page).getByRole('group', { name: '你可以继续询问' }).first()
    await previous.getByRole('checkbox', { name: choices[0]!, exact: true }).check()
    await typeSend(page, text)
    await expect(assistant(page)).toContainText('已经收到你的想法')
    await expect(previous.getByRole('checkbox', { checked: true })).toHaveCount(0)
    await expect(previous.getByRole('checkbox').first()).toBeDisabled()
    expect(requests[1]).toEqual({ message: text, session_id: session })
    expect(interestWrites).toEqual([])
  })
}

test('accepted choice survives failure as retry text, not selected UI state', async ({ page }) => {
  const { requests, interestWrites } = await setup(page, async (route, _input, count) => {
    if (count === 2) {
      await route.fulfill({ status: 503, json: { code: 503, message: '测试服务不可用', data: null } })
      return
    }
    await fulfill(route, count === 1 ? response('请选择体验', {
      suggested_replies: choices, reply_selection_mode: 'multiple',
    }) : response('重试成功'))
  })
  await start(page)
  const previous = log(page).getByRole('group', { name: '你可以继续询问' }).first()
  await previous.getByRole('checkbox', { name: choices[2]!, exact: true }).check()
  await previous.getByRole('checkbox', { name: choices[0]!, exact: true }).check()
  await composer(page).fill('独立草稿')
  await confirm(previous).click()
  await expect(assistant(page)).toContainText('测试服务不可用')
  await expect(previous.getByRole('checkbox', { checked: true })).toHaveCount(0)
  await expect(previous.getByRole('checkbox').first()).toBeDisabled()
  await expect(assistant(page).locator('.reply-options')).toHaveCount(0)
  await expect(composer(page)).toHaveValue('独立草稿')
  await assistant(page).getByRole('button', { name: '重试' }).click()
  await expect(assistant(page)).toContainText('重试成功')
  expect(requests.slice(1)).toEqual([
    { message: selection, session_id: session }, { message: selection, session_id: session },
  ])
  await expect(composer(page)).toHaveValue('独立草稿')
  expect(interestWrites).toEqual([])
})

for (const size of [1, 5]) {
  test(`accepts ${size} valid suggestions without truncation`, async ({ page }) => {
    const options = Array.from({ length: size }, (_, index) => `研究方向 ${index + 1}`)
    await setup(page, route => fulfill(route, response('探索正文', { suggested_replies: options })))
    await typeSend(page, '探索研究兴趣')
    await expect(group(page).getByRole('radio')).toHaveCount(size)
    await expect(assistant(page)).toContainText('探索正文')
  })
}

test('malformed options do not suppress the answer or free text', async ({ page }) => {
  const { requests } = await setup(page, (route, _input, count) => fulfill(route, count === 1
    ? response('探索正文仍然可用', { suggested_replies: ['继续', '   '], reply_selection_mode: 'multiple' })
    : response('自由输入成功')))
  await start(page)
  await expect(assistant(page)).toContainText('探索正文仍然可用')
  await expect(assistant(page).locator('.reply-options')).toHaveCount(0)
  await typeSend(page, '自由输入')
  await expect(assistant(page)).toContainText('自由输入成功')
  expect(requests[1]).toEqual({ message: '自由输入', session_id: session })
})

test('distinguishes normal exploration from an explicit no-result reply', async ({ page }) => {
  const { requests } = await setup(page, (route, _input, count) => fulfill(route, count === 1
    ? response('探索研究兴趣的正文', { suggested_replies: ['继续探索'] })
    : response('知识库中暂无相关信息', { no_relevant_info: true, suggested_replies: ['换个方向'] })))
  await start(page)
  await expect(assistant(page)).toContainText('探索研究兴趣的正文')
  await expect(assistant(page)).not.toContainText('知识库中暂无相关信息')
  await group(page).getByRole('radio', { name: '继续探索' }).check()
  await confirm(group(page)).click()
  await expect(assistant(page)).toContainText('知识库中暂无相关信息')
  await expect(group(page).getByRole('radio', { name: '换个方向' })).toBeEnabled()
  expect(requests[1]).toEqual({ message: '继续探索', session_id: session })
})
