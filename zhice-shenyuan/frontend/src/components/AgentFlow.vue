<script setup lang="ts">
import { computed } from 'vue'
import { useTaskStore } from '@/stores/task'
import { toLocalDate } from '@/utils/datetime'
import { AGENT_LABELS, STATUS_LABELS } from '@/types/api'

const taskStore = useTaskStore()

// Agent 执行流程（按预期顺序，Phase 3 完整版）
const FLOW_AGENTS = [
  'orchestrator',
  'literature_mining',
  'data_profiling',
  'geo_expert',
  'hypothesis_generator',
  'critic',
  'debate',
  'experiment_designer',
  'report_writer',
]

// 当前各 agent 状态
const agentStates = computed(() => {
  return FLOW_AGENTS.map((type) => {
    const run = taskStore.agentRuns.find((a) => a.agent_type === type)
    return {
      type,
      label: AGENT_LABELS[type] || type,
      status: run?.status || 'pending',
      summary: run?.output_summary,
    }
  })
})

const eventLog = computed(() =>
  taskStore.events
    .filter((e) => e.event !== 'ping')
    .slice(-50)
    .reverse(),
)

// 任务已结束但无事件记录（事件持久化功能上线前创建的旧任务）
const isLegacyFinishedTask = computed(() => {
  const status = taskStore.currentTask?.status
  return (
    !!status &&
    ['success', 'failed', 'cancelled'].includes(status) &&
    taskStore.events.length === 0
  )
})
</script>

<template>
  <div class="agent-flow">
    <!-- 流程图 -->
    <div class="flow-graph">
      <div
        v-for="(agent, i) in agentStates"
        :key="agent.type"
        class="flow-node-wrap"
      >
        <div
          class="flow-node"
          :class="`status-${agent.status}`"
        >
          <div class="node-icon">
            <el-icon v-if="agent.status === 'running'" class="zs-pulse">
              <Loading />
            </el-icon>
            <el-icon v-else-if="agent.status === 'success'">
              <CircleCheckFilled />
            </el-icon>
            <el-icon v-else-if="agent.status === 'failed'">
              <CircleCloseFilled />
            </el-icon>
            <el-icon v-else>
              <Clock />
            </el-icon>
          </div>
          <div class="node-label">{{ agent.label }}</div>
          <div class="node-status">{{ STATUS_LABELS[agent.status] || agent.status }}</div>
        </div>
        <div v-if="i < agentStates.length - 1" class="flow-connector">
          <div class="connector-line"></div>
          <el-icon class="connector-arrow"><ArrowRight /></el-icon>
        </div>
      </div>
    </div>

    <!-- 事件日志 -->
    <div class="event-log">
      <div class="log-header">
        <span>实时事件流</span>
        <el-tag size="small" effect="plain">
          {{ taskStore.events.length }} 条
        </el-tag>
      </div>
      <div class="log-body">
        <div v-if="!eventLog.length" class="log-empty">
          <el-icon size="20"><More /></el-icon>
          <span v-if="isLegacyFinishedTask">
            此任务在事件持久化功能上线前创建，无历史事件记录
          </span>
          <span v-else>等待任务启动...</span>
        </div>
        <div v-for="(e, i) in eventLog" :key="i" class="log-item">
          <span class="log-time">{{ toLocalDate(e.timestamp).toLocaleTimeString() }}</span>
          <el-tag
            size="small"
            :type="e.event === 'error' ? 'danger' : e.event === 'task_end' ? 'success' : 'primary'"
            effect="plain"
          >
            {{ e.event }}
          </el-tag>
          <span class="log-agent" v-if="e.agent_type">
            {{ AGENT_LABELS[e.agent_type] || e.agent_type }}
          </span>
          <span class="log-msg">{{ e.message }}</span>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.agent-flow {
  display: flex;
  flex-direction: column;
  gap: 16px;
  height: 100%;
}
.flow-graph {
  display: flex;
  align-items: center;
  gap: 0;
  padding: 16px;
  background: var(--zs-bg);
  border-radius: 8px;
  overflow-x: auto;
}
.flow-node-wrap {
  display: flex;
  align-items: center;
  flex-shrink: 0;
}
.flow-node {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 4px;
  padding: 12px 16px;
  border-radius: 8px;
  background: #fff;
  border: 2px solid var(--zs-border);
  min-width: 120px;
  transition: all 0.3s;
}
.flow-node.status-running {
  border-color: var(--zs-primary);
  box-shadow: 0 0 0 4px rgba(26, 86, 168, 0.1);
}
.flow-node.status-success {
  border-color: var(--zs-success);
  background: #f0fdf4;
}
.flow-node.status-failed {
  border-color: var(--zs-danger);
  background: #fef2f2;
}
.node-icon {
  font-size: 20px;
}
.status-success .node-icon {
  color: var(--zs-success);
}
.status-failed .node-icon {
  color: var(--zs-danger);
}
.status-running .node-icon {
  color: var(--zs-primary);
}
.status-pending .node-icon {
  color: #94a3b8;
}
.node-label {
  font-size: 13px;
  font-weight: 600;
  white-space: nowrap;
}
.node-status {
  font-size: 11px;
  color: var(--zs-text-secondary);
}
.flow-connector {
  display: flex;
  align-items: center;
  margin: 0 4px;
  color: #cbd5e1;
}
.connector-line {
  width: 24px;
  height: 2px;
  background: #cbd5e1;
}
.connector-arrow {
  font-size: 12px;
}
.event-log {
  flex: 1;
  background: #fff;
  border: 1px solid var(--zs-border);
  border-radius: 8px;
  display: flex;
  flex-direction: column;
  min-height: 200px;
}
.log-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 8px 12px;
  border-bottom: 1px solid var(--zs-border);
  font-size: 13px;
  font-weight: 600;
}
.log-body {
  flex: 1;
  overflow-y: auto;
  padding: 8px 12px;
  font-family: 'JetBrains Mono', Consolas, monospace;
  font-size: 12px;
}
.log-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
  color: #94a3b8;
  padding: 24px;
}
.log-item {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 4px 0;
  border-bottom: 1px dashed #f1f5f9;
}
.log-time {
  color: #94a3b8;
  font-size: 11px;
  white-space: nowrap;
}
.log-agent {
  color: var(--zs-primary);
  font-weight: 500;
  white-space: nowrap;
}
.log-msg {
  color: var(--zs-text-secondary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
</style>
