<script setup lang="ts">
import { onMounted, ref, reactive } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { useAppStore } from '@/stores/app'
import { getSettings, updateSettings } from '@/api'
import type { SettingsOut, SettingsUpdate } from '@/api'
import type { SystemMeta } from '@/types/api'

const router = useRouter()
const appStore = useAppStore()
const meta = ref<SystemMeta | null>(null)

// 设置面板状态
const settingsLoading = ref(false)
const saving = ref(false)
const settings = reactive<SettingsOut>({
  use_mock_llm: true,
  qwen_model: 'qwen-max',
  qwen_vl_model: 'qwen-vl-max',
  qwen_embed_model: 'text-embedding-v2',
  qwen_timeout: 60,
  qwen_max_retries: 3,
  dashscope_api_key_configured: false,
})

const QWEN_MODELS = [
  { value: 'qwen-max', label: 'Qwen-Max（最强，适合复杂推理）' },
  { value: 'qwen-plus', label: 'Qwen-Plus（均衡）' },
  { value: 'qwen-turbo', label: 'Qwen-Turbo（快速，适合轻量任务）' },
]

onMounted(async () => {
  meta.value = await appStore.loadMeta()
  await loadSettings()
})

async function loadSettings() {
  settingsLoading.value = true
  try {
    const s = await getSettings()
    Object.assign(settings, s)
  } catch (e) {
    console.error('加载设置失败:', e)
  } finally {
    settingsLoading.value = false
  }
}

async function handleSaveSettings() {
  saving.value = true
  try {
    const payload: SettingsUpdate = {
      use_mock_llm: settings.use_mock_llm,
      qwen_model: settings.qwen_model,
      qwen_timeout: settings.qwen_timeout,
      qwen_max_retries: settings.qwen_max_retries,
    }
    const res = await updateSettings(payload)
    Object.assign(settings, res.settings)
    // 刷新健康状态，使页头模式指示器实时更新
    await appStore.loadHealth()
    ElMessage.success('设置已保存并强制应用')
  } catch (e) {
    ElMessage.error('保存失败：' + (e as Error).message)
  } finally {
    saving.value = false
  }
}

function goWorkspace() {
  router.push('/workspace')
}

function goQuick() {
  router.push('/quick')
}

function goDemo() {
  router.push('/demo')
}
</script>

