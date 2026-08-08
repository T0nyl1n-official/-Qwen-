<script setup lang="ts">
import { onMounted, ref, computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { Download, Document, Back, Refresh } from '@element-plus/icons-vue'
import DefaultLayout from '@/layouts/DefaultLayout.vue'
import ReportFields from '@/components/ReportFields.vue'
import EvidenceChain from '@/components/EvidenceChain.vue'
import ExperimentDesign from '@/components/ExperimentDesign.vue'
import HypothesisRadar from '@/components/charts/HypothesisRadar.vue'
import { useTaskStore } from '@/stores/task'
import { exportReport } from '@/api'
import { STATUS_LABELS } from '@/types/api'
import type { HypothesisOut } from '@/types/api'

const route = useRoute()
const router = useRouter()
const taskStore = useTaskStore()

const loading = ref(false)
const exporting = ref(false)

const taskId = computed(() => route.params.taskId as string)
const hypothesis = computed<HypothesisOut | null>(
  () => taskStore.latestHypothesis,
)

// 导出报告
async function handleExport(format: 'markdown' | 'pdf' | 'json') {
  if (!taskId.value) return
  exporting.value = true
  try {
    const blob = await exportReport(taskId.value, format)
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    const ext = format === 'markdown' ? 'md' : format === 'pdf' ? 'pdf' : 'json'
    a.download = `研究报告_${taskId.value.slice(0, 8)}.${ext}`
    document.body.appendChild(a)
    a.click()
    document.body.removeChild(a)
    URL.revokeObjectURL(url)
    ElMessage.success(`已导出 ${format.toUpperCase()} 格式`)
  } catch (e) {
    ElMessage.error('导出失败，请检查报告是否已生成')
  } finally {
    exporting.value = false
  }
}

// 刷新数据
async function refresh() {
  if (!taskId.value) return
  loading.value = true
  try {
    await taskStore.refreshTaskResult(taskId.value)
  } finally {
    loading.value = false
  }
}

onMounted(async () => {
  if (taskId.value) {
    await taskStore.loadTask(taskId.value)
  }
})
</script>

<template>
  <DefaultLayout>
    <div class="report-page">
      <!-- 顶部操作栏 -->
      <div class="report-header">
        <div class="header-left">
          <el-button :icon="Back" text @click="router.push('/workspace')">
            返回工作台
          </el-button>
          <el-divider direction="vertical" />
          <div class="header-info" v-if="taskStore.currentTask">
            <span class="task-title">{{ taskStore.currentTask.title }}</span>
            <el-tag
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
          <el-button
            :icon="Refresh"
            :loading="loading"
            text
            @click="refresh"
          >
            刷新
          </el-button>
          <el-button
            type="primary"
            plain
            :icon="Document"
            :loading="exporting"
            @click="handleExport('markdown')"
          >
            Markdown
          </el-button>
          <el-button
            type="success"
            plain
            :icon="Download"
            :loading="exporting"
            @click="handleExport('pdf')"
          >
            PDF
          </el-button>
          <el-button
            plain
            :icon="Download"
            :loading="exporting"
            @click="handleExport('json')"
          >
            JSON
          </el-button>
        </div>
      </div>

      <!-- 加载中 -->
      <div v-if="loading && !hypothesis" class="loading-state">
        <el-skeleton :rows="8" animated />
      </div>

      <!-- 空状态 -->
      <div v-else-if="!hypothesis" class="empty-state">
        <el-empty description="尚未生成假设，请先在工作台启动任务">
          <el-button type="primary" @click="router.push('/workspace')">
            前往工作台
          </el-button>
        </el-empty>
      </div>

      <!-- 报告内容 -->
      <div v-else class="report-content">
        <!-- 假设标题区 -->
        <div class="hypothesis-banner">
          <div class="banner-title">
            <el-icon :size="24" color="var(--zs-primary)"><Document /></el-icon>
            <div>
              <h1>{{ hypothesis.paper_title || hypothesis.title }}</h1>
              <div class="banner-meta">
                <span>版本 v{{ hypothesis.version }}</span>
                <el-tag v-if="hypothesis.is_latest" type="success" size="small" effect="dark">
                  最新版
                </el-tag>
                <span v-if="hypothesis.scores" class="score-badge">
                  综合评分: {{ hypothesis.scores.overall }} / 100
                </span>
              </div>
            </div>
          </div>
        </div>

        <!-- Paper Abstract 摘要区 -->
        <div v-if="hypothesis.paper_abstract" class="abstract-card zs-card">
          <div class="zs-card-title">
            <el-icon><Tickets /></el-icon>
            <span>论文摘要</span>
          </div>
          <div class="abstract-text">{{ hypothesis.paper_abstract }}</div>
        </div>

        <!-- 12 字段报告 -->
        <div class="section-title">
          <span class="title-bar"></span>
          <span>比赛标准字段（12 项）</span>
        </div>
        <ReportFields :hypothesis="hypothesis" />

        <!-- 参考文献列表 -->
        <div v-if="hypothesis.references?.length" class="section-title">
          <span class="title-bar"></span>
          <span>参考文献（{{ hypothesis.references.length }} 篇）</span>
        </div>
        <div v-if="hypothesis.references?.length" class="ref-list zs-card">
          <div
            v-for="(ref, i) in hypothesis.references"
            :key="i"
            class="ref-entry"
          >
            <span class="ref-index">[{{ i + 1 }}]</span>
            <div class="ref-detail">
              <div class="ref-title-text">{{ ref.title }}</div>
              <div class="ref-meta-text">
                <span v-if="ref.authors?.length">{{ ref.authors.join(', ') }}</span>
                <span v-if="ref.year"> ({{ ref.year }})</span>
                <span v-if="ref.journal">, {{ ref.journal }}</span>
                <el-link
                  v-if="ref.doi"
                  :href="`https://doi.org/${ref.doi}`"
                  target="_blank"
                  type="primary"
                  underline="never"
                  size="small"
                >
                  DOI: {{ ref.doi }}
                </el-link>
                <el-link
                  v-if="ref.url"
                  :href="ref.url"
                  target="_blank"
                  type="primary"
                  underline="never"
                  size="small"
                >
                  原文链接
                </el-link>
              </div>
            </div>
          </div>
        </div>

        <!-- 证据链 -->
        <div v-if="taskStore.evidence.length" class="section-title">
          <span class="title-bar"></span>
          <span>证据链（{{ taskStore.evidence.length }} 条）</span>
        </div>
        <EvidenceChain v-if="taskStore.evidence.length" :evidence="taskStore.evidence" />

        <!-- 假设评分雷达图 -->
        <div v-if="hypothesis?.scores" class="section-title">
          <span class="title-bar"></span>
          <span>假设评分（4 维度）</span>
        </div>
        <div v-if="hypothesis?.scores" class="score-section zs-card">
          <div class="score-grid">
            <div class="score-radar-wrap">
              <HypothesisRadar :scores="hypothesis.scores" height="320px" />
            </div>
            <div class="score-details">
              <div
                v-for="item in [
                  { key: 'novelty', label: '创新性', weight: '30%' },
                  { key: 'verifiability', label: '可验证性', weight: '25%' },
                  { key: 'evidence_strength', label: '证据强度', weight: '25%' },
                  { key: 'application_potential', label: '应用潜力', weight: '20%' },
                ]"
                :key="item.key"
                class="score-item"
              >
                <div class="score-item-header">
                  <span class="score-label">{{ item.label }}</span>
                  <span class="score-weight">权重 {{ item.weight }}</span>
                </div>
                <div class="score-bar-wrap">
                  <div class="score-bar">
                    <div
                      class="score-bar-fill"
                      :style="{
                        width: `${(hypothesis.scores as any)[item.key] || 0}%`,
                        background:
                          (hypothesis.scores as any)[item.key] >= 80
                            ? '#10b981'
                            : (hypothesis.scores as any)[item.key] >= 60
                              ? '#1a56a8'
                              : '#f59e0b',
                      }"
                    ></div>
                  </div>
                  <span class="score-value">
                    {{ ((hypothesis.scores as any)[item.key] || 0).toFixed(1) }}
                  </span>
                </div>
              </div>
              <div class="score-overall">
                <span>综合评分</span>
                <strong>{{ hypothesis.scores.overall.toFixed(1) }}</strong>
              </div>
            </div>
          </div>
        </div>

        <!-- 实验设计 -->
        <div class="section-title">
          <span class="title-bar"></span>
          <span>实验设计方案（Baselines + Metrics）</span>
        </div>
        <ExperimentDesign :evidence="taskStore.evidence" />

        <!-- Markdown 预览 -->
        <div v-if="taskStore.report?.markdown_content" class="section-title">
          <span class="title-bar"></span>
          <span>Markdown 预览</span>
        </div>
        <div v-if="taskStore.report?.markdown_content" class="md-preview zs-card">
          <pre>{{ taskStore.report.markdown_content }}</pre>
        </div>
      </div>
    </div>
  </DefaultLayout>
