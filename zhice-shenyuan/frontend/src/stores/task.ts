import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import type {
  TaskOut,
  AgentRunOut,
  TaskEvent,
  EvidenceOut,
  HypothesisOut,
  ReportOut,
  FileOut,
} from '@/types/api'
import {
  createTask,
  getTask,
  listTasks,
  listAgentRuns,
  listEvidence,
  listHypotheses,
  getReport,
  listFiles,
  uploadFile,
  cancelTask,
  listTaskEvents,
} from '@/api'
import { SSEClient } from '@/utils/sse'
import { AGENT_LABELS } from '@/types/api'

export const useTaskStore = defineStore('task', () => {
  // 当前任务
  const currentTask = ref<TaskOut | null>(null)
  // 已上传文件
  const files = ref<FileOut[]>([])
  // Agent 运行记录
  const agentRuns = ref<AgentRunOut[]>([])
  // 实时事件流
  const events = ref<TaskEvent[]>([])
  // 证据链
  const evidence = ref<EvidenceOut[]>([])
  // 假设列表
  const hypotheses = ref<HypothesisOut[]>([])
  // 报告
  const report = ref<ReportOut | null>(null)
  // SSE 客户端
  const sseClient = ref<SSEClient | null>(null)
  // 任务配置
  const researchQuestion = ref('')
  const direction = ref('甜点区预测')
  const taskTitle = ref('')
  // 历史任务列表
  const taskList = ref<TaskOut[]>([])

  const isRunning = computed(
    () => currentTask.value?.status === 'running',
  )

  const latestHypothesis = computed(() =>
    hypotheses.value.find((h) => h.is_latest) || hypotheses.value[0] || null,
  )

  // 启动任务
  async function startTask(projectId: string) {
    if (!researchQuestion.value.trim()) {
      throw new Error('请输入研究问题')
    }
    const task = await createTask({
      project_id: projectId,
      title: taskTitle.value || `研究任务 ${new Date().toLocaleString()}`,
      research_question: researchQuestion.value,
      direction: direction.value,
    })
    currentTask.value = task
    events.value = []
    agentRuns.value = []
    evidence.value = []
    hypotheses.value = []
    report.value = null
    // 将新任务插入列表头部
    taskList.value.unshift(task)

    // 启动 SSE 监听
    connectSSE(task.id)
    return task
  }

  // 加载历史任务列表
  async function refreshTaskList(projectId: string) {
    try {
      taskList.value = await listTasks({ project_id: projectId, limit: 50 })
    } catch (e) {
      console.error('加载任务列表失败:', e)
      taskList.value = []
    }
  }

  // 连接 SSE
  function connectSSE(taskId: string) {
    // 关闭旧连接
    if (sseClient.value) {
      sseClient.value.close()
    }
    sseClient.value = new SSEClient(taskId)
    sseClient.value.on('*', (event) => {
      events.value.push(event)
      // 滚动到最新
      if (events.value.length > 200) {
        events.value = events.value.slice(-200)
      }
    })
    sseClient.value.on('task_start', (event) => {
      // 任务启动：立即更新当前任务状态为 running
      if (currentTask.value && currentTask.value.id === event.task_id) {
        currentTask.value.status = 'running'
        if (event.timestamp) {
          currentTask.value.started_at = event.timestamp
        }
        // 同步更新历史列表中的状态
        const idx = taskList.value.findIndex((t) => t.id === event.task_id)
        if (idx >= 0) {
          taskList.value[idx].status = 'running'
        }
      }
    })
    // SSE 重连后：重新加载历史事件避免遗漏
    sseClient.value.on('reconnect', async () => {
      try {
        const evts = await listTaskEvents(taskId)
        if (evts.length > 0) {
          // 仅追加不在本地的事件（按 id 去重）
          const localIds = new Set(events.value.map((e) => e.id))
          const fresh = evts.filter((e) => !localIds.has(e.id))
          if (fresh.length > 0) {
            events.value.push(...fresh)
            if (events.value.length > 200) {
              events.value = events.value.slice(-200)
            }
          }
        }
      } catch (e) {
        console.warn('SSE 重连后加载历史事件失败:', e)
      }
    })
    sseClient.value.on('agent_start', (event) => {
      // 添加到 agent 运行列表
      if (event.agent_type) {
        agentRuns.value.push({
          id: event.agent_run_id || '',
          task_id: taskId,
          agent_type: event.agent_type,
          status: 'running',
          input_summary: null,
          output_summary: null,
          output_json: null,
          token_usage: null,
          error_message: null,
          started_at: new Date().toISOString(),
          finished_at: null,
        })
      }
    })
    sseClient.value.on('agent_end', (event) => {
      // 更新 agent 状态
      const idx = agentRuns.value.findIndex(
        (a) => a.id === event.agent_run_id || a.agent_type === event.agent_type,
      )
      if (idx >= 0) {
        agentRuns.value[idx].status = event.status as any
        agentRuns.value[idx].output_summary = event.message
        agentRuns.value[idx].finished_at = new Date().toISOString()
      }
    })
    sseClient.value.on('task_end', async (event) => {
      // 任务结束，拉取最终结果并刷新历史列表
      await refreshTaskResult(taskId)
      if (currentTask.value?.project_id) {
        await refreshTaskList(currentTask.value.project_id)
      }
      // 任务已结束，关闭 SSE 连接避免 3s 循环重连
      sseClient.value?.close()
    })
    sseClient.value.connect()
  }

  // 刷新任务结果
  async function refreshTaskResult(taskId: string) {
    try {
      const [task, runs, evi, hyps, evts] = await Promise.all([
        getTask(taskId),
        listAgentRuns(taskId),
        listEvidence(taskId),
        listHypotheses(taskId),
        listTaskEvents(taskId),
      ])
      currentTask.value = task
      agentRuns.value = runs
      evidence.value = evi
      hypotheses.value = hyps
      // 填充历史事件（仅当 SSE 未推送实时事件时才覆盖，避免覆盖正在累积的事件）
      if (evts.length > 0 && events.value.length === 0) {
        events.value = evts
      }
      // 拉取报告
      try {
        report.value = await getReport(taskId)
      } catch {
        report.value = null
      }
    } catch (e) {
      console.error('刷新任务结果失败:', e)
    }
  }

  // 加载历史任务
  async function loadTask(taskId: string) {
    const task = await getTask(taskId)
    currentTask.value = task
    researchQuestion.value = task.research_question
    direction.value = task.direction
    taskTitle.value = task.title
    // 清空事件，便于 refreshTaskResult 填充历史事件
    events.value = []
    await refreshTaskResult(taskId)
    // 如果任务还在运行，连接 SSE
    if (task.status === 'running' || task.status === 'pending') {
      connectSSE(taskId)
    }
  }

  // 文件上传
  async function uploadFiles(projectId: string, fileList: File[]) {
    for (const f of fileList) {
      await uploadFile(projectId, f)
    }
    await refreshFiles(projectId)
  }

  async function refreshFiles(projectId: string) {
    files.value = await listFiles(projectId)
  }

  // 取消任务
  async function cancelCurrentTask() {
    if (currentTask.value) {
      const projectId = currentTask.value.project_id
      await cancelTask(currentTask.value.id)
      sseClient.value?.close()
      await refreshTaskResult(currentTask.value.id)
      // 同步刷新任务列表中的状态
      const idx = taskList.value.findIndex((t) => t.id === currentTask.value!.id)
      if (idx >= 0) {
        taskList.value[idx].status = 'cancelled'
      }
      // 整表刷新，确保与后端一致
      await refreshTaskList(projectId)
    }
  }

  // 断开 SSE
  function disconnectSSE() {
    if (sseClient.value) {
      sseClient.value.close()
      sseClient.value = null
    }
  }

  return {
    currentTask,
    files,
    agentRuns,
    events,
    evidence,
    hypotheses,
    report,
    researchQuestion,
    direction,
    taskTitle,
    taskList,
    isRunning,
    latestHypothesis,
    startTask,
    refreshTaskList,
    loadTask,
    refreshTaskResult,
    uploadFiles,
    refreshFiles,
    cancelCurrentTask,
    connectSSE,
    disconnectSSE,
  }
})