<template>
  <div class="home">
    <!-- Hero -->
    <section class="hero">
      <div class="hero-bg"></div>
      <div class="hero-content">
        <el-tag type="primary" effect="dark" round size="large" class="hero-badge">
          AI Scientist · 油气勘探
        </el-tag>
        <h1 class="hero-title">
          <span class="zs-gradient-text">{{ meta?.app_name || '智策深源' }}</span>
        </h1>
        <p class="hero-subtitle">
          {{ meta?.subtitle || '基于 Qwen 多智能体协同的油气勘探多模态数据智能挖掘与科学假设自驱生成系统' }}
        </p>
        <div class="hero-actions">
          <el-button type="primary" size="large" round @click="goWorkspace">
            <el-icon><Monitor /></el-icon>
            <span>进入专业模式</span>
          </el-button>
          <el-button size="large" round @click="goQuick">
            <el-icon><ChatDotRound /></el-icon>
            <span>快速模式</span>
          </el-button>
          <el-button size="large" round @click="goDemo">
            <el-icon><VideoPlay /></el-icon>
            <span>演示模式</span>
          </el-button>
        </div>
      </div>
    </section>

    <!-- 设置面板 -->
    <section class="section section-settings">
      <h2 class="section-title">系统设置</h2>
      <div class="settings-card" v-loading="settingsLoading">
        <div class="settings-row">
          <div class="settings-label">
            <span class="label-title">运行模式</span>
            <span class="label-desc">切换 Mock 预置数据 / 真实 Qwen API 调用</span>
          </div>
          <div class="settings-control">
            <el-switch
              v-model="settings.use_mock_llm"
              :active-value="false"
              :inactive-value="true"
              active-text="真实模式"
              inactive-text="Mock 模式"
              inline-prompt
              style="--el-switch-on-color: #10b981"
            />
          </div>
        </div>

        <div class="settings-row">
          <div class="settings-label">
            <span class="label-title">Qwen 模型</span>
            <span class="label-desc">文本对话使用的主模型</span>
          </div>
          <div class="settings-control">
            <el-select v-model="settings.qwen_model" style="width: 280px">
              <el-option
                v-for="m in QWEN_MODELS"
                :key="m.value"
                :label="m.label"
                :value="m.value"
              />
            </el-select>
          </div>
        </div>

        <div class="settings-row">
          <div class="settings-label">
            <span class="label-title">请求超时（秒）</span>
            <span class="label-desc">单次 Qwen API 调用的最长等待时间</span>
          </div>
          <div class="settings-control">
            <el-input-number
              v-model="settings.qwen_timeout"
              :min="5"
              :max="300"
              :step="5"
            />
          </div>
        </div>

        <div class="settings-row">
          <div class="settings-label">
            <span class="label-title">重试次数</span>
            <span class="label-desc">调用失败后的重试上限</span>
          </div>
          <div class="settings-control">
            <el-input-number
              v-model="settings.qwen_max_retries"
              :min="0"
              :max="10"
            />
          </div>
        </div>

        <div class="settings-row">
          <div class="settings-label">
            <span class="label-title">API Key 状态</span>
            <span class="label-desc">阿里云百炼 DashScope 密钥</span>
          </div>
          <div class="settings-control">
            <el-tag
              :type="settings.dashscope_api_key_configured ? 'success' : 'warning'"
              effect="plain"
            >
              {{ settings.dashscope_api_key_configured ? '已配置' : '未配置' }}
            </el-tag>
          </div>
        </div>

        <div class="settings-actions">
          <el-button
            type="primary"
            :loading="saving"
            @click="handleSaveSettings"
          >
            <el-icon><Check /></el-icon>
            <span style="margin-left: 4px">保存并强制应用</span>
          </el-button>
          <el-button @click="loadSettings" :disabled="saving">重置</el-button>
        </div>

        <div class="settings-tip">
          <el-icon><InfoFilled /></el-icon>
          <span>保存后配置写入 .env 文件，并立即重建 Qwen 客户端。正在执行的任务不受影响，新任务使用新配置。</span>
        </div>
      </div>
    </section>

    <!-- 能力卡片 -->
    <section class="section">
      <h2 class="section-title">核心能力</h2>
      <div class="cap-grid">
        <div
          v-for="cap in meta?.capabilities || []"
          :key="cap.key"
          class="cap-card"
        >
          <div class="cap-icon">
            <el-icon size="28">
              <component :is="cap.key === 'multimodal' ? 'Files' : cap.key === 'multi_agent' ? 'Connection' : cap.key === 'hypothesis' ? 'MagicStick' : 'Refresh'" />
            </el-icon>
          </div>
          <h3>{{ cap.title }}</h3>
          <p>{{ cap.desc }}</p>
        </div>
      </div>
    </section>

    <!-- 闭环流程 -->
    <section class="section section-alt">
      <h2 class="section-title">业务闭环</h2>
      <div class="flow">
        <div class="flow-step">
          <div class="flow-num">1</div>
          <div class="flow-label">数据输入</div>
          <div class="flow-desc">PDF 文献 / CSV 测井 / 地震剖面图 / 盆地说明</div>
        </div>
        <div class="flow-arrow">→</div>
        <div class="flow-step">
          <div class="flow-num">2</div>
          <div class="flow-label">多智能体协同</div>
          <div class="flow-desc">文献挖掘 · 数据分析 · 地质专家 · 假设生成 · 批判审稿</div>
        </div>
        <div class="flow-arrow">→</div>
        <div class="flow-step">
          <div class="flow-num">3</div>
          <div class="flow-label">科学假设</div>
          <div class="flow-desc">12 字段标准化研究计划，证据链可追溯</div>
        </div>
        <div class="flow-arrow">→</div>
        <div class="flow-step">
          <div class="flow-num">4</div>
          <div class="flow-label">人在回路</div>
          <div class="flow-desc">反馈方向调整 · 补充文献 · 重新设计实验</div>
        </div>
      </div>
    </section>

    <!-- 比赛亮点 -->
    <section class="section">
      <h2 class="section-title">比赛亮点</h2>
      <ul class="highlights">
        <li v-for="(h, i) in meta?.highlights || []" :key="i">
          <el-icon color="#1a56a8"><CircleCheckFilled /></el-icon>
          <span>{{ h }}</span>
        </li>
      </ul>
    </section>
  </div>
</template>

