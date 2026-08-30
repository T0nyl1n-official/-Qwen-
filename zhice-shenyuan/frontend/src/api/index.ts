import http from './http'
import type {
  FileOut,
  FileUploadOut,
  TaskCreateIn,
  TaskOut,
  AgentRunOut,
  TaskEvent,
  EvidenceOut,
  HypothesisOut,
  HypothesisScores,
  ReportOut,
  ProjectOut,
  FeedbackIn,
  FeedbackOut,
  SystemMeta,
  QuickSessionOut,
  QuickMessageOut,
  QuickChatOut,
  FollowupOut,
} from '@/types/api'

// ===== 系统 =====
export const getSystemMeta = () => http.get<any, SystemMeta>('/meta')

export interface HealthOut {
  status: string
  app: string
  version: string
  env: string
  use_mock_llm: boolean
}
export const getHealth = () => http.get<any, HealthOut>('/health')

// ===== 设置 =====
export interface SettingsOut {
  use_mock_llm: boolean
  qwen_model: string
  qwen_vl_model: string
  qwen_embed_model: string
  qwen_timeout: number
  qwen_max_retries: number
  dashscope_api_key_configured: boolean
}
export interface SettingsUpdate {
  use_mock_llm?: boolean
  qwen_model?: string
  qwen_timeout?: number
  qwen_max_retries?: number
  dashscope_api_key?: string
}
export interface SettingsUpdateResponse {
  detail: string
  settings: SettingsOut
}
export const getSettings = () => http.get<any, SettingsOut>('/settings')
export const updateSettings = (data: SettingsUpdate) =>
  http.put<any, SettingsUpdateResponse>('/settings', data)

// ===== 项目 =====
export const listProjects = (userId?: string) =>
  http.get<any, ProjectOut[]>('/projects', { params: { user_id: userId } })
export const createProject = (data: {
  user_id: string
  name: string
  description?: string
}) => http.post<any, ProjectOut>('/projects', data)
export const getDefaultProject = (userId: string) =>
  http.get<any, { project_id: string; name: string }>(
    `/projects/users/${userId}/default`,
  )

// ===== 文件 =====
export const uploadFile = (
  projectId: string,
  file: File,
): Promise<FileUploadOut> => {
  const form = new FormData()
  form.append('file', file)
  return http.post<any, FileUploadOut>(
    `/files/upload?project_id=${encodeURIComponent(projectId)}`,
    form,
    { headers: { 'Content-Type': 'multipart/form-data' } },
  )
}
export const listFiles = (projectId: string) =>
  http.get<any, FileOut[]>('/files', { params: { project_id: projectId } })
export const getFile = (fileId: string) =>
  http.get<any, FileOut>(`/files/${fileId}`)
export const getParsedResult = (fileId: string) =>
  http.get<any, any>(`/files/${fileId}/parsed`)
export const deleteFile = (fileId: string) =>
  http.delete<any, any>(`/files/${fileId}`)

// ===== 任务 =====
export const createTask = (data: TaskCreateIn) =>
  http.post<any, TaskOut>('/tasks', data)
export const listTasks = (params: {
  project_id?: string
  status?: string
  limit?: number
}) => http.get<any, TaskOut[]>('/tasks', { params })
export const getTask = (taskId: string) =>
  http.get<any, TaskOut>(`/tasks/${taskId}`)
export const listAgentRuns = (taskId: string) =>
  http.get<any, AgentRunOut[]>(`/tasks/${taskId}/agents`)
export const cancelTask = (taskId: string) =>
  http.post<any, any>(`/tasks/${taskId}/cancel`)
export const listTaskEvents = (taskId: string) =>
  http.get<any, TaskEvent[]>(`/tasks/${taskId}/events/history`)

// ===== 假设与证据 =====
export const listHypotheses = (taskId: string) =>
  http.get<any, HypothesisOut[]>(`/tasks/${taskId}/hypotheses`)
export const getLatestHypothesis = (taskId: string) =>
  http.get<any, HypothesisOut>(`/tasks/${taskId}/hypotheses/latest`)
export const getHypothesis = (taskId: string, hypothesisId: string) =>
  http.get<any, HypothesisOut>(
    `/tasks/${taskId}/hypotheses/${hypothesisId}`,
  )
export const scoreHypothesis = (taskId: string) =>
  http.post<any, HypothesisScores>(`/tasks/${taskId}/score`)
export const listEvidence = (taskId: string) =>
  http.get<any, EvidenceOut[]>(`/tasks/${taskId}/evidence`)

// ===== 报告 =====
export const getReport = (taskId: string) =>
  http.get<any, ReportOut>(`/tasks/${taskId}/report`)
export const exportReport = (
  taskId: string,
  format: 'markdown' | 'pdf' | 'json',
): Promise<Blob> =>
  http.get<any, Blob>(`/tasks/${taskId}/export`, {
    params: { format },
    responseType: 'blob',
  })

// ===== 反馈 =====
export const submitFeedback = (taskId: string, data: FeedbackIn) =>
  http.post<any, FeedbackOut>(`/tasks/${taskId}/feedback`, data)
export const listFeedbacks = (taskId: string) =>
  http.get<any, FeedbackOut[]>(`/tasks/${taskId}/feedbacks`)

// ===== 辩论 =====
export interface DebateMessage {
  id: number
  role: 'supporter' | 'opponent' | 'reviewer'
  round: number
  content: string
  timestamp: number
}
export interface DebateOut {
  task_id: string
  hypothesis_id: string | null
  hypothesis_version: number | null
  rounds: number
  messages: DebateMessage[]
  summary: string
}
export const getDebate = (taskId: string) =>
  http.get<any, DebateOut>(`/tasks/${taskId}/debate`)

// ===== 快速模式（类豆包问答） =====
export const createQuickSession = (title?: string) =>
  http.post<any, QuickSessionOut>('/quick/sessions', title ? { title } : null)
export const listQuickSessions = () =>
  http.get<any, QuickSessionOut[]>('/quick/sessions')
export const deleteQuickSession = (sessionId: string) =>
  http.delete<any, any>(`/quick/sessions/${sessionId}`)
export const listQuickMessages = (sessionId: string) =>
  http.get<any, QuickMessageOut[]>(`/quick/sessions/${sessionId}/messages`)
export const quickChat = (sessionId: string, question: string) =>
  http.post<any, QuickChatOut>('/quick/chat', { session_id: sessionId, question })

// ===== 专家模式任务追问 =====
export const submitFollowup = (taskId: string, question: string) =>
  http.post<any, FollowupOut>(`/tasks/${taskId}/followup`, { question })
export const listFollowups = (taskId: string) =>
  http.get<any, FollowupOut[]>(`/tasks/${taskId}/followups`)
