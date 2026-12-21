import { expect, test, type Page } from '@playwright/test'
import {
  fulfillChat,
  mockChatIdentity,
} from './helpers/chatBrowser'
import type { AnswerBasis } from '../src/api/types'

const sessionId = 'issue-132-session'

const reference = {
  mentor_id: 12,
  mentor_name: '虚构测试导师',
  field: 'research_directions',
  snippet: '地理信息科学',
  reason: '研究方向与问题一致',
  url: '/mentors/12',
}

async function sendMessage(page: Page, text: string) {
  await page.getByRole('textbox', {
    name: '输入问题',
  }).fill(text)

  await page.getByRole('button', {
    name: '发送',
    exact: true,
  }).click()
}

test.beforeEach(async ({ page }) => {
  await mockChatIdentity(page)

  await page.route(
    /\/api\/chat\/sessions(?:\?.*)?$/,
    route => {
      const url = new URL(route.request().url())

      return route.fulfill({
        status: 200,
        json: {
          code: 0,
          message: 'ok',
          data: {
            items: [],
            total: 0,
            page: Number(url.searchParams.get('page') || 1),
            page_size: Number(
              url.searchParams.get('page_size') || 20,
            ),
          },
        },
      })
    },
  )
})

for (const scenario of [
  {
    basis: 'general',
    noRelevantInfo: false,
    label: '通用建议（非知识库内容）',
    body: '建议先准备个人简历和套磁邮件。',
  },
  {
    basis: 'general',
    noRelevantInfo: true,
    label: '通用建议（非知识库内容）',
    body: '暂未找到相关导师资料。可以先明确研究兴趣。',
  },
  {
    basis: 'clarification',
    noRelevantInfo: false,
    label: '',
    body: '你想继续了解哪个研究方向？',
  },
  {
    basis: 'clarification',
    noRelevantInfo: true,
    label: '',
    body: '暂未找到相关资料。你想查询哪位导师？',
  },
] as const) {
  test(
    `issue 132: renders ${scenario.basis}, no result ${scenario.noRelevantInfo}`,
    async ({ page }) => {
      await page.route('**/api/chat/stream', route =>
        fulfillChat(route, {
          session_id: sessionId,
          reply: scenario.body,
          references: [],
          answer_basis: scenario.basis,
          no_relevant_info: scenario.noRelevantInfo,
          suggested_replies: [
            '继续了解',
            '换个方向',
          ],
        }),
      )

      await page.goto('/')
      await sendMessage(page, '测试问题')

      const answer = page.locator('.turn.assistant').last()

      await expect(answer.locator('.markdown-body'))
        .toHaveText(scenario.body)

      await expect(answer.locator('.refs')).toHaveCount(0)

      await expect(answer.locator('.retrieval-notice'))
        .toHaveCount(scenario.noRelevantInfo ? 1 : 0)

      if (scenario.label) {
        await expect(answer.locator('.answer-basis'))
          .toHaveText(scenario.label)
      } else {
        await expect(answer.locator('.answer-basis'))
          .toHaveCount(0)
      }

      await expect(answer.locator('.legacy-fallback'))
        .toHaveCount(0)

      await expect(answer.getByRole('radio'))
        .toHaveCount(2)

      await expect(answer.getByRole('button', {
        name: '确定',
        exact: true,
      })).toBeDisabled()

      const showLink =
        scenario.basis === 'general' ||
        scenario.noRelevantInfo

      await expect(answer.locator('.mentor-library-link'))
        .toHaveCount(showLink ? 1 : 0)

      if (showLink) {
        await expect(answer.locator('.mentor-library-link'))
          .toHaveAttribute('href', '/mentors')
      }
    },
  )
}

test('issue 132: mixed answers retain Markdown and citations', async ({ page }) => {
  await page.route('**/api/chat/stream', route =>
    fulfillChat(route, {
      session_id: sessionId,
      reply: '**知识库资料**\n\n以下为通用建议。',
      references: [reference],
      answer_basis: 'mixed',
      no_relevant_info: false,
    }),
  )

  await page.goto('/')
  await sendMessage(page, '推荐导师并给出联系建议')

  const answer = page.locator('.turn.assistant').last()

  await expect(answer.locator('.answer-basis'))
    .toHaveText('知识库 + 通用建议')

  await expect(answer.locator('.markdown-body strong'))
    .toHaveText('知识库资料')

  await expect(answer.locator('.markdown-body'))
    .toContainText('以下为通用建议。')

  await expect(answer.locator('.ref'))
    .toHaveCount(1)

  await expect(answer.locator('.ref'))
    .toHaveAttribute('href', '/mentors/12')
})

