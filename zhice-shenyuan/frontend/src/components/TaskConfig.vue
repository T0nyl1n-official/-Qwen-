<script setup lang="ts">
import { ref, watch } from 'vue'
import { useAppStore } from '@/stores/app'
import { useTaskStore } from '@/stores/task'
import { ElMessage } from 'element-plus'

const appStore = useAppStore()
const taskStore = useTaskStore()

const directions = [
  '储层预测',
  '油气藏识别',
  '甜点区预测',
  '异常地质体识别',
  '勘探风险评估',
  '自定义方向',
]

const defaultQuestions = [
  '某盆地深层碳酸盐岩储层发育主控因素是什么？',
  '如何融合多源数据预测深层碳酸盐岩甜点区？',
  '构造转换带为何成为有利储集相带？',
]

function fillExample() {
  taskStore.researchQuestion = defaultQuestions[0]
  taskStore.direction = '甜点区预测'
  taskStore.taskTitle = '深层碳酸盐岩储层甜点区预测'
  ElMessage.success('已加载示例问题')
}

async function start() {
  if (!taskStore.researchQuestion.trim()) {
    ElMessage.warning('请输入研究问题')
    return
  }
  const projectId = appStore.currentProject?.id
  if (!projectId) {
    ElMessage.error('项目未就绪')
    return
  }
  try {
    await taskStore.startTask(projectId)
    ElMessage.success('任务已启动')
  } catch (e) {
    console.error(e)
  }
}
</script>

<template>
  <div class="task-config">
    <el-form label-position="top" size="small">
      <el-form-item label="任务标题">
        <el-input
          v-model="taskStore.taskTitle"
          placeholder="例如：深层碳酸盐岩储层甜点区预测"
          clearable
        />
      </el-form-item>

      <el-form-item label="研究方向">
        <el-select v-model="taskStore.direction" style="width: 100%">
          <el-option
            v-for="d in directions"
            :key="d"
            :label="d"
            :value="d"
          />
        </el-select>
      </el-form-item>

      <el-form-item label="研究问题">
        <el-input
          v-model="taskStore.researchQuestion"
          type="textarea"
          :rows="4"
          placeholder="例如：某盆地深层碳酸盐岩储层发育主控因素是什么？"
          maxlength="500"
          show-word-limit
        />
      </el-form-item>

      <el-form-item>
        <div class="example-link" @click="fillExample">
          <el-icon><MagicStick /></el-icon>
          <span>加载示例问题</span>
        </div>
      </el-form-item>

      <el-form-item>
        <el-button
          type="primary"
          style="width: 100%"
          :loading="taskStore.isRunning"
          @click="start"
        >
          <el-icon><VideoPlay /></el-icon>
          <span>{{ taskStore.isRunning ? '运行中...' : '启动智能体' }}</span>
        </el-button>
      </el-form-item>
    </el-form>
  </div>
</template>

<style scoped>
.task-config {
  width: 100%;
}
.example-link {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  color: var(--zs-primary);
  cursor: pointer;
  font-size: 13px;
}
.example-link:hover {
  text-decoration: underline;
}
</style>
