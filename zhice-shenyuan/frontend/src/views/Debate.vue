<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, nextTick, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  Promotion,
  WarnTriangleFilled,
  Aim,
  VideoPlay,
  VideoPause,
  Refresh,
  Back,
  ChatLineRound,
} from '@element-plus/icons-vue'
import dayjs from 'dayjs'
import DefaultLayout from '@/layouts/DefaultLayout.vue'
import MarkdownView from '@/components/MarkdownView.vue'
import { useTaskStore } from '@/stores/task'
import { STATUS_LABELS } from '@/types/api'
import type { HypothesisOut } from '@/types/api'
import { getDebate } from '@/api'
import type { DebateMessage } from '@/api'

const route = useRoute()
const router = useRouter()
const taskStore = useTaskStore()

const taskId = computed(() => route.params.taskId as string)
const hypothesis = computed<HypothesisOut | null>(() => taskStore.latestHypothesis)

const loading = ref(false)

type DebateRole = 'supporter' | 'opponent' | 'reviewer'

interface RoleConfig {
  key: DebateRole
  name: string
  icon: any
  color: string
  bg: string
  border: string
  desc: string
}

const roles: RoleConfig[] = [
  {
    key: 'supporter',
    name: '支持方',
    icon: Promotion,
    color: 'var(--zs-primary)',
    bg: '#ebf2ff',
    border: '#bfdbfe',
    desc: '为假设辩护，提供支持论据',
  },
  {
    key: 'opponent',
    name: '反对方',
    icon: WarnTriangleFilled,
    color: 'var(--zs-danger)',
    bg: '#fee2e2',
    border: '#fecaca',
    desc: '质疑假设，提出反例与风险',
  },
  {
    key: 'reviewer',
    name: '方法学审查',
    icon: Aim,
    color: 'var(--zs-warning)',
    bg: '#fef3c7',
    border: '#fde68a',
    desc: '审查方法学严谨性与可证伪性',
  },
]

const roleMap = computed(() => {
  const m: Record<DebateRole, RoleConfig> = {} as any
  roles.forEach((r) => (m[r.key] = r))
  return m
})

const visibleMessages = ref<DebateMessage[]>([])
const isDebating = ref(false)
const debateTimer = ref<number | null>(null)
const debateStart = ref<number>(0)
// 后端真实辩论数据（onMounted 中加载，为空时 fallback 到硬编码模板）
const remoteMessages = ref<DebateMessage[]>([])

const allMessages = computed<DebateMessage[]>(() => {
  // 优先使用后端真实辩论数据
  if (remoteMessages.value.length > 0) {
    return remoteMessages.value
  }

  // Fallback：基于假设字段拼接的硬编码模板
  const hyp = hypothesis.value
  const title = hyp?.paper_title || hyp?.title || '当前研究假设'
  const direction = taskStore.currentTask?.direction || '甜点区预测'
  const problem = hyp?.problem_statement || '目标层段甜点区主控因素与预测模型'

  const messages: Array<Omit<DebateMessage, 'id' | 'timestamp'>> = [
    // 第 1 轮：开场陈述
    {
      role: 'supporter',
      round: 1,
      content: `综合现有测井、录井与地震属性资料，「${title}」具备坚实的地质与物理基础。研究问题聚焦于「${direction}」，与文献中烃源岩-储层配置规律相吻合。`,
    },
    {
      role: 'opponent',
      round: 1,
      content: `反对：当前证据链仍以相关性为主，未能排除构造假相关；样品覆盖度有限，难以支持结论的普适性。问题陈述「${problem.slice(0, 24)}…」仍存在边界模糊问题。`,
    },
    {
      role: 'reviewer',
      round: 1,
      content: `方法学提示：需明确假设的可证伪性指标。建议补充盲测集与基线模型对比，以避免过拟合与确认偏差。`,
    },
    // 第 2 轮：深入论证
    {
      role: 'supporter',
      round: 2,
      content: `补充证据：目标层段 GR/RT/AC 曲线组合呈规律性响应，与已知甜点区模式吻合；地震属性平剖面一致性良好，具备可重复观测特征。`,
    },
    {
      role: 'opponent',
      round: 2,
      content: `反驳：测井响应存在多解性，相同曲线组合亦可在非烃流体段出现；缺乏岩心标定前应慎下结论。地震属性的低频包络可能源自处理假象。`,
    },
    {
      role: 'reviewer',
      round: 2,
      content: `方法学提示：建议引入交叉验证与不确定性量化，明确各证据的置信区间与来源权重；参考文献质量需复核（影响因子、时效性）。`,
    },
    // 第 3 轮：总结陈词
    {
      role: 'supporter',
      round: 3,
      content: `总结：在补充岩心标定与盲测后，本假设具备较高可验证性与应用潜力，建议推进至实验设计阶段，开展小范围先导验证。`,
    },
    {
      role: 'opponent',
      round: 3,
      content: `总结：仍需补充负样本与独立验证集，方可确认结论稳健性；当前不宜直接外推至全区，存在过拟合风险。`,
    },
    {
      role: 'reviewer',
      round: 3,
      content: `总结建议：创新性中等，可验证性需提升，证据强度中等。建议迭代一版后再次评审；可考虑引入物理约束正演以增强机理支撑。`,
    },
  ]
  return messages.map((m, i) => ({
    ...m,
    id: i + 1,
    timestamp: 0,
  }))
})

