import axios from 'axios'
import { ElMessage } from 'element-plus'

const http = axios.create({
  baseURL: import.meta.env.VITE_API_BASE || '/api',
  timeout: 30000,
})

// 响应拦截器
http.interceptors.response.use(
  (response) => response.data,
  (error) => {
    const msg =
      error.response?.data?.detail ||
      error.message ||
      '请求失败'
    ElMessage.error(typeof msg === 'string' ? msg : JSON.stringify(msg))
    return Promise.reject(error)
  },
)

export default http
