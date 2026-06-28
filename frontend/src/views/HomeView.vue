<!-- 新的响应式布局 -->
<template>
  <div class="home">
    <div class="home-container">
      <!-- 主要内容区 -->
      <main class="home-main">
        <!-- 水平筛选栏 -->
        <section class="filters-section">
          <HorizontalFilterBarSimple
            :categories="categories"
            @search="handleSearch"
            @type-change="handleTypeChange"
            @ordering-change="handleOrderingChange"
            @reset="handleResetFilters"
          />
        </section>

  
        <!-- 地图内容区域 -->
        <section class="maps-section">
          <div class="maps-header">
            <div class="maps-info">
              <h2 class="maps-title">
                {{ getPageTitle }}
              </h2>
              <p v-if="mapStore.maps.length > 0" class="maps-count">
                共找到 {{ mapStore.maps.length }} 张地图
              </p>
            </div>
            <div class="maps-actions">
              <el-button-group>
                <el-button
                  :type="viewMode === 'grid' ? 'primary' : 'default'"
                  @click="viewMode = 'grid'"
                  title="网格视图"
                >
                  <el-icon><Grid /></el-icon>
                </el-button>
                <el-button
                  :type="viewMode === 'list' ? 'primary' : 'default'"
                  @click="viewMode = 'list'"
                  title="列表视图"
                >
                  <el-icon><List /></el-icon>
                </el-button>
              </el-button-group>
            </div>
          </div>

          <!-- 地图网格/列表 -->
          <div v-loading="mapStore.loading" class="maps-container">
            <!-- 网格视图 -->
            <div v-if="viewMode === 'grid'" class="maps-grid">
              <template v-if="mapStore.maps && mapStore.maps.length > 0">
                <div
                  v-for="(map, index) in mapStore.maps"
                  :key="map.id"
                  class="map-item"
                  :ref="index === mapStore.maps.length - 3 ? setTarget : null"
                >
                  <MapCard
                    :map="map"
                    :is-collected="isCollected(map.id)"
                    :is-selected="isSelected(map.id)"
                    @collect="handleCollect"
                    @select="handleSelect"
                  />
                </div>
              </template>
              <el-empty
                v-else
                description="暂无地图"
                :image-size="120"
              >
                <template #description>
                  <p class="empty-description">
                    {{ getEmptyMessage }}
                  </p>
                  <el-button
                    type="primary"
                    @click="handleResetFilters"
                    class="reset-filters-btn"
                  >
                    重置筛选条件
                  </el-button>
                </template>
              </el-empty>
            </div>

            <!-- 列表视图 -->
            <div v-else class="maps-list">
              <template v-if="mapStore.maps && mapStore.maps.length > 0">
                <div
                  v-for="(map, index) in mapStore.maps"
                  :key="map.id"
                  :ref="index === mapStore.maps.length - 1 ? setTarget : null"
                >
                  <MapListItem
                    :map="map"
                    :is-collected="isCollected(map.id)"
                    :is-selected="isSelected(map.id)"
                    @collect="handleCollect"
                    @select="handleSelect"
                  />
                </div>
              </template>
              <el-empty
                v-else
                description="暂无地图"
                :image-size="120"
              >
                <template #description>
                  <p class="empty-description">
                    {{ getEmptyMessage }}
                  </p>
                  <el-button
                    type="primary"
                    @click="handleResetFilters"
                    class="reset-filters-btn"
                  >
                    重置筛选条件
                  </el-button>
                </template>
              </el-empty>
            </div>
          </div>

          <!-- 加载状态指示器 -->
          <div v-if="isLoadingMore" class="loading-indicator">
            <el-icon class="is-loading"><Loading /></el-icon>
            <span>加载更多...</span>
          </div>

          <!-- 无限滚动触发器（隐藏） -->
          <div ref="scrollTarget" class="scroll-trigger"></div>

          <!-- 加载更多 -->
          <div v-if="mapStore.hasMore" class="load-more-section">
            <el-button
              :loading="mapStore.loading"
              @click="loadMore"
              size="large"
              class="load-more-btn"
            >
              {{ mapStore.loading ? '加载中...' : '加载更多' }}
            </el-button>
          </div>
        </section>
      </main>
    </div>

    <!-- 上传对话框 -->
    <el-dialog
      v-model="uploadDialogVisible"
      title="上传地图"
      width="50%"
      :before-close="handleCloseUpload"
    >
      <el-form
        ref="uploadFormRef"
        :model="uploadForm"
        :rules="uploadRules"
        label-width="100px"
      >
        <el-form-item label="地图文件" prop="map_file">
          <el-upload
            class="map-upload"
            drag
            action="#"
            :auto-upload="false"
            :on-change="handleFileChange"
            :limit="1"
          >
            <el-icon class="el-icon--upload"><upload-filled /></el-icon>
            <div class="el-upload__text">
              拖拽文件到此处或 <em>点击上传</em>
            </div>
            <template #tip>
              <div class="el-upload__tip">
                支持jpg/png/tiff格式，文件大小不超过10MB
              </div>
            </template>
          </el-upload>
        </el-form-item>

        <el-form-item label="标题" prop="title">
          <el-input v-model="uploadForm.title" />
        </el-form-item>

        <el-form-item label="副标题" prop="subtitle">
          <el-input v-model="uploadForm.subtitle" />
        </el-form-item>

        <el-form-item label="描述" prop="description">
          <el-input
            v-model="uploadForm.description"
            type="textarea"
            :rows="3"
          />
        </el-form-item>

        <el-form-item label="关键词" prop="keywords">
          <el-input v-model="uploadForm.keywords" />
        </el-form-item>

        <el-form-item label="历史时期" prop="historical_period">
          <el-select v-model="uploadForm.historical_period" placeholder="选择历史时期">
            <el-option
              v-for="period in categories?.historical_periods"
              :key="period.id"
              :label="period.name"
              :value="period.id"
            />
          </el-select>
        </el-form-item>

        <el-form-item label="地图类型" prop="map_type">
          <el-select v-model="uploadForm.map_type" placeholder="选择地图类型">
            <el-option
              v-for="type in categories?.map_types"
              :key="type.id"
              :label="type.name"
              :value="type.id"
            />
          </el-select>
        </el-form-item>
      </el-form>

      <template #footer>
        <span class="dialog-footer">
          <el-button @click="handleCloseUpload">取消</el-button>
          <el-button type="primary" @click="submitUpload" :loading="uploading">
            上传
          </el-button>
        </span>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, onUnmounted, nextTick } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, FormInstance, FormRules } from 'element-plus'
