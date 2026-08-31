<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import { useTaskStore } from '@/stores/task'
import { submitFeedback, listFeedbacks } from '@/api'
import { toLocalDate } from '@/utils/datetime'
import { FEEDBACK_OPTIONS } from '@/types/api'
import type { FeedbackOut } from '@/types/api'

const props = defineProps<{ taskId: string }>()
const taskStore = useTaskStore()
const selectedFeedback = ref('')
const comment = ref('')
const submitting = ref(false)
const history = ref<FeedbackOut[]>([])

onMounted(async () => {
  try {
    history.value = await listFeedbacks(props.taskId)
  } catch (e) {
    console.error(e)
  }
})

async function submit() {
  if (!selectedFeedback.value) {
    ElMessage.warning('请选择反馈类型')
    return
  }
  submitting.value = true
  try {
    await submitFeedback(props.taskId, {
      feedback_type: selectedFeedback.value,
      user_comment: comment.value || null,
    })
    ElMessage.success('反馈已提交，开始迭代...')
    history.value = await listFeedbacks(props.taskId)
    selectedFeedback.value = ''
    comment.value = ''
  } catch (e) {
    console.error(e)
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <div class="feedback-panel">
    <div class="fb-section">
      <div class="fb-title">选择反馈方向</div>
      <div class="fb-options">
        <div
          v-for="opt in FEEDBACK_OPTIONS"
          :key="opt.value"
          class="fb-option"
          :class="{ active: selectedFeedback === opt.value }"
          @click="selectedFeedback = opt.value"
        >
          <el-icon><component :is="opt.icon" /></el-icon>
          <span>{{ opt.label }}</span>
        </div>
      </div>
    </div>

    <div class="fb-section">
      <div class="fb-title">补充说明（可选）</div>
      <el-input
        v-model="comment"
        type="textarea"
        :rows="3"
        placeholder="例如：请重点加强构造转换带的力学机制分析..."
        maxlength="500"
        show-word-limit
      />
    </div>

    <el-button
      type="primary"
      style="width: 100%"
      :loading="submitting"
      @click="submit"
    >
      提交反馈并触发迭代
    </el-button>

    <div class="fb-history" v-if="history.length">
      <div class="fb-title">反馈历史</div>
      <div v-for="h in history" :key="h.id" class="fb-item">
        <el-tag size="small" type="warning">{{ h.feedback_type }}</el-tag>
        <span class="fb-time">{{ toLocalDate(h.created_at).toLocaleString() }}</span>
        <div class="fb-comment" v-if="h.user_comment">{{ h.user_comment }}</div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.feedback-panel {
  display: flex;
  flex-direction: column;
  gap: 14px;
  padding: 4px 0;
}
.fb-section {
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.fb-title {
  font-size: 12px;
  font-weight: 600;
  color: var(--zs-text-secondary);
}
.fb-options {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 6px;
}
.fb-option {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 8px 10px;
  background: var(--zs-bg);
  border: 1px solid var(--zs-border);
  border-radius: 6px;
  font-size: 12px;
  cursor: pointer;
  transition: all 0.2s;
}
.fb-option:hover {
  border-color: var(--zs-primary);
}
.fb-option.active {
  background: #ebf2ff;
  border-color: var(--zs-primary);
  color: var(--zs-primary);
}
.fb-history {
  border-top: 1px dashed var(--zs-border);
  padding-top: 12px;
}
.fb-item {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  padding: 6px 0;
  font-size: 12px;
}
.fb-time {
  color: var(--zs-text-secondary);
  font-size: 11px;
}
.fb-comment {
  width: 100%;
  color: var(--zs-text);
  padding-left: 4px;
}
</style>
