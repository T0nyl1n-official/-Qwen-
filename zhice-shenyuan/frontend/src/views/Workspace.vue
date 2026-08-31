<script setup lang="ts">
import { onMounted, onUnmounted, onBeforeUnmount, ref, computed, watch } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import DefaultLayout from '@/layouts/DefaultLayout.vue'
import FileUploader from '@/components/FileUploader.vue'
import TaskConfig from '@/components/TaskConfig.vue'
import TaskHistory from '@/components/TaskHistory.vue'
import AgentFlow from '@/components/AgentFlow.vue'
import EvidenceChain from '@/components/EvidenceChain.vue'
import HypothesisCard from '@/components/HypothesisCard.vue'
import FeedbackPanel from '@/components/FeedbackPanel.vue'
import TaskFollowup from '@/components/TaskFollowup.vue'
import { useAppStore } from '@/stores/app'
import { useTaskStore } from '@/stores/task'

const route = useRoute()
const appStore = useAppStore()
const taskStore = useTaskStore()
const activeTab = ref('evidence')
// 任务取消按钮 loading 状态
const cancelling = ref(false)

// ===== 分栏可拖动（类似 IDE）=====
// 左栏 / 右栏宽度（px），通过分隔条拖动调整
const containerEl = ref<HTMLElement | null>(null)
const leftWidth = ref(320)
const rightWidth = ref(380)

const MIN_LEFT = 240
const MAX_LEFT = 520
const MIN_RIGHT = 300
const MAX_RIGHT = 640
const MIN_CENTER = 360
// 预留空间：容器内边距 + 分隔条 + 间隙（保证组件不超出边框 margin）
const RESERVE = 72

let dragging: { axis: 'left' | 'right'; startX: number; startWidth: number } | null = null

function availableMax(axis: 'left' | 'right'): number {
  const cw = containerEl.value?.clientWidth || 1200
  // 扣除另一侧最小宽 + 中间最小宽 + 预留，保证三栏都在容器内且带 margin
  const otherMin = axis === 'left' ? MIN_RIGHT : MIN_LEFT
  const hardMax = axis === 'left' ? MAX_LEFT : MAX_RIGHT
  return Math.min(hardMax, Math.max(axis === 'left' ? MIN_LEFT : MIN_RIGHT, cw - RESERVE - otherMin - MIN_CENTER))
}

function startDrag(axis: 'left' | 'right', e: MouseEvent) {
  e.preventDefault()
  dragging = {
    axis,
    startX: e.clientX,
    startWidth: axis === 'left' ? leftWidth.value : rightWidth.value,
  }
  window.addEventListener('mousemove', onDragMove)
  window.addEventListener('mouseup', endDrag)
  document.body.style.cursor = 'col-resize'
  document.body.style.userSelect = 'none'
}

function onDragMove(e: MouseEvent) {
  if (!dragging) return
  const dx = e.clientX - dragging.startX
  // 左分隔条：右拉则左栏变宽；右分隔条：右栏贴右缘，右拉则右栏变窄、左拉则右栏变宽
  let next =
    dragging.axis === 'left' ? dragging.startWidth + dx : dragging.startWidth - dx
  const min = dragging.axis === 'left' ? MIN_LEFT : MIN_RIGHT
  next = Math.max(min, Math.min(next, availableMax(dragging.axis)))
  if (dragging.axis === 'left') leftWidth.value = next
  else rightWidth.value = next
}

function endDrag() {
  dragging = null
  window.removeEventListener('mousemove', onDragMove)
  window.removeEventListener('mouseup', endDrag)
  document.body.style.cursor = ''
  document.body.style.userSelect = ''
}

function clampWidths() {
  leftWidth.value = Math.min(leftWidth.value, availableMax('left'))
  rightWidth.value = Math.min(rightWidth.value, availableMax('right'))
}

onMounted(() => {
  window.addEventListener('resize', clampWidths)
  clampWidths()
})
onBeforeUnmount(() => {
  window.removeEventListener('resize', clampWidths)
  endDrag()
})

// 状态标签类型与文案
const statusTagType = computed(() => {
  const s = taskStore.currentTask?.status
  return ({
    pending: 'info',
    running: 'primary',
    success: 'success',
    failed: 'danger',
    cancelled: 'warning',
  } as const)[s as string] || 'info'
})

