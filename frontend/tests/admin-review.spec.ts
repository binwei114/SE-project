import { expect, test, type Page, type Route } from '@playwright/test'

interface MockUser {
  id: string
  email: string
  display_name: string
}

const ADMIN_USER: MockUser = {
  id: 'admin-uuid-1',
  email: 'reviewer@pku.edu.cn',
  display_name: '审核员',
}

const OTHER_USER_KEY = 'user:submitter-uuid-2'
const SELF_USER_KEY = `user:${ADMIN_USER.id}`

function makeMentor(id: number, overrides: Record<string, unknown> = {}) {
  return {
    id,
    name: `导师${id}`,
    title: '副教授',
    college: '信息科学技术学院',
    major: '计算机科学与技术',
    research_directions: ['人工智能'],
    topics: ['多智能体系统'],
    description: '客观研究简介与招生说明。',
    homepage_url: `https://example.edu.cn/mentor/${id}`,
    papers: [{ title: `代表论文 ${id}`, url: `https://example.edu.cn/paper/${id}` }],
    tags: ['系统', '大模型'],
    source_url: `https://cs.pku.edu.cn/faculty/${id}`,
    status: 'pending',
    embedding_status: 'not_applicable',
    created_by: OTHER_USER_KEY,
    created_at: '2026-11-25T08:00:00Z',
    updated_at: '2026-11-25T09:00:00Z',
    ...overrides,
  }
}

async function mockAuth(page: Page, user: MockUser | null) {
  let currentUser = user
  await page.route('**/api/auth/me', async (route) => {
    if (!currentUser) {
      await route.fulfill({
        status: 401,
        contentType: 'application/json',
        body: JSON.stringify({ code: 401, message: '未登录', data: {} }),
      })
      return
    }
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({
        code: 0,
        message: 'ok',
        data: { user: currentUser, expires_at: '2030-01-01T00:00:00Z' },
      }),
    })
  })
  await page.route('**/api/auth/logout', async (route) => {
    currentUser = null
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({ code: 0, message: 'ok', data: {} }),
    })
  })
  return {
    setUser(next: MockUser | null) {
      currentUser = next
    },
  }
}

function jsonOk(route: Route, data: unknown) {
  return route.fulfill({
    status: 200,
    contentType: 'application/json',
    body: JSON.stringify({ code: 0, message: 'ok', data }),
  })
}

function jsonError(route: Route, status: number, message: string, data: unknown = {}) {
  return route.fulfill({
    status,
    contentType: 'application/json',
    body: JSON.stringify({ code: status, message, data }),
  })
}

test('未登录访问 /admin/review 跳转登录并保留回跳地址', async ({ page }) => {
  await mockAuth(page, null)
  await page.goto('/admin/review')
  await expect(page).toHaveURL(/\/login\?returnTo=(?:\/|%2F)admin(?:\/|%2F)review$/)
})

