// 用户配置文件类型
export interface UserProfile {
  id: number
  username: string
  email: string
  avatar?: string
  is_staff?: boolean
  created_at: string
  last_login?: string
}

// 登录请求数据类型
export interface LoginRequest {
  username: string
  password: string
}

// 注册请求数据类型
export interface RegisterRequest {
  username: string
  email: string
  password: string
  confirmPassword: string
}

// 更新用户资料请求数据类型
export interface UpdateProfileRequest {
  username?: string
  email?: string
  avatar?: File
  newPassword?: string
  confirmPassword?: string
}

// 用户统计信息类型
export interface UserStats {
  collection_count: number
  view_count: number
  comment_count: number
  average_rating: number
}

// 认证响应类型
export interface AuthResponse {
  token: string
  user: UserProfile
}

// 密码修改请求类型
export interface ChangePasswordRequest {
  oldPassword: string
  newPassword: string
  confirmPassword: string
}

// 密码重置请求类型
export interface ResetPasswordRequest {
  email: string
}

// 用户设置类型
export interface UserSettings {
  emailNotifications: boolean
  language: string
  theme: 'light' | 'dark'
  timezone: string
}