for (const body of ['知识库中暂无相关信息', '']) {
  test(
    `issue 132: legacy no-result fallback, body length ${body.length}`,
    async ({ page }) => {
      await page.route('**/api/chat/stream', route =>
        fulfillChat(route, {
          session_id: sessionId,
          reply: body,
          references: [],
          no_relevant_info: true,
        }),
      )

      await page.goto('/')
      await sendMessage(page, '测试旧接口')

      const answer = page.locator('.turn.assistant').last()

      await expect(answer.getByText(
        '知识库中暂无相关信息',
        { exact: true },
      )).toHaveCount(1)

      await expect(answer.locator('.answer-basis'))
        .toHaveCount(0)

      await expect(answer.locator('.retrieval-notice'))
        .toHaveCount(0)
    },
  )
}

test('issue 132: old empty references do not imply no result', async ({ page }) => {
  await page.route('**/api/chat/stream', route =>
    fulfillChat(route, {
      session_id: sessionId,
      reply: '普通历史协议正文',
      references: [],
      no_relevant_info: false,
    }),
  )

  await page.goto('/')
  await sendMessage(page, '测试旧协议')

  const answer = page.locator('.turn.assistant').last()

  await expect(answer.locator('.markdown-body'))
    .toHaveText('普通历史协议正文')

  await expect(answer.locator('.answer-basis'))
    .toHaveCount(0)

  await expect(answer.locator('.notice'))
    .toHaveCount(0)
})

test('issue 132: suggestions require explicit confirmation', async ({ page }) => {
  const requests: Array<{
    message: string
    session_id?: string
  }> = []

  await page.route('**/api/chat/stream', route => {
    const body = route.request().postDataJSON()
    requests.push(body)

    const first = requests.length === 1

    return fulfillChat(route, {
      session_id: sessionId,
      reply: first
        ? '我可以帮助你了解科研方向。'
        : '这是后续介绍。',
      references: [],
      no_relevant_info: false,
      answer_basis: 'general' as AnswerBasis,
      suggested_replies: first
        ? ['介绍科研方向', '帮我写邮件']
        : [],
    })
  })

  await page.goto('/')
  await sendMessage(page, '你是谁')

  const first = page.locator('.turn.assistant').first()

  await expect(first.getByRole('radio'))
    .toHaveCount(2)

  const confirm = first.getByRole('button', {
    name: '确定',
    exact: true,
  })

  await expect(confirm).toBeDisabled()

  await first.getByRole('radio', {
    name: '介绍科研方向',
  }).check()

  expect(requests).toHaveLength(1)

  await expect(page.locator('.turn.user'))
    .toHaveCount(1)

  await first.getByRole('radio', {
    name: '帮我写邮件',
  }).check()

  await expect(first.getByRole('radio', {
    name: '介绍科研方向',
  })).not.toBeChecked()

  expect(requests).toHaveLength(1)

  await confirm.click()

  await expect(page.locator('.turn.user'))
    .toHaveCount(2)

  await expect(page.locator('.turn.user').last())
    .toContainText('帮我写邮件')

  await expect(page.locator('.turn.assistant').last())
    .toContainText('这是后续介绍。')

  expect(requests).toEqual([
    { message: '你是谁' },
    { message: '帮我写邮件', session_id: sessionId },
  ])

  await expect(confirm).toBeDisabled()
})