<style scoped>
.home {
  min-height: 100%;
}
.hero {
  position: relative;
  padding: 80px 24px 64px;
  text-align: center;
  overflow: hidden;
}
.hero-bg {
  position: absolute;
  inset: 0;
  background: radial-gradient(
      ellipse at top,
      rgba(26, 86, 168, 0.08) 0%,
      transparent 60%
    ),
    linear-gradient(180deg, #f5f7fa 0%, #fff 100%);
  z-index: -1;
}
.hero-badge {
  margin-bottom: 24px;
}
.hero-title {
  font-size: 56px;
  font-weight: 800;
  margin-bottom: 16px;
  letter-spacing: -1px;
}
.hero-subtitle {
  font-size: 18px;
  color: var(--zs-text-secondary);
  max-width: 720px;
  margin: 0 auto 40px;
  line-height: 1.6;
}
.hero-actions {
  display: flex;
  gap: 16px;
  justify-content: center;
}
.section {
  max-width: 1200px;
  margin: 0 auto;
  padding: 56px 24px;
}
.section-alt {
  max-width: 100%;
  background: #fff;
  border-top: 1px solid var(--zs-border);
  border-bottom: 1px solid var(--zs-border);
}
.section-title {
  font-size: 28px;
  font-weight: 700;
  text-align: center;
  margin-bottom: 40px;
  color: var(--zs-text);
}
.cap-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(260px, 1fr));
  gap: 20px;
}
.cap-card {
  background: #fff;
  border: 1px solid var(--zs-border);
  border-radius: 12px;
  padding: 28px 24px;
  transition: all 0.3s;
}
.cap-card:hover {
  border-color: var(--zs-primary);
  box-shadow: 0 8px 24px rgba(26, 86, 168, 0.12);
  transform: translateY(-2px);
}
.cap-icon {
  width: 56px;
  height: 56px;
  border-radius: 12px;
  background: linear-gradient(135deg, #ebf2ff, #dbeafe);
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--zs-primary);
  margin-bottom: 16px;
}
.cap-card h3 {
  font-size: 18px;
  font-weight: 600;
  margin-bottom: 8px;
}
.cap-card p {
  font-size: 14px;
  color: var(--zs-text-secondary);
  line-height: 1.6;
}
.flow {
  display: flex;
  align-items: center;
  justify-content: center;
  flex-wrap: wrap;
  gap: 12px;
}
.flow-step {
  flex: 1;
  min-width: 200px;
  max-width: 260px;
  text-align: center;
  background: var(--zs-bg);
  border-radius: 12px;
  padding: 24px 16px;
}
.flow-num {
  width: 36px;
  height: 36px;
  margin: 0 auto 12px;
  background: var(--zs-primary);
  color: #fff;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  font-weight: 700;
}
.flow-label {
  font-size: 16px;
  font-weight: 600;
  margin-bottom: 6px;
}
.flow-desc {
  font-size: 12px;
  color: var(--zs-text-secondary);
  line-height: 1.5;
}
.flow-arrow {
  font-size: 24px;
  color: var(--zs-primary);
  font-weight: 300;
}
.highlights {
  list-style: none;
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(360px, 1fr));
  gap: 16px;
}
.highlights li {
  display: flex;
  align-items: center;
  gap: 10px;
  background: #fff;
  border: 1px solid var(--zs-border);
  border-radius: 8px;
  padding: 16px 20px;
  font-size: 14px;
}
.section-settings {
  max-width: 800px;
}
.settings-card {
  background: #fff;
  border: 1px solid var(--zs-border);
  border-radius: 12px;
  padding: 24px;
}
.settings-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 14px 0;
  border-bottom: 1px solid #f1f5f9;
}
.settings-row:last-of-type {
  border-bottom: none;
}
.settings-label {
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.label-title {
  font-size: 14px;
  font-weight: 600;
  color: var(--zs-text);
}
.label-desc {
  font-size: 12px;
  color: var(--zs-text-secondary);
}
.settings-control {
  display: flex;
  align-items: center;
}
.settings-actions {
  display: flex;
  gap: 12px;
  margin-top: 20px;
  padding-top: 20px;
  border-top: 1px solid var(--zs-border);
}
.settings-tip {
  display: flex;
  align-items: flex-start;
  gap: 6px;
  margin-top: 12px;
  padding: 10px 12px;
  background: #f0f9ff;
  border-radius: 6px;
  font-size: 12px;
  color: var(--zs-text-secondary);
  line-height: 1.5;
}
.settings-tip .el-icon {
  color: var(--zs-primary);
  flex-shrink: 0;
  margin-top: 2px;
}
</style>
