<script setup lang="ts">
import { ref, onMounted, onUnmounted, nextTick, computed } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import DefaultLayout from '@/layouts/DefaultLayout.vue'
import QuickTaskPicker from '@/components/QuickTaskPicker.vue'
import MarkdownView from '@/components/MarkdownView.vue'
import { toLocalDate } from '@/utils/datetime'
import {
  createQuickSession,
  listQuickSessions,
  deleteQuickSession,
  listQuickMessages,
  quickChat,
} from '@/api'
import type { QuickSessionOut, QuickMessageOut } from '@/types/api'

const sessions = ref<QuickSessionOut[]>([])
const current = ref<QuickSessionOut | null>(null)
const messages = ref<QuickMessageOut[]>([])
const question = ref('')
const sending = ref(false)
const loadingSessions = ref(false)
const loadingMessages = ref(false)
const listEl = ref<HTMLElement | null>(null)
// 选中的已完成专家任务（多选，用于基于任务成果/记忆展开探究追问）
const selectedTaskIds = ref<string[]>([])
// 已展开"深度思考"的消息 id 集合（DeepSeek 式折叠块）
const expandedThink = ref<Set<string>>(new Set())

// ===== 会话侧栏可拖动（类似 IDE）=====
const qaContainerEl = ref<HTMLElement | null>(null)
const sidebarW = ref(280)
const MIN_SIDEBAR = 200
const MAX_SIDEBAR = 480
const MIN_MAIN = 420
// 预留：容器内边距 + 分隔条宽度
const SIDE_RESERVE = 40

let sideDragging: { startX: number; startW: number } | null = null

function sidebarMax(): number {
  const cw = qaContainerEl.value?.clientWidth || 1200
  return Math.min(MAX_SIDEBAR, Math.max(MIN_SIDEBAR, cw - SIDE_RESERVE - MIN_MAIN))
}

function startSideDrag(e: MouseEvent) {
  e.preventDefault()
  sideDragging = { startX: e.clientX, startW: sidebarW.value }
  window.addEventListener('mousemove', onSideMove)
  window.addEventListener('mouseup', endSideDrag)
  document.body.style.cursor = 'col-resize'
  document.body.style.userSelect = 'none'
}

function onSideMove(e: MouseEvent) {
  if (!sideDragging) return
  const dx = e.clientX - sideDragging.startX
  sidebarW.value = Math.max(MIN_SIDEBAR, Math.min(sidebarW.value + dx, sidebarMax()))
}

function endSideDrag() {
  sideDragging = null
  window.removeEventListener('mousemove', onSideMove)
  window.removeEventListener('mouseup', endSideDrag)
  document.body.style.cursor = ''
  document.body.style.userSelect = ''
}

function clampSidebar() {
  sidebarW.value = Math.min(sidebarW.value, sidebarMax())
}

onMounted(() => {
  window.addEventListener('resize', clampSidebar)
  clampSidebar()
})
onUnmounted(() => {
  window.removeEventListener('resize', clampSidebar)
  endSideDrag()
})

function toggleThink(id: string) {
  const next = new Set(expandedThink.value)
  if (next.has(id)) next.delete(id)
  else next.add(id)
  expandedThink.value = next
}

const summary = computed(() => current.value?.summary || '')

onMounted(async () => {
  await loadSessions()
  if (sessions.value.length) {
    await selectSession(sessions.value[0].id)
  }
})

async function loadSessions() {
  loadingSessions.value = true
  try {
    sessions.value = await listQuickSessions()
  } catch (e) {
    console.error(e)
  } finally {
    loadingSessions.value = false
  }
}

async function newSession() {
  try {
    const s = await createQuickSession()
    sessions.value.unshift(s)
    await selectSession(s.id)
    ElMessage.success('已创建新对话')
  } catch (e) {
    console.error(e)
    ElMessage.error('创建对话失败')
  }
}

async function selectSession(id: string) {
  const s = sessions.value.find((x) => x.id === id)
  if (!s) return
  current.value = s
  await loadMessages(id)
}

async function loadMessages(id: string) {
  loadingMessages.value = true
  try {
    // 直接整体替换，TransitionGroup 会按 key 复用已有 DOM，
    // 仅新消息触发入场动画，避免整屏重绘闪烁
    messages.value = await listQuickMessages(id)
    await scrollToBottom(false)
  } catch (e) {
    console.error(e)
  } finally {
    loadingMessages.value = false
  }
}