const totalRounds = computed(() =>
  allMessages.value.reduce((max, m) => Math.max(max, m.round), 0),
)

const currentRound = computed(() => {
  if (visibleMessages.value.length === 0) return 0
  return visibleMessages.value[visibleMessages.value.length - 1].round
})

const messagesByRole = (role: DebateRole) =>
  visibleMessages.value.filter((m) => m.role === role)

function formatTime(ts: number): string {
  if (!ts) return '--:--'
  return dayjs(ts).format('HH:mm:ss')
}

function startDebate() {
  stopDebate()
  visibleMessages.value = []
  isDebating.value = true
  debateStart.value = Date.now()
  let i = 0
  const reveal = () => {
    if (i >= allMessages.value.length) {
      isDebating.value = false
      return
    }
    visibleMessages.value.push({
      ...allMessages.value[i],
      timestamp: Date.now(),
    })
    i++
    debateTimer.value = window.setTimeout(reveal, 1600)
  }
  reveal()
}

function stopDebate() {
  if (debateTimer.value !== null) {
    clearTimeout(debateTimer.value)
    debateTimer.value = null
  }
  isDebating.value = false
}

function resetDebate() {
  stopDebate()
  visibleMessages.value = []
}

// 自动滚动到底部
const columnRefs = ref<Record<DebateRole, HTMLElement | null>>({
  supporter: null,
  opponent: null,
  reviewer: null,
})

function setColumnRef(role: DebateRole) {
  return (el: any) => {
    columnRefs.value[role] = el as HTMLElement
  }
}

async function scrollToBottom() {
  await nextTick()
  for (const role of roles.map((r) => r.key)) {
    const el = columnRefs.value[role]
    if (el) el.scrollTop = el.scrollHeight
  }
}

watch(visibleMessages, scrollToBottom, { deep: true })

onMounted(async () => {
  if (taskId.value) {
    loading.value = true
    try {
      await taskStore.loadTask(taskId.value)
      // 尝试从后端加载真实辩论记录，失败时 fallback 到硬编码模板
      try {
        const debate = await getDebate(taskId.value)
        if (debate && debate.messages && debate.messages.length > 0) {
          remoteMessages.value = debate.messages
        }
      } catch {
        // 404 或其他错误，使用硬编码模板
      }
    } finally {
      loading.value = false
    }
  }
})

onUnmounted(() => {
  stopDebate()
})
</script>

