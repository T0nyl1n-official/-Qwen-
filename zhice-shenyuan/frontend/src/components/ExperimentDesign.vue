<script setup lang="ts">
import { computed } from 'vue'
import { Aim, DataLine, TrendCharts, MapLocation } from '@element-plus/icons-vue'
import type { EvidenceOut } from '@/types/api'

const props = defineProps<{
  /** 证据链列表 (从中筛选 evidence_type="实验设计")  */
  evidence: EvidenceOut[]
}>()

// 基线方法
interface Baseline {
  name: string
  description: string
}
// 评估指标
interface Metric {
  name: string
  description: string
  target: string
}

/** 从证据链中提取实验设计内容 */
const designContent = computed(() => {
  const ev = props.evidence.find(
    (e) => e.evidence_type === '实验设计',
  )
  return ev?.content || ''
})

const hasDesign = computed(() => designContent.value.length > 0)

/** 解析 Baselines */
const baselines = computed<Baseline[]>(() => {
  const content = designContent.value
  if (!content) return []
  // 匹配 "## Baselines" 到下一个 "##" 之间的内容
  const section = extractSection(content, 'Baselines')
  if (!section) return []
  const lines = section
    .split('\n')
    .map((l) => l.trim())
    .filter((l) => l.startsWith('- ') || l.match(/^\d+\./))
  return lines.map((line) => {
    const text = line.replace(/^[-\d.]+\s*/, '').trim()
    // 尝试按"："或":"分割 name 和 description
    const idx = text.search(/[：:]/)
    if (idx > 0) {
      return {
        name: text.slice(0, idx).trim(),
        description: text.slice(idx + 1).trim(),
      }
    }
    return { name: text, description: '' }
  })
})

/** 解析 Metrics */
const metrics = computed<Metric[]>(() => {
  const content = designContent.value
  if (!content) return []
  const section = extractSection(content, 'Metrics')
  if (!section) return []
  const lines = section
    .split('\n')
    .map((l) => l.trim())
    .filter((l) => l.startsWith('- ') || l.match(/^\d+\./))
  return lines.map((line) => {
    const text = line.replace(/^[-\d.]+\s*/, '').trim()
    // 尝试提取目标值 (括号内 "目标: xxx") 
    let target = ''
    const targetMatch = text.match(/[ ((]\s*目标[:：]\s*([^) )]+)[) )]/)
    if (targetMatch) {
      target = targetMatch[1].trim()
    }
    // 去掉目标括号后的文本
    const cleanText = text.replace(/[ ((]\s*目标[:：]\s*[^) )]+[) )]/, '').trim()
    const idx = cleanText.search(/[：:]/)
    if (idx > 0) {
      return {
        name: cleanText.slice(0, idx).trim(),
        description: cleanText.slice(idx + 1).trim(),
        target,
      }
    }
    return { name: cleanText, description: '', target }
  })
})

/** 解析验证路径 */
const validationPath = computed(() => {
  const content = designContent.value
  if (!content) return ''
  return extractSection(content, '验证路径')?.trim() || ''
})

/** 解析数据需求 */
const dataRequirements = computed(() => {
  const content = designContent.value
  if (!content) return ''
  return extractSection(content, '数据需求')?.trim() || ''
})

/** 解析实施步骤 */
const experimentSteps = computed<string[]>(() => {
  const content = designContent.value
  if (!content) return []
  const section = extractSection(content, '实施步骤')
  if (!section) return []
  return section
    .split('\n')
    .map((l) => l.trim())
    .filter((l) => l.match(/^\d+\./))
    .map((l) => l.replace(/^\d+\.\s*/, '').trim())
    .filter(Boolean)
})

/** 从 Markdown 中提取指定 section 的内容 */
function extractSection(md: string, heading: string): string | null {
  // 匹配 ## {heading} 到下一个 ## 或文档末尾
  const pattern = new RegExp(
    `##\\s*${heading.replace(/[.*+?^${}()|[\\]\\\\]/g, '\\\\$&')}\\s*\\n([\\s\\S]*?)(?=\\n##\\s|$)`,
  )
  const m = md.match(pattern)
  return m ? m[1].trim() : null
}
</script>

