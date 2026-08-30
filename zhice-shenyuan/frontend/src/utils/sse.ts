import type { TaskEvent } from '@/types/api'

/**
 * SSE 客户端封装。
 *
 * 后端使用 sse-starlette，事件通过 `event:` 与 `data:` 字段推送。
 * 这里解析为结构化的 TaskEvent。
 *
 * 自动断线重连：网络中断后延迟重试，最多 5 次。
 * 重连成功后触发 'reconnect' 事件，便于上层重新加载历史事件避免遗漏。
 */
const MAX_RETRIES = 5
const RECONNECT_DELAY_MS = 3000

export class SSEClient {
  private es: EventSource | null = null
  private taskId: string
  private handlers: Map<string, ((event: TaskEvent) => void)[]> = new Map()
  private retryCount = 0
  private reconnectTimer: number | null = null
  private manualClosed = false
  // 已收到任务结束事件：断开后不再重连，避免 3s 循环
  private receivedEnd = false

  constructor(taskId: string) {
    this.taskId = taskId
  }

  on(eventType: string, handler: (event: TaskEvent) => void): this {
    if (!this.handlers.has(eventType)) {
      this.handlers.set(eventType, [])
    }
    this.handlers.get(eventType)!.push(handler)
    return this
  }

  connect(): void {
    this.manualClosed = false
    this.receivedEnd = false
    this.retryCount = 0
    this._open()
  }

  private _open(): void {
    const url = `${import.meta.env.VITE_API_BASE || '/api'}/tasks/${this.taskId}/events`
    this.es = new EventSource(url)

    // 注册通用 message 事件（捕获所有命名事件）
    const eventTypes = [
      'task_start',
      'task_status_changed',
      'agent_start',
      'agent_progress',
      'agent_end',
      'task_end',
      'error',
      'ping',
    ]
    for (const type of eventTypes) {
      this.es.addEventListener(type, (e: MessageEvent) => {
        try {
          const data: TaskEvent = JSON.parse(e.data)
          // 收到任务结束事件：置位结束标志，随后主动关闭连接跳出重连循环
          if (type === 'task_end') {
            this.receivedEnd = true
          }
          const handlers = this.handlers.get(type) || []
          handlers.forEach((h) => h(data))
          // 同时触发通配符
          const wildcard = this.handlers.get('*') || []
          wildcard.forEach((h) => h(data))
          if (type === 'task_end') {
            this.close()
          }
        } catch (err) {
          console.warn('SSE 解析失败:', err, e.data)
        }
      })
    }

    // 连接成功：重置重试计数
    this.es.onopen = () => {
      if (this.retryCount > 0) {
        console.info(`SSE 重连成功（第 ${this.retryCount} 次重试）`)
        // 触发 reconnect 事件，便于上层重新加载历史事件
        const reconnectHandlers = this.handlers.get('reconnect') || []
        reconnectHandlers.forEach((h) => h({} as TaskEvent))
      }
      this.retryCount = 0
    }

    this.es.onerror = (e) => {
      console.warn('SSE 连接错误:', e)
      this._scheduleReconnect()
    }
  }

  private _scheduleReconnect(): void {
    if (this.manualClosed || this.receivedEnd) return
    if (this.retryCount >= MAX_RETRIES) {
      console.error(`SSE 重连失败：已达最大重试次数 ${MAX_RETRIES}`)
      return
    }
    this.retryCount++
    console.warn(`SSE 将在 ${RECONNECT_DELAY_MS}ms 后尝试第 ${this.retryCount} 次重连...`)
    if (this.es) {
      this.es.close()
      this.es = null
    }
    if (this.reconnectTimer !== null) {
      clearTimeout(this.reconnectTimer)
    }
    this.reconnectTimer = window.setTimeout(() => {
      this._open()
    }, RECONNECT_DELAY_MS)
  }

  close(): void {
    this.manualClosed = true
    if (this.reconnectTimer !== null) {
      clearTimeout(this.reconnectTimer)
      this.reconnectTimer = null
    }
    if (this.es) {
      this.es.close()
      this.es = null
    }
  }
}
