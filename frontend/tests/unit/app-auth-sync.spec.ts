
/**
 * @vitest-environment jsdom
 */

import {
  afterEach,
  beforeEach,
  expect,
  test,
  vi,
} from 'vitest'

import {
  createApp,
  defineComponent,
  h,
  nextTick,
  onUnmounted,
  ref,
  type App as VueApplication,
} from 'vue'

import App from '../../src/App.vue'

import type {
  startAuthSyncLifecycle,
} from '../../src/auth/authSyncLifecycle'

// ========================================
// 1. 模拟 App 使用的外部模块
// ========================================

const mocks = vi.hoisted(() => ({
  useRoute: vi.fn(),
  useRouter: vi.fn(),
  useAuth: vi.fn(),
  useAuthNavigation: vi.fn(),
  startLifecycle: vi.fn(),
}))

vi.mock('vue-router', () => ({
  useRoute: mocks.useRoute,
  useRouter: mocks.useRouter,
}))

vi.mock('../../src/auth/useAuth', () => ({
  useAuth: mocks.useAuth,
}))

vi.mock(
  '../../src/auth/useAuthNavigation',
  () => ({
    useAuthNavigation: mocks.useAuthNavigation,
  }),
)

vi.mock(
  '../../src/auth/authSyncLifecycle',
  () => ({
    startAuthSyncLifecycle:
      mocks.startLifecycle,
  }),
)

vi.mock('../../src/api/mode', () => ({
  isSampleMode: () => false,
}))

vi.mock(
  '../../src/components/ExploreSidebar.vue',
  () => ({
    default: {
      render: () => null,
    },
  }),
)

// ========================================
// 2. 测试状态
// ========================================

type LifecycleOptions = Parameters<
  typeof startAuthSyncLifecycle
>[0]

type TestAuthStatus =
  | 'initializing'
  | 'authenticated'
  | 'guest'
  | 'unavailable'
  | 'logout_pending'

let lifecycleOptions: LifecycleOptions

let cleanupLifecycle: ReturnType<typeof vi.fn>

let authStatus: ReturnType<
  typeof ref<TestAuthStatus>
>

let revalidate: ReturnType<typeof vi.fn>

let routeViewKey: ReturnType<typeof ref<string>>

let app: VueApplication<Element> | null = null

let container: HTMLDivElement | null = null

let protectedMounts = 0
let protectedUnmounts = 0

// ========================================
// 3. 模拟受保护页面
// ========================================

/**
 * 用一个带输入框的页面，模拟聊天草稿
 * 或导师资料提交表单。
 */
const ProtectedPage = defineComponent({
  name: 'ProtectedPage',

  setup() {
    protectedMounts += 1

    const draft = ref('')

    onUnmounted(() => {
      protectedUnmounts += 1
    })

    return () =>
      h('input', {
        id: 'protected-draft',
        value: draft.value,

        onInput: (event: Event) => {
          draft.value = (
            event.target as HTMLInputElement
          ).value
        },
      })
  },
})

// ========================================
// 4. 模拟 RouterLink 和 RouterView
// ========================================

const RouterLinkStub = defineComponent({
  name: 'RouterLink',

  props: ['to'],

  setup(_, { slots }) {
    return () =>
      h(
        'a',
        { href: '#' },
        slots.default?.(),
      )
  },
})

const RouterViewStub = defineComponent({
  name: 'RouterView',

  setup(_, { slots }) {
    return () =>
      slots.default?.({
        Component: ProtectedPage,
      })
  },
})

// ========================================
// 5. 每个测试开始前重置状态
// ========================================

