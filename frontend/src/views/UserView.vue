<template>
  <div class="user-center">
    <el-row :gutter="20">
      <el-col :span="6">
        <div class="user-info card">
          <div class="avatar">
            <el-avatar :size="80" :src="userStore.currentUser?.avatar">
              {{ userStore.username?.charAt(0).toUpperCase() }}
            </el-avatar>
          </div>
          <h2>{{ userStore.username }}</h2>
          <p class="email">{{ userStore.currentUser?.email }}</p>
          <div class="stats">
            <div class="stat-item">
              <span class="number">{{ collectionsTotal }}</span>
              <span class="label">收藏</span>
            </div>
            <div class="stat-item">
              <span class="number">{{ historyTotal }}</span>
              <span class="label">浏览</span>
            </div>
          </div>
        </div>
      </el-col>

      <el-col :span="18">
        <el-tabs v-model="activeTab" class="user-tabs">
          <el-tab-pane label="我的收藏" name="collections">
            <div v-loading="loading.collections">
              <!-- 对比模式工具栏 -->
              <div v-if="collections.length" class="collection-toolbar">
                <template v-if="compareMode">
                  <span class="toolbar-hint">已选 {{ compareSelected.length }}/2，请选择两张地图进行对比</span>
                  <div class="toolbar-actions">
                    <el-button
                      type="primary"
                      size="small"
                      :disabled="compareSelected.length !== 2"
                      @click="goCompare"
                    >
                      开始对比
                    </el-button>
                    <el-button size="small" @click="exitCompareMode">
                      取消
                    </el-button>
                  </div>
                </template>
                <template v-else>
                  <el-button type="primary" size="small" plain @click="enterCompareMode">
                    <el-icon><ScaleToOriginal /></el-icon>
                    选择对比
                  </el-button>
                </template>
              </div>

              <div v-if="collections.length" class="map-grid">
                <el-card
                  v-for="item in collections"
                  :key="item.id"
                  class="map-card"
                  :class="{ 'compare-selected': compareSelected.includes(item.map.id) }"
                  @click="handleCardClick(item)"
                >
                  <!-- 对比选择角标 -->
                  <div v-if="compareMode" class="compare-check">
                    <el-checkbox
                      :model-value="compareSelected.includes(item.map.id)"
                      @click.stop
                      @change="toggleCompareSelect(item.map.id)"
                    />
                  </div>
                  <img :src="getMapImageUrl(item.map)" class="map-image" />
                  <div class="map-info">
                    <h3>{{ item.map.title }}</h3>
                    <p class="collected-time">
                      收藏于 {{ formatDate(item.collected_at) }}
                    </p>
                    <div class="card-footer">
                      <el-tag v-if="item.map.map_type_name" size="small">{{ item.map.map_type_name }}</el-tag>
                      <span v-else />
                      <el-button
                        v-if="!compareMode"
                        type="danger"
                        size="small"
                        @click.stop="handleRemoveCollection(item.id)"
                      >
                        取消收藏
                      </el-button>
                    </div>
                  </div>
                </el-card>
              </div>
              <el-empty v-else description="暂无收藏的地图" />
              <div v-if="collectionsTotal > pageSize" class="pagination-wrap">
                <el-pagination
                  v-model:current-page="collectionsPage"
                  :page-size="pageSize"
                  :total="collectionsTotal"
                  layout="prev, pager, next"
                  @current-change="fetchCollections"
                />
              </div>
            </div>
          </el-tab-pane>

          <el-tab-pane label="浏览历史" name="history">
            <div v-loading="loading.history">
              <div v-if="history.length" class="history-header">
                <el-button type="danger" size="small" plain @click="handleClearHistory">
                  清除全部历史
                </el-button>
              </div>
              <div v-if="history.length" class="map-grid">
                <el-card
                  v-for="item in history"
                  :key="item.id"
                  class="map-card"
                  @click="viewMap(item.map.id)"
                >
                  <img :src="getMapImageUrl(item.map)" class="map-image" />
                  <div class="map-info">
                    <h3>{{ item.map.title }}</h3>
                    <p class="viewed-time">
                      浏览于 {{ formatDate(item.viewed_at) }}
                    </p>
                    <div class="card-footer">
                      <el-tag v-if="item.map.map_type_name" size="small">{{ item.map.map_type_name }}</el-tag>
                    </div>
                  </div>
                </el-card>
              </div>
              <el-empty v-else description="暂无浏览历史" />
              <div v-if="historyTotal > pageSize" class="pagination-wrap">
                <el-pagination
                  v-model:current-page="historyPage"
                  :page-size="pageSize"
                  :total="historyTotal"
                  layout="prev, pager, next"
                  @current-change="fetchHistory"
                />
              </div>
            </div>
          </el-tab-pane>

          <el-tab-pane label="账号设置" name="settings">
            <el-form
              ref="settingsFormRef"
              :model="settingsForm"
              :rules="settingsRules"
              label-width="100px"
              class="settings-form"
            >
              <el-form-item label="用户名" prop="username">
                <el-input v-model="settingsForm.username" />
              </el-form-item>

              <el-form-item label="邮箱" prop="email">
                <el-input v-model="settingsForm.email" />
              </el-form-item>

              <el-form-item label="新密码" prop="newPassword">
                <el-input
                  v-model="settingsForm.newPassword"
                  type="password"
                  show-password
                  placeholder="不修改请留空"
                />
              </el-form-item>

              <el-form-item label="确认密码" prop="confirmPassword">
                <el-input
                  v-model="settingsForm.confirmPassword"
                  type="password"
                  show-password
                  placeholder="不修改请留空"
                />
              </el-form-item>

              <el-form-item>
                <el-button type="primary" @click="handleUpdateSettings">
                  保存修改
                </el-button>
              </el-form-item>
            </el-form>
          </el-tab-pane>
        </el-tabs>
      </el-col>
    </el-row>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { ScaleToOriginal } from '@element-plus/icons-vue'
