<script setup lang="ts">
import { ref, computed, onMounted, onUnmounted, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import {
  VideoPlay,
  Document,
  ChatLineRound,
  TrendCharts,
  Connection,
  DataAnalysis,
  Check,
  Loading,
  Right,
} from '@element-plus/icons-vue'
import DefaultLayout from '@/layouts/DefaultLayout.vue'
import AgentFlow from '@/components/AgentFlow.vue'
import HypothesisCard from '@/components/HypothesisCard.vue'
import HypothesisRadar from '@/components/charts/HypothesisRadar.vue'
import ExperimentDesign from '@/components/ExperimentDesign.vue'
import { useAppStore } from '@/stores/app'
import { useTaskStore } from '@/stores/task'
import { AGENT_LABELS, STATUS_LABELS } from '@/types/api'
import type { HypothesisOut } from '@/types/api'

const router = useRouter()
const appStore = useAppStore()
const taskStore = useTaskStore()

// ===== 演示预置数据 =====
const DEMO_CONFIG = {
  title: '【演示】深层碳酸盐岩储层甜点区预测',
  researchQuestion:
    '某盆地深层碳酸盐岩储层发育的主控因素是什么？如何基于断裂-热液-溶蚀耦合机制预测甜点区？',
  direction: '甜点区预测',
}

const DEMO_STEPS = [
  {
    key: 'parse',
    label: '数据解析',
    desc: '解析上传的 PDF 文献、CSV 测井数据、地震剖面图',
    icon: DataAnalysis,
  },
  {
    key: 'orchestrator',
    label: '总控调度',
    desc: 'Orchestrator Agent 拆解任务、制定执行计划',
    icon: Connection,
  },
  {
    key: 'agents',
    label: '多智能体协同',
    desc: '文献挖掘 → 数据分析 → 地质专家 → 假设生成',
    icon: Connection,
  },
  {
    key: 'critique',
    label: '批判与辩论',
    desc: 'Critic 审查 → 三方辩论 → 实验设计',
    icon: ChatLineRound,
  },
  {
    key: 'scoring',
    label: '评分与报告',
    desc: '4 维度评分 → 生成标准研究报告',
    icon: TrendCharts,
  },
]

// ===== 状态 =====
const starting = ref(false)
const started = ref(false)
const currentStepIndex = ref(-1)

const task = computed(() => taskStore.currentTask)
const isRunning = computed(() => taskStore.isRunning)
const isDone = computed(
  () => task.value?.status === 'success',
)
const isFailed = computed(
  () => task.value?.status === 'failed',
)
const hypothesis = computed<HypothesisOut | null>(
  () => taskStore.latestHypothesis,
)

// 根据事件流推断当前步骤
const currentStep = computed(() => {
  if (!started.value) return -1
  if (isDone.value) return DEMO_STEPS.length - 1

  const events = taskStore.events
  if (events.length === 0) return 0

  // 查找最新的 agent 相关事件
  const agentEvents = events.filter(
    (e) => e.agent_type && e.event !== 'ping',
  )
  if (agentEvents.length === 0) return 0

  const latestAgent = agentEvents[agentEvents.length - 1].agent_type
  if (!latestAgent) return 0

  // 映射 agent_type 到步骤
  if (latestAgent === 'orchestrator') return 1
  if (['literature_mining', 'data_profiling', 'geo_expert', 'hypothesis_generator'].includes(latestAgent))
    return 2
  if (['critic', 'debate', 'experiment_designer'].includes(latestAgent))
    return 3
  if (latestAgent === 'report_writer') return 4
  return currentStepIndex.value
})

// 事件日志（最近 30 条）
const eventLog = computed(() =>
  taskStore.events
    .filter((e) => e.event !== 'ping')
    .slice(-30)
    .reverse(),
)

// 证据统计
const evidenceStats = computed(() => {
  const evs = taskStore.evidence
  const byType: Record<string, number> = {}
  evs.forEach((e) => {
    byType[e.evidence_type] = (byType[e.evidence_type] || 0) + 1
  })
  return { total: evs.length, byType }
})

// ===== 启动演示 =====
async function startDemo() {
  starting.value = true
  started.value = true
  currentStepIndex.value = 0

  try {
    // 获取默认项目
    const projectId = await appStore.loadDefaultProject()
    if (!projectId) {
      ElMessage.error('无法获取默认项目，请确保后端已启动')
      starting.value = false
      return
    }

    // 预填演示数据
    taskStore.researchQuestion = DEMO_CONFIG.researchQuestion
    taskStore.direction = DEMO_CONFIG.direction
    taskStore.taskTitle = DEMO_CONFIG.title

    // 启动任务
    await taskStore.startTask(projectId)
    ElMessage.success('演示任务已启动，多智能体开始协同分析')
  } catch (e: any) {
    ElMessage.error('演示启动失败: ' + (e?.message || '未知错误'))
    started.value = false
  } finally {
    starting.value = false
  }
}

// ===== 导航 =====
function goReport() {
  if (task.value) {
    router.push(`/report/${task.value.id}`)
  }
}

function goDebate() {
  if (task.value) {
    router.push(`/debate/${task.value.id}`)
  }
}

function goWorkspace() {
  router.push('/workspace')
}

// 监听任务完成
watch(isDone, (done) => {
  if (done) {
    currentStepIndex.value = DEMO_STEPS.length - 1
    ElMessage.success('演示完成！可查看完整研究报告')
  }
})

onMounted(async () => {
  await appStore.loadMeta()
})

onUnmounted(() => {
  // 不自动断开 SSE，让用户可以继续查看
})
</script>

<template>
  <DefaultLayout>
    <div class="demo-page">
      <!-- 演示介绍区 -->
      <div v-if="!started" class="demo-intro zs-card">
        <div class="intro-header">
          <el-icon :size="32" color="var(--zs-primary)"><VideoPlay /></el-icon>
          <div>
            <h2>一键演示模式</h2>
            <p>加载预置示例数据，自动运行完整多智能体协同流程</p>
          </div>
        </div>

        <!-- 演示数据预览 -->
        <div class="data-preview">
          <div class="preview-section">
            <div class="preview-label">研究问题</div>
            <div class="preview-value">{{ DEMO_CONFIG.researchQuestion }}</div>
          </div>
          <div class="preview-section">
            <div class="preview-label">研究方向</div>
            <el-tag type="primary" effect="dark">{{ DEMO_CONFIG.direction }}</el-tag>
          </div>
          <div class="preview-section">
            <div class="preview-label">示例数据</div>
            <div class="preview-tags">
              <el-tag size="small" effect="plain">PDF 文献（预设）</el-tag>
              <el-tag size="small" effect="plain">CSV 测井数据</el-tag>
              <el-tag size="small" effect="plain">地震剖面图（Mock）</el-tag>
              <el-tag size="small" effect="plain">盆地背景说明</el-tag>
            </div>
          </div>
        </div>

        <!-- 流程预览 -->
        <div class="flow-preview">
          <div
            v-for="(step, i) in DEMO_STEPS"
            :key="step.key"
            class="flow-step"
          >
            <div class="step-num">{{ i + 1 }}</div>
            <div class="step-content">
              <div class="step-label">{{ step.label }}</div>
              <div class="step-desc">{{ step.desc }}</div>
            </div>
            <el-icon v-if="i < DEMO_STEPS.length - 1" class="step-arrow">
              <Right />
            </el-icon>
          </div>
        </div>

        <!-- 启动按钮 -->
        <div class="start-area">
          <el-button
            type="primary"
            size="large"
            round
            :loading="starting"
            :icon="VideoPlay"
            @click="startDemo"
          >
            一键启动演示
          </el-button>
          <span class="hint">Mock 模式下约 30 秒完成全流程</span>
        </div>
      </div>

      <!-- 运行中 / 完成 -->
      <template v-if="started">
        <!-- 任务状态条 -->
        <div class="status-bar zs-card">
          <div class="status-left">
            <el-icon
              v-if="isRunning"
              class="zs-pulse"
              :size="20"
              color="var(--zs-primary)"
            >
              <Loading />
            </el-icon>
            <el-icon
              v-else-if="isDone"
              :size="20"
              color="var(--zs-success)"
            >
              <Check />
            </el-icon>
            <el-icon
              v-else-if="isFailed"
              :size="20"
              color="var(--zs-danger)"
            >
              <Document />
            </el-icon>
            <div class="status-info">
              <span class="status-title">{{ DEMO_CONFIG.title }}</span>
              <el-tag
                v-if="task"
                :type="
                  isDone ? 'success' : isFailed ? 'danger' : isRunning ? 'primary' : 'info'
                "
                size="small"
                effect="light"
              >
                {{ STATUS_LABELS[task.status] || '未知' }}
              </el-tag>
            </div>
          </div>
          <div class="status-right">
            <el-button text @click="goWorkspace">返回专业模式</el-button>
          </div>
        </div>

        <!-- 步骤进度 -->
        <div class="steps-progress zs-card">
          <div
            v-for="(step, i) in DEMO_STEPS"
            :key="step.key"
            class="progress-step"
            :class="{
              active: i === currentStep,
              done: i < currentStep || isDone,
              failed: isFailed,
            }"
          >
            <div class="progress-icon-wrap">
              <el-icon v-if="i < currentStep || isDone" :size="16" color="#fff">
                <Check />
              </el-icon>
              <el-icon v-else-if="i === currentStep && isRunning" class="zs-pulse" :size="16" color="#fff">
                <Loading />
              </el-icon>
              <span v-else class="progress-num">{{ i + 1 }}</span>
            </div>
            <div class="progress-label">{{ step.label }}</div>
          </div>
        </div>

        <!-- 双栏：左 Agent 流程 / 右 实时日志 -->
        <div class="demo-grid">
          <!-- 左：Agent 流程 -->
          <div class="demo-left">
            <div class="panel zs-card">
              <div class="panel-title">
                <el-icon color="var(--zs-primary)"><Connection /></el-icon>
                <span>多智能体协同</span>
                <el-tag v-if="isRunning" type="primary" size="small" effect="dark" class="zs-pulse">
                  运行中
                </el-tag>
              </div>
              <AgentFlow />
            </div>
          </div>

          <!-- 右：实时事件日志 -->
          <div class="demo-right">
            <div class="panel zs-card">
              <div class="panel-title">
                <el-icon color="var(--zs-success)"><DataAnalysis /></el-icon>
                <span>实时事件流</span>
                <el-tag size="small" effect="plain">{{ eventLog.length }} 条</el-tag>
              </div>
              <div class="event-log">
                <div v-if="eventLog.length === 0" class="log-empty">
                  等待事件...
                </div>
                <div
                  v-for="(evt, i) in eventLog"
                  :key="i"
                  class="log-item"
                >
                  <span class="log-time">{{ evt.timestamp?.slice(11, 19) || '--:--:--' }}</span>
                  <el-tag
                    v-if="evt.agent_type"
                    size="small"
                    effect="plain"
                    :type="
                      evt.event === 'agent_end' ? 'success'
                      : evt.event === 'error' ? 'danger'
                      : 'info'
                    "
                  >
                    {{ AGENT_LABELS[evt.agent_type] || evt.agent_type }}
                  </el-tag>
                  <span class="log-msg">{{ evt.message || evt.event }}</span>
                </div>
              </div>
            </div>
          </div>
        </div>

        <!-- 结果展示区（任务完成后） -->
        <template v-if="isDone && hypothesis">
          <div class="section-title">
            <span class="title-bar"></span>
            <span>科学假设与研究计划</span>
          </div>

          <!-- 假设卡片 -->
          <HypothesisCard :hypothesis="hypothesis" />

          <!-- 评分雷达图 -->
          <div v-if="hypothesis.scores" class="section-title">
            <span class="title-bar"></span>
            <span>假设评分</span>
          </div>
          <div v-if="hypothesis.scores" class="score-wrap zs-card">
            <HypothesisRadar :scores="hypothesis.scores" height="280px" />
          </div>

          <!-- 证据统计 -->
          <div class="section-title">
            <span class="title-bar"></span>
            <span>证据链统计（{{ evidenceStats.total }} 条）</span>
          </div>
          <div class="evidence-stats zs-card">
            <el-tag
              v-for="(count, type) in evidenceStats.byType"
              :key="type"
              class="ev-tag"
              effect="light"
            >
              {{ type }}: {{ count }}
            </el-tag>
          </div>

          <!-- 实验设计 -->
          <div class="section-title">
            <span class="title-bar"></span>
            <span>实验设计方案</span>
          </div>
          <ExperimentDesign :evidence="taskStore.evidence" />

          <!-- 导航按钮 -->
          <div class="nav-actions">
            <el-button type="primary" size="large" :icon="Document" @click="goReport">
              查看完整研究报告
            </el-button>
            <el-button size="large" :icon="ChatLineRound" @click="goDebate">
              查看 Agent 辩论
            </el-button>
          </div>
        </template>

        <!-- 失败提示 -->
        <div v-if="isFailed" class="failed-state zs-card">
          <el-empty description="任务执行失败">
            <el-button type="primary" @click="startDemo">重新启动</el-button>
          </el-empty>
        </div>
      </template>
    </div>
  </DefaultLayout>
