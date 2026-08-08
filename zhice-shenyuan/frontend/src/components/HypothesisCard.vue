<script setup lang="ts">
import { useRouter } from 'vue-router'
import type { HypothesisOut } from '@/types/api'

const props = defineProps<{
  hypothesis: HypothesisOut
  compact?: boolean
}>()

const router = useRouter()

function viewReport() {
  router.push(`/report/${props.hypothesis.task_id}`)
}
</script>

<template>
  <div class="hyp-card">
    <div class="hyp-header">
      <div class="hyp-title">{{ hypothesis.title }}</div>
      <el-tag type="primary" size="small" effect="dark">
        v{{ hypothesis.version }}
      </el-tag>
    </div>

    <div class="hyp-fields" v-if="!compact">
      <div class="field">
        <div class="field-label">Problem Statement</div>
        <div class="field-content">{{ hypothesis.problem_statement }}</div>
      </div>
      <div class="field">
        <div class="field-label">Rationale</div>
        <div class="field-content">{{ hypothesis.rationale }}</div>
      </div>
      <div class="field">
        <div class="field-label">Paper Title</div>
        <div class="field-content">{{ hypothesis.paper_title }}</div>
      </div>
    </div>

    <div class="hyp-stats" v-if="!compact">
      <div class="stat">
        <el-icon color="#1a56a8"><Document /></el-icon>
        <span>{{ hypothesis.references.length }} 篇参考文献</span>
      </div>
      <div class="stat" v-if="hypothesis.scores">
        <el-icon color="#10b981"><TrendCharts /></el-icon>
        <span>综合评分 {{ hypothesis.scores.overall?.toFixed(1) }}</span>
      </div>
    </div>

    <div class="hyp-actions">
      <el-button type="primary" size="small" @click="viewReport">
        查看完整报告
        <el-icon><ArrowRight /></el-icon>
      </el-button>
    </div>
  </div>
</template>

<style scoped>
.hyp-card {
  background: #fff;
  border: 1px solid var(--zs-border);
  border-radius: 8px;
  padding: 14px;
  margin-bottom: 12px;
  transition: all 0.2s;
}
.hyp-card:hover {
  border-color: var(--zs-primary);
  box-shadow: 0 4px 12px rgba(26, 86, 168, 0.08);
}
.hyp-header {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 8px;
  margin-bottom: 10px;
}
.hyp-title {
  font-size: 14px;
  font-weight: 600;
  line-height: 1.4;
  flex: 1;
}
.hyp-fields {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin-bottom: 12px;
}
.field {
  font-size: 12px;
}
.field-label {
  font-weight: 600;
  color: var(--zs-primary);
  margin-bottom: 2px;
  font-size: 11px;
  text-transform: uppercase;
  letter-spacing: 0.5px;
}
.field-content {
  color: var(--zs-text);
  line-height: 1.5;
  display: -webkit-box;
  -webkit-line-clamp: 3;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
.hyp-stats {
  display: flex;
  gap: 16px;
  padding: 8px 0;
  border-top: 1px dashed var(--zs-border);
  font-size: 12px;
  color: var(--zs-text-secondary);
}
.stat {
  display: flex;
  align-items: center;
  gap: 4px;
}
.hyp-actions {
  display: flex;
  justify-content: flex-end;
  margin-top: 8px;
}
</style>