import { UploadFilled, Grid, List, Upload, Loading } from '@element-plus/icons-vue'
import { useMapStore } from '@/stores/map'
import { useUserStore } from '@/stores/user'
import HorizontalFilterBarSimple from '@/components/HorizontalFilterBar-simple.vue'
import MapCard from '@/components/MapCard.vue'
import MapListItem from '@/components/MapListItem.vue'
import type { MapListItem as MapListItemType, Categories, MapStats } from '@/types/map'

const router = useRouter()
const mapStore = useMapStore()
const userStore = useUserStore()

// 收藏和选择状态
const collectedMaps = ref<Set<number>>(new Set())
const selectedMaps = ref<Set<number>>(new Set())

// 筛选状态
const selectedType = ref<number | null>(null)
const searchQuery = ref('')

// 视图模式
const viewMode = ref<'grid' | 'list'>('grid')

// 数据状态
const categories = ref<Categories | null>(null)
const mapStats = ref<MapStats | null>(null)

// 安全的无限滚动实现
const scrollTarget = ref<Element | null>(null)
const scrollLoading = ref(false)
const isScrollListenerActive = ref(false)

// 检查是否需要加载更多
const checkAndLoadMore = async () => {
  if (!scrollLoading.value && mapStore.hasMore && !mapStore.loading) {
    scrollLoading.value = true
    try {
      await mapStore.loadMore()
    } catch (error) {
      console.error('Failed to load more:', error)
    } finally {
      scrollLoading.value = false
    }
  }
}

