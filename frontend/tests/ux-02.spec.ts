import { expect, test, type Locator, type Page } from '@playwright/test'
import { mockChatIdentity } from './helpers/chatBrowser'
import { mockEmptyChatHistory } from './helpers/chatHistoryBrowser'
import { sseFrame } from './helpers/chatSse'

const widths = [320, 768, 1280]
const tolerance = 0.5

type StreamState = {
  messages: string[]
  cancelled: number
}

type StreamWindow = Window & {
  __ux02Stream: StreamState
}

async function assertCentered(button: Locator) {
  await expect(button).toBeVisible()

  const icon = button.locator('svg')
  await expect(icon).toHaveCount(1)
  await expect(icon).toBeVisible()
  await expect(icon).toHaveAttribute('aria-hidden', 'true')

  const buttonBox = await button.boundingBox()
  const iconBox = await icon.boundingBox()

  if (!buttonBox || !iconBox) {
    throw new Error('Missing button or SVG bounding box')
  }

  const dx = Math.abs(
    buttonBox.x + buttonBox.width / 2
    - iconBox.x - iconBox.width / 2
  )

  const dy = Math.abs(
    buttonBox.y + buttonBox.height / 2
    - iconBox.y - iconBox.height / 2
  )

  expect(dx).toBeLessThanOrEqual(tolerance)
  expect(dy).toBeLessThanOrEqual(tolerance)

  expect([25, 36]).toContain(buttonBox.width)
  expect(buttonBox.height).toBe(buttonBox.width)

  expect(
    await button.evaluate(el => getComputedStyle(el).padding)
  ).toBe('0px')

  return {
    width: buttonBox.width,
    height: buttonBox.height,
  }
}

async function assertNoOverflow(page: Page) {
  await expect.poll(() =>
    page.evaluate(() =>
      document.documentElement.scrollWidth <= window.innerWidth
    )
  ).toBe(true)
}

async function installPendingStream(page: Page) {
  const initialBody =
    sseFrame('meta', { session_id: 'ux-02-session' }) +
    sseFrame('delta', { text: 'UX-02 partial response' })

  await page.addInitScript(({ initialBody }) => {
    const state: StreamState = {
      messages: [],
      cancelled: 0,
    }

    ;(window as StreamWindow).__ux02Stream = state

    const nativeFetch = window.fetch.bind(window)

    window.fetch = async (input, init) => {
      const url = new URL(
        input instanceof Request ? input.url : String(input),
        location.href,
      )

      if (url.pathname !== '/api/chat/stream') {
        return nativeFetch(input, init)
      }

      const payload = JSON.parse(String(init?.body ?? '{}'))
      state.messages.push(payload.message)

      const body = new ReadableStream<Uint8Array>({
        start(controller) {
          controller.enqueue(
            new TextEncoder().encode(initialBody)
          )
        },
        cancel() {
          state.cancelled++
        },
      })

      return new Response(body, {
        headers: {
          'Content-Type': 'text/event-stream; charset=utf-8',
        },
      })
    }
  }, { initialBody })
}

async function assertChevron(
  summary: Locator,
  expanded: boolean,
) {
  const icon = summary.locator('svg.filter-chevron')
  const label = summary.locator('.filter-summary-label')

  await expect(icon).toHaveCount(1)
  await expect(icon).toHaveAttribute('aria-hidden', 'true')
  await expect(icon).toHaveAttribute('stroke', 'currentColor')
  await expect(label).toBeVisible()

  expect(await summary.textContent()).not.toContain('\u2304')

  const iconBox = await icon.boundingBox()
  const labelBox = await label.boundingBox()

  if (!iconBox || !labelBox) {
    throw new Error('Missing filter icon or label bounding box')
  }

  expect(Math.abs(
    iconBox.y + iconBox.height / 2
    - labelBox.y - labelBox.height / 2
  )).toBeLessThanOrEqual(tolerance)

  await expect.poll(() =>
    icon.evaluate((el, expanded) => {
      const transform = getComputedStyle(el).transform
      const matrix = transform === 'none'
        ? new DOMMatrixReadOnly()
        : new DOMMatrixReadOnly(transform)

      const sign = expanded ? -1 : 1

      return (
        Math.abs(matrix.a - sign) < 0.001 &&
        Math.abs(matrix.d - sign) < 0.001 &&
        Math.abs(matrix.b) < 0.001 &&
        Math.abs(matrix.c) < 0.001
      )
    }, expanded)
  ).toBe(true)

  expect(
    await summary.evaluate(el => getComputedStyle(el).listStyleType)
  ).toBe('none')
}

const mentor = {
  id: 12,
  name: 'UX-02测试导师',
  title: '教授',
  college: '测试学院',
  major: '',
  research_directions: ['人工智能', '空间分析'],
  topics: ['测试课题'],
  description: 'UX-02 fixture',
  homepage_url: 'https://example.com/profile',
  papers: [],
  tags: ['GIS', 'NLP'],
  status: 'approved',
  created_by: 'seed',
  created_at: '2026-10-01T00:00:00Z',
  updated_at: '2026-10-01T00:00:00Z',
  source_url: 'https://example.com/source',
}