test('issue 132: confirmed suggestions are disabled during generation and can be retried', async ({ page }) => {
  const requests: Array<{
    message: string
    session_id?: string
  }> = []

  let release!: () => void

  const gate = new Promise<void>(resolve => {
    release = resolve
  })

  const errorMessage =
    '暂时无法理解你的问题，请换个说法或重试'

  await page.route('**/api/chat/stream', async route => {
    requests.push(route.request().postDataJSON())

    if (requests.length === 1) {
      return fulfillChat(route, {
        session_id: sessionId,
        reply: '你可以继续了解科研方向。',
        references: [],
        answer_basis: 'general',
        no_relevant_info: false,
        suggested_replies: ['继续介绍', '换个方向'],
      })
    }

    if (requests.length === 2) {
      await gate

      return route.fulfill({
        status: 503,
        json: {
          code: 503,
          message: errorMessage,
          data: {},
        },
      })
    }

    return fulfillChat(route, {
      session_id: sessionId,
      reply: '重试成功，下面继续介绍科研方向。',
      references: [],
      answer_basis: 'general',
      no_relevant_info: false,
    })
  })

  try {
    await page.goto('/')
    await sendMessage(page, '你能做什么')

    const first = page.locator('.turn.assistant').first()

    const option = first.getByRole('radio', {
      name: '继续介绍',
    })

    const confirm = first.getByRole('button', {
      name: '确定',
      exact: true,
    })

    await option.check()

    expect(requests).toHaveLength(1)

    await confirm.click()

    await expect.poll(() => requests.length).toBe(2)

    await expect(option).toBeDisabled()
    await expect(confirm).toBeDisabled()

    await expect(
      page.locator('.turn.assistant').last(),
    ).toHaveAttribute('aria-busy', 'true')

    await expect(page.locator('.turn.user'))
      .toHaveCount(2)
  } finally {
    release()
  }

  const failed = page.locator('.turn.assistant').last()

  await expect(failed.locator('.error'))
    .toHaveText(errorMessage)

  await expect(failed.locator('.retrieval-notice'))
    .toHaveCount(0)

  await expect(failed.locator('.legacy-fallback'))
    .toHaveCount(0)

  await expect(failed.locator('.reply-options'))
    .toHaveCount(0)

  await failed.getByRole('button', {
    name: '重试',
    exact: true,
  }).click()

  await expect(
    page.locator('.turn.assistant').last()
      .locator('.markdown-body'),
  ).toHaveText('重试成功，下面继续介绍科研方向。')

  expect(requests).toEqual([
    { message: '你能做什么' },
    { message: '继续介绍', session_id: sessionId },
    { message: '继续介绍', session_id: sessionId },
  ])

  await expect(page.locator('.turn.user'))
    .toHaveCount(2)

  await expect(page.locator('.turn.assistant'))
    .toHaveCount(2)
})

test('issue 132: forwards short inputs and corrections without frontend classification', async ({ page }) => {
  const requests: Array<{
    message: string
    session_id?: string
  }> = []

  const scenarios: Array<{
    input: string
    output: string
    basis: AnswerBasis
  }> = [
    {
      input: '推荐人工智能方向导师',
      output: '这是人工智能方向的测试推荐。',
      basis: 'knowledge_base',
    },
    {
      input: '。',
      output: '你想继续了解哪个方面？',
      basis: 'clarification',
    },
    {
      input: '？',
      output: '你是对研究方向还是联系方法有疑问？',
      basis: 'clarification',
    },
    {
      input: '好',
      output: '我们可以先明确研究兴趣。',
      basis: 'general',
    },
    {
      input: '还有呢',
      output: '这里是其他候选的测试资料。',
      basis: 'knowledge_base',
    },
    {
      input: '他呢',
      output: '你具体指的是哪一位导师？',
      basis: 'clarification',
    },
    {
      input: '……',
      output: '你可以告诉我还想了解什么。',
      basis: 'clarification',
    },
    {
      input: '改为地理信息科学，不要人工智能方向',
      output: '下面按新的方向查询测试资料。',
      basis: 'knowledge_base',
    },
  ]

  await page.route('**/api/chat/stream', route => {
    const body = route.request().postDataJSON()

    requests.push(body)

    const scenario = scenarios[requests.length - 1]!

    return fulfillChat(route, {
      session_id: sessionId,
      reply: scenario.output,
      answer_basis: scenario.basis,
      references: scenario.basis === 'knowledge_base'
        ? [reference]
        : [],
      no_relevant_info: false,
    })
  })

  await page.goto('/')

  for (let index = 0; index < scenarios.length; index++) {
    const scenario = scenarios[index]!

    await sendMessage(page, scenario.input)

    await expect(
      page.locator('.turn.assistant').last()
        .locator('.markdown-body'),
    ).toHaveText(scenario.output)

    await expect(
      page.locator('.turn.assistant').last(),
    ).toHaveAttribute('aria-busy', 'false')

    expect(requests[index]).toEqual({
      message: scenario.input,
      ...(index > 0 ? { session_id: sessionId } : {}),
    })

    await expect(page.locator('.turn.user'))
      .toHaveCount(index + 1)
  }

  expect(requests).toHaveLength(scenarios.length)
})