// 滚动事件处理器
const handleScroll = () => {
  if (!scrollTarget.value) return

  const rect = scrollTarget.value.getBoundingClientRect()
  const isVisible = rect.top < window.innerHeight && rect.bottom >= 0

  if (isVisible) {
    checkAndLoadMore()
  }
}

// 设置滚动目标
const setTarget = (element: Element | null) => {
  // 移除旧的监听器
  if (isScrollListenerActive.value) {
    window.removeEventListener('scroll', handleScroll)
    isScrollListenerActive.value = false
  }

  scrollTarget.value = element

  // 添加新的监听器
  if (element) {
    window.addEventListener('scroll', handleScroll, { passive: true })
    isScrollListenerActive.value = true
    // 立即检查一次
    handleScroll()
  }
}

// 简化的计算属性，避免循环依赖
const getPageTitle = computed(() => {
  return '全部地图'
})

const getEmptyMessage = computed(() => {
  return '暂无地图，请上传地图或调整筛选条件'
})

const isCollecting = ref(false)
const isLoadingMore = computed(() => mapStore.loading || scrollLoading.value)

// 上传相关
const uploadDialogVisible = ref(false)
const uploadFormRef = ref<FormInstance>()
const uploading = ref(false)
const uploadForm = ref({
  map_file: null as File | null,
  title: '',
  subtitle: '',
  description: '',
  keywords: '',
  historical_period: undefined as number | undefined,
  map_type: undefined as number | undefined
})

// 上传表单验证规则
const uploadRules: FormRules = {
  map_file: [
    { required: true, message: '请上传地图文件', trigger: 'change' }
  ],
  title: [
    { required: true, message: '请输入标题', trigger: 'blur' },
    { min: 2, max: 100, message: '长度在2到100个字符之间', trigger: 'blur' }
  ],
  description: [
    { required: true, message: '请输入描述', trigger: 'blur' },
    { min: 10, max: 500, message: '长度在10到500个字符之间', trigger: 'blur' }
  ],
  keywords: [
    { required: true, message: '请输入关键词', trigger: 'blur' }
  ],
  historical_period: [
    { required: true, message: '请选择历史时期', trigger: 'change' }
  ],
  map_type: [
    { required: true, message: '请选择地图类型', trigger: 'change' }
  ]
}

// 获取分类数据
const fetchCategories = async () => {
  if (!categories.value) {
    const response = await mapStore.fetchCategories()
    if (response) {
      categories.value = response
    }
  }
}

// 获取统计数据
const fetchMapStats = async () => {
  if (!mapStats.value) {
    const response = await mapStore.fetchMapStats()
    if (response) {
      mapStats.value = response
    }
  }
}

// 筛选处理函数
const handleSearch = (query: string) => {
  searchQuery.value = query
  mapStore.searchMaps(query)
}


const handleTypeChange = (typeId: number | undefined) => {
  selectedType.value = typeId
  mapStore.filterByType(typeId)
}


const handleOrderingChange = (ordering: string) => {
  mapStore.setOrdering(ordering)
}

const handleResetFilters = () => {
  selectedType.value = null
  searchQuery.value = ''
  mapStore.resetFilters()
  mapStore.fetchMaps(true)
}


// 检查是否已收藏
const isCollected = (mapId: number): boolean => {
  return collectedMaps.value.has(mapId)
}

// 检查是否已选择
const isSelected = (mapId: number): boolean => {
  return selectedMaps.value.has(mapId)
}

// 处理收藏
const handleCollect = (map: MapListItemType) => {
  if (collectedMaps.value.has(map.id)) {
    collectedMaps.value.delete(map.id)
  } else {
    collectedMaps.value.add(map.id)
  }
}

