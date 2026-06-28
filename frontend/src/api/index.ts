import axios from 'axios'
import type { AxiosError } from 'axios'

// 创建axios实例
const api = axios.create({
  // 使用相对路径，通过Vite代理转发请求
  baseURL: '',
  timeout: 15000,
  withCredentials: true,  // 允许跨域请求携带cookie
  headers: {
    'Content-Type': 'application/json',
    'Accept': 'application/json',
    'X-Requested-With': 'XMLHttpRequest'  // 添加CSRF头
  }
})

// 请求拦截器
api.interceptors.request.use(
  config => {
    // 注入 Token 认证头
    const token = localStorage.getItem('token')
    if (token) {
      config.headers['Authorization'] = `Token ${token}`
    }
    // 获取CSRF Token（session 路径备选认证用）
    const csrfToken = document.cookie.match(/csrftoken=([^;]+)/)?.[1]
    if (csrfToken) {
      config.headers['X-CSRFToken'] = csrfToken
    }
    console.log('[axios req]', config.method, config.url, 'token=', token ? token.slice(0, 8) + '...' : 'null')
    return config
  },
  error => {
    console.error('Request error:', error)
    return Promise.reject(error)
  }
)

// 响应拦截器
api.interceptors.response.use(
  response => {
    // 如果响应成功，直接返回数据
    return response.data
  },
  (error: AxiosError) => {
    // 处理错误响应
    console.error('Response error:', error)
    console.error('Error response data:', error.response?.data)  // 添加数据日志

    // 401 未授权：清 token，跳首页（避免刷新后用失效 token 反复跳登录）
    if (error.response?.status === 401) {
      console.warn('[axios 401]', error.config?.method, error.config?.url)
      localStorage.removeItem('token')
      // 仅当不在首页时跳转，避免循环
      if (window.location.pathname !== '/') {
        window.location.href = '/?redirect=' + encodeURIComponent(window.location.pathname)
      }
      return Promise.reject(error)
    }

    // 如果有响应且有错误信息，直接返回错误对象
    if (error.response?.data) {
      return Promise.reject(error)
    }

    // 如果没有响应，说明是网络错误
    if (!error.response) {
      const networkError = {
        response: {
          data: {
            error: '网络连接失败，请检查网络'
          }
        }
      }
      return Promise.reject(networkError)
    }

    // 其他错误情况
    const defaultError = {
      response: {
        data: {
          error: '服务器错误，请稍后重试'
        }
      }
    }
    return Promise.reject(defaultError)
  }
)

export default api