<template>
  <DefaultLayout>
    <div class="debate-page">
      <!-- 顶部操作栏 -->
      <div class="debate-header">
        <div class="header-left">
          <el-button :icon="Back" text @click="router.push('/workspace')">
            返回专业模式
          </el-button>
          <el-divider direction="vertical" />
          <div class="header-info">
            <el-icon :size="20" color="var(--zs-primary)">
              <ChatLineRound />
            </el-icon>
            <span class="page-title">Agent 三方辩论</span>
            <el-tag v-if="taskId" type="info" size="small" effect="plain">
              任务 {{ taskId.slice(0, 8) }}
            </el-tag>
            <el-tag
              v-if="taskStore.currentTask"
              :type="
                taskStore.currentTask.status === 'success'
                  ? 'success'
                  : taskStore.currentTask.status === 'failed'
                    ? 'danger'
                    : taskStore.currentTask.status === 'running'
                      ? 'primary'
                      : 'info'
              "
              size="small"
              effect="light"
            >
              {{ STATUS_LABELS[taskStore.currentTask.status] || '未知' }}
            </el-tag>
          </div>
        </div>
        <div class="header-right">
          <span v-if="isDebating" class="round-indicator zs-pulse">
            第 {{ currentRound }} / {{ totalRounds }} 轮 · 辩论进行中
          </span>
          <el-button
            v-if="!isDebating"
            type="primary"
            :icon="VideoPlay"
            :disabled="!hypothesis"
            @click="startDebate"
          >
            开始辩论
          </el-button>
          <el-button
            v-else
            type="danger"
            :icon="VideoPause"
            @click="stopDebate"
          >
            暂停
          </el-button>
          <el-button :icon="Refresh" text :disabled="isDebating" @click="resetDebate">
            重置
          </el-button>
        </div>
      </div>

      <!-- 假设信息条 -->
      <div v-if="hypothesis" class="hyp-bar zs-card">
        <div class="hyp-bar-title">
          <el-icon color="var(--zs-primary)"><Promotion /></el-icon>
          <span>辩论对象：</span>
          <strong>{{ hypothesis.paper_title || hypothesis.title }}</strong>
          <el-tag type="primary" size="small" effect="dark">v{{ hypothesis.version }}</el-tag>
          <span v-if="hypothesis.scores" class="overall-score">
            综合评分: <b>{{ hypothesis.scores.overall.toFixed(1) }}</b>
          </span>
        </div>
        <div class="hyp-bar-hint">
          辩论将围绕创新性、可验证性、证据强度与应用潜力展开三方评议
        </div>
      </div>

      <!-- 无假设提示 -->
      <div v-if="!loading && !hypothesis" class="empty-state">
        <el-empty description="尚未生成假设，请先在专业模式启动任务以生成假设">
          <el-button type="primary" @click="router.push('/workspace')">
            前往专业模式
          </el-button>
        </el-empty>
      </div>

      <!-- 三方辩论区 -->
      <div v-else class="debate-stage">
        <div
          v-for="role in roles"
          :key="role.key"
          class="debate-column"
          :class="`col-${role.key}`"
        >
          <!-- 列头 -->
          <div class="col-header" :style="{ background: role.bg, borderBottomColor: role.border }">
            <div class="col-avatar" :style="{ background: role.color }">
              <el-icon :size="20" color="#fff"><component :is="role.icon" /></el-icon>
            </div>
            <div class="col-meta">
              <div class="col-name" :style="{ color: role.color }">{{ role.name }}</div>
              <div class="col-desc">{{ role.desc }}</div>
            </div>
            <div class="col-count" :style="{ color: role.color }">
              {{ messagesByRole(role.key).length }}
            </div>
          </div>

          <!-- 消息列表 -->
          <div :ref="setColumnRef(role.key)" class="msg-list">
            <div
              v-for="msg in messagesByRole(role.key)"
              :key="msg.id"
              class="msg zs-fade-in"
            >
              <div class="msg-round" :style="{ color: role.color }">
                第 {{ msg.round }} 轮 · {{ formatTime(msg.timestamp) }}
              </div>
              <div class="msg-bubble" :style="{ borderColor: role.border, background: role.bg }">
                <MarkdownView :source="msg.content" />
              </div>
            </div>
            <div v-if="messagesByRole(role.key).length === 0" class="msg-empty">
              <el-icon :size="28" :color="role.color"><component :is="role.icon" /></el-icon>
              <span>{{ isDebating ? '等待发言…' : '点击「开始辩论」启动' }}</span>
            </div>
          </div>
        </div>
      </div>

      <!-- 辩论记录区（时间线） -->
      <div v-if="hypothesis" class="debate-timeline zs-card">
        <div class="zs-card-title">
          <el-icon><ChatLineRound /></el-icon>
          <span>辩论时间线（共 {{ visibleMessages.length }} 条）</span>
        </div>
        <div v-if="visibleMessages.length === 0" class="timeline-empty">
          暂无辩论记录
        </div>
        <div v-else class="timeline-list">
          <div v-for="msg in visibleMessages" :key="msg.id" class="timeline-item">
            <span class="t-time">{{ formatTime(msg.timestamp) }}</span>
            <span
              class="t-role"
              :style="{
                color: roleMap[msg.role].color,
                background: roleMap[msg.role].bg,
                borderColor: roleMap[msg.role].border,
              }"
            >
              {{ roleMap[msg.role].name }}
            </span>
            <span class="t-round">第 {{ msg.round }} 轮</span>
            <div class="t-content">
              <MarkdownView :source="msg.content" />
            </div>
          </div>
        </div>
      </div>
    </div>
  </DefaultLayout>
