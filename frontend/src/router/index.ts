import { createRouter, createWebHistory } from 'vue-router'
import type { RouteRecordRaw } from 'vue-router'
import CoverView from '../views/CoverView.vue'
import HomeView from '../views/HomeView.vue'

const routes: RouteRecordRaw[] = [
  {
    path: '',
    name: 'cover-empty',
    component: CoverView
  },
  {
    path: '/',
    name: 'home',
    component: CoverView,
    alias: ['/index', '/index.html']
  },
  {
    path: '/browse',
    name: 'browse',
    component: HomeView
  },
  // 更具体的路由放在前面
  {
    path: '/map/:id/edit',
    name: 'map-edit',
    component: () => import('../views/MapEditView.vue'),
    props: true,
    meta: { requiresAuth: true }
  },
  {
    path: '/map/:id/puzzle',
    name: 'map-puzzle',
    component: () => import('../views/PuzzleView.vue'),
    props: true,
    meta: { requiresAuth: true }
  },
  {
    path: '/map/:id',
    name: 'map-detail',
    component: () => import('../views/MapDetailView.vue'),
    props: true
  },
  {
    path: '/compare',
    name: 'compare',
    component: () => import('../views/CompareView.vue')
  },
  {
    path: '/user',
    name: 'user',
    component: () => import('../views/UserView.vue'),
    meta: { requiresAuth: true }
  },
  {
    path: '/ai-center',
    name: 'ai-center',
    component: () => import('../views/AiCenterView.vue'),
    meta: { requiresAuth: true }
  },
  {
    path: '/upload-recognize',
    name: 'upload-recognize',
    component: () => import('../views/MapUploadRecognizeView.vue'),
    meta: { requiresAuth: true }
  },
  {
    path: '/map-import',
    name: 'map-import',
    component: () => import('../views/MapImportView.vue'),
    meta: { requiresAuth: true }
  },
  {
    path: '/admin/scan-tasks',
    name: 'scan-tasks',
    component: () => import('../views/ScanTasksView.vue'),
    meta: { requiresAuth: true }
  }
]

const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes,
  scrollBehavior(to, from, savedPosition) {
    if (savedPosition) {
      return savedPosition
    } else {
      return { top: 0 }
    }
  }
})

// 导航守卫
router.beforeEach((to, from, next) => {
  // 检查路由是否需要认证
  if (to.matched.some(record => record.meta.requiresAuth)) {
    // 检查用户是否已登录
    const token = localStorage.getItem('token')
    if (!token) {
      // 如果没有登录，重定向到首页
      next({
        path: '/',
        query: { redirect: to.fullPath }
      })
    } else {
      next()
    }
  } else {
    next()
  }
})

export default router
