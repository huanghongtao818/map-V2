/**
 * Token 认证 - 前端单元测试
 *
 * 测试 axios 拦截器与 user store 的 Token 认证逻辑：
 * - 请求拦截器：localStorage 有 token 时加 Authorization 头
 * - 请求拦截器：无 token 时不动 Authorization
 * - 响应拦截器：401 时清 localStorage.token
 * - userStore.login：把后端返回的真实 token 存入 localStorage
 * - userStore.logout：清掉 localStorage token
 */
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { setActivePinia, createPinia } from 'pinia'

// Mock @/api/user（store 调用层），保留 @/api (axios 实例 + 拦截器) 真实
// 用 vi.hoisted 让 mock 对象在 vi.mock 工厂里可用（vi.mock 被提升到顶部）
const { mockUserApi } = vi.hoisted(() => ({
  mockUserApi: {
    login: vi.fn(),
    logout: vi.fn(),
    getCurrentUser: vi.fn(),
    updateProfile: vi.fn(),
    changePassword: vi.fn()
  }
}))
vi.mock('@/api/user', () => ({
  userApi: mockUserApi
}))

import api from '@/api'
import { useUserStore } from '@/stores/user'

describe('Token 认证', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    localStorage.clear()
    vi.clearAllMocks()
  })

  describe('请求拦截器', () => {
    it('test_request_interceptor_adds_authorization_header', async () => {
      localStorage.setItem('token', 'abc123realtoken')
      const config = { headers: {} as any }
      const handler = (api as any).interceptors.request.handlers[0]
      const result = await handler.fulfilled(config)
      expect(result.headers['Authorization']).toBe('Token abc123realtoken')
    })

    it('test_no_token_no_authorization_header', async () => {
      // 不设置 token
      const config = { headers: {} as any }
      const handler = (api as any).interceptors.request.handlers[0]
      const result = await handler.fulfilled(config)
      expect(result.headers['Authorization']).toBeUndefined()
    })
  })

  describe('响应拦截器 401 处理', () => {
    it('test_response_401_clears_token', async () => {
      localStorage.setItem('token', 'oldtoken')
      const handler = (api as any).interceptors.response.handlers[0]
      const error = { response: { status: 401, data: { error: '未授权' } } }
      await expect(handler.rejected(error)).rejects.toBeTruthy()
      expect(localStorage.getItem('token')).toBeNull()
    })
  })

  describe('userStore 初始化清理无效 token', () => {
    it('test_init_clears_session_auth_placeholder', async () => {
      localStorage.setItem('token', 'session_auth')
      // 触发 store 重新初始化（pinia 单例，需要重置）
      const { useUserStore } = await import('/src/stores/user.ts?t=' + Date.now())
      const { createPinia, setActivePinia } = await import('pinia')
      setActivePinia(createPinia())
      const store = useUserStore()

      // localStorage 应被清，store.token 应为 null
      expect(localStorage.getItem('token')).toBeNull()
      expect(store.token).toBeNull()
    })

    it('test_init_keeps_valid_40char_token', async () => {
      const validToken = 'a'.repeat(40)
      localStorage.setItem('token', validToken)
      const { useUserStore } = await import('/src/stores/user.ts?t=' + Date.now() + '2')
      const { createPinia, setActivePinia } = await import('pinia')
      setActivePinia(createPinia())
      const store = useUserStore()

      expect(localStorage.getItem('token')).toBe(validToken)
      expect(store.token).toBe(validToken)
    })
  })

  describe('userStore.login', () => {
    it('test_store_login_stores_real_token', async () => {
      const realToken = 'a'.repeat(40)  // 40 位真实 token
      mockUserApi.login.mockResolvedValue({
        data: {
          token: realToken,
          user: { id: 1, username: 'u', email: 'e@e.com', created_at: '2024-01-01' }
        }
      })

      const store = useUserStore()
      await store.login({
        username: 'u',
        password: 'p',
        captcha_key: 'k',
        captcha_value: 'v'
      } as any)

      expect(localStorage.getItem('token')).toBe(realToken)
      expect(store.token).toBe(realToken)
      expect(store.currentUser?.username).toBe('u')
    })

    it('test_store_logout_clears_token', async () => {
      localStorage.setItem('token', 'xxx')
      mockUserApi.logout.mockResolvedValue({ message: '退出成功' })

      const store = useUserStore()
      await store.logout()

      expect(localStorage.getItem('token')).toBeNull()
      expect(store.token).toBeNull()
      expect(store.currentUser).toBeNull()
    })
  })
})
