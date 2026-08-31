import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import type { UserOut, LoginIn, RegisterIn } from '@/types/api'
import { login as apiLogin, register as apiRegister, getMe } from '@/api'
import { TOKEN_KEY } from '@/api/http'

export const useAuthStore = defineStore('auth', () => {
  // JWT 令牌（持久化到 localStorage，刷新页面保持登录态）
  const token = ref<string>(localStorage.getItem(TOKEN_KEY) || '')
  // 当前登录用户信息
  const user = ref<UserOut | null>(null)

  const isLoggedIn = computed(() => !!token.value)
  // 管理员：可查看/修改知识库
  const isAdmin = computed(() => user.value?.role === 'admin')

  /** 登录：获取 JWT 并保存用户信息 */
  async function login(payload: LoginIn) {
    const res = await apiLogin(payload)
    token.value = res.access_token
    user.value = res.user
    localStorage.setItem(TOKEN_KEY, res.access_token)
    return res
  }

  /** 注册新用户（默认非管理员），注册成功即登录 */
  async function register(payload: RegisterIn) {
    const res = await apiRegister(payload)
    token.value = res.access_token
    user.value = res.user
    localStorage.setItem(TOKEN_KEY, res.access_token)
    return res
  }

  /** 刷新登录态：从后端拉取当前用户（页面刷新后调用） */
  async function loadMe(): Promise<UserOut | null> {
    if (!token.value) {
      user.value = null
      return null
    }
    try {
      user.value = await getMe()
    } catch {
      // 401 已由 http 拦截器统一处理跳转
      user.value = null
    }
    return user.value
  }

  /** 退出登录：清除本地令牌与用户信息 */
  function logout() {
    token.value = ''
    user.value = null
    localStorage.removeItem(TOKEN_KEY)
  }

  return {
    token,
    user,
    isLoggedIn,
    isAdmin,
    login,
    register,
    loadMe,
    logout,
  }
})