</template>

<style scoped>
.report-page {
  display: flex;
  flex-direction: column;
  gap: 16px;
  min-height: calc(100vh - 60px);
}

/* 顶部操作栏 */
.report-header {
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
.task-title {
  font-weight: 600;
  font-size: 14px;
  color: var(--zs-text);
}
.header-right {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

/* 加载/空状态 */
.loading-state,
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

/* 报告内容 */
.report-content {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

/* 假设横幅 */
.hypothesis-banner {
  background: linear-gradient(135deg, #f0f6ff 0%, #e0f2fe 100%);
  border: 1px solid #bfdbfe;
  border-radius: 10px;
  padding: 20px 24px;
}
.banner-title {
  display: flex;
  align-items: flex-start;
  gap: 12px;
}
.banner-title h1 {
  font-size: 20px;
  font-weight: 700;
  color: var(--zs-text);
  line-height: 1.4;
  margin: 0;
}
.banner-meta {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-top: 6px;
  font-size: 13px;
  color: var(--zs-text-secondary);
}
.score-badge {
  background: var(--zs-success);
  color: #fff;
  padding: 2px 10px;
  border-radius: 10px;
  font-size: 12px;
  font-weight: 600;
}

/* 摘要卡片 */
.abstract-card {
  border-left: 4px solid var(--zs-accent);
}
.abstract-text {
  font-size: 14px;
  line-height: 1.8;
  color: var(--zs-text);
  white-space: pre-wrap;
}

/* 区段标题 */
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

/* 参考文献列表 */
.ref-list {
  display: flex;
  flex-direction: column;
  gap: 0;
}
.ref-entry {
  display: flex;
  gap: 8px;
  padding: 10px 0;
  border-bottom: 1px dashed var(--zs-border);
}
.ref-entry:last-child {
  border-bottom: none;
}
.ref-index {
  color: var(--zs-primary);
  font-weight: 700;
  flex-shrink: 0;
  font-size: 14px;
}
.ref-detail {
  flex: 1;
}
.ref-title-text {
  font-weight: 500;
  font-size: 14px;
  line-height: 1.4;
  color: var(--zs-text);
}
.ref-meta-text {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
  margin-top: 4px;
  font-size: 12px;
  color: var(--zs-text-secondary);
}

/* Markdown 预览 */
.md-preview {
  overflow-x: auto;
}
.md-preview pre {
  font-family: 'Fira Code', 'Cascadia Code', 'Consolas', monospace;
  font-size: 13px;
  line-height: 1.6;
  white-space: pre-wrap;
  word-break: break-word;
  color: var(--zs-text);
}

/* 假设评分区 */
.score-section {
  padding: 20px;
}
.score-grid {
  display: grid;
  grid-template-columns: 320px 1fr;
  gap: 24px;
  align-items: center;
}
.score-radar-wrap {
  display: flex;
  align-items: center;
  justify-content: center;
}
.score-details {
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.score-item {
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.score-item-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.score-label {
  font-size: 13px;
  font-weight: 600;
  color: var(--zs-text);
}
.score-weight {
  font-size: 11px;
  color: var(--zs-text-secondary);
}
.score-bar-wrap {
  display: flex;
  align-items: center;
  gap: 8px;
}
.score-bar {
  flex: 1;
  height: 8px;
  background: var(--zs-bg);
  border-radius: 4px;
  overflow: hidden;
}
.score-bar-fill {
  height: 100%;
  border-radius: 4px;
  transition: width 0.6s ease;
}
.score-value {
  font-size: 14px;
  font-weight: 700;
  color: var(--zs-text);
  min-width: 36px;
  text-align: right;
}
.score-overall {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 10px 14px;
  background: linear-gradient(135deg, #ebf2ff, #e0f2fe);
  border-radius: 8px;
  margin-top: 4px;
}
.score-overall span {
  font-size: 14px;
  font-weight: 600;
  color: var(--zs-text);
}
.score-overall strong {
  font-size: 22px;
  color: var(--zs-primary);
}

@media (max-width: 768px) {
  .score-grid {
    grid-template-columns: 1fr;
  }
}
</style>
