import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import { userApi } from '../api/user'
import type { UserProfile, LoginRequest, RegisterRequest } from '../types/user'

interface LoginData extends LoginRequest {
  captcha_key: string
  captcha_value: string
  remember?: boolean
}

interface RegisterData extends RegisterRequest {
}

export const useUserStore = defineStore('user', () => {
  // 状态
  const currentUser = ref<UserProfile | null>(null)

  // 初始化 token：清理旧的无效 token（'session_auth' 占位符或非 40 位真实 token）
  // 旧版本登录会在 localStorage 里存 'session_auth' 字符串，新 Token 认证不认
  const rawToken = localStorage.getItem('token')
  if (rawToken && (rawToken === 'session_auth' || rawToken.length !== 40)) {
    console.warn('[auth] 检测到无效 token，已清理:', rawToken.slice(0, 20))
    localStorage.removeItem('token')
  }
  const token = ref<string | null>(localStorage.getItem('token'))
  const loading = ref(false)

  // 计算属性
  const isLoggedIn = computed(() => !!currentUser.value)
  const username = computed(() => currentUser.value?.username || '')
  const isStaff = computed(() => currentUser.value?.is_staff === true)
  const user = computed(() => currentUser.value)

  // 方法
  const setToken = (newToken: string | null) => {
    token.value = newToken
    if (newToken) {
      localStorage.setItem('token', newToken)
    } else {
      localStorage.removeItem('token')
    }
  }

  const setUser = (user: UserProfile | null) => {
    currentUser.value = user
  }

  const login = async (loginData: LoginData) => {
    loading.value = true
    try {
      const response = await userApi.login(loginData)
      setToken(response.data.token)
      setUser(response.data.user)
      return true
    } catch (error) {
      console.error('Login failed:', error)
      throw error
    } finally {
      loading.value = false
    }
  }

  const register = async (registerData: RegisterData) => {
    loading.value = true
    try {
      const response = await userApi.register(registerData)
      setToken(response.data.token)
      setUser(response.data.user)
      return true
    } catch (error) {
      console.error('Register failed:', error)
      throw error
    } finally {
      loading.value = false
    }
  }

  const logout = async () => {
    loading.value = true
    try {
      await userApi.logout()
    } catch (error) {
      console.error('Logout failed:', error)
    } finally {
      setToken(null)
      setUser(null)
      loading.value = false
    }
  }

  const fetchCurrentUser = async () => {
    if (!token.value) return

    loading.value = true
    try {
      const response = await userApi.getCurrentUser()
      // 后端返回 {user: {...}}，axios 拦截器已剥一层 .data
      setUser(response.user || (response as any).data?.user || null)
    } catch (error) {
      console.error('Failed to fetch current user:', error)
      // 401 由 axios 拦截器统一清 token；这里只清用户状态
      setUser(null)
    } finally {
      loading.value = false
    }
  }

  const updateProfile = async (data: {
    username?: string
    email?: string
    avatar?: File
  }) => {
    loading.value = true
    try {
      const response = await userApi.updateProfile(data)
      setUser(response.data)
      return true
    } catch (error) {
      console.error('Failed to update profile:', error)
      return false
    } finally {
      loading.value = false
    }
  }

  const changePassword = async (oldPassword: string, newPassword: string) => {
    loading.value = true
    try {
      await userApi.changePassword({ oldPassword, newPassword })
      return true
    } catch (error) {
      console.error('Failed to change password:', error)
      return false
    } finally {
      loading.value = false
    }
  }

  // 初始化：如果有token就获取用户信息
  if (token.value) {
    fetchCurrentUser()
  }

  return {
    // 状态
    currentUser,
    token,
    loading,
    
    // 计算属性
    isLoggedIn,
    username,
    isStaff,
    user,
    
    // 方法
    login,
    register,
    logout,
    fetchCurrentUser,
    updateProfile,
    changePassword,
    setUser,
    setToken
  }
})
