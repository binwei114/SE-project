import {
  expect,
  test,
  type Page,
  type Route,
} from '@playwright/test'

import {
  mockChatIdentity,
  fulfillChat,
} from './helpers/chatBrowser'

const A = '00000000-0000-4000-8000-000000000101'
const B = '00000000-0000-4000-8000-000000000102'

const LIST_URL = /\/api\/chat\/sessions(?:\?.*)?$/
const DETAIL_URL = /\/api\/chat\/sessions\/[^/?]+(?:\?.*)?$/

const created = '2026-11-29T01:00:00Z'
const active = '2026-11-29T01:05:00Z'
const expires = '2026-12-06T01:05:00Z'

const reference = {
  mentor_id: 12,
  mentor_name: '历史测试导师',
  field: 'research_directions',
  snippet: '研究方向：空间分析',
  url: '/mentors/12',
  reason: '匹配研究兴趣',
}

function summary(
  id: string,
  label: string,
  count = 2,
) {
  return {
    session_id: id,
    created_at: created,
    last_active_at: active,
    expires_at: expires,
    message_count: count,
    last_message: `${label}历史摘要`,
  }
}

function rows(label: string) {
  return [
    {
      id: 101,
      role: 'user',
      content: `${label}历史问题`,
      citations: [],
      created_at: created,
    },
    {
      id: 102,
      role: 'assistant',
      content: `${label}历史**回答**`,
      citations: [reference],
      created_at: active,
    },
  ]
}

function pagination(route: Route) {
  const url = new URL(route.request().url())

  return {
    page: Number(url.searchParams.get('page') || 1),
    page_size: Number(url.searchParams.get('page_size') || 20),
  }
}

function success(route: Route, data: unknown) {
  return route.fulfill({
    status: 200,
    json: {
      code: 0,
      message: 'ok',
      data,
    },
  })
}

function failure(
  route: Route,
  status: number,
  message: string,
) {
  return route.fulfill({
    status,
    json: {
      code: status,
      message,
      data: null,
    },
  })
}

function respondList(
  route: Route,
  items: ReturnType<typeof summary>[],
) {
  const { page, page_size } = pagination(route)
  const offset = (page - 1) * page_size

  return success(route, {
    items: items.slice(offset, offset + page_size),
    total: items.length,
    page,
    page_size,
  })
}

function respondDetail(
  route: Route,
  id: string,
  messages: ReturnType<typeof rows>,
) {
  const { page, page_size } = pagination(route)
  const offset = (page - 1) * page_size

  return success(route, {
    session_id: id,
    created_at: created,
    last_active_at: active,
    expires_at: expires,
    items: messages.slice(offset, offset + page_size),
    total: messages.length,
    page,
    page_size,
  })
}

async function mockList(
  page: Page,
  items = [summary(A, 'A'), summary(B, 'B')],
) {
  await page.route(LIST_URL, route =>
    respondList(route, items),
  )
}

async function mockDetails(page: Page) {
  await page.route(DETAIL_URL, route => {
    const id = new URL(
      route.request().url(),
    ).pathname.split('/').at(-1)!

    return respondDetail(
      route,
      id,
      rows(id === A ? 'A' : 'B'),
    )
  })
}

function historyButton(page: Page, label: string) {
  return page.locator('.history').getByRole('button', {
    name: new RegExp(`${label}历史摘要`),
  })
}

function composer(page: Page) {
  return page.getByRole('textbox', {
    name: '输入问题',
  })
}

async function send(page: Page, text: string) {
  await composer(page).fill(text)

  await page.getByRole('button', {
    name: '发送',
    exact: true,
  }).click()
}

function deferred() {
  let resolve!: () => void

  const promise = new Promise<void>(res => {
    resolve = res
  })

  return { promise, resolve }
}

test.beforeEach(async ({ page }) => {
  await mockChatIdentity(page)
})

test('shows an empty history list', async ({ page }) => {
  await mockList(page, [])

  await page.goto('/')

  await expect(
    page.getByText('暂无历史对话', { exact: true }),
  ).toBeVisible()

  await expect(composer(page)).toBeEnabled()
})

test('retries a failed history list request', async ({ page }) => {
  let attempts = 0

  await page.route(LIST_URL, route => {
    attempts += 1

    if (attempts === 1) {
      return failure(route, 503, '服务暂不可用')
    }

    return respondList(route, [summary(A, 'A')])
  })

  await page.goto('/')

  await expect(
    page.getByText('历史列表服务暂时不可用，请重试。'),
  ).toBeVisible()

  await page.getByRole('button', {
    name: '重试加载列表',
  }).click()

  await expect(historyButton(page, 'A')).toBeVisible()
  await expect(page.getByRole('button', {
    name: '重试加载列表',
  })).toHaveCount(0)
})

