import { createRouter, createWebHistory } from 'vue-router'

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
      meta: { title: '工作台' },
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
      meta: { title: '工作台' },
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
  ],
})

router.afterEach((to) => {
  const title = (to.meta.title as string) || ''
  document.title = title ? `${title} - 智策深源` : '智策深源'
})

export default router
