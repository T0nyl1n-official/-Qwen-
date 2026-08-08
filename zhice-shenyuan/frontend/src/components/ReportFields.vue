<script setup lang="ts">
import { computed } from 'vue'
import type { HypothesisOut } from '@/types/api'

const props = defineProps<{
  hypothesis: HypothesisOut | null
}>()

// 比赛 12 个标准字段
const FIELDS = [
  { key: 'problem_statement', label: 'Problem Statement', icon: 'Aim', color: '#ef4444' },
  { key: 'rationale', label: 'Rationale', icon: 'Connection', color: '#f59e0b' },
  { key: 'technical_details', label: 'Technical Details', icon: 'Setting', color: '#0ea5e9' },
  { key: 'datasets', label: 'Datasets', icon: 'FolderOpened', color: '#10b981' },
  { key: 'source', label: 'Source', icon: 'Document', color: '#8b5cf6' },
  { key: 'target', label: 'Target', icon: 'Flag', color: '#ec4899' },
  { key: 'paper_title', label: 'Paper Title', icon: 'EditPen', color: '#1a56a8' },
  { key: 'paper_abstract', label: 'Paper Abstract', icon: 'Tickets', color: '#0284c7' },
  { key: 'methods', label: 'Methods', icon: 'Tools', color: '#059669' },
  { key: 'experiments', label: 'Experiments', icon: 'DataAnalysis', color: '#d97706' },
  { key: 'results', label: 'Results', icon: 'TrendCharts', color: '#16a34a' },
  { key: 'references', label: 'References', icon: 'Collection', color: '#9333ea' },
] as const

const fieldValues = computed(() => {
  if (!props.hypothesis) return {}
  const result: Record<string, any> = {}
  for (const f of FIELDS) {
    const val = (props.hypothesis as any)[f.key]
    if (f.key === 'references') {
      result[f.key] = Array.isArray(val) ? val : []
    } else {
      result[f.key] = val || ''
    }
  }
  return result
})
</script>

<template>
  <div class="report-fields">
    <el-empty v-if="!hypothesis" description="尚未生成假设" />
    <template v-else>
      <div class="fields-grid">
        <div
          v-for="field in FIELDS"
          :key="field.key"
          class="field-card"
        >
          <div class="field-header" :style="{ borderColor: field.color }">
            <el-icon :color="field.color" :size="18">
              <component :is="field.icon" />
            </el-icon>
            <span class="field-label">{{ field.label }}</span>
          </div>
          <div class="field-body">
            <template v-if="field.key === 'references'">
              <div
                v-for="(ref, i) in fieldValues[field.key]"
                :key="i"
                class="ref-item"
              >
                <span class="ref-num">[{{ i + 1 }}]</span>
                <div class="ref-content">
                  <div class="ref-title">{{ ref.title }}</div>
                  <div class="ref-meta">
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
                      DOI:{{ ref.doi }}
                    </el-link>
                  </div>
                </div>
              </div>
              <div v-if="!fieldValues[field.key]?.length" class="empty">
                暂无参考文献
              </div>
            </template>
            <template v-else>
              <pre class="field-text">{{ fieldValues[field.key] }}</pre>
            </template>
          </div>
        </div>
      </div>
    </template>
  </div>
</template>

<style scoped>
.report-fields {
  width: 100%;
}
.fields-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(360px, 1fr));
  gap: 16px;
}
.field-card {
  background: #fff;
  border: 1px solid var(--zs-border);
  border-radius: 8px;
  overflow: hidden;
}
.field-header {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 14px;
  background: var(--zs-bg);
  border-left: 4px solid;
  font-size: 13px;
  font-weight: 600;
  color: var(--zs-text);
}
.field-body {
  padding: 12px 14px;
  max-height: 320px;
  overflow-y: auto;
}
.field-text {
  font-family: inherit;
  font-size: 13px;
  line-height: 1.6;
  white-space: pre-wrap;
  word-break: break-word;
  color: var(--zs-text);
  margin: 0;
}
.ref-item {
  display: flex;
  gap: 6px;
  padding: 6px 0;
  border-bottom: 1px dashed var(--zs-border);
  font-size: 12px;
}
.ref-item:last-child {
  border-bottom: none;
}
.ref-num {
  color: var(--zs-primary);
  font-weight: 600;
  flex-shrink: 0;
}
.ref-content {
  flex: 1;
}
.ref-title {
  font-weight: 500;
  line-height: 1.4;
}
.ref-meta {
  color: var(--zs-text-secondary);
  font-size: 11px;
  margin-top: 2px;
  display: flex;
  align-items: center;
  gap: 4px;
  flex-wrap: wrap;
}
.empty {
  color: #94a3b8;
  font-size: 12px;
  padding: 8px 0;
}
</style>