test('restores history after reload and continues the same session', async ({ page }) => {
  const stored = rows('A')
  const requests: unknown[] = []

  await page.route(LIST_URL, route =>
    respondList(route, [
      summary(A, 'A', stored.length),
    ]),
  )

  await page.route(DETAIL_URL, route =>
    respondDetail(route, A, stored),
  )

  await page.route('**/api/chat/stream', async route => {
    const body = route.request().postDataJSON()
    requests.push(body)

    expect(body.session_id).toBe(A)

    stored.push(
      {
        id: 103,
        role: 'user',
        content: body.message,
        citations: [],
        created_at: active,
      },
      {
        id: 104,
        role: 'assistant',
        content: '续聊成功的新回答',
        citations: [reference],
        created_at: active,
      },
    )

    await fulfillChat(route, {
      session_id: A,
      reply: '续聊成功的新回答',
      references: [reference],
      no_relevant_info: false,
    })
  })

  await page.goto('/')
  await expect(historyButton(page, 'A')).toBeVisible()

  await page.reload()
  await historyButton(page, 'A').click()

  const log = page.getByRole('log', {
    name: '对话记录',
  })

  await expect(log.locator('.user'))
    .toContainText('A历史问题')

  await expect(log.locator('.assistant strong'))
    .toHaveText('回答')

  await expect(log.getByRole('link', {
    name: /历史测试导师/,
  })).toHaveAttribute('href', '/mentors/12')

  await expect(historyButton(page, 'A'))
    .toHaveAttribute('aria-current', 'true')

  await send(page, '恢复后继续提问')

  await expect(log.locator('.assistant').last())
    .toContainText('续聊成功的新回答')

  await expect(log.locator('.assistant').last())
    .toHaveAttribute('aria-busy', 'false')

  expect(requests).toEqual([{
    message: '恢复后继续提问',
    session_id: A,
  }])

  await expect(historyButton(page, 'A'))
    .toContainText('4 条消息')

  await page.reload()
  await historyButton(page, 'A').click()

  await expect(log.locator('.turn')).toHaveCount(4)

  await expect(log.locator('.assistant').last())
    .toContainText('续聊成功的新回答')
})

test('retries failed history detail and blocks sending until recovery', async ({ page }) => {
  await mockList(page)

  let attempts = 0

  await page.route(DETAIL_URL, route => {
    attempts += 1

    if (attempts === 1) {
      return failure(route, 503, '服务暂不可用')
    }

    return respondDetail(route, A, rows('A'))
  })

  await page.goto('/')
  await historyButton(page, 'A').click()

  await expect(
    page.getByText('历史对话服务暂时不可用，请稍后重试。'),
  ).toBeVisible()

  await expect(composer(page)).toBeDisabled()

  await page.getByRole('button', {
    name: '重试加载历史',
  }).click()

  await expect(
    page.locator('.thread .user'),
  ).toContainText('A历史问题')

  await expect(composer(page)).toBeEnabled()
})

test('handles expired history without restoring invalid messages', async ({ page }) => {
  let expired = false

  await page.route(LIST_URL, route =>
    respondList(
      route,
      expired ? [summary(B, 'B')] : [
        summary(A, 'A'),
        summary(B, 'B'),
      ],
    ),
  )

  await page.route(DETAIL_URL, route => {
    const id = new URL(
      route.request().url(),
    ).pathname.split('/').at(-1)

    if (id === A) {
      expired = true
      return failure(route, 410, '会话已失效')
    }

    return respondDetail(route, B, rows('B'))
  })

  await page.goto('/')
  await historyButton(page, 'A').click()

  await expect(page.getByText(
    '该历史会话已过期或不存在，请选择其他会话或新建对话。',
  )).toBeVisible()

  await expect(composer(page)).toBeDisabled()
  await expect(historyButton(page, 'A')).toHaveCount(0)

  await expect(page.getByRole('button', {
    name: '重试加载历史',
  })).toHaveCount(0)

  await historyButton(page, 'B').click()

  await expect(page.locator('.thread .user'))
    .toContainText('B历史问题')

  await expect(composer(page)).toBeEnabled()
})

test('handles forbidden history without leaving the previous conversation visible', async ({ page }) => {
  await mockList(page)

  await page.route(DETAIL_URL, route => {
    const id = new URL(
      route.request().url(),
    ).pathname.split('/').at(-1)

    if (id === B) {
      return failure(route, 403, '无权访问')
    }

    return respondDetail(route, A, rows('A'))
  })

  await page.goto('/')
  await historyButton(page, 'A').click()

  await expect(page.locator('.thread .user'))
    .toContainText('A历史问题')

  await historyButton(page, 'B').click()

  await expect(
    page.getByText('无法访问该历史会话，请选择其他会话。'),
  ).toBeVisible()

  await expect(page.locator('.thread .turn'))
    .toHaveCount(0)

  await expect(composer(page)).toBeDisabled()

  await page.getByRole('button', {
    name: '开启新对话',
    exact: true,
  }).click()

  await expect(composer(page)).toBeEnabled()
})

test('keeps the newest selection when an earlier detail response is delayed', async ({ page }) => {
  await mockList(page)

  const release = deferred()
  let started = false
  let settled = false

  await page.route(DETAIL_URL, async route => {
    const id = new URL(
      route.request().url(),
    ).pathname.split('/').at(-1)

    if (id === A) {
      started = true
      await release.promise

      try {
        await respondDetail(route, A, rows('A'))
      } catch {
        // The browser may already have aborted this request.
      } finally {
        settled = true
      }

      return
    }

    await respondDetail(route, B, rows('B'))
  })

  await page.goto('/')

  try {
    await historyButton(page, 'A').click()

    await expect.poll(() => started).toBe(true)

    await expect(composer(page)).toBeDisabled()

    await historyButton(page, 'B').click()

    await expect(page.locator('.thread .user'))
      .toContainText('B历史问题')

    release.resolve()

    await expect.poll(() => settled).toBe(true)

    await expect(page.locator('.thread .user'))
      .toContainText('B历史问题')

    await expect(page.getByText('A历史问题', {
      exact: true,
    })).toHaveCount(0)

    await expect(composer(page)).toBeEnabled()
  } finally {
    release.resolve()
  }
})