test('凭证解锁覆盖 403 错误凭证与 503 服务不可用，有效凭证进入队列且不落 Web Storage', async ({ page }) => {
  await mockAuth(page, ADMIN_USER)
  let serverUnavailable = true

  await page.route('**/api/review/pending*', async (route) => {
    const token = route.request().headers()['x-admin-token']
    if (serverUnavailable) {
      await jsonError(route, 503, '审核服务暂时不可用')
      return
    }
    if (token !== 'valid-admin-token') {
      await jsonError(route, 403, '无审核权限')
      return
    }
    await jsonOk(route, {
      items: [makeMentor(14)],
      total: 1,
      page: 1,
      page_size: 20,
    })
  })

  await page.route('**/api/review/14', async (route) => {
    await jsonOk(route, {
      item: makeMentor(14),
      review_records: [
        {
          id: 1,
          mentor_id: 14,
          decision: 'submit',
          reason: '',
          reviewer: OTHER_USER_KEY,
          previous_status: null,
          new_status: 'pending',
          created_at: '2026-11-25T08:00:00Z',
        },
      ],
    })
  })

  await page.goto('/admin/review')
  await page.getByLabel('管理员凭证').fill('any-token')
  await page.getByRole('button', { name: '验证并进入审核后台' }).click()
  await expect(page.getByRole('alert')).toContainText('审核服务暂时不可用')

  serverUnavailable = false
  await page.getByLabel('管理员凭证').fill('wrong-token')
  await page.getByRole('button', { name: '验证并进入审核后台' }).click()
  await expect(page.getByRole('alert')).toContainText('无审核权限')

  await page.getByLabel('管理员凭证').fill('valid-admin-token')
  await page.getByRole('button', { name: '验证并进入审核后台' }).click()
  await expect(page.getByRole('heading', { name: /导师14/ })).toBeVisible()
  await expect(page.getByRole('link', { name: 'https://cs.pku.edu.cn/faculty/14' })).toBeVisible()
  await expect(page.getByText('提交审核', { exact: true })).toBeVisible()

  const storageDump = await page.evaluate(() => ({
    local: JSON.stringify(localStorage),
    session: JSON.stringify(sessionStorage),
  }))
  expect(storageDump.local).not.toContain('valid-admin-token')
  expect(storageDump.session).not.toContain('valid-admin-token')
})

test('本人提交条目标注禁用，且后端本人限制 403 不误清管理员凭证', async ({ page }) => {
  await mockAuth(page, ADMIN_USER)
  const selfItem = makeMentor(21, { name: '自提交导师', created_by: SELF_USER_KEY })
  // 模拟列表页故意漏掉 created_by 对比或后端返回本人限制 403 的场景
  const spoofedItem = makeMentor(22, { name: '边界校验导师', created_by: OTHER_USER_KEY })

  await page.route('**/api/review/pending*', async (route) => {
    await jsonOk(route, {
      items: [selfItem, spoofedItem],
      total: 2,
      page: 1,
      page_size: 20,
    })
  })

  await page.route('**/api/review/21', async (route) => {
    await jsonOk(route, { item: selfItem, review_records: [] })
  })
  await page.route('**/api/review/22', async (route) => {
    await jsonOk(route, { item: spoofedItem, review_records: [] })
  })
  await page.route('**/api/review/22/approve', async (route) => {
    await jsonError(route, 403, '不能审核本人提交的资料')
  })

  await page.goto('/admin/review')
  await page.getByLabel('管理员凭证').fill('valid-admin-token')
  await page.getByRole('button', { name: '验证并进入审核后台' }).click()

  await expect(page.getByText('不能审核本人提交的资料')).toBeVisible()
  await expect(page.getByRole('button', { name: '通过并发布' })).toBeDisabled()
  await expect(page.getByRole('button', { name: '驳回条目' })).toBeDisabled()

  await page.getByRole('button', { name: /边界校验导师/ }).click()
  await page.getByRole('button', { name: '通过并发布' }).click()
  await page.getByRole('button', { name: '确认通过' }).click()
  await expect(page.getByRole('alert')).toContainText('不能审核本人提交的资料')
  // 内存凭证未被误清，仍然留在后台队列界面
  await expect(page.getByRole('heading', { name: '待审队列' })).toBeVisible()
})

