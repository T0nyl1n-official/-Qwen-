<script setup lang="ts">
import { computed } from 'vue'
import type { EvidenceOut } from '@/types/api'

const props = defineProps<{
  evidence: EvidenceOut[]
}>()

// 按证据类型分组
const groupedEvidence = computed(() => {
  const groups: Record<string, EvidenceOut[]> = {}
  for (const e of props.evidence) {
    const type = e.evidence_type || '其他'
    if (!groups[type]) groups[type] = []
    groups[type].push(e)
  }
  return groups
})

const groupKeys = computed(() => Object.keys(groupedEvidence.value))

// 类型标签映射
const TYPE_LABELS: Record<string, { label: string; color: string; icon: string }> = {
  literature: { label: '文献证据', color: '#1a56a8', icon: 'Document' },
  data: { label: '数据证据', color: '#0ea5e9', icon: 'DataAnalysis' },
  image: { label: '图像证据', color: '#10b981', icon: 'Picture' },
  text: { label: '文本证据', color: '#f59e0b', icon: 'Tickets' },
  其他: { label: '其他证据', color: '#8b5cf6', icon: 'Collection' },
}

function getTypeInfo(type: string) {
  return TYPE_LABELS[type] || TYPE_LABELS['其他']
}
</script>

<template>
  <div class="reasoning-chain">
    <el-empty v-if="!evidence.length" description="暂无推理链" :image-size="80" />
    <div v-else class="chain-flow">
      <!-- 起点 -->
      <div class="chain-start">
        <div class="chain-node start-node">
          <el-icon :size="20"><Upload /></el-icon>
          <span>多模态数据输入</span>
        </div>
      </div>

      <!-- 证据组 -->
      <div class="chain-arrow">↓</div>
      <div
        v-for="key in groupKeys"
        :key="key"
        class="chain-group"
      >
        <div class="group-header" :style="{ borderColor: getTypeInfo(key).color }">
          <el-icon :color="getTypeInfo(key).color" :size="16">
            <component :is="getTypeInfo(key).icon" />
          </el-icon>
          <span>{{ getTypeInfo(key).label }}</span>
          <el-badge :value="groupedEvidence[key].length" type="primary" />
        </div>
        <div class="group-items">
          <div
            v-for="(ev, i) in groupedEvidence[key]"
            :key="ev.id || i"
            class="evidence-item"
          >
            <div class="evidence-content">{{ ev.content }}</div>
            <div class="evidence-source">
              <span v-if="ev.source_title">{{ ev.source_title }}</span>
              <span v-if="ev.source_year"> ({{ ev.source_year }})</span>
              <span v-if="ev.confidence != null" class="confidence">
                置信度: {{ (ev.confidence * 100).toFixed(0) }}%
              </span>
            </div>
          </div>
        </div>
      </div>

      <!-- 终点 -->
      <div class="chain-arrow">↓</div>
      <div class="chain-end">
        <div class="chain-node end-node">
          <el-icon :size="20"><MagicStick /></el-icon>
          <span>科学假设生成</span>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.reasoning-chain {
  width: 100%;
}

.chain-flow {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 0;
}

/* 起点/终点节点 */
.chain-start,
.chain-end {
  display: flex;
  justify-content: center;
}
.chain-node {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 24px;
  border-radius: 24px;
  font-size: 14px;
  font-weight: 600;
}
.start-node {
  background: linear-gradient(135deg, #e0f2fe, #f0f9ff);
  color: var(--zs-primary);
  border: 2px solid var(--zs-primary);
}
.end-node {
  background: linear-gradient(135deg, #d1fae5, #ecfdf5);
  color: var(--zs-success);
  border: 2px solid var(--zs-success);
}

/* 箭头 */
.chain-arrow {
  font-size: 20px;
  color: var(--zs-text-secondary);
  padding: 4px 0;
  line-height: 1;
}

/* 证据组 */
.chain-group {
  width: 100%;
  max-width: 600px;
  background: #fff;
  border: 1px solid var(--zs-border);
  border-radius: 8px;
  margin: 4px 0;
  overflow: hidden;
}
.group-header {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 14px;
  background: var(--zs-bg);
  border-left: 4px solid;
  font-size: 13px;
  font-weight: 600;
  color: var(--zs-text);
}
.group-items {
  padding: 8px 14px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.evidence-item {
  padding: 8px 10px;
  background: #f9fafb;
  border-radius: 6px;
  border: 1px solid #f3f4f6;
}
.evidence-content {
  font-size: 13px;
  line-height: 1.5;
  color: var(--zs-text);
  white-space: pre-wrap;
  word-break: break-word;
}
.evidence-source {
  display: flex;
  align-items: center;
  gap: 4px;
  flex-wrap: wrap;
  margin-top: 6px;
  font-size: 11px;
  color: var(--zs-text-secondary);
}
.confidence {
  margin-left: auto;
  background: var(--zs-bg);
  padding: 1px 6px;
  border-radius: 8px;
  font-weight: 500;
}
</style>