test('issue 132: punctuation in a new session remains a valid message', async ({ page }) => {
  const requests: unknown[] = []

  await page.route('**/api/chat/stream', route => {
    requests.push(route.request().postDataJSON())

    return fulfillChat(route, {
      session_id: sessionId,
      reply: '你好，你想了解什么？',
      references: [],
      answer_basis: 'clarification',
      no_relevant_info: false,
    })
  })

  await page.goto('/')
  await sendMessage(page, '。')

  await expect(
    page.locator('.turn.assistant').last()
      .locator('.markdown-body'),
  ).toHaveText('你好，你想了解什么？')

  expect(requests).toEqual([
    { message: '。' },
  ])
})

test('issue 132: restores optional reply metadata and confirms a suggestion in the original session', async ({ page }) => {
  await page.setViewportSize({
    width: 1280,
    height: 800,
  })

  const requests: unknown[] = []
  const created = '2026-12-07T01:00:00Z'
  const active = '2026-12-07T01:05:00Z'
  const expires = '2026-12-14T01:05:00Z'

  const historicalBody =
    '暂未找到相关资料。**你可以先明确研究方向。**'

  await page.route(
    /\/api\/chat\/sessions(?:\?.*)?$/,
    route => {
      const url = new URL(route.request().url())

      return route.fulfill({
        status: 200,
        json: {
          code: 0,
          message: 'ok',
          data: {
            items: [{
              session_id: sessionId,
              created_at: created,
              last_active_at: active,
              expires_at: expires,
              message_count: 4,
              title: '历史研究方向咨询',
              last_message: '历史回复摘要',
            }],
            total: 1,
            page: Number(
              url.searchParams.get('page') || 1,
            ),
            page_size: Number(
              url.searchParams.get('page_size') || 20,
            ),
          },
        },
      })
    },
  )

  await page.route(
    /\/api\/chat\/sessions\/[^/?]+(?:\?.*)?$/,
    route => route.fulfill({
      status: 200,
      json: {
        code: 0,
        message: 'ok',
        data: {
          session_id: sessionId,
          created_at: created,
          last_active_at: active,
          expires_at: expires,
          total: 4,
          page: 1,
          page_size: 100,
          items: [
            {
              id: 101,
              role: 'user',
              content: '介绍研究方向',
              citations: null,
              created_at: created,
            },
            {
              id: 102,
              role: 'assistant',
              content: '这是旧协议保存的完整正文。',
              citations: null,
              created_at: created,
            },
            {
              id: 103,
              role: 'user',
              content: '寻找相关导师',
              citations: null,
              created_at: active,
            },
            {
              id: 104,
              role: 'assistant',
              content: historicalBody,
              citations: [],
              answer_basis: 'clarification',
              no_relevant_info: true,
              suggested_replies: [
                '继续查询地理信息科学方向',
                '换个研究方向',
              ],
              created_at: active,
            },
          ],
        },
      },
    }),
  )

  await page.route('**/api/chat/stream', route => {
    requests.push(route.request().postDataJSON())

    const punctuation = requests.length === 1

    return fulfillChat(route, {
      session_id: sessionId,
      reply: punctuation
        ? '你想继续查询哪个方向？'
        : '这是续聊后的测试回复。',
      references: [],
      answer_basis: punctuation
        ? 'clarification'
        : 'general',
      no_relevant_info: false,
      suggested_replies: punctuation
        ? ['继续查询地理信息科学方向', '换个方向']
        : [],
    })
  })

  await page.goto('/')

  await page.locator('.history-item')
    .filter({ hasText: '历史回复摘要' })
    .click()

  await expect(page.locator('.thread .turn'))
    .toHaveCount(4)

  const old = page.locator('.turn.assistant').first()

  await expect(old.locator('.markdown-body'))
    .toHaveText('这是旧协议保存的完整正文。')

  await expect(old.locator('.answer-basis'))
    .toHaveCount(0)

  await expect(old.locator('.retrieval-notice'))
    .toHaveCount(0)

  const restored = page.locator('.turn.assistant').nth(1)

  await expect(restored.locator('.markdown-body'))
    .toHaveText('暂未找到相关资料。你可以先明确研究方向。')

  await expect(restored.locator('.markdown-body strong'))
    .toHaveText('你可以先明确研究方向。')

  await expect(restored.locator('.retrieval-notice'))
    .toHaveText('知识库未覆盖该问题')

  await expect(restored.getByRole('radio'))
    .toHaveCount(2)

  const oldOption = restored.getByRole('radio', {
    name: '换个研究方向',
  })

  await oldOption.check()

  expect(requests).toHaveLength(0)

  await sendMessage(page, '。')

  await expect(
    page.locator('.turn.assistant').last()
      .locator('.markdown-body'),
  ).toHaveText('你想继续查询哪个方向？')

  await expect(oldOption).toBeDisabled()
  await expect(oldOption).not.toBeChecked()

  const latest = page.locator('.turn.assistant').last()

  await latest.getByRole('radio', {
    name: '继续查询地理信息科学方向',
  }).check()

  expect(requests).toHaveLength(1)

  await latest.getByRole('button', {
    name: '确定',
    exact: true,
  }).click()

  await expect(
    page.locator('.turn.assistant').last()
      .locator('.markdown-body'),
  ).toHaveText('这是续聊后的测试回复。')

  expect(requests).toEqual([
    {
      message: '。',
      session_id: sessionId,
    },
    {
      message: '继续查询地理信息科学方向',
      session_id: sessionId,
    },
  ])

  await expect(page.locator('.thread .turn'))
    .toHaveCount(8)
})