import type { FormInstance, FormRules } from 'element-plus'
import { useUserStore } from '../stores/user'
import { userApi } from '../api/user'
import type { MapCollection, MapViewHistory } from '../types/map'
import { getMapImageUrl } from '../utils/imageUtils'

const router = useRouter()
const userStore = useUserStore()
const activeTab = ref('collections')
const pageSize = 12

const loading = ref({
  collections: false,
  history: false
})

// 收藏列表
const collections = ref<MapCollection[]>([])
const collectionsPage = ref(1)
const collectionsTotal = ref(0)

// 浏览历史
const history = ref<MapViewHistory[]>([])
const historyPage = ref(1)
const historyTotal = ref(0)

// 对比选择
const compareMode = ref(false)
const compareSelected = ref<number[]>([])

// 账号设置表单
const settingsFormRef = ref<FormInstance>()
const settingsForm = ref({
  username: '',
  email: '',
  newPassword: '',
  confirmPassword: ''
})

const settingsRules: FormRules = {
  username: [
    { required: true, message: '请输入用户名', trigger: 'blur' },
    { min: 3, max: 20, message: '长度在 3 到 20 个字符', trigger: 'blur' }
  ],
  email: [
    { required: true, message: '请输入邮箱地址', trigger: 'blur' },
    { type: 'email', message: '请输入正确的邮箱地址', trigger: 'blur' }
  ],
  newPassword: [
    { min: 6, message: '密码长度不能小于 6 个字符', trigger: 'blur' }
  ],
  confirmPassword: [
    {
      validator: (_rule: any, value: string, callback: Function) => {
        if (value && value !== settingsForm.value.newPassword) {
          callback(new Error('两次输入密码不一致'))
        } else {
          callback()
        }
      },
      trigger: 'blur'
    }
  ]
}

const fetchCollections = async () => {
  loading.value.collections = true
  try {
    const res = await userApi.getCollections(collectionsPage.value)
    collections.value = res.data || []
    collectionsTotal.value = res.total || 0
  } catch (error) {
    console.error('Failed to fetch collections:', error)
    ElMessage.error('获取收藏列表失败')
  } finally {
    loading.value.collections = false
  }
}

const fetchHistory = async () => {
  loading.value.history = true
  try {
    const res = await userApi.getViewHistory(historyPage.value)
    history.value = res.data || []
    historyTotal.value = res.total || 0
  } catch (error) {
    console.error('Failed to fetch history:', error)
    ElMessage.error('获取浏览历史失败')
  } finally {
    loading.value.history = false
  }
}

const handleRemoveCollection = async (id: number) => {
  try {
    await ElMessageBox.confirm('确定要取消收藏这张地图吗？', '提示', {
      confirmButtonText: '确定',
      cancelButtonText: '取消',
      type: 'warning'
    })

    await userApi.removeCollection(id)
    ElMessage.success('已取消收藏')
    fetchCollections()
  } catch (error) {
    if (error !== 'cancel') {
      console.error('Failed to remove collection:', error)
      ElMessage.error('取消收藏失败')
    }
  }
}

const handleClearHistory = async () => {
  try {
    await ElMessageBox.confirm('确定要清除所有浏览历史吗？此操作不可撤销。', '提示', {
      confirmButtonText: '确定',
      cancelButtonText: '取消',
      type: 'warning'
    })

    await userApi.clearHistory()
    ElMessage.success('浏览历史已清除')
    history.value = []
    historyTotal.value = 0
  } catch (error) {
    if (error !== 'cancel') {
      console.error('Failed to clear history:', error)
      ElMessage.error('清除浏览历史失败')
    }
  }
}