test('空理由拦截、409 状态/版本冲突刷新、通过（含索引失败警示）、驳回与锁定/退出清凭证', async ({ page }) => {
  await mockAuth(page, ADMIN_USER)

  let pendingItems = [
    makeMentor(31, { name: '张教授', updated_at: '2026-11-25T09:00:00Z' }),
    makeMentor(32, { name: '李教授', updated_at: '2026-11-25T09:00:00Z' }),
    makeMentor(33, { name: '王教授', updated_at: '2026-11-25T09:00:00Z' }),
  ]

  let detail31 = makeMentor(31, { name: '张教授', updated_at: '2026-11-25T09:00:00Z' })
  let detail32 = makeMentor(32, { name: '李教授', updated_at: '2026-11-25T09:00:00Z' })
  let detail33 = makeMentor(33, { name: '王教授', updated_at: '2026-11-25T09:00:00Z' })
  let records31: Record<string, unknown>[] = []
  let records32: Record<string, unknown>[] = []
  let records33: Record<string, unknown>[] = []
  let rejectRequestsOn31 = 0
  let conflictTriggered = false
  let lastApproveBody: Record<string, unknown> | null = null

  await page.route('**/api/review/pending*', async (route) => {
    await jsonOk(route, {
      items: pendingItems,
      total: pendingItems.length,
      page: 1,
      page_size: 20,
    })
  })

  await page.route('**/api/review/31', async (route) => {
    await jsonOk(route, { item: detail31, review_records: records31 })
  })
  await page.route('**/api/review/32', async (route) => {
    await jsonOk(route, { item: detail32, review_records: records32 })
  })
  await page.route('**/api/review/33', async (route) => {
    await jsonOk(route, { item: detail33, review_records: records33 })
  })

  await page.route('**/api/review/31/reject', async (route) => {
    rejectRequestsOn31 += 1
    const body = route.request().postDataJSON() as { reason: string; expected_updated_at?: string }
    expect(body.expected_updated_at).toBe('2026-11-25T09:00:00Z')
    detail31 = { ...detail31, status: 'rejected' }
    records31 = [
      {
        id: 101,
        mentor_id: 31,
        decision: 'reject',
        reason: body.reason,
        reviewer: SELF_USER_KEY,
        previous_status: 'pending',
        new_status: 'rejected',
        created_at: '2026-11-25T10:00:00Z',
      },
    ]
    pendingItems = pendingItems.filter((item) => item.id !== 31)
    await jsonOk(route, { id: 31, status: 'rejected', reason: body.reason })
  })

  await page.route('**/api/review/32/approve', async (route) => {
    lastApproveBody = route.request().postDataJSON() as Record<string, unknown>
    if (!conflictTriggered) {
      conflictTriggered = true
      detail32 = {
        ...detail32,
        description: '重提更新后的客观简介',
        updated_at: '2026-11-25T10:30:00Z',
      }
      await jsonError(route, 409, '条目版本或状态已变更', { status: 'pending' })
      return
    }
    detail32 = { ...detail32, status: 'approved', embedding_status: 'failed' }
    records32 = [
      {
        id: 102,
        mentor_id: 32,
        decision: 'approve',
        reason: '',
        reviewer: SELF_USER_KEY,
        previous_status: 'pending',
        new_status: 'approved',
        created_at: '2026-11-25T10:35:00Z',
      },
    ]
    pendingItems = pendingItems.filter((item) => item.id !== 32)
    await jsonOk(route, { id: 32, status: 'approved', embedding_status: 'failed' })
  })

  await page.route('**/api/review/33/approve', async (route) => {
    detail33 = { ...detail33, status: 'approved', embedding_status: 'ready' }
    pendingItems = pendingItems.filter((item) => item.id !== 33)
    await jsonOk(route, { id: 33, status: 'approved', embedding_status: 'ready' })
  })

  await page.goto('/admin/review')
  await page.getByLabel('管理员凭证').fill('valid-admin-token')
  await page.getByRole('button', { name: '验证并进入审核后台' }).click()

  // 1) 空理由前端直接拦截，不发请求
  await page.getByLabel(/驳回理由/).fill('   ')
  await page.getByRole('button', { name: '驳回条目' }).click()
  await expect(page.getByRole('alert')).toContainText('请填写驳回理由')
  expect(rejectRequestsOn31).toBe(0)

  // 2) 合法理由驳回成功，详情保留驳回回执
  await page.getByLabel(/驳回理由/).fill('缺少官方师资页面链接')
  await page.getByRole('button', { name: '驳回条目' }).click()
  await expect(page.getByText('「张教授」已驳回。')).toBeVisible()
  await expect(page.getByText('驳回理由：缺少官方师资页面链接', { exact: true })).toBeVisible()
  await expect(page.getByText('理由：缺少官方师资页面链接', { exact: true })).toBeVisible()

  // 3) 409 冲突携带 expected_updated_at 并自动刷新最新详情；随后再次通过触发索引失败警示
  await page.getByRole('button', { name: /李教授/ }).click()
  await page.getByRole('button', { name: '通过并发布' }).click()
  await page.getByRole('button', { name: '确认通过' }).click()
  expect(lastApproveBody).toEqual({ expected_updated_at: '2026-11-25T09:00:00Z' })
  await expect(page.getByRole('alert')).toContainText('条目状态或版本已变更，已自动刷新')
  await expect(page.getByText('重提更新后的客观简介')).toBeVisible()

  await page.getByRole('button', { name: '通过并发布' }).click()
  await page.getByRole('button', { name: '确认通过' }).click()
  expect(lastApproveBody).toEqual({ expected_updated_at: '2026-11-25T10:30:00Z' })
  await expect(page.getByRole('alert')).toContainText('向量索引构建失败')

  // 4) 通过且索引就绪
  await page.getByRole('button', { name: /王教授/ }).click()
  await page.getByRole('button', { name: '通过并发布' }).click()
  await page.getByRole('button', { name: '确认通过' }).click()
  await expect(page.getByText('向量索引已就绪')).toBeVisible()

  // 5) 手动锁定立即清凭证并返回解锁页
  await page.getByRole('button', { name: '锁定凭证' }).click()
  await expect(page.getByLabel('管理员凭证')).toBeVisible()

  // 6) 重新解锁后点退出登录，凭证随登出清理并跳登录页
  await page.getByLabel('管理员凭证').fill('valid-admin-token')
  await page.getByRole('button', { name: '验证并进入审核后台' }).click()
  await expect(page.getByRole('heading', { name: '待审队列' })).toBeVisible()
  await page.getByRole('button', { name: '退出登录' }).click()
  await expect(page).toHaveURL(/\/login/)
})