test('cancels an active SSE stream when opening another history', async ({ page }) => {
  await mockList(page)
  await mockDetails(page)

  await page.addInitScript(() => {
    const state = window as Window & {
      __historyStreamCancelled: boolean
    }

    state.__historyStreamCancelled = false

    const nativeFetch = window.fetch.bind(window)

    window.fetch = async (input, init) => {
      const url = new URL(
        input instanceof Request
          ? input.url
          : String(input),
        location.href,
      )

      if (url.pathname !== '/api/chat/stream') {
        return nativeFetch(input, init)
      }

      const encoder = new TextEncoder()

      const frame = (event: string, data: unknown) =>
        encoder.encode(
          `event: ${event}\ndata: ${JSON.stringify(data)}\n\n`,
        )

      const stream = new ReadableStream<Uint8Array>({
        start(controller) {
          controller.enqueue(frame('meta', {
            session_id: 'active-stream-session',
          }))

          controller.enqueue(frame('delta', {
            text: '正在生成的旧会话草稿',
          }))
        },
        cancel() {
          state.__historyStreamCancelled = true
        },
      })

      return new Response(stream, {
        headers: {
          'Content-Type': 'text/event-stream; charset=utf-8',
        },
      })
    }
  })

  await page.goto('/')

  await send(page, '生成中的旧问题')

  await expect(page.locator('.assistant').last())
    .toContainText('正在生成的旧会话草稿')

  await historyButton(page, 'B').click()

  await expect.poll(() => page.evaluate(
    () => (window as Window & {
      __historyStreamCancelled: boolean
    }).__historyStreamCancelled,
  )).toBe(true)

  await expect(page.locator('.thread .user'))
    .toContainText('B历史问题')

  await expect(
    page.getByText('正在生成的旧会话草稿'),
  ).toHaveCount(0)

  await expect(page.locator('.thread .assistant'))
    .toHaveCount(1)

  await expect(composer(page)).toBeEnabled()
})

test('clears old history and draft after changing accounts', async ({ page }) => {
  let account = 'A'

  await page.route(LIST_URL, route =>
    respondList(route, account === 'A'
      ? [summary(A, 'A')]
      : [summary(B, 'B')],
    ),
  )

  await mockDetails(page)

  await page.goto('/')
  await historyButton(page, 'A').click()

  await expect(page.locator('.thread .user'))
    .toContainText('A历史问题')

  await composer(page).fill('账号A未发送的草稿')

  account = 'B'

  await page.route('**/api/auth/me', route =>
    success(route, {
      user: {
        id: 'history-account-b',
        email: 'history-b@stu.pku.edu.cn',
        display_name: '历史测试账号B',
      },
      expires_at: new Date(
        Date.now() + 86_400_000,
      ).toISOString(),
    }),
  )

  await page.evaluate(() => {
    window.dispatchEvent(new Event('focus'))
  })

  await expect(page.locator('.sidebar .account-name'))
    .toHaveText('历史测试账号B')

  await expect(historyButton(page, 'B')).toBeVisible()
  await expect(historyButton(page, 'A')).toHaveCount(0)

  await expect(page.getByRole('log', { name: '对话记录' }).locator('.turn')).toHaveCount(0)
  await expect(page.getByRole('group', { name: '请选择', exact: true })).toBeVisible()
  await expect(page.getByRole('group', { name: '请选择', exact: true }).getByRole('radio', { checked: true })).toHaveCount(0)

  await expect(composer(page)).toHaveValue('')

  await historyButton(page, 'B').click()

  await expect(page.locator('.thread .user'))
    .toContainText('B历史问题')
})

test('loads additional history list pages', async ({ page }) => {
  const items = Array.from(
    { length: 21 },
    (_, index) => summary(
      `session-${index + 1}`,
      `会话${index + 1}`,
    ),
  )

  await mockList(page, items)

  await page.goto('/')

  await expect(page.locator('.history-item'))
    .toHaveCount(20)

  await page.getByRole('button', {
    name: '加载更多',
    exact: true,
  }).click()

  await expect(page.locator('.history-item'))
    .toHaveCount(21)

  await expect(
    historyButton(page, '会话21'),
  ).toBeVisible()

  await expect(page.getByRole('button', {
    name: '加载更多',
    exact: true,
  })).toHaveCount(0)
})

test('issue 131: distinct titles with identical fallback replies', async ({ page }) => {
  const items = [
    {
      ...summary(A, 'A'),
      title: '你是谁',
      last_message: '知识库中暂无相关信息',
    },
    {
      ...summary(B, 'B'),
      title: '如何给导师写套磁邮件',
      last_message: '知识库中暂无相关信息',
    },
  ]

  let detailRequests = 0

  await mockList(page, items)

  await page.route(DETAIL_URL, route => {
    detailRequests += 1
    return respondDetail(route, A, rows('A'))
  })

  await page.goto('/')

  await expect(
    page.locator('.history-title'),
  ).toHaveText([
    '你是谁',
    '如何给导师写套磁邮件',
  ])

  await expect(
    page.locator('.history-preview'),
  ).toHaveText([
    '知识库中暂无相关信息',
    '知识库中暂无相关信息',
  ])

  expect(detailRequests).toBe(0)
})