test('issue 132: general and no-result answers link to the mentor library', async ({ page }) => {
  await page.route(
    /\/api\/mentors(?:\?.*)?$/,
    route => route.fulfill({
      status: 200,
      json: {
        code: 0,
        message: 'ok',
        data: {
          items: [],
          total: 0,
          page: 1,
          page_size: 20,
        },
      },
    }),
  )

  await page.route('**/api/chat/stream', route =>
    fulfillChat(route, {
      session_id: sessionId,
      reply: '暂未找到相关资料，可以浏览导师库。',
      references: [],
      answer_basis: 'general',
      no_relevant_info: true,
    }),
  )

  await page.goto('/')
  await sendMessage(page, '寻找相关导师')

  await page.locator('.turn.assistant')
    .last()
    .getByRole('link', {
      name: /去导师库看看/,
    })
    .click()

  await expect(page).toHaveURL(/\/mentors(?:[?#]|$)/)
})

for (const width of [320, 1280]) {
  test(
    `issue 132: responsive and keyboard-accessible suggestions at ${width}px`,
    async ({ page }, testInfo) => {
      await page.setViewportSize({
        width,
        height: 800,
      })

      const requests: unknown[] = []

      const longOption =
        '进一步了解地理信息科学与人工智能交叉研究方向，以及本科生参与科研需要准备的相关知识和技能'

      await page.route('**/api/chat/stream', route => {
        requests.push(route.request().postDataJSON())

        return fulfillChat(route, {
          session_id: sessionId,
          reply: requests.length === 1
            ? '以下是可继续了解的研究方向。'
            : '已确认选择。',
          references: [],
          answer_basis: 'general',
          no_relevant_info: false,
          suggested_replies: requests.length === 1
            ? [longOption, '换个方向']
            : [],
        })
      })

      await page.goto('/')
      await sendMessage(page, '你能做什么')

      const answer = page.locator('.turn.assistant').last()

      const option = answer.getByRole('radio', {
        name: longOption,
        exact: true,
      })

      const confirm = answer.getByRole('button', {
        name: '确定',
        exact: true,
      })

      await expect(option).toBeEnabled()

      await option.focus()
      await page.keyboard.press('Space')

      await expect(option).toBeChecked()
      expect(requests).toHaveLength(1)

      const dimensions = await answer.evaluate(element => {
        const options = element.querySelector('.reply-options')!
        const root = document.documentElement

        return {
          optionsWidth: options.clientWidth,
          optionsScrollWidth: options.scrollWidth,
          viewportWidth: root.clientWidth,
          pageWidth: root.scrollWidth,
        }
      })

      expect(dimensions.optionsScrollWidth)
        .toBeLessThanOrEqual(dimensions.optionsWidth + 1)

      expect(dimensions.pageWidth)
        .toBeLessThanOrEqual(dimensions.viewportWidth + 1)

      await page.screenshot({
        path: testInfo.outputPath(
          `issue132-suggestions-${width}.png`,
        ),
        animations: 'disabled',
      })

      await page.keyboard.press('Tab')
      await expect(page.locator('.turn.assistant').last().getByRole('button', { name: '清空选择', exact: true })).toBeFocused()
      await page.keyboard.press('Tab')
      await expect(confirm).toBeFocused()

      await page.keyboard.press('Enter')

      await expect(
        page.locator('.turn.assistant').last()
          .locator('.markdown-body'),
      ).toHaveText('已确认选择。')

      expect(requests).toEqual([
        { message: '你能做什么' },
        {
          message: longOption,
          session_id: sessionId,
        },
      ])
    },
  )
}
