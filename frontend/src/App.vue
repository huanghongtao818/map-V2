<template>
  <el-config-provider :locale="zhCn">
    <div class="app">
      <!-- 封面页：全屏独立展示，无导航栏/页脚 -->
      <template v-if="isCoverPage">
        <router-view v-slot="{ Component }">
          <component :is="Component" />
        </router-view>
      </template>

      <!-- 其他页面：带导航栏+页脚 -->
      <el-container v-else>
        <el-header>
          <div class="header-content">
            <div class="header-left">
              <router-link :to="{ name: 'home' }" class="logo">
                <img src="@/assets/logo.png" alt="Logo" class="logo-image">
                <span class="logo-text">湖北历史地图资源库</span>
              </router-link>
              <div class="nav-menu">
                <router-link
                  v-for="nav in visibleNavItems"
                  :key="nav.name"
                  :to="{ name: nav.name }"
                  class="nav-item"
                  :class="{ 'nav-item-active': isRouteActive(nav.name) }"
                >
                  {{ nav.label }}
                </router-link>
              </div>
            </div>
            <div class="header-right">
              <template v-if="userStore.isLoggedIn">
                <el-dropdown>
                  <span class="user-info">
                    <el-icon class="user-icon"><User /></el-icon>
                    <span class="username">{{ userStore.username }}</span>
                    <el-icon class="el-icon--right">
                      <arrow-down />
                    </el-icon>
                  </span>
                  <template #dropdown>
                    <el-dropdown-menu>
                      <el-dropdown-item @click="router.push('/user')">
                        个人中心
                      </el-dropdown-item>
                      <el-dropdown-item @click="handleLogout">
                        退出登录
                      </el-dropdown-item>
                    </el-dropdown-menu>
                  </template>
                </el-dropdown>
              </template>
              <template v-else>
                <el-button type="primary" @click="showLoginDialog">
                  <el-icon class="login-icon"><User /></el-icon>
                  <span class="login-text">登录</span>
                </el-button>
              </template>
            </div>
          </div>
        </el-header>

        <el-main>
          <router-view v-slot="{ Component }">
            <transition name="fade" mode="out-in">
              <component :is="Component" />
            </transition>
          </router-view>
        </el-main>

        <el-footer>
          <div class="footer-content">
            <p>© 2026 湖北历史地图资源库. All rights reserved.</p>
          </div>
        </el-footer>
      </el-container>

      <!-- 登录对话框 -->
      <login-dialog
        v-model="loginDialogVisible"
        @success="handleLoginSuccess"
      />
    </div>
  </el-config-provider>
</template>

<script setup lang="ts">
import { ref, computed } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { ElMessage } from 'element-plus'
import { ArrowDown, User } from '@element-plus/icons-vue'
import zhCn from 'element-plus/dist/locale/zh-cn.mjs'
import { useUserStore } from '@/stores/user'
import LoginDialog from '@/components/LoginDialog.vue'

const router = useRouter()
const route = useRoute()
const userStore = useUserStore()
const loginDialogVisible = ref(false)

// 封面页判断（无导航栏/页脚）
const isCoverPage = computed(() => {
  return route.name === 'home' || route.name === 'home-empty' || route.name === 'cover-empty'
})

// 导航项配置
const navItems: Array<{ name: string; label: string; requiresAuth?: boolean }> = [
  { name: 'home', label: '首页' },
  { name: 'browse', label: '浏览地图' },
  { name: 'compare', label: '地图对比' },
  { name: 'map-import', label: '批量录入', requiresAuth: true },
  { name: 'upload-recognize', label: '上传识别', requiresAuth: true },
  { name: 'ai-center', label: 'AI识别中心', requiresAuth: true }
]

// 根据登录状态过滤导航项
const visibleNavItems = computed(() => {
  return navItems.filter(nav => {
    if (nav.requiresAuth) {
      return userStore.isLoggedIn
    }
    return true
  })
})