test('issue 131: legacy and malformed titles use creation time', async ({ page }) => {
  const items = [
    {
      ...summary(A, 'A'),
      created_at: '2026-12-07T01:00:00Z',
    },
    {
      ...summary(B, 'B'),
      created_at: '2026-12-07T02:00:00Z',
      title: null,
    },
    {
      ...summary('empty-session', 'C', 0),
      created_at: '2026-12-07T03:00:00Z',
      title: '',
      last_message: '',
    },
    {
      ...summary('invalid-session', 'D'),
      created_at: '2026-12-07T04:00:00Z',
      title: 123,
    },
  ]

  let detailRequests = 0

  await mockList(page, items)

  await page.route(DETAIL_URL, route => {
    detailRequests += 1
    return respondDetail(route, A, rows('A'))
  })

  await page.goto('/')

  await expect(
    page.locator('.history-title'),
  ).toHaveText([
    '新对话 · 12/07 09:00',
    '新对话 · 12/07 10:00',
    '新对话 · 12/07 11:00',
    '新对话 · 12/07 12:00',
  ])

  await expect(
    page.locator('.history-preview').nth(2),
  ).toHaveText('空对话')

  expect(detailRequests).toBe(0)

  await expect(
    page.getByText('历史会话摘要格式异常'),
  ).toHaveCount(0)
})

test('issue 131: long titles and previews do not expand the sidebar', async ({ page }) => {
  await page.setViewportSize({
    width: 1280,
    height: 900,
  })

  const title = '研究'.repeat(14) + '中😀…'
  const preview = '非常长的历史消息预览'.repeat(10)

  const items = [{
    ...summary(A, 'A'),
    title,
    last_message: preview,
  }]

  await mockList(page, items)

  await page.goto('/')

  const item = page.locator('.history-item').first()

  await expect(item.locator('.history-title'))
    .toHaveText(title)

  await expect(item.locator('.history-preview'))
    .toHaveText(preview)

  const dimensions = await item.evaluate(element => {
    const title = element.querySelector('.history-title')!
    const preview = element.querySelector('.history-preview')!
    const sidebar = element.closest('.sidebar')!

    return {
      itemWidth: element.getBoundingClientRect().width,
      sidebarWidth: sidebar.getBoundingClientRect().width,
      titleOverflow: title.scrollWidth > title.clientWidth,
      previewOverflow: preview.scrollWidth > preview.clientWidth,
      titleEllipsis: getComputedStyle(title).textOverflow,
      previewEllipsis: getComputedStyle(preview).textOverflow,
    }
  })

  expect(dimensions.sidebarWidth).toBeLessThanOrEqual(281)
  expect(dimensions.itemWidth).toBeLessThan(dimensions.sidebarWidth)
  expect(dimensions.titleOverflow).toBe(true)
  expect(dimensions.previewOverflow).toBe(true)
  expect(dimensions.titleEllipsis).toBe('ellipsis')
  expect(dimensions.previewEllipsis).toBe('ellipsis')
})

test('issue 131: restores the same title before and after continuation', async ({ page }) => {
  const stored = rows('A')

  const firstQuestion = '人工智能方向有哪些导师'

  stored[0]!.content = firstQuestion
  stored[1]!.content = '知识库中暂无相关信息'
  stored[1]!.citations = []

  await page.route(LIST_URL, route => {
    const item = {
      ...summary(A, 'A', stored.length),
      title: firstQuestion,
      last_message: stored.at(-1)!.content,
    }

    return respondList(route, [item])
  })

  await page.route(DETAIL_URL, route =>
    respondDetail(route, A, stored),
  )

  await page.route('**/api/chat/stream', async route => {
    const body = route.request().postDataJSON()

    expect(body.session_id).toBe(A)

    stored.push(
      {
        id: 103,
        role: 'user',
        content: body.message,
        citations: [],
        created_at: active,
      },
      {
        id: 104,
        role: 'assistant',
        content: '继续回答',
        citations: [],
        created_at: active,
      },
    )

    await fulfillChat(route, {
      session_id: A,
      reply: '继续回答',
      references: [],
      no_relevant_info: false,
    })
  })

  await page.goto('/')

  await page.locator('.history-item').first().click()

  await expect(page.locator('.chat-title'))
    .toHaveText(firstQuestion)

  await send(page, '还有其他导师吗')

  await expect(page.locator('.assistant').last())
    .toContainText('继续回答')

  await expect(page.locator('.history-preview'))
    .toHaveText('继续回答')

  await expect(page.locator('.history-title'))
    .toHaveText(firstQuestion)

  await expect(page.locator('.chat-title'))
    .toHaveText(firstQuestion)

  await page.reload()

  await page.locator('.history-item').first().click()

  await expect(page.locator('.chat-title'))
    .toHaveText(firstQuestion)

  await expect(page.locator('.thread .turn'))
    .toHaveCount(4)
})

