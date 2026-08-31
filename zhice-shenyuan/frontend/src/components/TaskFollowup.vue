<script setup lang="ts">
import { ref, onMounted, nextTick } from 'vue'
import { ElMessage } from 'element-plus'
import { submitFollowup, listFollowups } from '@/api'
import { toLocalDate } from '@/utils/datetime'
import type { FollowupOut } from '@/types/api'

const props = defineProps<{ taskId: string }>()

const question = ref('')
const loading = ref(false)
const list = ref<FollowupOut[]>([])
const listEl = ref<HTMLElement | null>(null)

onMounted(async () => {
  try {
    list.value = await listFollowups(props.taskId)
    await scrollToBottom()
  } catch (e) {
    console.error(e)
  }
})

async function scrollToBottom() {
  await nextTick()
  if (listEl.value) listEl.value.scrollTop = listEl.value.scrollHeight
}

async function ask() {
  const q = question.value.trim()
  if (!q) {
    ElMessage.warning('请输入追问内容')
    return
  }
  loading.value = true
  try {
    const record = await submitFollowup(props.taskId, q)
    list.value.push(record)
    question.value = ''
    await scrollToBottom()
  } catch (e) {
    console.error(e)
    ElMessage.error('追问失败，请稍后重试')
  } finally {
    loading.value = false
  }
}

function fmtTime(s: string) {
  return toLocalDate(s).toLocaleString('zh-CN', {
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
  })
}
</script>

<template>
  <div class="task-followup">
    <div ref="listEl" class="fu-list">
      <el-empty
        v-if="!list.length"
        description="暂无追问，输入问题并回车即可基于当前研究继续检索追问"
        :image-size="60"
      />
      <div v-for="item in list" :key="item.id" class="fu-item">
        <div class="fu-q">
          <span class="fu-badge q">问</span>
          <span class="fu-text">{{ item.question }}</span>
          <span class="fu-time">{{ fmtTime(item.created_at) }}</span>
        </div>
        <div class="fu-a">
          <span class="fu-badge a">答</span>
          <div class="fu-answer">{{ item.answer }}</div>
        </div>
        <el-collapse v-if="item.references && item.references.length" class="fu-refs">
          <el-collapse-item title="引用文献">
            <div v-for="(r, i) in item.references" :key="i" class="fu-ref">
              <el-tag size="small" type="info">[{{ r.rank }}]</el-tag>
              <span class="fu-ref-content">{{ r.content }}</span>
            </div>
          </el-collapse-item>
        </el-collapse>
      </div>
    </div>

    <div class="fu-input">
      <el-input
        v-model="question"
        type="textarea"
        :rows="6"
        resize="none"
        placeholder="针对当前研究继续提问，例如：进一步检索该构造带的应力场演化证据..."
        maxlength="4000"
        @keydown.enter.exact.prevent="ask"
      />
      <el-button
        type="primary"
        :loading="loading"
        :disabled="!question.trim()"
        @click="ask"
      >
        追问
      </el-button>
    </div>
  </div>
</template>

<style scoped>
.task-followup {
  display: flex;
  flex-direction: column;
  height: 100%;
  gap: 10px;
}
.fu-list {
  flex: 1;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding-right: 4px;
}
.fu-item {
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: 10px 12px;
  background: var(--zs-bg);
  border: 1px solid var(--zs-border);
  border-radius: 8px;
}
.fu-q {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  font-size: 13px;
  font-weight: 600;
  color: var(--zs-text);
}
.fu-a {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  font-size: 13px;
  color: var(--zs-text);
  line-height: 1.7;
}
.fu-answer {
  white-space: pre-wrap;
  word-break: break-word;
}
.fu-badge {
  flex-shrink: 0;
  width: 20px;
  height: 20px;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 12px;
  color: #fff;
}
.fu-badge.q {
  background: var(--zs-primary);
}
.fu-badge.a {
  background: #10b981;
}
.fu-time {
  margin-left: auto;
  font-size: 11px;
  color: var(--zs-text-secondary);
  font-weight: 400;
}
.fu-refs {
  margin-top: 4px;
}
.fu-ref {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  padding: 4px 0;
  font-size: 12px;
  color: var(--zs-text-secondary);
}
.fu-ref-content {
  flex: 1;
  line-height: 1.6;
  word-break: break-word;
}
.fu-input {
  display: flex;
  gap: 8px;
  align-items: flex-end;
}
.fu-input .el-textarea {
  flex: 1;
}
</style>
