import api from './index'
import type { ApiResponse, MapCollection, MapViewHistory } from '../types/map'
import type {
  UserProfile,
  LoginRequest,
  RegisterRequest,
  UpdateProfileRequest,
  UserStats,
  AuthResponse
} from '../types/user'

interface LoginData extends LoginRequest {
  captcha_key: string
  captcha_value: string
  remember?: boolean
}

export const userApi = {
  // 获取验证码
  getCaptcha(): Promise<ApiResponse<{ hashkey: string; image_url: string }>> {
    return api.get('/api/auth/captcha/')
  },

  // 用户登录
  login(data: LoginData): Promise<ApiResponse<AuthResponse>> {
    return api.post('/api/auth/login/', data)
  },

  // 用户注册
  register(data: RegisterRequest): Promise<ApiResponse<AuthResponse>> {
    return api.post('/api/auth/register/', data)
  },

  // 退出登录
  logout(): Promise<ApiResponse<{ message: string }>> {
    return api.post('/api/auth/logout/')
  },

  // 获取当前用户信息
  getCurrentUser(): Promise<ApiResponse<UserProfile>> {
    return api.get('/api/auth/user/')
  },

  // 更新用户信息
  updateProfile(data: UpdateProfileRequest): Promise<ApiResponse<UserProfile>> {
    const formData = new FormData()
    Object.entries(data).forEach(([key, value]) => {
      if (value !== undefined) {
        formData.append(key, value)
      }
    })
    return api.patch('/api/auth/user/', formData, {
      headers: {
        'Content-Type': 'multipart/form-data'
      }
    })
  },

  // 修改密码
  changePassword(data: { oldPassword: string; newPassword: string }): Promise<ApiResponse<{ message: string }>> {
    return api.post('/api/auth/change-password/', data)
  },

  // 重置密码
  resetPassword(email: string): Promise<ApiResponse<{ message: string }>> {
    return api.post('/api/auth/reset-password/', { email })
  },

  // 获取用户收藏列表
  getCollections(page: number = 1): Promise<{ data: MapCollection[]; total: number; page: number; page_size: number }> {
    return api.get('/api/collections/', { params: { page } })
  },

  // 获取浏览历史
  getViewHistory(page: number = 1): Promise<{ data: MapViewHistory[]; total: number; page: number; page_size: number }> {
    return api.get('/api/history/', { params: { page } })
  },

  // 删除收藏
  removeCollection(collectionId: number): Promise<ApiResponse<{ status: string }>> {
    return api.delete(`/api/collections/${collectionId}/`)
  },

  // 清空浏览历史
  clearHistory(): Promise<ApiResponse<{ status: string; count: number }>> {
    return api.delete('/api/history/clear_all/')
  },

  // 检查邮箱是否已注册
  checkEmail(email: string): Promise<ApiResponse<{ exists: boolean }>> {
    return api.get('/api/auth/check-email/', { params: { email } })
  },

  // 检查用户名是否已存在
  checkUsername(username: string): Promise<ApiResponse<{ exists: boolean }>> {
    return api.get('/api/auth/check-username/', { params: { username } })
  },

  // 验证邮箱
  verifyEmail(token: string): Promise<ApiResponse<{ message: string }>> {
    return api.post('/api/auth/verify-email/', { token })
  },

  // 获取用户统计信息
  getUserStats(): Promise<ApiResponse<UserStats>> {
    return api.get('/api/user/stats/')
  }
}