const statusLabel = computed(() => {
  const s = taskStore.currentTask?.status
  return ({
    pending: '待执行',
    running: '运行中',
    success: '已完成',
    failed: '失败',
    cancelled: '已取消',
  } as const)[s as string] || s
})

async function handleCancel() {
  try {
    await ElMessageBox.confirm(
      '确定取消当前任务？已完成的 Agent 步骤不会回滚。',
      '取消任务',
      { type: 'warning', confirmButtonText: '确定取消', cancelButtonText: '再想想' }
    )
  } catch {
    return // 用户放弃取消
  }
  cancelling.value = true
  try {
    await taskStore.cancelCurrentTask()
    ElMessage.success('任务已取消')
  } catch (e) {
    ElMessage.error('取消失败：' + (e as Error).message)
  } finally {
    cancelling.value = false
  }
}

onMounted(async () => {
  await appStore.loadDefaultProject()
  if (appStore.currentProject) {
    await taskStore.refreshFiles(appStore.currentProject.id)
    // 加载历史任务列表
    await taskStore.refreshTaskList(appStore.currentProject.id)
  }
  // 如果有 taskId 参数，加载历史任务
  const taskId = route.params.taskId as string
  if (taskId) {
    await taskStore.loadTask(taskId)
  }
})

// 监听路由 taskId 变化：组件复用时 onMounted 不会再次触发，需通过 watch 加载新任务
watch(
  () => route.params.taskId,
  async (newTaskId, oldTaskId) => {
    if (newTaskId && newTaskId !== oldTaskId) {
      await taskStore.loadTask(newTaskId as string)
    }
  },
)

onUnmounted(() => {
  taskStore.disconnectSSE()
})
</script>

<template>
  <DefaultLayout>
    <div class="workspace">
      <!-- 顶部状态条 -->
      <div class="status-bar">
        <div class="status-left">
          <el-breadcrumb separator="/">
            <el-breadcrumb-item>{{ appStore.currentProject?.name || '加载中...' }}</el-breadcrumb-item>
            <el-breadcrumb-item v-if="taskStore.currentTask">
              {{ taskStore.currentTask.title }}
            </el-breadcrumb-item>
          </el-breadcrumb>
        </div>
        <div class="status-right">
          <el-tag
            v-if="taskStore.currentTask"
            :type="statusTagType as any"
            effect="dark"
            size="small"
          >
            {{ statusLabel }}
          </el-tag>
          <!-- 取消任务按钮：仅运行中显示 -->
          <el-button
            v-if="taskStore.isRunning"
            type="danger"
            size="small"
            plain
            :loading="cancelling"
            @click="handleCancel"
          >
            <el-icon><CircleClose /></el-icon>
            <span style="margin-left: 4px">取消任务</span>
          </el-button>
        </div>
      </div>

      <!-- 三栏布局（分栏可拖动，类似 IDE） -->
      <div ref="containerEl" class="three-column">
        <!-- 左栏：输入 -->
        <aside class="col-left" :style="{ width: leftWidth + 'px' }">
          <div class="panel">
            <div class="panel-title">
              <el-icon><Upload /></el-icon>
              <span>数据上传</span>
            </div>
            <FileUploader />
          </div>
          <div class="panel">
            <div class="panel-title">
              <el-icon><Setting /></el-icon>
              <span>任务配置</span>
            </div>
            <TaskConfig />
          </div>
          <!-- 历史任务列表 -->
          <div class="panel">
            <TaskHistory />
          </div>
        </aside>

        <!-- 分隔条：左/中栏可拖动 -->
        <div
          class="resizer"
          title="拖动调整左栏宽度"
          @mousedown.prevent="startDrag('left', $event)"
        />

        <!-- 中栏：Agent 流程 -->
        <main class="col-center">
          <div class="panel panel-flex">
            <div class="panel-title">
              <el-icon><Connection /></el-icon>
              <span>多智能体协同</span>
              <el-tag v-if="taskStore.isRunning" type="primary" size="small" effect="dark">
                运行中
              </el-tag>
            </div>
            <div class="panel-body">
              <AgentFlow />
            </div>
          </div>
        </main>

        <!-- 分隔条：中/右栏可拖动 -->
        <div
          class="resizer"
          title="拖动调整右栏宽度"
          @mousedown.prevent="startDrag('right', $event)"
        />

        <!-- 右栏：结果输出 -->
        <aside class="col-right" :style="{ width: rightWidth + 'px' }">
          <div class="panel panel-flex">
            <el-tabs v-model="activeTab" class="result-tabs">
              <el-tab-pane label="证据链" name="evidence">
                <EvidenceChain />
              </el-tab-pane>
              <el-tab-pane label="假设" name="hypothesis">
                <div class="hyp-list">
                  <el-empty
                    v-if="!taskStore.hypotheses.length"
                    description="尚未生成假设"
                    :image-size="60"
                  />
                  <HypothesisCard
                    v-for="h in taskStore.hypotheses"
                    :key="h.id"
                    :hypothesis="h"
                    compact
                  />
                </div>
              </el-tab-pane>
              <el-tab-pane label="反馈" name="feedback" :disabled="!taskStore.currentTask">
                <FeedbackPanel
                  v-if="taskStore.currentTask"
                  :task-id="taskStore.currentTask.id"
                />
              </el-tab-pane>
              <el-tab-pane label="追问" name="followup" :disabled="!taskStore.currentTask">
                <div class="followup-wrap">
                  <TaskFollowup
                    v-if="taskStore.currentTask"
                    :task-id="taskStore.currentTask.id"
                  />
                </div>
              </el-tab-pane>
            </el-tabs>
          </div>
        </aside>
      </div>
    </div>
  </DefaultLayout>
