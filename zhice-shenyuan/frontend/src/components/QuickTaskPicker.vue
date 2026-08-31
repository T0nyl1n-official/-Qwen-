<script setup lang="ts">
import { ref, onMounted, computed } from 'vue'
import { listTasks } from '@/api'
import { toLocalDate } from '@/utils/datetime'
import type { TaskOut } from '@/types/api'

const props = defineProps<{ modelValue: string[] }>()
const emit = defineEmits<{ (e: 'update:modelValue', v: string[]): void }>()

const tasks = ref<TaskOut[]>([])
const loading = ref(false)
const expanded = ref(false)

// 仅展示已完成（success）的专家模式任务
const completedTasks = computed(() =>
  tasks.value
    .filter((t) => t.status === 'success')
    .sort((a, b) => (a.created_at < b.created_at ? 1 : -1)),
)

onMounted(loadTasks)

async function loadTasks() {
  loading.value = true
  try {
    tasks.value = await listTasks({ status: 'success' })
  } catch (e) {
    console.error('[QuickTaskPicker] 加载任务列表失败', e)
  } finally {
    loading.value = false
  }
}

function toggle(id: string) {
  const idx = props.modelValue.indexOf(id)
  if (idx >= 0) {
    emit(
      'update:modelValue',
      props.modelValue.filter((x) => x !== id),
    )
  } else {
    emit('update:modelValue', [...props.modelValue, id])
  }
}

function onToggleBar() {
  expanded.value = !expanded.value
  // 首次展开时若尚无数据则重新拉取（任务可能刚在后台完成）
  if (expanded.value && !tasks.value.length && !loading.value) {
    loadTasks()
  }
}

function clearAll() {
  emit('update:modelValue', [])
}

function fmtTime(s: string) {
  return toLocalDate(s).toLocaleString('zh-CN', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
  })
}
</script>

<template>
  <div class="qp-picker" :class="{ expanded }">
    <!-- 折叠栏 -->
    <div class="qp-bar" @click="onToggleBar">
      <el-icon class="qp-bar-icon"><FolderOpened /></el-icon>
      <span class="qp-bar-title">基于已完成专家任务探究 / 追问</span>
      <span v-if="modelValue.length" class="qp-count">
        已选 {{ modelValue.length }} 项
      </span>
      <el-icon class="qp-chevron" :class="{ open: expanded }">
        <ArrowDown />
      </el-icon>
    </div>

    <Transition name="qp-fade">
      <div v-if="expanded" class="qp-body">
        <div v-if="loading" v-loading="loading" class="qp-loading" />
        <el-empty
          v-else-if="!completedTasks.length"
          description="暂无已完成任务，可先到专业模式完成任务后再来展开探究"
          :image-size="50"
        />
        <div v-else class="qp-grid">
          <div
            v-for="t in completedTasks"
            :key="t.id"
            class="qp-item"
            :class="{ checked: modelValue.includes(t.id) }"
            @click="toggle(t.id)"
          >
            <div class="qp-item-top">
              <span class="qp-check">
                <el-icon v-if="modelValue.includes(t.id)"><Check /></el-icon>
              </span>
              <span class="qp-item-title">{{ t.title }}</span>
            </div>
            <div class="qp-item-meta">
              <el-tag size="small" type="primary" effect="plain" class="qp-code">
                {{ t.task_code || `ID: ${t.id.slice(0, 8)}` }}
              </el-tag>
              <span class="qp-item-time">{{ fmtTime(t.created_at) }}</span>
            </div>
          </div>
        </div>
        <div v-if="modelValue.length" class="qp-footer">
          <span class="qp-hint">支持多选，将基于所选任务成果与记忆展开探究</span>
          <el-button size="small" text type="primary" @click.stop="clearAll">
            清空选择
          </el-button>
        </div>
      </div>
    </Transition>
  </div>
</template>

<style scoped>
.qp-picker {
  border: 1px solid var(--zs-border);
  border-radius: 10px;
  background: #fff;
  overflow: hidden;
  transition: box-shadow 0.25s;
}
.qp-picker:hover {
  box-shadow: 0 2px 10px rgba(26, 86, 168, 0.08);
}
.qp-bar {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 12px;
  cursor: pointer;
  user-select: none;
  transition: background 0.2s;
}
.qp-bar:hover {
  background: #f5f8ff;
}
.qp-bar-icon {
  color: var(--zs-primary);
}
.qp-bar-title {
  font-size: 13px;
  font-weight: 600;
  color: var(--zs-text);
}
.qp-count {
  font-size: 12px;
  color: var(--zs-primary);
  background: #ebf2ff;
  padding: 1px 8px;
  border-radius: 10px;
}
.qp-chevron {
  margin-left: auto;
  font-size: 12px;
  color: var(--zs-text-secondary);
  transition: transform 0.25s;
}
.qp-chevron.open {
  transform: rotate(180deg);
}
.qp-body {
  padding: 4px 10px 10px;
  border-top: 1px dashed var(--zs-border);
}
.qp-loading {
  height: 60px;
}
.qp-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(220px, 1fr));
  gap: 8px;
  max-height: 220px;
  overflow-y: auto;
}
.qp-item {
  border: 1px solid var(--zs-border);
  border-radius: 8px;
  padding: 8px 10px;
  cursor: pointer;
  transition: all 0.2s;
  background: #fafbfc;
}
.qp-item:hover {
  border-color: var(--zs-primary);
  background: #f5f8ff;
}
.qp-item.checked {
  border-color: var(--zs-primary);
  background: #ebf2ff;
  box-shadow: 0 0 0 1px var(--zs-primary) inset;
}
.qp-item-top {
  display: flex;
  align-items: flex-start;
  gap: 6px;
}
.qp-check {
  flex-shrink: 0;
  width: 16px;
  height: 16px;
  margin-top: 1px;
  border-radius: 4px;
  border: 1.5px solid #c4ccd8;
  display: flex;
  align-items: center;
  justify-content: center;
  color: #fff;
  font-size: 11px;
  transition: all 0.2s;
}
.qp-item.checked .qp-check {
  background: var(--zs-primary);
  border-color: var(--zs-primary);
}
.qp-item-title {
  flex: 1;
  font-size: 13px;
  font-weight: 500;
  color: var(--zs-text);
  line-height: 1.4;
  word-break: break-word;
}
.qp-item-meta {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-top: 6px;
  padding-left: 22px;
}
.qp-code {
  flex-shrink: 0;
}
.qp-item-time {
  font-size: 11px;
  color: var(--zs-text-secondary);
}
.qp-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-top: 8px;
}
.qp-hint {
  font-size: 12px;
  color: var(--zs-text-secondary);
}
/* 展开过渡 */
.qp-fade-enter-active,
.qp-fade-leave-active {
  transition: opacity 0.25s, transform 0.25s;
}
.qp-fade-enter-from,
.qp-fade-leave-to {
  opacity: 0;
  transform: translateY(-6px);
}
</style>