</template>

<style scoped>
.demo-page {
  display: flex;
  flex-direction: column;
  gap: 16px;
  min-height: calc(100vh - 60px);
}

/* ===== 演示介绍区 ===== */
.demo-intro {
  padding: 32px;
}
.intro-header {
  display: flex;
  align-items: center;
  gap: 16px;
  margin-bottom: 24px;
}
.intro-header h2 {
  font-size: 22px;
  font-weight: 700;
  color: var(--zs-text);
  margin: 0;
}
.intro-header p {
  font-size: 14px;
  color: var(--zs-text-secondary);
  margin: 4px 0 0;
}

/* 数据预览 */
.data-preview {
  display: flex;
  flex-direction: column;
  gap: 16px;
  margin-bottom: 24px;
}
.preview-section {
  display: flex;
  align-items: flex-start;
  gap: 16px;
}
.preview-label {
  font-size: 13px;
  font-weight: 600;
  color: var(--zs-text-secondary);
  min-width: 80px;
  flex-shrink: 0;
  padding-top: 2px;
}
.preview-value {
  font-size: 14px;
  line-height: 1.6;
  color: var(--zs-text);
  flex: 1;
}
.preview-tags {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}

/* 流程预览 */
.flow-preview {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 24px;
  padding: 16px;
  background: var(--zs-bg);
  border-radius: 8px;
}
.flow-step {
  display: flex;
  align-items: center;
  gap: 8px;
}
.step-num {
  width: 28px;
  height: 28px;
  border-radius: 50%;
  background: var(--zs-primary);
  color: #fff;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 13px;
  font-weight: 700;
  flex-shrink: 0;
}
.step-content {
  display: flex;
  flex-direction: column;
}
.step-label {
  font-size: 13px;
  font-weight: 600;
  color: var(--zs-text);
}
.step-desc {
  font-size: 11px;
  color: var(--zs-text-secondary);
}
.step-arrow {
  color: var(--zs-text-secondary);
  margin: 0 4px;
}