beforeEach(() => {
  vi.clearAllMocks()

  protectedMounts = 0
  protectedUnmounts = 0

  cleanupLifecycle = vi.fn()

  authStatus = ref<TestAuthStatus>(
    'authenticated',
  )

  routeViewKey = ref('chat:1')

  revalidate = vi.fn(
    async () => {},
  )

  mocks.useRoute.mockReturnValue({
    name: 'chat',
    path: '/',
    fullPath: '/',
    query: {},
    meta: {
      requiresAuth: true,
    },
  })

  mocks.useRouter.mockReturnValue({
    replace: vi.fn(),
    push: vi.fn(),
  })

  mocks.useAuth.mockReturnValue({
    status: authStatus,

    user: ref({
      id: 'account-a',
      email: 'a@stu.pku.edu.cn',
      display_name: '账号 A',
    }),

    errorMessage: ref(''),

    revalidateAuth: revalidate,

    logoutAuth: vi.fn(
      async () => {},
    ),
  })

  mocks.useAuthNavigation.mockReturnValue({
    canRenderRoute: ref(true),
    routeViewKey,
  })

  mocks.startLifecycle.mockImplementation(
    (options: LifecycleOptions) => {
      lifecycleOptions = options

      return cleanupLifecycle
    },
  )
})

afterEach(() => {
  app?.unmount()
  app = null

  container?.remove()
  container = null

  vi.restoreAllMocks()
})

// ========================================
// 6. 挂载真正的 App.vue
// ========================================

function mountApp() {
  container = document.createElement('div')

  document.body.appendChild(container)

  app = createApp(App)

  app.component(
    'RouterLink',
    RouterLinkStub,
  )

  app.component(
    'RouterView',
    RouterViewStub,
  )

  app.mount(container)

  return container
}

// ========================================
// 测试 1：App 正确启动身份同步监听
// ========================================

test('App 挂载后只启动一套身份同步监听', async () => {
  mountApp()

  expect(
    mocks.startLifecycle,
  ).toHaveBeenCalledTimes(1)

  expect(
    typeof lifecycleOptions.revalidate,
  ).toBe('function')

  await lifecycleOptions.revalidate()

  expect(
    revalidate,
  ).toHaveBeenCalledTimes(1)

  expect(
    lifecycleOptions.isLogoutPending(),
  ).toBe(false)

  authStatus.value = 'logout_pending'

  expect(
    lifecycleOptions.isLogoutPending(),
  ).toBe(true)
})

// ========================================
// 测试 2：同账号验证不销毁页面草稿
// ========================================

test('重新确认同一账号期间保留页面实例与草稿', async () => {
  const root = mountApp()

  const input = root.querySelector(
    '#protected-draft',
  ) as HTMLInputElement

  expect(input).not.toBeNull()

  // 模拟用户正在填写的草稿
  input.value = '这是一段尚未提交的内容'

  input.dispatchEvent(
    new Event('input', {
      bubbles: true,
    }),
  )

  await nextTick()

  expect(protectedMounts).toBe(1)

  // 模拟其他标签页发来身份变化通知
  // App 开始重新确认身份
  lifecycleOptions.setChecking(true)

  await nextTick()

  expect(
    root.querySelector('main')?.classList.contains(
      'auth-sync-checking',
    ),
  ).toBe(true)

  expect(
    root.textContent,
  ).toContain('正在重新确认登录身份')

  // 模拟服务器确认仍是同一个账号
  lifecycleOptions.setChecking(false)

  await nextTick()

  const inputAfter = root.querySelector(
    '#protected-draft',
  ) as HTMLInputElement

  // 仍是原来的 DOM 节点
  expect(inputAfter).toBe(input)

  // 组件没有被卸载重建
  expect(protectedMounts).toBe(1)
  expect(protectedUnmounts).toBe(0)

  // 用户草稿仍在
  expect(inputAfter.value).toBe(
    '这是一段尚未提交的内容',
  )
})

// ========================================
// 测试 3：身份轮次变化允许重建页面
// ========================================

test('路由页面 key 改变时重建受保护组件', async () => {
  mountApp()

  expect(protectedMounts).toBe(1)
  expect(protectedUnmounts).toBe(0)

  // 模拟身份切换导致 routeViewKey 更新
  routeViewKey.value = 'chat:2'

  await nextTick()

  expect(protectedMounts).toBe(2)
  expect(protectedUnmounts).toBe(1)
})

