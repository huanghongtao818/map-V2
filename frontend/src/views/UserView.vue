<template>
  <div class="user-center">
    <el-row :gutter="20">
      <el-col :span="6">
        <div class="user-info card">
          <div class="avatar">
            <el-avatar :size="80" :src="userInfo.avatar">
              {{ userInfo.username?.charAt(0).toUpperCase() }}
            </el-avatar>
          </div>
          <h2>{{ userInfo.username }}</h2>
          <p class="email">{{ userInfo.email }}</p>
          <div class="stats">
            <div class="stat-item">
              <span class="number">{{ collections.length }}</span>
              <span class="label">收藏</span>
            </div>
            <div class="stat-item">
              <span class="number">{{ history.length }}</span>
              <span class="label">浏览</span>
            </div>
          </div>
        </div>
      </el-col>

      <el-col :span="18">
        <el-tabs v-model="activeTab" class="user-tabs">
          <el-tab-pane label="我的收藏" name="collections">
            <div v-loading="loading.collections">
              <div v-if="collections.length" class="map-grid">
                <el-card
                  v-for="item in collections"
                  :key="item.id"
                  class="map-card"
                  @click="viewMap(item.map.id)"
                >
                  <img :src="item.map.thumbnail" class="map-image" />
                  <div class="map-info">
                    <h3>{{ item.map.title }}</h3>
                    <p class="collected-time">
                      收藏于 {{ formatDate(item.collected_at) }}
                    </p>
                    <div class="card-footer">
                      <el-tag size="small">{{ item.map.map_type }}</el-tag>
                      <el-button
                        type="danger"
                        size="small"
                        @click.stop="removeCollection(item.id)"
                      >
                        取消收藏
                      </el-button>
                    </div>
                  </div>
                </el-card>
              </div>
              <el-empty v-else description="暂无收藏的地图" />
            </div>
          </el-tab-pane>

          <el-tab-pane label="浏览历史" name="history">
            <div v-loading="loading.history">
              <div v-if="history.length" class="map-grid">
                <el-card
                  v-for="item in history"
                  :key="item.id"
                  class="map-card"
                  @click="viewMap(item.map.id)"
                >
                  <img :src="item.map.thumbnail" class="map-image" />
                  <div class="map-info">
                    <h3>{{ item.map.title }}</h3>
                    <p class="viewed-time">
                      浏览于 {{ formatDate(item.viewed_at) }}
                    </p>
                    <div class="card-footer">
                      <el-tag size="small">{{ item.map.map_type }}</el-tag>
                    </div>
                  </div>
                </el-card>
              </div>
              <el-empty v-else description="暂无浏览历史" />
            </div>
          </el-tab-pane>

          <el-tab-pane label="账号设置" name="settings">
            <el-form
              ref="settingsForm"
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
                />
              </el-form-item>
              
              <el-form-item label="确认密码" prop="confirmPassword">
                <el-input
                  v-model="settingsForm.confirmPassword"
                  type="password"
                  show-password
                />
              </el-form-item>
              
              <el-form-item>
                <el-button type="primary" @click="updateSettings">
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
import type { FormInstance, FormRules } from 'element-plus'

const router = useRouter()
const activeTab = ref('collections')
const loading = ref({
  collections: false,
  history: false
})

// 用户信息
const userInfo = ref({
  username: '示例用户',
  email: 'example@email.com',
  avatar: ''
})

// 收藏列表
const collections = ref<any[]>([])

// 浏览历史
const history = ref<any[]>([])

// 账号设置表单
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
      validator: (rule: any, value: string, callback: Function) => {
        if (value !== settingsForm.value.newPassword) {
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
    // TODO: 实现API调用
    // const response = await userApi.getCollections()
    // collections.value = response.data
    
    // 模拟数据
    collections.value = Array(4).fill(null).map((_, index) => ({
      id: index + 1,
      map: {
        id: index + 1,
        title: `收藏的地图 ${index + 1}`,
        thumbnail: 'https://via.placeholder.com/300x200',
        map_type: '政治地图'
      },
      collected_at: new Date().toISOString()
    }))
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
    // TODO: 实现API调用
    // const response = await userApi.getHistory()
    // history.value = response.data
    
    // 模拟数据
    history.value = Array(4).fill(null).map((_, index) => ({
      id: index + 1,
      map: {
        id: index + 1,
        title: `浏览的地图 ${index + 1}`,
        thumbnail: 'https://via.placeholder.com/300x200',
        map_type: '政治地图'
      },
      viewed_at: new Date().toISOString()
    }))
  } catch (error) {
    console.error('Failed to fetch history:', error)
    ElMessage.error('获取浏览历史失败')
  } finally {
    loading.value.history = false
  }
}

const removeCollection = async (id: number) => {
  try {
    await ElMessageBox.confirm('确定要取消收藏这张地图吗？', '提示', {
      confirmButtonText: '确定',
      cancelButtonText: '取消',
      type: 'warning'
    })
    
    // TODO: 实现API调用
    // await userApi.removeCollection(id)
    collections.value = collections.value.filter(item => item.id !== id)
    ElMessage.success('已取消收藏')
  } catch (error) {
    if (error !== 'cancel') {
      console.error('Failed to remove collection:', error)
      ElMessage.error('取消收藏失败')
    }
  }
}

const viewMap = (id: number) => {
  router.push({ name: 'map-detail', params: { id } })
}

const updateSettings = async () => {
  try {
    // TODO: 实现API调用
    // await userApi.updateSettings(settingsForm.value)
    ElMessage.success('设置已更新')
  } catch (error) {
    console.error('Failed to update settings:', error)
    ElMessage.error('更新设置失败')
  }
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
  settingsForm.value.username = userInfo.value.username
  settingsForm.value.email = userInfo.value.email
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

.map-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
  gap: 20px;
}

.map-card {
  cursor: pointer;
  transition: transform 0.2s;
}

.map-card:hover {
  transform: translateY(-5px);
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

.settings-form {
  max-width: 500px;
  margin: 0 auto;
}
</style>