</template>

<style scoped>
.workspace {
  height: 100%;
  display: flex;
  flex-direction: column;
}
.status-bar {
  height: 48px;
  background: #fff;
  border-bottom: 1px solid var(--zs-border);
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 24px;
  flex-shrink: 0;
}
.status-right {
  display: flex;
  align-items: center;
  gap: 8px;
}
.three-column {
  flex: 1;
  display: flex;
  gap: 8px;
  padding: 12px;
  overflow: hidden;
  min-width: 0;
}
.col-left {
  display: flex;
  flex-direction: column;
  gap: 12px;
  overflow-y: auto;
  flex-shrink: 0;
  min-width: 0;
}
.col-center {
  display: flex;
  overflow: hidden;
  flex: 1;
  min-width: 0;
}
.col-right {
  display: flex;
  overflow: hidden;
  flex-shrink: 0;
  min-width: 0;
}
/* 可拖动分隔条（IDE 风格） */
.resizer {
  width: 6px;
  flex-shrink: 0;
  cursor: col-resize;
  background: transparent;
  border-radius: 3px;
  transition: background 0.2s;
  align-self: stretch;
}
.resizer:hover,
.resizer:active {
  background: var(--zs-primary);
  opacity: 0.35;
}
.panel {
  background: #fff;
  border: 1px solid var(--zs-border);
  border-radius: 8px;
  display: flex;
  flex-direction: column;
}
.panel-flex {
  flex: 1;
  overflow: hidden;
}
.panel-title {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 10px 14px;
  border-bottom: 1px solid var(--zs-border);
  font-size: 14px;
  font-weight: 600;
}
.panel-title .el-tag {
  margin-left: auto;
}
.panel-body {
  flex: 1;
  padding: 12px;
  overflow: hidden;
}
.result-tabs {
  height: 100%;
  display: flex;
  flex-direction: column;
}
/* 右栏 Tabs 小 header：与面板左侧留出间距，避免紧贴边框 */
.result-tabs :deep(.el-tabs__header) {
  padding-left: 16px;
}
.result-tabs :deep(.el-tabs__content) {
  flex: 1;
  overflow-y: auto;
  padding: 0 12px 12px;
}
.hyp-list {
  padding: 8px 0;
}
.followup-wrap {
  height: calc(100vh - 280px);
  min-height: 320px;
}
/* 窄屏时保持最小宽度不溢出，交由 JS 在 resize 时收紧 */
@media (max-width: 1200px) {
  .three-column {
    padding: 8px;
    gap: 6px;
  }
}
</style>
