// 与后端 schema 对齐的类型定义

export interface FileUploadOut {
  file_id: string
  filename: string
  file_type: string
  size: number
  mime_type: string | null
}

export interface FileOut {
  id: string
  project_id: string
  filename: string
  file_type: string
  size: number
  mime_type: string | null
  parsed: boolean
  parsed_path: string | null
  metadata_json: Record<string, unknown> | null
  created_at: string
}

export interface TaskCreateIn {
  project_id: string
  title: string
  research_question: string
  direction: string
  file_ids?: string[]
}

export interface TaskOut {
  id: string
  task_code: string | null
  project_id: string
  title: string
  research_question: string
  direction: string
  status: TaskStatus
  error_message: string | null
  started_at: string | null
  finished_at: string | null
  created_at: string
  updated_at: string
}

export type TaskStatus = 'pending' | 'running' | 'success' | 'failed' | 'cancelled'

export interface AgentRunOut {
  id: string
  task_id: string
  agent_type: string
  status: 'pending' | 'running' | 'success' | 'failed'
  input_summary: string | null
  output_summary: string | null
  output_json: Record<string, unknown> | null
  token_usage: number | null
  error_message: string | null
  started_at: string | null
  finished_at: string | null
}

export interface TaskEvent {
  // id 仅在从历史端点加载时存在；SSE 实时推送的事件无此字段
  id?: string
  event: string
  task_id: string
  agent_type: string | null
  agent_run_id: string | null
  status: string | null
  message: string | null
  payload: Record<string, unknown> | null
  timestamp: string
}

export interface EvidenceOut {
  id: string
  task_id: string
  file_id: string | null
  chunk_id: string | null
  evidence_type: string
  content: string
  source_title: string | null
  source_authors: string | null
  source_year: number | null
  source_doi: string | null
  source_page: number | null
  confidence: number | null
  created_at: string
}

export interface ReferenceItem {
  title: string
  authors: string[]
  year: number | null
  journal?: string | null
  doi?: string | null
  url?: string | null
  evidence_id?: string | null
}

export interface HypothesisScores {
  novelty: number
  verifiability: number
  evidence_strength: number
  application_potential: number
  overall: number
}

export interface HypothesisOut {
  id: string
  task_id: string
  title: string
  version: number
  is_latest: boolean
  // 比赛 12 个标准字段
  problem_statement: string
  rationale: string
  technical_details: string
  datasets: string
  source: string
  target: string
  paper_title: string
  paper_abstract: string
  methods: string
  experiments: string
  results: string
  references: ReferenceItem[]
  scores: HypothesisScores | null
  created_at: string
}

export interface ReportOut {
  id: string
  task_id: string
  hypothesis_id: string
  markdown_content: string
  full_json: Record<string, unknown>
  version: number
  created_at: string
}

export interface ProjectOut {
  id: string
  user_id: string
  name: string
  description: string | null
  created_at: string
}

export interface FeedbackIn {
  feedback_type: string
  user_comment?: string | null
}

export interface FeedbackOut {
  id: string
  task_id: string
  feedback_type: string
  user_comment: string | null
  new_hypothesis_id: string | null
  created_at: string
}

export interface SystemMeta {
  app_name: string
  version: string
  subtitle: string
  research_directions: string[]
  capabilities: Array<{ key: string; title: string; desc: string }>
  highlights: string[]
}

// Agent 类型映射（中文名）
export const AGENT_LABELS: Record<string, string> = {
  orchestrator: '总控 Agent',
  literature_mining: '文献挖掘 Agent',
  data_profiling: '数据分析 Agent',
  geo_expert: '地质专家 Agent',
  hypothesis_generator: '假设生成 Agent',
  critic: '批判审稿 Agent',
  experiment_designer: '实验设计 Agent',
  report_writer: '报告生成 Agent',
  human_feedback: '人在回路 Agent',
}

export const STATUS_LABELS: Record<string, string> = {
  pending: '待执行',
  running: '运行中',
  success: '成功',
  failed: '失败',
  cancelled: '已取消',
}

export const FEEDBACK_OPTIONS = [
  { value: '更偏地质机制', label: '更偏地质机制', icon: 'Histogram' },
  { value: '更偏工程验证', label: '更偏工程验证', icon: 'Tools' },
  { value: '提高创新性', label: '提高创新性', icon: 'Star' },
  { value: '补充参考文献', label: '补充参考文献', icon: 'Document' },
  { value: '重新设计实验', label: '重新设计实验', icon: 'Setting' },
]

// ===== 快速模式（类豆包问答） =====
export interface QuickSessionOut {
  id: string
  title: string
  summary: string | null
  compressed_count: number
  message_count: number
  created_at: string
  updated_at: string
}

export interface QuickMessageOut {
  id: string
  session_id: string
  role: 'user' | 'assistant'
  content: string
  thinking: string | null
  references: Array<{
    content: string
    score: number
    metadata: Record<string, unknown> | null
    rank: number
  }> | null
  tokens: number | null
  created_at: string
}

export interface QuickChatOut {
  session_id: string
  answer: string
  thinking: string | null
  references: Array<{
    content: string
    score: number
    metadata: Record<string, unknown> | null
    rank: number
  }>
  compressed: boolean
  summary: string | null
  tokens: number | null
  message_count: number
}

// ===== 专家模式任务追问 =====
export interface FollowupOut {
  id: string
  task_id: string
  question: string
  answer: string
  references: Array<{
    content: string
    score: number
    metadata: Record<string, unknown> | null
    rank: number
  }> | null
  created_at: string
}

// ===== 用户认证 =====
export interface UserOut {
  id: string
  username: string
  display_name: string | null
  // admin=管理员（可修改知识库）| user=非管理员
  role: string
  created_at: string
}

export interface LoginIn {
  username: string
  password: string
}

export interface RegisterIn {
  username: string
  password: string
  confirm_password: string
}

export interface LoginOut {
  access_token: string
  token_type: string
  user: UserOut
}

// ===== 知识库管理（管理员 CRUD + RAG 自学习） =====
export interface KnowledgeItemOut {
  id: string
  category: string
  title: string
  content: string
  // learned=自学习入库 | manual=管理员手工维护
  source: string
  source_ref: string | null
  content_hash: string | null
  created_at: string
  updated_at: string
}

export interface KnowledgeCreateIn {
  category?: string | null
  title?: string
  content: string
  source_ref?: string | null
}

export interface KnowledgeUpdateIn {
  category?: string | null
  title?: string | null
  content?: string | null
  source_ref?: string | null
}

export interface KnowledgeLearnIn {
  content: string
  category?: string | null
  title?: string
  source_ref?: string | null
}

export interface KnowledgeLearnOut {
  added: boolean
  // added / exact_duplicate / similar_duplicate / empty
  reason: string
  category: string
  item_id: string | null
  score: number | null
  total: number
  detail: string
}

export interface KnowledgeSearchHit {
  id: string
  category: string
  title: string
  content: string
  source: string
  score: number
}

export interface KnowledgeStats {
  category: string
  count: number
}