// 处理选择
const handleSelect = (map: MapListItemType) => {
  if (selectedMaps.value.has(map.id)) {
    selectedMaps.value.delete(map.id)
  } else {
    if (selectedMaps.value.size >= 2) {
      ElMessage.warning('最多只能选择两张地图进行对比')
      return
    }
    selectedMaps.value.add(map.id)

    // 如果已选择两张地图，跳转到对比页面
    if (selectedMaps.value.size === 2) {
      const selectedIds = Array.from(selectedMaps.value)
      router.push({
        name: 'compare',
        query: {
          map1: selectedIds[0].toString(),
          map2: selectedIds[1].toString()
        }
      })
      // 清空选择状态
      selectedMaps.value.clear()
    }
  }
}

// 加载更多
const loadMore = () => {
  mapStore.loadMore()
}

// 处理上传按钮点击
const handleUpload = () => {
  uploadDialogVisible.value = true
}

// 处理文件选择
const handleFileChange = (file: any) => {
  uploadForm.value.map_file = file.raw
}

// 处理关闭上传对话框
const handleCloseUpload = () => {
  uploadDialogVisible.value = false
  uploadForm.value = {
    map_file: null,
    title: '',
    subtitle: '',
    description: '',
    keywords: '',
    historical_period: undefined,
    map_type: undefined
  }
  if (uploadFormRef.value) {
    uploadFormRef.value.resetFields()
  }
}

// 提交上传
const submitUpload = async () => {
  if (!uploadFormRef.value) return
  
  await uploadFormRef.value.validate(async (valid) => {
    if (valid) {
      uploading.value = true
      try {
        const formData = new FormData()
        if (uploadForm.value.map_file) {
          formData.append('map_file', uploadForm.value.map_file)
        }
        formData.append('title', uploadForm.value.title)
        formData.append('subtitle', uploadForm.value.subtitle || '')
        formData.append('description', uploadForm.value.description)
        formData.append('keywords', uploadForm.value.keywords)
        if (uploadForm.value.historical_period) {
          formData.append('historical_period', uploadForm.value.historical_period.toString())
        }
        if (uploadForm.value.map_type) {
          formData.append('map_type', uploadForm.value.map_type.toString())
        }

        const response = await mapStore.createMap(formData)
        if (response) {
          ElMessage.success('上传成功')
          handleCloseUpload()
          mapStore.fetchMaps(true)
        }
      } catch (error) {
        console.error('Failed to upload map:', error)
        ElMessage.error('上传失败')
      } finally {
        uploading.value = false
      }
    }
  })
}

// 组件卸载时清理事件监听器
onUnmounted(() => {
  if (isScrollListenerActive.value) {
    window.removeEventListener('scroll', handleScroll)
    isScrollListenerActive.value = false
  }
})

// 初始化数据
onMounted(async () => {
  console.log('HomeView mounted')
  try {
    // 获取分类数据
    await fetchCategories()
    await fetchMapStats()

    // 获取地图数据
    if (mapStore.maps.length === 0) {
      await mapStore.fetchMaps()
    }

    // 等待DOM更新后设置无限滚动
    await nextTick()
  } catch (error) {
    console.error('Failed to initialize data:', error)
  }
})
</script>

<style scoped>
/* 主容器样式 */
.home {
  min-height: 100vh;
  background: var(--color-bg-secondary);
}

.home-container {
  max-width: var(--container-xl);
  margin: 0 auto;
  min-height: 100vh;
  display: flex;
  flex-direction: column;
}

/* 主要内容区 */
.home-main {
  flex: 1;
  padding: var(--spacing-6) var(--spacing-6) var(--spacing-8);
  display: flex;
  flex-direction: column;
  gap: var(--spacing-5);
}

/* 筛选区域 */
.filters-section {
  animation: fadeInUp var(--transition-base) ease-out;
}


.advanced-filters-section {
  animation: fadeInUp var(--transition-base) ease-out 0.2s both;
}

/* 地图内容区域 */
.maps-section {
  animation: fadeInUp var(--transition-base) ease-out 0.3s both;
}

.maps-header {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  margin-bottom: var(--spacing-6);
  gap: var(--spacing-4);
}

.maps-info {
  flex: 1;
}

.maps-title {
  font-size: var(--font-size-2xl);
  font-weight: var(--font-weight-semibold);
  color: var(--color-text-primary);
  margin: 0 0 var(--spacing-2) 0;
  line-height: var(--line-height-tight);
}