<template>
  <div class="experiment-design">
    <el-empty
      v-if="!hasDesign"
      description="暂无实验设计方案"
      :image-size="80"
    />

    <template v-else>
      <!-- Baselines 表格 -->
      <div v-if="baselines.length" class="design-section">
        <div class="section-header">
          <el-icon :size="18" color="#1a56a8"><Aim /></el-icon>
          <span class="section-title">Baselines (基线方法) </span>
          <el-tag type="primary" size="small" effect="plain">
            {{ baselines.length }} 个
          </el-tag>
        </div>
        <el-table :data="baselines" border stripe size="small" class="design-table">
          <el-table-column type="index" label="#" width="50" align="center" />
          <el-table-column prop="name" label="方法名称" min-width="180">
            <template #default="{ row }">
              <span class="baseline-name">{{ row.name }}</span>
            </template>
          </el-table-column>
          <el-table-column prop="description" label="原理与实现" min-width="280">
            <template #default="{ row }">
              <span class="baseline-desc">{{ row.description || '—' }}</span>
            </template>
          </el-table-column>
        </el-table>
      </div>

      <!-- Metrics 表格 -->
      <div v-if="metrics.length" class="design-section">
        <div class="section-header">
          <el-icon :size="18" color="#059669"><DataLine /></el-icon>
          <span class="section-title">Metrics (评估指标) </span>
          <el-tag type="success" size="small" effect="plain">
            {{ metrics.length }} 个
          </el-tag>
        </div>
        <el-table :data="metrics" border stripe size="small" class="design-table">
          <el-table-column type="index" label="#" width="50" align="center" />
          <el-table-column prop="name" label="指标名称" min-width="120">
            <template #default="{ row }">
              <span class="metric-name">{{ row.name }}</span>
            </template>
          </el-table-column>
          <el-table-column prop="description" label="定义" min-width="220">
            <template #default="{ row }">
              <span>{{ row.description || '—' }}</span>
            </template>
          </el-table-column>
          <el-table-column prop="target" label="目标值" width="140" align="center">
            <template #default="{ row }">
              <el-tag
                v-if="row.target"
                type="warning"
                size="small"
                effect="light"
              >
                {{ row.target }}
              </el-tag>
              <span v-else>—</span>
            </template>
          </el-table-column>
        </el-table>
      </div>

      <!-- 验证路径 -->
      <div v-if="validationPath" class="design-section">
        <div class="section-header">
          <el-icon :size="18" color="#d97706"><MapLocation /></el-icon>
          <span class="section-title">验证路径</span>
        </div>
        <div class="path-box">
          <MarkdownView :source="validationPath" />
        </div>
      </div>

      <!-- 数据需求 -->
      <div v-if="dataRequirements" class="design-section">
        <div class="section-header">
          <el-icon :size="18" color="#8b5cf6"><DataLine /></el-icon>
          <span class="section-title">数据需求</span>
        </div>
        <div class="path-box">
          <MarkdownView :source="dataRequirements" />
        </div>
      </div>

      <!-- 实施步骤 -->
      <div v-if="experimentSteps.length" class="design-section">
        <div class="section-header">
          <el-icon :size="18" color="#0ea5e9"><TrendCharts /></el-icon>
          <span class="section-title">实施步骤</span>
          <el-tag type="info" size="small" effect="plain">
            {{ experimentSteps.length }} 步
          </el-tag>
        </div>
        <el-timeline class="steps-timeline">
          <el-timeline-item
            v-for="(step, i) in experimentSteps"
            :key="i"
            :timestamp="`步骤 ${i + 1}`"
            placement="top"
            :color="'#1a56a8'"
          >
            {{ step }}
          </el-timeline-item>
        </el-timeline>
      </div>
    </template>
  </div>
</template>

<style scoped>
.experiment-design {
  display: flex;
  flex-direction: column;
  gap: 20px;
}

/* 区块 */
.design-section {
  background: #fff;
  border: 1px solid var(--zs-border);
  border-radius: 8px;
  padding: 16px;
}
.section-header {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 12px;
}
.section-title {
  font-size: 14px;
  font-weight: 600;
  color: var(--zs-text);
}

/* 表格 */
.design-table {
  width: 100%;
}
:deep(.design-table .el-table__header th) {
  background: var(--zs-bg);
  color: var(--zs-text);
  font-weight: 600;
  font-size: 12px;
}
.baseline-name {
  font-weight: 600;
  color: var(--zs-primary);
  font-size: 13px;
}
.baseline-desc {
  font-size: 12px;
  color: var(--zs-text);
  line-height: 1.5;
}
.metric-name {
  font-weight: 600;
  color: #059669;
  font-size: 13px;
  font-family: 'Fira Code', 'Consolas', monospace;
}

/* 路径/需求框 */
.path-box {
  background: var(--zs-bg);
  border: 1px dashed var(--zs-border);
  border-radius: 6px;
  padding: 12px 16px;
  font-size: 13px;
  line-height: 1.7;
  color: var(--zs-text);
  word-break: break-word;
}

/* 时间线 */
.steps-timeline {
  padding-left: 8px;
  padding-top: 8px;
}
:deep(.steps-timeline .el-timeline-item__timestamp) {
  font-size: 12px;
  font-weight: 600;
  color: var(--zs-primary);
}
:deep(.steps-timeline .el-timeline-item__content) {
  font-size: 13px;
  line-height: 1.6;
  color: var(--zs-text);
}
</style>