/* 启动区 */
.start-area {
  display: flex;
  align-items: center;
  gap: 16px;
  justify-content: center;
  padding-top: 8px;
}
.hint {
  font-size: 12px;
  color: var(--zs-text-secondary);
}

/* ===== 状态条 ===== */
.status-bar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 12px 20px;
}
.status-left {
  display: flex;
  align-items: center;
  gap: 10px;
}
.status-info {
  display: flex;
  align-items: center;
  gap: 8px;
}
.status-title {
  font-size: 14px;
  font-weight: 600;
  color: var(--zs-text);
}

/* ===== 步骤进度 ===== */
.steps-progress {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 16px 24px;
  gap: 8px;
}
.progress-step {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 6px;
  flex: 1;
}
.progress-icon-wrap {
  width: 32px;
  height: 32px;
  border-radius: 50%;
  background: var(--zs-border);
  display: flex;
  align-items: center;
  justify-content: center;
  transition: all 0.3s ease;
}
.progress-num {
  font-size: 14px;
  font-weight: 700;
  color: var(--zs-text-secondary);
}
.progress-step.active .progress-icon-wrap {
  background: var(--zs-primary);
  box-shadow: 0 0 0 4px rgba(26, 86, 168, 0.15);
}
.progress-step.done .progress-icon-wrap {
  background: var(--zs-success);
}
.progress-step.failed .progress-icon-wrap {
  background: var(--zs-danger);
}
.progress-label {
  font-size: 12px;
  color: var(--zs-text-secondary);
  text-align: center;
  white-space: nowrap;
}
.progress-step.active .progress-label,
.progress-step.done .progress-label {
  color: var(--zs-text);
  font-weight: 600;
}