// ========================================
// 测试 4：App 卸载时清理身份监听器
// ========================================

test('App 卸载时停止跨标签页身份监听', () => {
  mountApp()

  expect(
    mocks.startLifecycle,
  ).toHaveBeenCalledTimes(1)

  expect(
    cleanupLifecycle,
  ).not.toHaveBeenCalled()

  app?.unmount()
  app = null

  expect(
    cleanupLifecycle,
  ).toHaveBeenCalledTimes(1)
})

// ========================================
// 测试 5：临时 503 锁住页面并保留草稿
// ========================================

test('临时 503 时锁住页面，恢复后保留原有草稿', async () => {
  const root = mountApp()

  const input = root.querySelector(
    '#protected-draft',
  ) as HTMLInputElement

  expect(input).not.toBeNull()

  // 模拟用户已经填写但尚未提交的内容
  input.value = '尚未提交的导师资料草稿'

  input.dispatchEvent(
    new Event('input', {
      bubbles: true,
    }),
  )

  await nextTick()

  const originalInput = input

  expect(protectedMounts).toBe(1)
  expect(protectedUnmounts).toBe(0)

  // 模拟重新验证 /me 时服务器返回 503
  authStatus.value = 'unavailable'

  await nextTick()

  const main = root.querySelector('main')

  // 页面被锁住
  expect(
    main?.classList.contains('auth-sync-checking'),
  ).toBe(true)

  // 禁止用户操作页面
  expect(main?.hasAttribute('inert')).toBe(true)

  // 隐藏受保护页面的辅助技术内容
  expect(main?.getAttribute('aria-hidden')).toBe(
    'true',
  )

  // 出现身份异常提示
  expect(root.textContent).toContain(
    '身份服务暂时无法确认',
  )

  // 组件并未被销毁
  expect(protectedMounts).toBe(1)
  expect(protectedUnmounts).toBe(0)

  // 模拟服务器恢复，确认仍为原账号
  authStatus.value = 'authenticated'

  await nextTick()

  const restoredInput = root.querySelector(
    '#protected-draft',
  ) as HTMLInputElement

  // 恢复的必须是同一个 DOM 节点
  expect(restoredInput).toBe(originalInput)

  // 草稿不能消失
  expect(restoredInput.value).toBe(
    '尚未提交的导师资料草稿',
  )

  // 不能重新挂载业务组件
  expect(protectedMounts).toBe(1)
  expect(protectedUnmounts).toBe(0)

  // 身份恢复后解除交互锁定
  expect(
    root.querySelector('main')?.hasAttribute('inert'),
  ).toBe(false)
})

// ========================================
// 测试 6：503 后的手动重试按钮正常工作
// ========================================

test('身份服务异常时可以手动重新验证', async () => {
  const root = mountApp()

  let finishRequest!: () => void

  // 模拟一个尚未完成的 /me 请求
  revalidate.mockImplementationOnce(
    () =>
      new Promise<void>((resolve) => {
        finishRequest = resolve
      }),
  )

  // 进入临时身份异常状态
  authStatus.value = 'unavailable'

  await nextTick()

  const button = root.querySelector(
    '.auth-sync-notice button',
  ) as HTMLButtonElement

  expect(button).not.toBeNull()

  expect(button.textContent).toContain(
    '重新确认身份',
  )

  // 用户点击重试
  button.click()

  await nextTick()

  expect(revalidate).toHaveBeenCalledTimes(1)

  // 请求期间不能重复点击
  expect(button.disabled).toBe(true)

  // 模拟请求结束
  finishRequest()

  await vi.waitFor(() => {
    expect(button.disabled).toBe(false)
  })

  expect(revalidate).toHaveBeenCalledTimes(1)
})