for (const width of widths) {
  test(`UX-02 chat icons centered at ${width}px`, async ({
    page,
  }, testInfo) => {
    await page.setViewportSize({ width, height: 900 })

    await mockChatIdentity(page)
    await mockEmptyChatHistory(page)
    await installPendingStream(page)

    await page.goto('/')

    const input = page.getByRole('textbox', {
      name: '输入问题',
    })

    const send = page.getByRole('button', {
      name: '发送',
      exact: true,
    })

    const cancel = page.getByRole('button', {
      name: '取消请求',
      exact: true,
    })

    // Disabled send button.
    await expect(send).toBeDisabled()
    const disabledSize = await assertCentered(send)

    await assertNoOverflow(page)

    // Enabled send button.
    await input.fill('UX-02 question')
    await expect(send).toBeEnabled()

    const enabledSize = await assertCentered(send)
    expect(enabledSize).toEqual(disabledSize)

    await page.screenshot({
      path: testInfo.outputPath(`chat-send-${width}.png`),
    })

    // Native keyboard submission.
    await send.focus()
    await expect(send).toBeFocused()
    await page.keyboard.press('Space')

    await expect(
      page.getByText('UX-02 partial response', { exact: true })
    ).toBeVisible()

    await expect(cancel).toBeEnabled()

    const cancelSize = await assertCentered(cancel)
    expect(cancelSize).toEqual(enabledSize)

    await expect(cancel.locator('svg rect')).toHaveCount(1)

    await expect.poll(() =>
      page.evaluate(() =>
        (window as StreamWindow).__ux02Stream.messages
      )
    ).toEqual(['UX-02 question'])

    await assertNoOverflow(page)

    await page.screenshot({
      path: testInfo.outputPath(`chat-cancel-${width}.png`),
    })

    // Native keyboard cancellation.
    await cancel.focus()
    await expect(cancel).toBeFocused()
    await page.keyboard.press('Enter')

    await expect(cancel).toHaveCount(0)
    await expect(send).toBeVisible()

    await assertCentered(send)

    await expect.poll(() =>
      page.evaluate(() =>
        (window as StreamWindow).__ux02Stream.cancelled
      )
    ).toBe(1)

    await assertNoOverflow(page)
  })

  test(`UX-02 filter chevrons and keyboard at ${width}px`, async ({
    page,
  }, testInfo) => {
    await page.setViewportSize({ width, height: 900 })

    await mockChatIdentity(page)

    await page.route('**/api/mentors?*', route =>
      route.fulfill({
        status: 200,
        json: {
          code: 0,
          message: 'ok',
          data: {
            items: [mentor],
            total: 1,
            page: 1,
            page_size: 20,
          },
        },
      })
    )

    await page.goto('/mentors')

    await expect(
      page.getByText('UX-02测试导师', { exact: true })
    ).toBeVisible()

    const groups = page.locator(
      '.library-filters details.filter-group'
    )

    await expect(groups).toHaveCount(3)
    await assertNoOverflow(page)

    // All filters start collapsed.
    for (let i = 0; i < 3; i++) {
      const group = groups.nth(i)
      await expect.poll(() =>
        group.evaluate(el => (el as HTMLDetailsElement).open)
      ).toBe(false)

      await assertChevron(group.locator('summary'), false)
    }

    await page.screenshot({
      path: testInfo.outputPath(`mentors-closed-${width}.png`),
      fullPage: true,
    })

    // Tab navigation and native Enter/Space behavior.
    // The last control before the filters is now in the shared navigation.
    await page.getByRole('button', {
      name: width < 860 ? '打开侧边栏' : '退出登录',
      exact: true,
    }).focus()

    for (let i = 0; i < 3; i++) {
      const group = groups.nth(i)
      const summary = group.locator('summary')

      await page.keyboard.press('Tab')
      await expect(summary).toBeFocused()

      await page.keyboard.press('Enter')

      await expect.poll(() =>
        group.evaluate(el => (el as HTMLDetailsElement).open)
      ).toBe(true)

      await expect(summary).toBeFocused()
      await assertChevron(summary, true)
      await assertNoOverflow(page)

      await page.keyboard.press('Space')

      await expect.poll(() =>
        group.evaluate(el => (el as HTMLDetailsElement).open)
      ).toBe(false)

      await expect(summary).toBeFocused()
      await assertChevron(summary, false)
    }

    // All filters expanded: capture layout evidence.
    for (let i = 0; i < 3; i++) {
      const group = groups.nth(i)
      const summary = group.locator('summary')

      await summary.click()
      await expect.poll(() =>
        group.evaluate(el => (el as HTMLDetailsElement).open)
      ).toBe(true)

      await assertChevron(summary, true)
    }

    await assertNoOverflow(page)

    await page.screenshot({
      path: testInfo.outputPath(`mentors-open-${width}.png`),
      fullPage: true,
    })
  })
}