/* ===== 双栏布局 ===== */
.demo-grid {
  display: grid;
  grid-template-columns: 1fr 380px;
  gap: 16px;
}
.panel {
  padding: 16px;
  display: flex;
  flex-direction: column;
}
.panel-title {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 14px;
  font-weight: 600;
  color: var(--zs-text);
  margin-bottom: 12px;
}

/* 事件日志 */
.event-log {
  max-height: 500px;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.log-empty {
  text-align: center;
  color: var(--zs-text-secondary);
  padding: 24px;
  font-size: 13px;
}
.log-item {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  padding: 6px 8px;
  border-radius: 6px;
  background: var(--zs-bg);
  flex-wrap: wrap;
}
.log-time {
  font-family: 'Fira Code', 'Consolas', monospace;
  color: var(--zs-text-secondary);
  flex-shrink: 0;
}
.log-msg {
  color: var(--zs-text);
  line-height: 1.4;
  flex: 1;
  min-width: 0;
}

/* ===== 结果区 ===== */
.section-title {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 16px;
  font-weight: 600;
  color: var(--zs-text);
  margin-top: 8px;
}
.title-bar {
  width: 4px;
  height: 18px;
  background: var(--zs-primary);
  border-radius: 2px;
}
.score-wrap {
  display: flex;
  justify-content: center;
  padding: 20px;
}

/* 证据统计 */
.evidence-stats {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  padding: 16px;
}
.ev-tag {
  font-size: 13px;
}

/* 导航按钮 */
.nav-actions {
  display: flex;
  gap: 12px;
  justify-content: center;
  padding: 16px 0;
}

/* 失败状态 */
.failed-state {
  padding: 40px;
  display: flex;
  justify-content: center;
}

/* 响应式 */
@media (max-width: 1024px) {
  .demo-grid {
    grid-template-columns: 1fr;
  }
  .steps-progress {
    overflow-x: auto;
  }
}
</style>
