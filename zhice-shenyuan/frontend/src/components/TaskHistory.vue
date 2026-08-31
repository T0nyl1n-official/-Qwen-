<script setup lang="ts">
import { useRouter } from 'vue-router'
import { useTaskStore } from '@/stores/task'
import { toLocalDate } from '@/utils/datetime'
import type { TaskStatus } from '@/types/api'

const taskStore = useTaskStore()
const router = useRouter()

function statusType(s: string) {
  return ({
    pending: 'info',
    running: 'primary',
    success: 'success',
    failed: 'danger',
    cancelled: 'warning',
  } as const)[s as TaskStatus] || 'info'
}

function statusLabel(s: string) {
  return ({
    pending: '待执行',
    running: '运行中',
    success: '已完成',
    failed: '失败',
    cancelled: '已取消',
  } as const)[s as TaskStatus] || s
}

function loadHistory(taskId: string) {
  router.push(`/workspace/${taskId}`)
}
</script>

<template>
  <div class="task-history">
    <div class="panel-title">
      <el-icon><Clock /></el-icon>
      <span>历史任务</span>
      <el-tag size="small" effect="plain" style="margin-left: auto">
        {{ taskStore.taskList.length }}
      </el-tag>
    </div>
    <div class="history-list">
      <div
        v-for="t in taskStore.taskList"
        :key="t.id"
        class="history-item"
        :class="{ active: t.id === taskStore.currentTask?.id }"
        @click="loadHistory(t.id)"
      >
        <div class="item-title-row">
          <span class="item-title">{{ t.title }}</span>
          <el-tag
            v-if="t.task_code"
            size="small"
            type="primary"
            effect="plain"
            class="item-code"
          >
            {{ t.task_code }}
          </el-tag>
        </div>
        <div class="item-meta">
          <el-tag :type="statusType(t.status) as any" size="small" effect="plain">
            {{ statusLabel(t.status) }}
          </el-tag>
          <span class="item-time">{{ toLocalDate(t.created_at).toLocaleString() }}</span>
        </div>
      </div>
      <el-empty
        v-if="!taskStore.taskList.length"
        description="暂无历史任务"
        :image-size="40"
      />
    </div>
  </div>
</template>

<style scoped>
.task-history {
  display: flex;
  flex-direction: column;
  height: 100%;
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
.history-list {
  flex: 1;
  overflow-y: auto;
  padding: 8px;
}
.history-item {
  padding: 8px 10px;
  border-radius: 6px;
  cursor: pointer;
  transition: all 0.2s;
  border: 1px solid transparent;
}
.history-item:hover {
  background: var(--zs-bg);
}
.history-item.active {
  background: #ebf2ff;
  border-color: var(--zs-primary);
}
.item-title-row {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-bottom: 4px;
  min-width: 0;
}
.item-code {
  flex-shrink: 0;
}
.item-title {
  font-size: 13px;
  font-weight: 500;
  color: var(--zs-text);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  flex: 1;
}
.item-meta {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.item-time {
  font-size: 11px;
  color: var(--zs-text-secondary);
}
</style>