test('issue 131: restored title skips punctuation and emoji-only questions', async ({ page }) => {
  const stored = [
    {
      ...rows('A')[0]!,
      id: 101,
      content: '。',
    },
    {
      ...rows('A')[1]!,
      id: 102,
      content: '请补充您的问题',
    },
    {
      ...rows('A')[0]!,
      id: 103,
      content: '😀🎉',
    },
    {
      ...rows('A')[1]!,
      id: 104,
      content: '请补充您的问题',
    },
    {
      ...rows('A')[0]!,
      id: 105,
      content: '  空间分析\n\t研究方向  ',
    },
    {
      ...rows('A')[1]!,
      id: 106,
      content: '相关研究方向',
    },
  ]

  const items = [{
    ...summary(A, 'A', stored.length),
    title: '空间分析 研究方向',
    last_message: '相关研究方向',
  }]

  await mockList(page, items)

  await page.route(DETAIL_URL, route =>
    respondDetail(route, A, stored),
  )

  await page.goto('/')

  await expect(page.locator('.history-title'))
    .toHaveText('空间分析 研究方向')

  await page.locator('.history-item').first().click()

  await expect(page.locator('.chat-title'))
    .toHaveText('空间分析 研究方向')
})

for (const viewport of [
  { width: 320, height: 640 },
  { width: 768, height: 600 },
  { width: 1280, height: 800 },
  { width: 320, height: 360 },
]) {
  test(
    `issue 131 layout: independent scrolling at ${viewport.width}x${viewport.height}`,
    async ({ page }, testInfo) => {
      await page.setViewportSize(viewport)

      const items = Array.from(
        { length: 21 },
        (_, index) => ({
          ...summary(`layout-${index + 1}`, `会话${index + 1}`),
          title: `${index + 1} 人工智能与空间分析研究方向`,
          last_message: '知识库中暂无相关信息'.repeat(8),
        }),
      )

      await mockList(page, items)
      await page.goto('/')

      if (viewport.width < 860) {
        await page.getByRole('button', {
          name: '打开侧边栏',
        }).click()
      }

      const sidebar = page.locator('.sidebar')
      const history = sidebar.locator('.history')
      const top = sidebar.locator('.sidebar-top')
      const nav = sidebar.locator('.sidebar-nav')
      const account = sidebar.locator('.account')

      await expect(sidebar).toBeInViewport()

      await expect(
        history.locator('.history-item'),
      ).toHaveCount(20)

      await expect(
        top.getByRole('button', { name: '新对话' }),
      ).toBeInViewport()

      await expect(
        nav.getByRole('link', { name: '导师探索' }),
      ).toBeInViewport()

      await expect(
        nav.getByRole('link', { name: '收藏与对比' }),
      ).toBeInViewport()

      await expect(account).toBeInViewport()

      await expect(sidebar.getByRole('link'))
        .toHaveText(['对话', '导师探索', '收藏与对比', '我的兴趣', '我的提交', '提交导师资料'])
      await expect(sidebar.locator('a[aria-current="page"]')).toHaveText('对话')
      await expect(nav.locator(':scope > h2')).toHaveText(['导师', '我的'])
      await expect(sidebar.locator('.sidebar-top + .history + .sidebar-nav')).toHaveCount(1)

      const before = await sidebar.evaluate(element => {
        const history = element.querySelector('.history')!
        const top = element.querySelector('.sidebar-top')!
        const nav = element.querySelector('.sidebar-nav')!
        const account = element.querySelector('.account')!
        const root = document.documentElement

        return {
          topY: top.getBoundingClientRect().top,
          navY: nav.getBoundingClientRect().top,
          accountY: account.getBoundingClientRect().top,
          accountBottom: account.getBoundingClientRect().bottom,
          sidebarBottom: element.getBoundingClientRect().bottom,
          historyHeight: history.clientHeight,
          historyScrollHeight: history.scrollHeight,
          historyWidth: history.clientWidth,
          historyScrollWidth: history.scrollWidth,
          sidebarWidth: element.clientWidth,
          sidebarScrollWidth: element.scrollWidth,
          viewportWidth: root.clientWidth,
          pageWidth: root.scrollWidth,
          overflowY: getComputedStyle(history).overflowY,
        }
      })

      expect(before.overflowY).toBe('auto')
      expect(before.historyHeight).toBeGreaterThanOrEqual(64)
      expect(before.historyScrollHeight)
        .toBeGreaterThan(before.historyHeight)

      expect(before.historyScrollWidth)
        .toBeLessThanOrEqual(before.historyWidth + 1)

      expect(before.sidebarScrollWidth)
        .toBeLessThanOrEqual(before.sidebarWidth + 1)

      expect(before.pageWidth)
        .toBeLessThanOrEqual(before.viewportWidth + 1)

      expect(
        Math.abs(before.accountBottom - before.sidebarBottom),
        JSON.stringify(before),
      ).toBeLessThanOrEqual(2)

      await page.screenshot({
        path: testInfo.outputPath(
          `sidebar-${viewport.width}x${viewport.height}.png`,
        ),
        animations: 'disabled',
      })

      await history.evaluate(element => {
        element.scrollTop = element.scrollHeight
      })

      await expect.poll(
        () => history.evaluate(element => element.scrollTop),
      ).toBeGreaterThan(0)

      const after = await sidebar.evaluate(element => ({
        topY: element
          .querySelector('.sidebar-top')!
          .getBoundingClientRect().top,
        navY: element
          .querySelector('.sidebar-nav')!
          .getBoundingClientRect().top,
        accountY: element
          .querySelector('.account')!
          .getBoundingClientRect().top,
      }))

      expect(after.topY).toBeCloseTo(before.topY, 0)
      expect(after.navY).toBeCloseTo(before.navY, 0)
      expect(after.accountY).toBeCloseTo(before.accountY, 0)

      await history.getByRole('button', {
        name: '加载更多',
      }).click()

      await expect(
        history.locator('.history-item'),
      ).toHaveCount(21)

      await expect(nav.getByRole('link', {
        name: '导师探索',
      })).toBeInViewport()

      await expect(nav.getByRole('link', {
        name: '收藏与对比',
      })).toBeInViewport()

      await expect(account).toBeInViewport()
    },
  )
}

