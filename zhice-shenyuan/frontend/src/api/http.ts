import axios from 'axios'
import { ElMessage } from 'element-plus'

// JWT 令牌在 localStorage 中的存储键
export const TOKEN_KEY = 'zs_access_token'

const http = axios.create({
  baseURL: import.meta.env.VITE_API_BASE || '/api',
  timeout: 30000, // 30 secs
})

// 请求拦截器：自动附加 Bearer JWT 令牌
http.interceptors.request.use((config) => {
  const token = localStorage.getItem(TOKEN_KEY)
  if (token) {
    config.headers = config.headers || {}
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

// 响应拦截器
http.interceptors.response.use(
  (response) => response.data,
  (error) => {
    const status = error.response?.status
    const url: string = error.config?.url || ''
    // 401 未登录/令牌过期：清除本地令牌并跳转登录页（认证接口自身不跳转，避免循环）
    if (status === 401 && !url.startsWith('/auth/')) {
      localStorage.removeItem(TOKEN_KEY)
      // 动态引入 router，避免 http <-> router 循环依赖
      import('@/router').then(({ default: router }) => {
        const current = router.currentRoute.value
        if (current.path !== '/login') {
          router.replace({
            path: '/login',
            query: { redirect: current.fullPath },
          })
        }
      })
    }
    const msg =
      error.response?.data?.detail ||
      error.message ||
      '请求失败'
    ElMessage.error(typeof msg === 'string' ? msg : JSON.stringify(msg))
    return Promise.reject(error)
  },
)

export default http
