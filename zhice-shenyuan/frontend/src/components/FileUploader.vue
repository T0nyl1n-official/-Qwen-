<script setup lang="ts">
import { ref, computed } from 'vue'
import { ElMessage } from 'element-plus'
import type { FileOut } from '@/types/api'
import { useTaskStore } from '@/stores/task'
import { useAppStore } from '@/stores/app'

const taskStore = useTaskStore()
const appStore = useAppStore()
const uploading = ref(false)
const dragOver = ref(false)

const accept = '.pdf,.csv,.xlsx,.png,.jpg,.jpeg,.txt,.md,.segy,.sgy'

async function handleFiles(files: File[]) {
  if (!files.length) return
  const projectId = appStore.currentProject?.id
  if (!projectId) {
    ElMessage.warning('项目未就绪，请稍后重试')
    return
  }
  uploading.value = true
  try {
    await taskStore.uploadFiles(projectId, files)
    ElMessage.success(`已上传 ${files.length} 个文件`)
  } catch (e) {
    console.error(e)
  } finally {
    uploading.value = false
  }
}

function onDrop(e: DragEvent) {
  dragOver.value = false
  const files = Array.from(e.dataTransfer?.files || [])
  handleFiles(files)
}

function onFileInput(e: Event) {
  const input = e.target as HTMLInputElement
  const files = Array.from(input.files || [])
  handleFiles(files)
  input.value = ''
}

function fileTypeIcon(type: string): string {
  const map: Record<string, string> = {
    pdf: 'Document',
    csv: 'Grid',
    excel: 'Grid',
    image: 'Picture',
    text: 'Tickets',
    seg_y: 'Film',
    other: 'Document',
  }
  return map[type] || 'Document'
}

function formatSize(size: number): string {
  if (size < 1024) return `${size} B`
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KB`
  return `${(size / 1024 / 1024).toFixed(2)} MB`
}
</script>

<template>
  <div class="uploader">
    <div
      class="drop-zone"
      :class="{ active: dragOver }"
      @dragover.prevent="dragOver = true"
      @dragleave="dragOver = false"
      @drop.prevent="onDrop"
    >
      <el-icon size="32" color="#94a3b8"><Upload /></el-icon>
      <p class="drop-text">拖拽文件到此处或</p>
      <label class="upload-btn">
        <input
          type="file"
          multiple
          :accept="accept"
          @change="onFileInput"
          style="display: none"
        />
        <el-button type="primary" size="small" :loading="uploading">
          选择文件
        </el-button>
      </label>
      <p class="drop-hint">支持 PDF / CSV / Excel / 图片 / TXT / SEG-Y</p>
    </div>

    <div class="file-list" v-if="taskStore.files.length">
      <div
        v-for="f in taskStore.files"
        :key="f.id"
        class="file-item"
      >
        <el-icon :size="18" color="#1a56a8">
          <component :is="fileTypeIcon(f.file_type)" />
        </el-icon>
        <div class="file-info">
          <div class="file-name" :title="f.filename">{{ f.filename }}</div>
          <div class="file-meta">
            {{ f.file_type.toUpperCase() }} · {{ formatSize(f.size) }}
          </div>
        </div>
        <el-tag
          :type="f.parsed ? 'success' : 'info'"
          size="small"
          effect="plain"
        >
          {{ f.parsed ? '已解析' : '待解析' }}
        </el-tag>
      </div>
    </div>
    <el-empty
      v-else
      description="尚未上传文件"
      :image-size="60"
    />
  </div>
</template>

<style scoped>
.uploader {
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.drop-zone {
  border: 2px dashed var(--zs-border);
  border-radius: 8px;
  padding: 20px 16px;
  text-align: center;
  transition: all 0.2s;
  background: var(--zs-bg);
}
.drop-zone.active {
  border-color: var(--zs-primary);
  background: #ebf2ff;
}
.drop-text {
  font-size: 13px;
  color: var(--zs-text-secondary);
  margin: 8px 0;
}
.drop-hint {
  font-size: 11px;
  color: #94a3b8;
  margin-top: 4px;
}
.file-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
  max-height: 240px;
  overflow-y: auto;
}
.file-item {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 8px 10px;
  background: #fff;
  border: 1px solid var(--zs-border);
  border-radius: 6px;
}
.file-info {
  flex: 1;
  min-width: 0;
}
.file-name {
  font-size: 13px;
  font-weight: 500;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.file-meta {
  font-size: 11px;
  color: var(--zs-text-secondary);
  margin-top: 2px;
}
</style>
