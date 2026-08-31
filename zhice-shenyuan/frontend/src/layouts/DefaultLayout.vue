<script setup lang="ts">
import { RouterLink, useRoute, useRouter } from 'vue-router'
import { computed, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import { useAppStore } from '@/stores/app'
import { useAuthStore } from '@/stores/auth'

const route = useRoute()
const router = useRouter()
const appStore = useAppStore()
const authStore = useAuthStore()
const pageTitle = computed(() => (route.meta.title as string) || '智策深源')

const userLabel = computed(() => authStore.user?.display_name || authStore.user?.username || '')

function handleLogout() {
  authStore.logout()
  ElMessage.success('已退出登录')
  router.push('/')
}

onMounted(async () => {
  await appStore.loadHealth()
  // 有令牌时刷新登录态（判断管理员身份以展示知识库入口）
  if (authStore.isLoggedIn && !authStore.user) {
    await authStore.loadMe()
  }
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
          <RouterLink to="/workspace" class="nav-link">专业模式</RouterLink>
          <RouterLink to="/demo" class="nav-link">演示模式</RouterLink>
          <!-- 知识库入口：仅管理员可见 -->
          <RouterLink
            v-if="authStore.isAdmin"
            to="/knowledge"
            class="nav-link admin-link"
          >
            <el-icon><Notebook /></el-icon>
            <span>知识库</span>
          </RouterLink>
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

          <!-- 登录态 / 用户信息 -->
          <template v-if="authStore.isLoggedIn">
            <el-dropdown trigger="click" @command="(cmd: string) => cmd === 'logout' && handleLogout()">
              <div class="user-box">
                <el-avatar :size="28" class="user-avatar">
                  {{ userLabel.slice(0, 1).toUpperCase() }}
                </el-avatar>
                <span class="user-name">{{ userLabel }}</span>
                <el-tag
                  size="small"
                  :type="authStore.isAdmin ? 'danger' : 'info'"
                  effect="plain"
                >
                  {{ authStore.isAdmin ? '管理员' : '用户' }}
                </el-tag>
              </div>
              <template #dropdown>
                <el-dropdown-menu>
                  <el-dropdown-item disabled>
                    {{ userLabel }} · {{ authStore.isAdmin ? '管理员' : '非管理员' }}
                  </el-dropdown-item>
                  <el-dropdown-item command="logout" divided>
                    <el-icon><SwitchButton /></el-icon>退出登录
                  </el-dropdown-item>
                </el-dropdown-menu>
              </template>
            </el-dropdown>
          </template>
          <RouterLink v-else to="/login" class="login-btn">
            登录 / 注册
          </RouterLink>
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
  display: inline-flex;
  align-items: center;
  gap: 4px;
  text-decoration: none;
}
.nav-link:hover {
  background: var(--zs-bg);
  color: var(--zs-primary);
}
.nav-link.router-link-active {
  background: #ebf2ff;
  color: var(--zs-primary);
}
.admin-link {
  color: #c0392b;
}
.admin-link.router-link-active {
  background: #fdecea;
  color: #c0392b;
}
.header-right {
  display: flex;
  align-items: center;
  gap: 16px;
}
.user-box {
  display: flex;
  align-items: center;
  gap: 8px;
  cursor: pointer;
  padding: 4px 8px;
  border-radius: 8px;
  transition: background 0.2s;
}
.user-box:hover {
  background: var(--zs-bg);
}
.user-avatar {
  background: linear-gradient(135deg, #1a56a8, #0ea5e9);
  color: #fff;
  font-weight: 700;
}
.user-name {
  font-size: 14px;
  font-weight: 500;
  color: var(--zs-text);
  max-width: 120px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.login-btn {
  font-size: 14px;
  font-weight: 500;
  color: var(--zs-primary);
  text-decoration: none;
  padding: 6px 14px;
  border: 1px solid var(--zs-primary);
  border-radius: 6px;
  transition: all 0.2s;
}
.login-btn:hover {
  background: var(--zs-primary);
  color: #fff;
}
.main {
  flex: 1;
  overflow: auto;
}
</style>