test('409 后条目已被驳回时，冲突提示仍留在详情顶部', async ({ page }) => {
  await mockAuth(page, ADMIN_USER)
  let detail = makeMentor(41, { name: '冲突刷新导师' })
  let records: Record<string, unknown>[] = []
  let pending = [detail]

  await page.route('**/api/review/pending*', async (route) => {
    await jsonOk(route, { items: pending, total: pending.length, page: 1, page_size: 20 })
  })
  await page.route('**/api/review/41', async (route) => {
    await jsonOk(route, { item: detail, review_records: records })
  })
  await page.route('**/api/review/41/approve', async (route) => {
    detail = { ...detail, status: 'rejected', updated_at: '2026-11-25T11:00:00Z' }
    records = [
      {
        id: 201,
        mentor_id: 41,
        decision: 'reject',
        reason: '另一管理员已驳回',
        reviewer: OTHER_USER_KEY,
        previous_status: 'pending',
        new_status: 'rejected',
        created_at: '2026-11-25T10:59:00Z',
      },
    ]
    pending = []
    await jsonError(route, 409, '当前状态不允许此操作', { status: 'rejected' })
  })

  await page.goto('/admin/review')
  await page.getByLabel('管理员凭证').fill('valid-admin-token')
  await page.getByRole('button', { name: '验证并进入审核后台' }).click()
  await page.getByRole('button', { name: /冲突刷新导师/ }).click()
  await page.getByRole('button', { name: '通过并发布' }).click()
  await page.getByRole('button', { name: '确认通过' }).click()

  await expect(page.getByRole('alert')).toContainText('条目状态或版本已变更')
  await expect(page.getByText('已驳回', { exact: false }).first()).toBeVisible()
  await expect(page.getByText('另一管理员已驳回')).toBeVisible()
  await expect(page.getByRole('button', { name: '通过并发布' })).toHaveCount(0)
})