// 对比模式
const enterCompareMode = () => {
  compareMode.value = true
  compareSelected.value = []
}

const exitCompareMode = () => {
  compareMode.value = false
  compareSelected.value = []
}

const toggleCompareSelect = (mapId: number) => {
  const idx = compareSelected.value.indexOf(mapId)
  if (idx >= 0) {
    compareSelected.value.splice(idx, 1)
  } else if (compareSelected.value.length < 2) {
    compareSelected.value.push(mapId)
  }
}

const handleCardClick = (item: MapCollection) => {
  if (compareMode.value) {
    toggleCompareSelect(item.map.id)
  } else {
    viewMap(item.map.id)
  }
}

const goCompare = () => {
  if (compareSelected.value.length !== 2) return
  router.push({
    name: 'compare',
    query: {
      map1: compareSelected.value[0],
      map2: compareSelected.value[1]
    }
  })
}

const viewMap = (id: number) => {
  router.push({ name: 'map-detail', params: { id } })
}

const handleUpdateSettings = async () => {
  if (!settingsFormRef.value) return
  await settingsFormRef.value.validate(async (valid) => {
    if (!valid) return

    try {
      const data: { username?: string; email?: string; newPassword?: string } = {
        username: settingsForm.value.username,
        email: settingsForm.value.email,
      }
      if (settingsForm.value.newPassword) {
        await userStore.changePassword('', settingsForm.value.newPassword)
      }
      await userStore.updateProfile(data)
      ElMessage.success('设置已更新')
    } catch (error) {
      console.error('Failed to update settings:', error)
      ElMessage.error('更新设置失败')
    }
  })
}

const formatDate = (date: string) => {
  return new Date(date).toLocaleDateString('zh-CN', {
    year: 'numeric',
    month: 'long',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit'
  })
}

onMounted(() => {
  fetchCollections()
  fetchHistory()

  // 初始化设置表单
  settingsForm.value.username = userStore.currentUser?.username || ''
  settingsForm.value.email = userStore.currentUser?.email || ''
})
</script>

<style scoped>
.user-center {
  padding: 20px;
  max-width: 1400px;
  margin: 0 auto;
}

.card {
  background: #fff;
  border-radius: 8px;
  padding: 20px;
  box-shadow: 0 2px 12px 0 rgba(0, 0, 0, 0.1);
}

.user-info {
  text-align: center;
}

.avatar {
  margin-bottom: 15px;
}

.user-info h2 {
  margin: 0;
  font-size: 1.5rem;
}

.email {
  color: #909399;
  margin: 5px 0 15px;
}

.stats {
  display: flex;
  justify-content: space-around;
  margin-top: 20px;
  padding-top: 20px;
  border-top: 1px solid #ebeef5;
}

.stat-item {
  display: flex;
  flex-direction: column;
  align-items: center;
}

.stat-item .number {
  font-size: 1.5rem;
  font-weight: bold;
  color: #409EFF;
}

.stat-item .label {
  color: #909399;
  font-size: 0.9rem;
}

.user-tabs {
  background: #fff;
  border-radius: 8px;
  padding: 20px;
  box-shadow: 0 2px 12px 0 rgba(0, 0, 0, 0.1);
}

.collection-toolbar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 16px;
  padding: 10px 12px;
  background: #f5f7fa;
  border-radius: 6px;
}

.toolbar-hint {
  font-size: 14px;
  color: #606266;
}

.toolbar-actions {
  display: flex;
  gap: 8px;
}

.map-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
  gap: 20px;
}

.map-card {
  cursor: pointer;
  transition: transform 0.2s;
  position: relative;
}

.map-card:hover {
  transform: translateY(-5px);
}

.map-card.compare-selected {
  border: 2px solid #409EFF;
  box-shadow: 0 0 8px rgba(64, 158, 255, 0.3);
}

.compare-check {
  position: absolute;
  top: 8px;
  right: 8px;
  z-index: 1;
  background: rgba(255, 255, 255, 0.9);
  border-radius: 4px;
  padding: 2px 4px;
}

.map-image {
  width: 100%;
  height: 180px;
  object-fit: cover;
  border-radius: 4px;
}

.map-info {
  margin-top: 12px;
}

.map-info h3 {
  margin: 0;
  font-size: 16px;
  line-height: 1.4;
}

.collected-time,
.viewed-time {
  color: #909399;
  font-size: 14px;
  margin: 8px 0;
}

.card-footer {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-top: 10px;
}

.history-header {
  display: flex;
  justify-content: flex-end;
  margin-bottom: 16px;
}

.pagination-wrap {
  display: flex;
  justify-content: center;
  margin-top: 20px;
}

.settings-form {
  max-width: 500px;
  margin: 0 auto;
}
</style>