.maps-count {
  font-size: var(--font-size-sm);
  color: var(--color-text-secondary);
  margin: 0;
  display: flex;
  align-items: center;
  gap: var(--spacing-2);
}

.filter-indicator {
  color: var(--color-primary-600);
  font-weight: var(--font-weight-medium);
}

.maps-actions {
  display: flex;
  gap: var(--spacing-3);
  align-items: center;
}

/* 地图网格 */
.maps-container {
  min-height: 400px;
}

.maps-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(300px, 1fr));
  gap: var(--spacing-6);
  animation: fadeIn var(--transition-base) ease-out;
}

.map-item {
  height: 100%;
  animation: fadeInUp var(--transition-base) ease-out;
}

/* 空状态 */
.empty-description {
  font-size: var(--font-size-base);
  color: var(--color-text-secondary);
  margin-bottom: var(--spacing-4);
  line-height: var(--line-height-relaxed);
}

.reset-filters-btn {
  font-weight: var(--font-weight-medium);
}

/* 列表视图 */
.maps-list {
  display: flex;
  flex-direction: column;
  gap: var(--spacing-4);
}

/* 加载更多 */
.load-more-section {
  display: flex;
  justify-content: center;
  margin-top: var(--spacing-8);
  padding-top: var(--spacing-6);
  border-top: 1px solid var(--color-border-light);
}

.load-more-btn {
  min-width: 120px;
  font-weight: var(--font-weight-medium);
}

/* 无限滚动样式 */
.loading-indicator {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: var(--spacing-2);
  padding: var(--spacing-4);
  color: var(--color-text-tertiary);
  font-size: var(--font-size-sm);
}

.loading-indicator .is-loading {
  animation: spin 1s linear infinite;
}

.scroll-trigger {
  height: 1px;
  width: 100%;
  visibility: hidden;
}

/* 上传对话框样式 */
.map-upload {
  width: 100%;
}

:deep(.el-upload) {
  width: 100%;
}

:deep(.el-upload-dragger) {
  width: 100%;
}

/* 动画 */
@keyframes fadeIn {
  from {
    opacity: 0;
  }
  to {
    opacity: 1;
  }
}

@keyframes fadeInUp {
  from {
    opacity: 0;
    transform: translateY(20px);
  }
  to {
    opacity: 1;
    transform: translateY(0);
  }
}

/* 响应式设计 */
@media (max-width: 1024px) {
  .maps-grid {
    grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
    gap: var(--spacing-5);
  }
}

@media (max-width: 768px) {
  .home-container {
    max-width: 100%;
  }

  .home-main {
    padding: var(--spacing-4) var(--spacing-4) var(--spacing-6);
    gap: var(--spacing-4);
  }

  .maps-header {
    flex-direction: column;
    align-items: flex-start;
    gap: var(--spacing-3);
  }

  .maps-title {
    font-size: var(--font-size-xl);
  }

  .maps-grid {
    grid-template-columns: repeat(auto-fill, minmax(250px, 1fr));
    gap: var(--spacing-4);
  }
}

@media (max-width: 480px) {
  .home-main {
    padding: var(--spacing-3) var(--spacing-3) var(--spacing-4);
    gap: var(--spacing-3);
  }

  .maps-title {
    font-size: var(--font-size-lg);
  }

  .maps-grid {
    grid-template-columns: 1fr;
    gap: var(--spacing-3);
  }

  .maps-header {
    margin-bottom: var(--spacing-3);
  }

  .load-more-section {
    margin-top: var(--spacing-5);
    padding-top: var(--spacing-3);
  }
}

/* 打印样式 */
@media print {
  .filters-section,
  .map-types-section,
  .maps-actions,
  .load-more-section {
    display: none;
  }

  .maps-grid {
    grid-template-columns: repeat(auto-fill, minmax(200px, 1fr));
    gap: var(--spacing-3);
  }

  .map-item {
    break-inside: avoid;
  }
}
</style>
