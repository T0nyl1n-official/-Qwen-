<script setup lang="ts">
import { computed } from 'vue'
import { useTaskStore } from '@/stores/task'
import MarkdownView from '@/components/MarkdownView.vue'
import type { EvidenceOut } from '@/types/api'

const taskStore = useTaskStore()

const groupedEvidence = computed(() => {
  const groups: Record<string, EvidenceOut[]> = {}
  for (const ev of taskStore.evidence) {
    const key = ev.evidence_type
    if (!groups[key]) groups[key] = []
    groups[key].push(ev)
  }
  return groups
})

const groupLabels: Record<string, string> = {
  文献: '文献证据',
  文献总结: '综合总结',
  数据: '数据证据',
  图表: '图表证据',
  地质知识: '地质知识',
}

function confidenceColor(c: number | null): string {
  if (!c) return ''
  if (c >= 0.85) return 'success'
  if (c >= 0.7) return 'warning'
  return 'info'
}
</script>

<template>
  <div class="evidence-chain">
    <div class="chain-header">
      <span>证据链</span>
      <el-tag size="small" effect="plain">
        {{ taskStore.evidence.length }} 条
      </el-tag>
    </div>
    <div class="chain-body">
      <el-empty
        v-if="!taskStore.evidence.length"
        description="尚未生成证据"
        :image-size="60"
      />
      <template v-else>
        <div
          v-for="(items, type) in groupedEvidence"
          :key="type"
          class="evidence-group"
        >
          <div class="group-title">
            {{ groupLabels[type] || type }}
            <span class="group-count">{{ items.length }}</span>
          </div>
          <div
            v-for="ev in items"
            :key="ev.id"
            class="evidence-item"
          >
            <div class="ev-content">
              <MarkdownView :source="ev.content" />
            </div>
            <div class="ev-source" v-if="ev.source_title">
              <el-icon><Document /></el-icon>
              <span class="src-title">{{ ev.source_title }}</span>
              <span v-if="ev.source_year" class="src-year">({{ ev.source_year }})</span>
              <el-link
                v-if="ev.source_doi"
                :href="`https://doi.org/${ev.source_doi}`"
                target="_blank"
                type="primary"
                underline="never"
                size="small"
              >
                DOI
              </el-link>
            </div>
            <el-tag
              v-if="ev.confidence"
              :type="confidenceColor(ev.confidence)"
              size="small"
              effect="plain"
            >
              可信度 {{ (ev.confidence * 100).toFixed(0) }}%
            </el-tag>
          </div>
        </div>
      </template>
    </div>
  </div>
</template>

<style scoped>
.evidence-chain {
  display: flex;
  flex-direction: column;
  height: 100%;
  background: #fff;
  border: 1px solid var(--zs-border);
  border-radius: 8px;
}
.chain-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 8px 12px;
  border-bottom: 1px solid var(--zs-border);
  font-size: 13px;
  font-weight: 600;
}
.chain-body {
  flex: 1;
  overflow-y: auto;
  padding: 12px;
}
.evidence-group {
  margin-bottom: 16px;
}
.group-title {
  font-size: 12px;
  font-weight: 600;
  color: var(--zs-primary);
  margin-bottom: 8px;
  display: flex;
  align-items: center;
  gap: 6px;
}
.group-count {
  background: #ebf2ff;
  color: var(--zs-primary);
  border-radius: 8px;
  padding: 0 6px;
  font-size: 11px;
}
.evidence-item {
  padding: 8px 10px;
  background: var(--zs-bg);
  border-radius: 6px;
  margin-bottom: 6px;
  border-left: 3px solid var(--zs-primary);
}
.ev-content {
  font-size: 12px;
  line-height: 1.5;
  color: var(--zs-text);
  margin-bottom: 6px;
}
.ev-source {
  display: flex;
  align-items: center;
  gap: 4px;
  font-size: 11px;
  color: var(--zs-text-secondary);
  flex-wrap: wrap;
}
.src-title {
  font-style: italic;
}
.src-year {
  color: #94a3b8;
}
</style>