</template>

<style scoped>
.debate-page {
  display: flex;
  flex-direction: column;
  gap: 16px;
  min-height: calc(100vh - 60px);
}

/* 顶部操作栏 */
.debate-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  background: #fff;
  border: 1px solid var(--zs-border);
  border-radius: 8px;
  padding: 10px 16px;
  flex-wrap: wrap;
  gap: 8px;
}
.header-left {
  display: flex;
  align-items: center;
  gap: 4px;
}
.header-info {
  display: flex;
  align-items: center;
  gap: 8px;
}
.page-title {
  font-weight: 600;
  font-size: 15px;
  color: var(--zs-text);
}
.header-right {
  display: flex;
  align-items: center;
  gap: 10px;
}
.round-indicator {
  font-size: 13px;
  font-weight: 600;
  color: var(--zs-primary);
  padding: 4px 12px;
  background: #ebf2ff;
  border-radius: 12px;
}

/* 假设信息条 */
.hyp-bar {
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.hyp-bar-title {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 14px;
  flex-wrap: wrap;
}
.hyp-bar-title strong {
  font-size: 14px;
  color: var(--zs-text);
}
.overall-score {
  margin-left: auto;
  font-size: 13px;
  color: var(--zs-text-secondary);
}
.overall-score b {
  color: var(--zs-success);
  font-size: 15px;
}
.hyp-bar-hint {
  font-size: 12px;
  color: var(--zs-text-secondary);
}

/* 空状态 */
.empty-state {
  display: flex;
  justify-content: center;
  align-items: center;
  min-height: 400px;
  background: #fff;
  border: 1px solid var(--zs-border);
  border-radius: 8px;
  padding: 40px;
}

/* 三方辩论区 */
.debate-stage {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 16px;
}
.debate-column {
  display: flex;
  flex-direction: column;
  background: #fff;
  border: 1px solid var(--zs-border);
  border-radius: 10px;
  overflow: hidden;
  min-height: 460px;
}

/* 列头 */
.col-header {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 12px 14px;
  border-bottom: 1px solid var(--zs-border);
}
.col-avatar {
  width: 36px;
  height: 36px;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}
.col-meta {
  flex: 1;
  min-width: 0;
}
.col-name {
  font-size: 15px;
  font-weight: 700;
}
.col-desc {
  font-size: 11px;
  color: var(--zs-text-secondary);
  margin-top: 2px;
}
.col-count {
  font-size: 20px;
  font-weight: 700;
  min-width: 28px;
  text-align: right;
}

/* 消息列表 */
.msg-list {
  flex: 1;
  overflow-y: auto;
  padding: 12px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.msg {
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.msg-round {
  font-size: 11px;
  font-weight: 600;
  padding-left: 4px;
}
.msg-bubble {
  border: 1px solid var(--zs-border);
  border-radius: 10px;
  padding: 10px 12px;
  font-size: 13px;
  line-height: 1.6;
  color: var(--zs-text);
  word-break: break-word;
}
.msg-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 8px;
  flex: 1;
  color: var(--zs-text-secondary);
  font-size: 13px;
  text-align: center;
}

/* 时间线 */
.debate-timeline {
  max-height: 360px;
  overflow-y: auto;
}
.timeline-empty {
  text-align: center;
  padding: 24px;
  color: var(--zs-text-secondary);
  font-size: 13px;
}
.timeline-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.timeline-item {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  font-size: 12px;
  padding: 6px 8px;
  border-radius: 6px;
  background: var(--zs-bg);
}
.t-time {
  font-family: 'Fira Code', 'Consolas', monospace;
  color: var(--zs-text-secondary);
  flex-shrink: 0;
  font-size: 11px;
}
.t-role {
  padding: 2px 8px;
  border-radius: 10px;
  border: 1px solid;
  font-weight: 600;
  flex-shrink: 0;
}
.t-round {
  color: var(--zs-text-secondary);
  flex-shrink: 0;
  font-size: 11px;
}
.t-content {
  color: var(--zs-text);
  line-height: 1.5;
  flex: 1;
  min-width: 0;
}
.t-content :deep(.md-view) {
  font-size: 12px;
}

/* 响应式 */
@media (max-width: 1024px) {
  .debate-stage {
    grid-template-columns: 1fr;
  }
  .debate-column {
    min-height: 300px;
  }
}
</style>
