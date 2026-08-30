<script setup lang="ts">
import { RouterLink, useRoute } from 'vue-router'
import { computed, onMounted } from 'vue'
import { useAppStore } from '@/stores/app'

const route = useRoute()
const appStore = useAppStore()
const pageTitle = computed(() => (route.meta.title as string) || '智策深源')

onMounted(async () => {
  await appStore.loadHealth()
})
</script>

<template>
  <div class="layout">
    <header class="header">
      <div class="header-inner">
        <RouterLink to="/" class="logo">
          <span class="logo-icon">智</span>
          <span class="logo-text">智策深源</span>
        </RouterLink>
        <nav class="nav">
          <RouterLink to="/" class="nav-link">首页</RouterLink>
          <RouterLink to="/quick" class="nav-link">快速模式</RouterLink>
          <RouterLink to="/workspace" class="nav-link">工作台</RouterLink>
          <RouterLink to="/demo" class="nav-link">演示模式</RouterLink>
        </nav>
        <div class="header-right">
          <el-tooltip
            :content="appStore.isMockMode
              ? '当前为 Mock 模式：返回预置数据，不调用 Qwen API'
              : '当前为真实模式：调用阿里云百炼 Qwen API'"
            placement="bottom"
          >
            <el-tag
              :type="appStore.isMockMode ? 'warning' : 'success'"
              effect="dark"
              size="small"
            >
              <el-icon><Cpu /></el-icon>
              <span style="margin-left: 4px">
                {{ appStore.isMockMode ? 'Mock 模式' : 'Qwen 真实模式' }}
              </span>
            </el-tag>
          </el-tooltip>
        </div>
      </div>
    </header>
    <main class="main">
      <slot />
    </main>
  </div>
</template>

<style scoped>
.layout {
  height: 100%;
  display: flex;
  flex-direction: column;
}
.header {
  height: 56px;
  background: #fff;
  border-bottom: 1px solid var(--zs-border);
  flex-shrink: 0;
  position: sticky;
  top: 0;
  z-index: 100;
}
.header-inner {
  max-width: 1600px;
  margin: 0 auto;
  height: 100%;
  display: flex;
  align-items: center;
  padding: 0 24px;
  gap: 32px;
}
.logo {
  display: flex;
  align-items: center;
  gap: 8px;
  text-decoration: none;
}
.logo-icon {
  width: 32px;
  height: 32px;
  background: linear-gradient(135deg, #1a56a8, #0ea5e9);
  border-radius: 8px;
  display: flex;
  align-items: center;
  justify-content: center;
  color: #fff;
  font-weight: 700;
  font-size: 18px;
}
.logo-text {
  font-size: 18px;
  font-weight: 700;
  color: var(--zs-text);
}
.nav {
  display: flex;
  gap: 4px;
  flex: 1;
}
.nav-link {
  padding: 6px 16px;
  border-radius: 6px;
  color: var(--zs-text-secondary);
  font-size: 14px;
  font-weight: 500;
  transition: all 0.2s;
}
.nav-link:hover {
  background: var(--zs-bg);
  color: var(--zs-primary);
  text-decoration: none;
}
.nav-link.router-link-active {
  background: #ebf2ff;
  color: var(--zs-primary);
}
.main {
  flex: 1;
  overflow: auto;
}
</style>