// 检查路由是否激活
const isRouteActive = (name: string) => {
  if (name === 'home') {
    return route.name === 'home' || route.name === 'home-empty' || route.name === 'cover-empty'
  }
  if (name === 'browse') {
    return route.name === 'browse'
  }
  return route.name === name
}

const showLoginDialog = () => {
  loginDialogVisible.value = true
}

const handleLoginSuccess = () => {
  loginDialogVisible.value = false
  ElMessage.success('登录成功')
}

const handleLogout = async () => {
  try {
    await userStore.logout()
    ElMessage.success('退出登录成功')
    router.push({ name: 'home' })
  } catch (error) {
    console.error('Logout failed:', error)
    ElMessage.error('退出登录失败')
  }
}
</script>

<style>
.app {
  min-height: 100vh;
  display: flex;
  flex-direction: column;
}

.el-container {
  min-height: 100vh;
}

.el-header {
  background-color: #fff;
  border-bottom: 1px solid #ebeef5;
  padding: 0;
  position: sticky;
  top: 0;
  z-index: 100;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.05);
}

.header-content {
  max-width: 1400px;
  margin: 0 auto;
  padding: 0 20px;
  height: 64px;
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.header-left {
  display: flex;
  align-items: center;
  gap: 48px;
}

.logo {
  display: flex;
  align-items: center;
  gap: 12px;
  text-decoration: none;
  height: 64px;
  padding: 12px 0;
}

.logo-image {
  height: 28px;
  width: auto;
  object-fit: contain;
}

.logo-text {
  font-size: 22px;
  font-weight: bold;
  color: #303133;
  white-space: nowrap;
}

.nav-menu {
  display: flex;
  align-items: center;
  gap: 36px;
  height: 64px;
}

.nav-item {
  font-size: 16px;
  color: #606266;
  text-decoration: none;
  height: 64px;
  line-height: 64px;
  position: relative;
  transition: all 0.3s;
  padding: 0 4px;
}

.nav-item:hover {
  color: #409EFF;
}

.nav-item-active {
  color: #409EFF;
  font-weight: 500;
}

.nav-item-active::after {
  content: '';
  position: absolute;
  bottom: 0;
  left: 0;
  width: 100%;
  height: 3px;
  background-color: #409EFF;
  border-radius: 2px 2px 0 0;
}

.header-right {
  display: flex;
  align-items: center;
  gap: 20px;
}

.user-info {
  display: flex;
  align-items: center;
  gap: 8px;
  cursor: pointer;
  color: #409EFF;
  font-size: 14px;
  padding: 4px 8px;
  border-radius: 4px;
  transition: all 0.3s;
}

.user-info:hover {
  background-color: #ecf5ff;
}

.user-icon {
  font-size: 16px;
}

.username {
  font-weight: 500;
  margin: 0 4px;
}

.login-icon {
  margin-right: 4px;
  font-size: 14px;
}

.login-text {
  margin-left: 2px;
}

.el-main {
  padding: 0;
  background-color: #f5f7fa;
}

.el-footer {
  background-color: #fff;
  border-top: 1px solid #ebeef5;
  padding: 20px 0;
}

.footer-content {
  max-width: 1400px;
  margin: 0 auto;
  padding: 0 20px;
  text-align: center;
  color: #909399;
}

.fade-enter-active,
.fade-leave-active {
  transition: opacity 0.3s ease;
}

.fade-enter-from,
.fade-leave-to {
  opacity: 0;
}

/* 响应式调整 */
@media (max-width: 768px) {
  .header-content {
    padding: 0 16px;
  }

  .header-left {
    gap: 24px;
  }

  .logo-image {
    height: 24px;
  }

  .logo-text {
    font-size: 18px;
  }

  .nav-menu {
    gap: 24px;
  }

  .nav-item {
    font-size: 14px;
  }
}
</style>