async function removeSession(s: QuickSessionOut) {
  try {
    await ElMessageBox.confirm(
      `确定删除对话「${s.title}」？对话记录将不可恢复。`,
      '删除对话',
      { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' }
    )
  } catch {
    return
  }
  try {
    await deleteQuickSession(s.id)
    sessions.value = sessions.value.filter((x) => x.id !== s.id)
    if (current.value?.id === s.id) {
      current.value = null
      messages.value = []
    }
    ElMessage.success('对话已删除')
  } catch (e) {
    console.error(e)
    ElMessage.error('删除失败')
  }
}

async function scrollToBottom(smooth = true) {
  await nextTick()
  if (!listEl.value) return
  const el = listEl.value
  if (smooth) {
    el.scrollTo({ top: el.scrollHeight, behavior: 'smooth' })
  } else {
    el.scrollTop = el.scrollHeight
  }
}

async function send() {
  const q = question.value.trim()
  if (!q) return
  if (!current.value) {
    // 无会话时自动创建
    await newSession()
    if (!current.value) return
  }
  sending.value = true
  // 乐观追加用户消息
  const tempUser: QuickMessageOut = {
    id: `temp-${Date.now()}`,
    session_id: current.value.id,
    role: 'user',
    content: q,
    thinking: null,
    references: null,
    tokens: null,
    created_at: new Date().toISOString(),
  }
  messages.value.push(tempUser)
  question.value = ''
  await scrollToBottom()
  try {
    const res = await quickChat(current.value.id, q, selectedTaskIds.value)
    // 移除临时用户消息，用服务端真实消息刷新
    await loadMessages(current.value.id)
    // 刷新会话列表（标题/消息数/摘要实时更新）
    await loadSessions()
    if (res.compressed) {
      ElMessage.info('上下文已自动压缩，早期对话已折叠为摘要，以保留更长对话记忆')
    }
  } catch (e) {
    console.error(e)
    messages.value = messages.value.filter((x) => x.id !== tempUser.id)
    ElMessage.error('发送失败，请稍后重试')
  } finally {
    sending.value = false
  }
}

function fmtTime(s: string) {
  const d = toLocalDate(s)
  const now = new Date()
  const sameDay = d.toDateString() === now.toDateString()
  return sameDay
    ? d.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' })
    : d.toLocaleString('zh-CN', {
        month: '2-digit',
        day: '2-digit',
        hour: '2-digit',
        minute: '2-digit',
      })
}
</script>

<template>
  <DefaultLayout>
    <div ref="qaContainerEl" class="quick-qa">
      <!-- 会话侧栏（宽度可拖动） -->
      <aside class="qq-sidebar" :style="{ width: sidebarW + 'px' }">
        <div class="qq-side-head">
          <el-button type="primary" style="width: 100%" @click="newSession">
            <el-icon><Plus /></el-icon>
            <span>新对话</span>
          </el-button>
        </div>
        <div class="qq-session-list" v-loading="loadingSessions">
          <el-empty v-if="!sessions.length" description="暂无对话" :image-size="60" />
          <TransitionGroup name="side" tag="div" class="qq-session-group">
            <div
              v-for="s in sessions"
              :key="s.id"
              class="qq-session"
              :class="{ active: current?.id === s.id }"
              @click="selectSession(s.id)"
            >
              <div class="qq-session-title">{{ s.title }}</div>
              <div class="qq-session-meta">
                <span>{{ s.message_count }} 条消息</span>
                <span v-if="s.compressed_count">· 已压缩 {{ s.compressed_count }} 条</span>
                <el-icon
                  class="qq-session-del"
                  title="删除对话"
                  @click.stop="removeSession(s)"
                >
                  <Delete />
                </el-icon>
              </div>
            </div>
          </TransitionGroup>
        </div>
      </aside>

      <!-- 分隔条：侧栏/主区可拖动 -->
      <div
        class="qq-resizer"
        title="拖动调整会话侧栏宽度"
        @mousedown.prevent="startSideDrag($event)"
      />

      <!-- 聊天主区 -->
      <main class="qq-main">
        <!-- 欢迎页 / 无会话 -->
        <div v-if="!current" class="qq-welcome">
          <div class="qq-welcome-icon">
            <el-icon size="40"><ChatDotRound /></el-icon>
          </div>
          <h2>智策深源 · 快速模式</h2>
          <p>
            接入 RAG 检索增强的智能问答，支持连续追问与上下文记忆。
            <br />
            可选已完成专家任务作为探究基础，直接输入问题开始对话。
          </p>
          <div class="qq-welcome-body">
            <QuickTaskPicker v-model="selectedTaskIds" />
            <div class="qq-welcome-input">
              <el-input
                v-model="question"
                type="textarea"
                :rows="3"
                resize="none"
                maxlength="4000"
                placeholder="输入你的问题，例如：鄂尔多斯盆地延长组长7段页岩油的富集主控因素是什么？"
                @keydown.enter.exact.prevent="send"
              />
              <div class="qq-welcome-send">
                <el-button
                  type="primary"
                  :loading="sending"
                  :disabled="!question.trim()"
                  @click="send"
                >
                  <el-icon><Promotion /></el-icon>
                  <span style="margin-left: 4px">发送</span>
                </el-button>
              </div>
            </div>
          </div>
        </div>

        <!-- 对话界面 -->
        <template v-else>
          <div class="qq-head">
            <span class="qq-head-title">{{ current.title }}</span>
            <el-tag v-if="current.compressed_count" size="small" type="info">
              记忆压缩 x{{ current.compressed_count }}
            </el-tag>
          </div>

          <div ref="listEl" class="qq-messages" v-loading="loadingMessages">
            <!-- 已压缩的早期摘要 -->
            <div v-if="summary" class="qq-summary">
              <el-icon><Collection /></el-icon>
              <div class="qq-summary-body">
                <div class="qq-summary-title">早期对话摘要（已压缩）</div>
                <div class="qq-summary-text">{{ summary }}</div>
              </div>
            </div>

            <div v-if="!messages.length" class="qq-empty">
              开始新的对话吧，输入问题即可，支持连续追问。
            </div>

            <TransitionGroup name="msg" tag="div" class="qq-msg-group">
              <div
                v-for="m in messages"
                :key="m.id"
                class="qq-msg"
                :class="m.role"
              >
                <div class="qq-avatar">
                  <el-icon v-if="m.role === 'user'"><User /></el-icon>
                  <el-icon v-else><Cpu /></el-icon>
                </div>
                <div class="qq-bubble-wrap">
                  <!-- 深度思考折叠块（与正文分离，参考 DeepSeek 网页） -->
                  <div
                    v-if="m.role === 'assistant' && m.thinking"
                    class="qq-think"
                  >
                    <div class="qq-think-head" @click="toggleThink(m.id)">
                      <el-icon class="qq-think-icon"><Brush /></el-icon>
                      <span>深度思考</span>
                      <el-icon
                        class="qq-think-chevron"
                        :class="{ open: expandedThink.has(m.id) }"
                      >
                        <ArrowDown />
                      </el-icon>
                    </div>
                    <Transition name="think-fade">
                      <div v-if="expandedThink.has(m.id)" class="qq-think-body">
                        {{ m.thinking }}
                      </div>
                    </Transition>
                  </div>
                  <div
                    class="qq-bubble"
                    :class="{ 'is-md': m.role === 'assistant' }"
                  >
                    <MarkdownView
                      v-if="m.role === 'assistant'"
                      :source="m.content"
                    />
                    <template v-else>{{ m.content }}</template>
                  </div>
                  <div class="qq-msg-meta">{{ fmtTime(m.created_at) }}</div>
                  <el-collapse
                    v-if="m.references && m.references.length"
                    class="qq-refs"
                  >
                    <el-collapse-item title="引用文献">
                      <div v-for="(r, i) in m.references" :key="i" class="qq-ref">
                        <el-tag size="small" type="info">[{{ r.rank }}]</el-tag>
                        <span class="qq-ref-content">{{ r.content }}</span>
                      </div>
                    </el-collapse-item>
                  </el-collapse>
                </div>
              </div>

              <div v-if="sending" :key="'typing'" class="qq-msg assistant">
                <div class="qq-avatar">
                  <el-icon><Cpu /></el-icon>
                </div>
                <div class="qq-bubble qq-typing">
                  <span class="dot" />
                  <span class="dot" />
                  <span class="dot" />
                </div>
              </div>
            </TransitionGroup>
          </div>

          <div class="qq-input-wrap">
            <!-- 任务选择组件：嵌入在回答栏中，多选复选框 + ID/创建时间 -->
            <QuickTaskPicker v-model="selectedTaskIds" />
            <div class="qq-input">
              <el-input
                v-model="question"
                type="textarea"
                :rows="4"
                resize="none"
                placeholder="输入问题，Enter 发送（Shift+Enter 换行），支持连续追问"
                maxlength="4000"
                @keydown.enter.exact.prevent="send"
              />
              <el-button
                type="primary"
                :loading="sending"
                :disabled="!question.trim()"
                @click="send"
              >
                <el-icon><Promotion /></el-icon>
                <span style="margin-left: 4px">发送</span>
              </el-button>
            </div>
          </div>
        </template>
      </main>
    </div>
  </DefaultLayout>
</template>

<style scoped>
.quick-qa {
  height: 100%;
  display: flex;
  background: #fff;
}
/* ===== 侧栏 ===== */
.qq-sidebar {
  width: 280px;
  border-right: 1px solid var(--zs-border);
  display: flex;
  flex-direction: column;
  flex-shrink: 0;
  background: #fafbfc;
}
.qq-side-head {
  padding: 12px;
  border-bottom: 1px solid var(--zs-border);
}
/* 可拖动分隔条（IDE 风格） */
.qq-resizer {
  width: 6px;
  flex-shrink: 0;
  cursor: col-resize;
  background: transparent;
  border-radius: 3px;
  transition: background 0.2s;
  align-self: stretch;
}
.qq-resizer:hover,
.qq-resizer:active {
  background: var(--zs-primary);
  opacity: 0.35;
}
.qq-session-list {
  flex: 1;
  overflow-y: auto;
  padding: 8px;
}
.qq-session-group {
  display: flex;
  flex-direction: column;
}
.qq-session {
  padding: 10px 12px;
  border-radius: 8px;
  cursor: pointer;
  transition: background 0.2s, transform 0.2s;
  margin-bottom: 4px;
}
.qq-session:hover {
  background: #f0f4f8;
  transform: translateX(2px);
}
.qq-session.active {
  background: #ebf2ff;
}
.qq-session-title {
  font-size: 13px;
  font-weight: 600;
  color: var(--zs-text);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.qq-session-meta {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 11px;
  color: var(--zs-text-secondary);
  margin-top: 4px;
}
.qq-session-del {
  margin-left: auto;
  cursor: pointer;
  opacity: 0;
  transition: opacity 0.2s;
}
.qq-session:hover .qq-session-del {
  opacity: 1;
}
.qq-session-del:hover {
  color: #f56c6c;
}
/* 侧栏会话入场动画 */
.side-enter-active {
  transition: all 0.3s ease;
}
.side-enter-from {
  opacity: 0;
  transform: translateX(-10px);
}
/* ===== 主区 ===== */
.qq-main {
  flex: 1;
  display: flex;
  flex-direction: column;
  min-width: 0;
}
.qq-head {
  height: 52px;
  border-bottom: 1px solid var(--zs-border);
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 0 20px;
  flex-shrink: 0;
}
.qq-head-title {
  font-size: 15px;
  font-weight: 600;
  color: var(--zs-text);
}
.qq-messages {
  flex: 1;
  overflow-y: auto;
  padding: 20px;
  display: flex;
  flex-direction: column;
  gap: 16px;
  background: #f7f9fc;
}
.qq-msg-group {
  display: flex;
  flex-direction: column;
  gap: 16px;
}
/* 消息入场动画 */
.msg-enter-active {
  transition: all 0.35s ease;
}
.msg-enter-from {
  opacity: 0;
  transform: translateY(12px);
}
.msg-move {
  transition: transform 0.3s ease;
}
/* 欢迎页 */
.qq-welcome {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 8px;
  text-align: center;
  padding: 24px;
  overflow-y: auto;
}
.qq-welcome-icon {
  width: 88px;
  height: 88px;
  border-radius: 24px;
  background: linear-gradient(135deg, #ebf2ff, #dbeafe);
  color: var(--zs-primary);
  display: flex;
  align-items: center;
  justify-content: center;
  margin-bottom: 8px;
  animation: qq-float 3s ease-in-out infinite;
}
@keyframes qq-float {
  0%,
  100% {
    transform: translateY(0);
  }
  50% {
    transform: translateY(-8px);
  }
}
.qq-welcome h2 {
  font-size: 24px;
  font-weight: 700;
  color: var(--zs-text);
}
.qq-welcome p {
  font-size: 14px;
  color: var(--zs-text-secondary);
  line-height: 1.7;
}
.qq-welcome-body {
  width: 100%;
  max-width: 760px;
  margin-top: 24px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.qq-welcome-input {
  width: 100%;
  display: flex;
  flex-direction: column;
  gap: 10px;
}
/* 开始界面输入框：多行文本，高度约为单行输入框的 3 倍 */
.qq-welcome-input :deep(.el-textarea__inner) {
  min-height: 120px;
  font-size: 14px;
}
.qq-welcome-send {
  display: flex;
  justify-content: flex-end;
}
/* 摘要块 */
.qq-summary {
  display: flex;
  gap: 10px;
  background: #fffbeb;
  border: 1px solid #fde68a;
  border-radius: 10px;
  padding: 12px 14px;
  color: #92400e;
}
.qq-summary > .el-icon {
  flex-shrink: 0;
  margin-top: 2px;
}
.qq-summary-title {
  font-size: 12px;
  font-weight: 600;
  margin-bottom: 4px;
}
.qq-summary-text {
  font-size: 12px;
  line-height: 1.7;
}
.qq-empty {
  text-align: center;
  color: var(--zs-text-secondary);
  font-size: 13px;
  padding: 40px 0;
}
/* 消息气泡 */
.qq-msg {
  display: flex;
  gap: 10px;
  max-width: 86%;
}
.qq-msg.user {
  align-self: flex-end;
  flex-direction: row-reverse;
}
.qq-msg.assistant {
  align-self: flex-start;
}
.qq-avatar {
  width: 32px;
  height: 32px;
  border-radius: 50%;
  flex-shrink: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  color: #fff;
  font-size: 15px;
}
.qq-msg.user .qq-avatar {
  background: var(--zs-primary);
}
.qq-msg.assistant .qq-avatar {
  background: #10b981;
}
.qq-bubble-wrap {
  display: flex;
  flex-direction: column;
  gap: 4px;
  max-width: 100%;
}
.qq-bubble {
  padding: 10px 14px;
  border-radius: 12px;
  font-size: 14px;
  line-height: 1.7;
  word-break: break-word;
  white-space: pre-wrap;
  transition: box-shadow 0.25s, transform 0.25s;
}
.qq-msg.user .qq-bubble {
  background: var(--zs-primary);
  color: #fff;
  border-top-right-radius: 4px;
}
.qq-msg.assistant .qq-bubble {
  background: #fff;
  border: 1px solid var(--zs-border);
  border-top-left-radius: 4px;
  /* Markdown 由 MarkdownView 处理排版，取消 pre-wrap 避免双重换行 */
  white-space: normal;
}
.qq-msg.assistant .qq-bubble:hover {
  box-shadow: 0 4px 14px rgba(26, 86, 168, 0.1);
}
/* ===== 深度思考折叠块（DeepSeek 式） ===== */
.qq-think {
  border: 1px solid #e5e7eb;
  border-radius: 10px;
  background: #f8f9fa;
  overflow: hidden;
  margin-bottom: 6px;
}
.qq-think-head {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 6px 12px;
  cursor: pointer;
  user-select: none;
  color: #6b7280;
  font-size: 12.5px;
  font-weight: 600;
  transition: background 0.2s;
}
.qq-think-head:hover {
  background: #f1f2f3;
}
.qq-think-icon {
  color: #9ca3af;
}
.qq-think-chevron {
  margin-left: auto;
  font-size: 11px;
  transition: transform 0.25s;
}
.qq-think-chevron.open {
  transform: rotate(180deg);
}
.qq-think-body {
  padding: 8px 14px 10px;
  font-size: 12.5px;
  line-height: 1.7;
  color: #6b7280;
  white-space: pre-wrap;
  word-break: break-word;
  border-top: 1px dashed #e5e7eb;
}
.think-fade-enter-active,
.think-fade-leave-active {
  transition: opacity 0.25s, transform 0.25s;
}
.think-fade-enter-from,
.think-fade-leave-to {
  opacity: 0;
  transform: translateY(-4px);
}
.qq-msg-meta {
  font-size: 11px;
  color: var(--zs-text-secondary);
}
.qq-msg.user .qq-msg-meta {
  text-align: right;
}
.qq-refs {
  margin-top: 2px;
}
.qq-ref {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  padding: 4px 0;
  font-size: 12px;
  color: var(--zs-text-secondary);
}
.qq-ref-content {
  flex: 1;
  line-height: 1.6;
  word-break: break-word;
}
/* 打字指示 */
.qq-typing {
  display: flex;
  gap: 4px;
  align-items: center;
}
.qq-typing .dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: #94a3b8;
  animation: qq-blink 1.2s infinite;
}
.qq-typing .dot:nth-child(2) {
  animation-delay: 0.2s;
}
.qq-typing .dot:nth-child(3) {
  animation-delay: 0.4s;
}
@keyframes qq-blink {
  0%,
  80%,
  100% {
    opacity: 0.3;
  }
  40% {
    opacity: 1;
  }
}
/* 输入区 */
.qq-input-wrap {
  padding: 10px 20px 14px;
  border-top: 1px solid var(--zs-border);
  background: #fff;
  flex-shrink: 0;
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.qq-input {
  display: flex;
  gap: 10px;
  align-items: flex-end;
}
.qq-input .el-textarea {
  flex: 1;
}
</style>
