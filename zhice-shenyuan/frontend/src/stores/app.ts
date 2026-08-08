import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import type { ProjectOut, SystemMeta } from '@/types/api'
import { getSystemMeta, getHealth, listProjects, getDefaultProject } from '@/api'
import type { HealthOut } from '@/api'

// 演示用户 ID（启动时由后端 bootstrap 创建）
const DEMO_USER_ID_KEY = 'zs_demo_user_id'

export const useAppStore = defineStore('app', () => {
  const meta = ref<SystemMeta | null>(null)
  const currentProject = ref<ProjectOut | null>(null)
  const loading = ref(false)
  // 系统健康状态（包含 use_mock_llm 模式开关）
  const health = ref<HealthOut | null>(null)

  // 是否为 Mock 模式
  const isMockMode = computed(() => health.value?.use_mock_llm ?? false)

  async function loadMeta() {
    if (meta.value) return meta.value
    try {
      meta.value = await getSystemMeta()
    } catch (e) {
      console.error('加载系统元信息失败:', e)
    }
    return meta.value
  }

  // 加载健康状态（用于判断真实/Mock 模式）
  async function loadHealth() {
    try {
      health.value = await getHealth()
    } catch (e) {
      console.error('加载健康状态失败:', e)
    }
    return health.value
  }

  async function loadDefaultProject() {
    loading.value = true
    try {
      const userId = localStorage.getItem(DEMO_USER_ID_KEY) || 'demo'
      const res = await getDefaultProject(userId)
      // 获取完整项目信息
      const projects = await listProjects(userId)
      const found = projects.find((p) => p.id === res.project_id)
      if (found) {
        currentProject.value = found
      }
      return res.project_id
    } catch (e) {
      console.error('加载默认项目失败:', e)
      return null
    } finally {
      loading.value = false
    }
  }

  function setProject(project: ProjectOut) {
    currentProject.value = project
  }

  return {
    meta,
    currentProject,
    loading,
    health,
    isMockMode,
    loadMeta,
    loadHealth,
    loadDefaultProject,
    setProject,
  }
})
