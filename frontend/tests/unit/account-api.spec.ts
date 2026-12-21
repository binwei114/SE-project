import { beforeEach, describe, expect, it, vi } from 'vitest'

vi.mock('../../src/auth/protectedRequest', () => ({
  protectedRequest: vi.fn(),
}))

import { protectedRequest } from '../../src/auth/protectedRequest'
import { updateDisplayName } from '../../src/api/account'

const requestMock = vi.mocked(protectedRequest)

const user = {
  id: 'user-1',
  email: 'student@stu.pku.edu.cn',
  display_name: '张三',
}

describe('#147 account display name API', () => {
  beforeEach(() => {
    requestMock.mockReset()
  })

  it('sends only display_name through the protected PATCH endpoint', async () => {
    const controller = new AbortController()
    requestMock.mockResolvedValueOnce(user)

    await expect(updateDisplayName('张三', controller.signal)).resolves.toEqual(user)
    expect(requestMock).toHaveBeenCalledWith('/api/me', {
      method: 'PATCH',
      body: JSON.stringify({ display_name: '张三' }),
      signal: controller.signal,
    })
  })

  it('rejects a response whose user shape is invalid', async () => {
    requestMock.mockResolvedValueOnce({
      id: '',
      email: 'student@stu.pku.edu.cn',
      display_name: '张三',
    })

    await expect(updateDisplayName('张三')).rejects.toMatchObject({
      kind: 'protocol',
      message: '显示名接口返回格式不符合约定',
    })
  })

  it('passes through a protected 401 without swallowing it', async () => {
    const error = Object.assign(new Error('登录已失效，请重新登录'), { status: 401 })
    requestMock.mockRejectedValueOnce(error)

    await expect(updateDisplayName('张三')).rejects.toBe(error)
  })
})
