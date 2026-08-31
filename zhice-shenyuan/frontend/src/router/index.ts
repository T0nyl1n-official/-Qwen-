import { createRouter, createWebHistory } from 'vue-router'
import { useAuthStore } from '@/stores/auth'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    {
      path: '/',
      name: 'home',
      component: () => import('@/views/Home.vue'),
      meta: { title: '首页' },
    },
    {
      path: '/workspace',
      name: 'workspace',
      component: () => import('@/views/Workspace.vue'),
      meta: { title: '专业模式' },
    },
    {
      path: '/quick',
      name: 'quick',
      component: () => import('@/views/QuickQA.vue'),
      meta: { title: '快速模式' },
    },
    {
      path: '/workspace/:taskId',
      name: 'workspace-task',
      component: () => import('@/views/Workspace.vue'),
      meta: { title: '专业模式' },
    },
    {
      path: '/report/:taskId',
      name: 'report',
      component: () => import('@/views/Report.vue'),
      meta: { title: '研究报告' },
    },
    {
      path: '/debate/:taskId',
      name: 'debate',
      component: () => import('@/views/Debate.vue'),
      meta: { title: 'Agent 辩论' },
    },
    {
      path: '/demo',
      name: 'demo',
      component: () => import('@/views/Demo.vue'),
      meta: { title: '演示模式' },
    },
    {
      path: '/login',
      name: 'login',
      component: () => import('@/views/Login.vue'),
      meta: { title: '登录 / 注册' },
    },
    {
      path: '/knowledge',
      name: 'knowledge',
      component: () => import('@/views/Knowledge.vue'),
      meta: { title: '知识库管理', requiresAuth: true, requiresAdmin: true },
    },
  ],
})

// 全局前置守卫：所有功能页面（除登录页外）未登录一律强制跳转登录页
router.beforeEach(async (to) => {
  // 登录页本身不拦截
  if (to.path === '/login') return true

  const auth = useAuthStore()
  // 未登录：强制跳转登录页（记录来源，登录后回跳）
  if (!auth.isLoggedIn) {
    return { path: '/login', query: { redirect: to.fullPath } }
  }
  // 有令牌但本地无用户信息时，先从后端拉取（令牌过期会由拦截器跳转登录）
  if (!auth.user) {
    await auth.loadMe()
    if (!auth.isLoggedIn) {
      return { path: '/login', query: { redirect: to.fullPath } }
    }
  }
  // 管理员专属页面：非管理员拦截回首页
  if (to.meta.requiresAdmin && auth.user?.role !== 'admin') {
    return { path: '/' }
  }
  return true
})

router.afterEach((to) => {
  const title = (to.meta.title as string) || ''
  document.title = title ? `${title} - 智策深源` : '智策深源'
})

export default router