for (const width of [320, 1280]) {
  test(
    `issue 131 layout: keyboard navigation at ${width}px`,
    async ({ page }) => {
      await page.setViewportSize({
        width,
        height: 640,
      })

      const items = [
        {
          ...summary(A, 'A'),
          title: 'A历史问题',
        },
        {
          ...summary(B, 'B'),
          title: 'B历史问题',
        },
      ]

      await mockList(page, items)
      await mockDetails(page)

      await page.route(
        /\/api\/mentors(?:\?.*)?$/,
        route => success(route, {
          items: [],
          total: 0,
          ...pagination(route),
        }),
      )

      await page.route(
        /\/api\/me\/favorites(?:\?.*)?$/,
        route => success(route, {
          items: [],
          total: 0,
          ...pagination(route),
        }),
      )

      await page.goto('/')

      await page.locator('.composer textarea').fill('切换后清空这段草稿')
      const sidebar = page.locator('.sidebar')
      const menu = page.getByRole('button', {
        name: '打开侧边栏',
      })

      const newChat = sidebar.getByRole('button', {
        name: '新对话',
        exact: true,
      })

      const refresh = sidebar.getByRole('button', {
        name: '刷新',
        exact: true,
      })

      const firstHistory = sidebar
        .locator('.history-item')
        .first()

      const mentors = sidebar.getByRole('link', {
        name: '导师探索',
        exact: true,
      })

      const favorites = sidebar.getByRole('link', {
        name: '收藏与对比',
        exact: true,
      })

      if (width < 860) {
        await expect(sidebar).toBeHidden()

        await menu.focus()
        await page.keyboard.press('Enter')

        await expect(menu)
          .toHaveAttribute('aria-expanded', 'true')
      } else {
        await newChat.focus()
      }

      await expect(newChat).toBeFocused()
      await expect(refresh).toBeEnabled()

      await page.keyboard.press('Tab')
      await expect(sidebar.getByRole('link', { name: '对话', exact: true })).toBeFocused()

      await page.keyboard.press('Tab')
      await expect(refresh).toBeFocused()

      await page.keyboard.press('Tab')
      await expect(firstHistory).toBeFocused()

      await page.keyboard.press('Enter')

      await expect(page.locator('.chat-title'))
        .toHaveText('A历史问题')
      await expect(page.locator('.composer textarea')).toHaveValue('')

      if (width < 860) {
        await expect(sidebar).toBeHidden()
        await expect(menu).toBeFocused()

        await page.keyboard.press('Enter')
        await expect(newChat).toBeFocused()
      } else {
        await newChat.focus()
      }

      await page.keyboard.press('Enter')

      await expect(page.locator('.chat-title'))
        .toHaveText('新对话')

      await expect(page.getByRole('log', { name: '对话记录' }).locator('.turn')).toHaveCount(0)
      await expect(page.getByRole('group', { name: '请选择', exact: true })).toBeVisible()
      await expect(page.getByRole('group', { name: '请选择', exact: true }).getByRole('radio', { checked: true })).toHaveCount(0)

      if (width < 860) {
        await expect(sidebar).toBeHidden()
        await expect(menu).toBeFocused()

        await page.keyboard.press('Enter')
        await expect(newChat).toBeFocused()
      }

      // Reach navigation through the actual sidebar tab order.
      await expect(refresh).toBeEnabled()
      await expect(sidebar.locator('.history-item')).toHaveCount(2)
      await expect(newChat).toBeFocused()

      await page.keyboard.press('Tab')
      await expect(sidebar.getByRole('link', { name: '对话', exact: true })).toBeFocused()

      await page.keyboard.press('Tab')
      await expect(refresh).toBeFocused()

      await page.keyboard.press('Tab')
      await expect(firstHistory).toBeFocused()

      await page.keyboard.press('Tab')
      await expect(
        sidebar.locator('.history-item').nth(1),
      ).toBeFocused()

      await page.keyboard.press('Tab')
      await expect(mentors).toBeFocused()

      await page.keyboard.press('Tab')
      await expect(favorites).toBeFocused()

      await page.keyboard.press('Shift+Tab')
      await expect(mentors).toBeFocused()

      await page.keyboard.press('Enter')
      await expect(page).toHaveURL(/\/mentors(?:[?#]|$)/)

      await page.goto('/')

      if (width < 860) {
        await menu.focus()
        await page.keyboard.press('Enter')
      }

      await favorites.focus()
      await expect(favorites).toBeFocused()

      await page.keyboard.press('Enter')
      await expect(page).toHaveURL(/\/compare(?:[?#]|$)/)
    },
  )
}
// P4-12-C: history guidance acceptance
const historyGuidanceGroup = (page: Page) => page.getByRole('log', { name: '对话记录' })
  .getByRole('group', { name: '你可以继续询问' })

function guidanceRows(label: string) {
  const original = rows(label)
  return [
    original[0]!,
    {
      ...original[1]!,
      content: `${label}探索问题`,
      citations: [],
      no_relevant_info: false,
      suggested_replies: [`${label}选项一`, `${label}选项二`],
      reply_selection_mode: 'multiple' as const,
    },
  ]
}

test('issue 130: restores guidance across three history pages and continues the original session', async ({ page }, testInfo) => {
  const options = ['编程实现一个功能', '理解数学原理', '分析数据或实验现象']
  const stored = Array.from({ length: 202 }, (_, index) => ({
    ...rows('A')[index % 2]!,
    id: index + 1,
    content: `历史消息 ${index + 1}`,
    citations: [],
    ...(index === 1 ? {
      content: '知识库中暂无相关信息',
      no_relevant_info: true,
      suggested_replies: ['早期单选'],
      reply_selection_mode: 'single',
    } : index === 101 ? {
      content: '第二页的探索问题',
      no_relevant_info: false,
      suggested_replies: ['中间选项'],
      reply_selection_mode: 'multiple',
    } : index === 201 ? {
      content: '最后一条探索问题',
      no_relevant_info: false,
      suggested_replies: options,
      reply_selection_mode: 'multiple',
    } : {}),
  }))
  const requestedPages: number[] = []
  const requests: unknown[] = []
  await mockList(page, [summary(A, 'A', stored.length), summary(B, 'B')])
  await page.route(DETAIL_URL, route => {
    const id = new URL(route.request().url()).pathname.split('/').at(-1)!
    if (id === A) {
      requestedPages.push(pagination(route).page)
      return respondDetail(route, A, stored)
    }
    return respondDetail(route, B, rows('B'))
  })
  await page.route('**/api/chat/stream', async route => {
    requests.push(route.request().postDataJSON())
    await fulfillChat(route, {
      session_id: A, reply: '历史选项续聊成功', references: [], no_relevant_info: false,
    })
  })
  await page.goto('/')
  await historyButton(page, 'A').click()
  const log = page.getByRole('log', { name: '对话记录' })
  await expect(log.locator('.turn')).toHaveCount(202)
  expect(requestedPages).toEqual([1, 2, 3])
  expect(requests).toEqual([])
  await expect(log.locator('.turn').nth(1)).toContainText('知识库中暂无相关信息')
  await expect(log.locator('.turn').nth(3).locator('.reply-options')).toHaveCount(0)
  const groups = historyGuidanceGroup(page)
  await expect(groups).toHaveCount(3)
  await expect(groups.nth(0).getByRole('radio', { name: '早期单选' })).toBeDisabled()
  await expect(groups.nth(1).getByRole('checkbox', { name: '中间选项' })).toBeDisabled()
  const current = groups.last()
  await expect(current.getByRole('checkbox')).toHaveCount(3)
  await expect(log.locator('.turn').last()).toContainText('最后一条探索问题')
  await expect(log.locator('.turn').last()).not.toContainText('知识库中暂无相关信息')
  await current.getByRole('checkbox', { name: options[2]!, exact: true }).check()
  await historyButton(page, 'B').click()
  await expect(log.locator('.user')).toContainText('B历史问题')
  await expect(groups).toHaveCount(0)
  await historyButton(page, 'A').click()
  await expect(log.locator('.turn')).toHaveCount(202)
  expect(requestedPages).toEqual([1, 2, 3, 1, 2, 3])
  await expect(current.getByRole('checkbox', { checked: true })).toHaveCount(0)
  await expect(current.getByRole('button', { name: '确定', exact: true })).toBeDisabled()
  await composer(page).fill('历史续聊独立草稿')
  await current.getByRole('checkbox', { name: options[2]!, exact: true }).check()
  await current.getByRole('checkbox', { name: options[0]!, exact: true }).check()
  expect(requests).toEqual([])
  await page.screenshot({ path: testInfo.outputPath('history-restored-multiple.png') })
  await current.getByRole('button', { name: '确定', exact: true }).click()
  await expect(log.locator('.assistant').last()).toContainText('历史选项续聊成功')
  expect(requests).toEqual([{ message: `我选择：${options[0]}；${options[2]}`, session_id: A }])
  await expect(groups.last().getByRole('checkbox', { checked: true })).toHaveCount(0)
  await expect(groups.last().getByRole('checkbox').first()).toBeDisabled()
  await expect(composer(page)).toHaveValue('历史续聊独立草稿')
})

test('issue 130: a history ending with a user message disables all old choices', async ({ page }) => {
  const stored = [...guidanceRows('A'), {
    ...rows('A')[0]!, id: 103, content: '已回答但尚未收到回复',
  }]
  let requests = 0
  await mockList(page, [summary(A, 'A', stored.length)])
  await page.route(DETAIL_URL, route => respondDetail(route, A, stored))
  await page.route('**/api/chat/stream', route => { requests += 1; return route.abort() })
  await page.goto('/')
  await historyButton(page, 'A').click()
  await expect(page.getByRole('log', { name: '对话记录' }).locator('.turn')).toHaveCount(3)
  const groups = historyGuidanceGroup(page)
  await expect(groups).toHaveCount(1)
  for (const option of ['A选项一', 'A选项二']) {
    await expect(groups.getByRole('checkbox', { name: option })).toBeDisabled()
  }
  await expect(groups.getByRole('button', { name: '确定', exact: true })).toBeDisabled()
  await expect(composer(page)).toBeEnabled()
  expect(requests).toBe(0)
})

test('issue 130: delayed history cannot publish choices into a newer session', async ({ page }) => {
  await mockList(page)
  const release = deferred()
  let started = false
  let settled = false
  await page.route(DETAIL_URL, async route => {
    const id = new URL(route.request().url()).pathname.split('/').at(-1)!
    if (id === A) {
      started = true
      await release.promise
      try { await respondDetail(route, A, guidanceRows('A')) }
      catch { /* The old request can be cancelled by the browser. */ }
      finally { settled = true }
      return
    }
    await respondDetail(route, B, guidanceRows('B'))
  })
  await page.goto('/')
  try {
    await historyButton(page, 'A').click()
    await expect.poll(() => started).toBe(true)
    await expect(composer(page)).toBeDisabled()
    await expect(historyGuidanceGroup(page)).toHaveCount(0)
    await historyButton(page, 'B').click()
    const group = historyGuidanceGroup(page)
    await group.getByRole('checkbox', { name: 'B选项一' }).check()
    release.resolve()
    await expect.poll(() => settled).toBe(true)
    await expect(group).toHaveCount(1)
    await expect(group.getByRole('checkbox', { name: 'B选项一' })).toBeChecked()
    await expect(page.getByText('A探索问题', { exact: true })).toHaveCount(0)
    await expect(page.getByRole('checkbox', { name: 'A选项一' })).toHaveCount(0)
  } finally { release.resolve() }
})

test('issue 130: account changes clear restored selections and independent drafts', async ({ page }) => {
  let account = 'A'
  await page.route(LIST_URL, route => respondList(route, account === 'A' ? [summary(A, 'A')] : [summary(B, 'B')]))
  await page.route(DETAIL_URL, route => {
    const id = new URL(route.request().url()).pathname.split('/').at(-1)!
    return respondDetail(route, id, guidanceRows(id === A ? 'A' : 'B'))
  })
  await page.goto('/')
  await historyButton(page, 'A').click()
  await historyGuidanceGroup(page).getByRole('checkbox', { name: 'A选项一' }).check()
  await composer(page).fill('账号A引导草稿')
  account = 'B'
  await page.route('**/api/auth/me', route => success(route, {
    user: { id: 'guidance-account-b', email: 'guidance-b@stu.pku.edu.cn', display_name: '引导测试账号B' },
    expires_at: new Date(Date.now() + 86_400_000).toISOString(),
  }))
  await page.evaluate(() => window.dispatchEvent(new Event('focus')))
  await expect(page.locator('.sidebar .account-name')).toHaveText('引导测试账号B')
  await expect(historyButton(page, 'B')).toBeVisible()
  await expect(historyButton(page, 'A')).toHaveCount(0)
  await expect(page.getByRole('log', { name: '对话记录' })).toHaveCount(0)
  await expect(page.getByText('A探索问题', { exact: true })).toHaveCount(0)
  await expect(page.getByRole('checkbox', { name: 'A选项一' })).toHaveCount(0)
  const welcome = page.getByRole('group', { name: '请选择', exact: true })
  await expect(welcome.getByRole('radio', { checked: true })).toHaveCount(0)
  await expect(welcome.getByRole('button', { name: '确定', exact: true })).toBeDisabled()
  await expect(composer(page)).toHaveValue('')
  await historyButton(page, 'B').click()
  await expect(historyGuidanceGroup(page).getByRole('checkbox', { name: 'B选项一' })).toBeEnabled()
  await expect(historyGuidanceGroup(page).getByRole('checkbox', { checked: true })).toHaveCount(0)
})

test('issue 130: late SSE choices cannot replace a restored conversation', async ({ page }) => {
  await mockList(page)
  await page.route(DETAIL_URL, route => respondDetail(route, B, guidanceRows('B')))
  const release = deferred()
  let started = false
  let settled = false
  await page.route('**/api/chat/stream', async route => {
    started = true
    await release.promise
    try {
      await fulfillChat(route, {
        session_id: 'late-guidance', reply: '旧流式选项正文', references: [], no_relevant_info: false,
        suggested_replies: ['迟到选项'], reply_selection_mode: 'single',
      })
    } catch { /* The browser may abort the stream before the mock returns. */ }
    finally { settled = true }
  })
  await page.goto('/')
  try {
    await send(page, '启动尚未完成的引导')
    await expect.poll(() => started).toBe(true)
    await historyButton(page, 'B').click()
    const group = historyGuidanceGroup(page)
    await group.getByRole('checkbox', { name: 'B选项一' }).check()
    release.resolve()
    await expect.poll(() => settled).toBe(true)
    await expect(group).toHaveCount(1)
    await expect(group.getByRole('checkbox', { name: 'B选项一' })).toBeChecked()
    await expect(page.getByText('旧流式选项正文', { exact: true })).toHaveCount(0)
    await expect(page.getByRole('radio', { name: '迟到选项' })).toHaveCount(0)
  } finally { release.resolve() }
})
