<template>
  <div class="home">
    <div class="home-container">
      <main class="home-main">
        <!-- 顶部一排：标题 + 筛选 + 视图切换 -->
        <section class="top-bar">
          <h2 class="maps-title">全部地图（共 {{ mapStore.totalMaps.toLocaleString() }} 幅）</h2>

          <el-input
            v-model="localSearch"
            placeholder="搜索标题、描述、朝代、区域、制图者..."
            clearable
            :prefix-icon="Search"
            class="search-input"
            @input="handleSearchDebounced"
            @clear="handleSearchClear"
            @keyup.enter="doSearch"
          />
          <el-button type="primary" @click="doSearch">
            <el-icon><Search /></el-icon>
          </el-button>

          <el-select
            v-model="localPeriod"
            placeholder="历史时期"
            clearable
            class="filter-select period-select"
            @change="handlePeriodChange"
          >
            <el-option
              v-for="p in STANDARD_PERIODS"
              :key="p.value"
              :label="p.label"
              :value="p.value"
            />
          </el-select>

          <el-select
            v-model="localType"
            placeholder="地图类型"
            clearable
            filterable
            class="filter-select"
            @change="handleTypeChange"
          >
            <el-option
              v-for="type in categories?.map_types"
              :key="type.id"
              :label="type.name"
              :value="type.id"
            />
          </el-select>

          <el-select
            v-model="localOrdering"
            class="filter-select"
            @change="handleOrderingChange"
          >
            <el-option value="-publication_date" label="年代 新→旧" />
            <el-option value="publication_date" label="年代 旧→新" />
            <el-option value="-created_at" label="最新上传" />
            <el-option value="created_at" label="最早上传" />
            <el-option value="-view_count" label="最多浏览" />
            <el-option value="-average_rating" label="最高评分" />
          </el-select>

          <el-button v-if="hasActiveFilters" @click="handleResetFilters" size="small">
            重置
          </el-button>

          <el-button-group class="view-toggle">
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
        </section>

        <!-- 活动筛选标签 -->
        <div v-if="activeFilterTags.length" class="active-filters">
          <el-tag
            v-for="tag in activeFilterTags"
            :key="tag.key"
            closable
            size="small"
            @close="tag.clear"
          >
            {{ tag.label }}
          </el-tag>
        </div>

        <!-- 地图内容区域 -->
        <section class="maps-section">
          <div v-loading="mapStore.loading && mapStore.maps.length === 0" class="maps-container">
            <!-- 网格视图 -->
            <div v-if="viewMode === 'grid'" class="maps-grid">
              <template v-if="mapStore.maps && mapStore.maps.length > 0">
                <div v-for="map in mapStore.maps" :key="map.id" class="map-item">
                  <MapCard
                    :map="map"
                    :is-collected="isCollected(map.id)"
                    :is-selected="isSelected(map.id)"
                    @collect="handleCollect"
                    @select="handleSelect"
                  />
                </div>
              </template>
              <el-empty v-else description="暂无地图" :image-size="120">
                <template #description>
                  <p class="empty-description">
                    暂无地图，请上传地图或调整筛选条件
                  </p>
                  <el-button type="primary" @click="handleResetFilters" class="reset-filters-btn">
                    重置筛选条件
                  </el-button>
                </template>
              </el-empty>
            </div>

            <!-- 列表视图 -->
            <div v-else class="maps-list">
              <template v-if="mapStore.maps && mapStore.maps.length > 0">
                <div v-for="map in mapStore.maps" :key="map.id">
                  <MapListItem
                    :map="map"
                    :is-collected="isCollected(map.id)"
                    :is-selected="isSelected(map.id)"
                    @collect="handleCollect"
                    @select="handleSelect"
                  />
                </div>
              </template>
              <el-empty v-else description="暂无地图" :image-size="120">
                <template #description>
                  <p class="empty-description">
                    暂无地图，请上传地图或调整筛选条件
                  </p>
                  <el-button type="primary" @click="handleResetFilters" class="reset-filters-btn">
                    重置筛选条件
                  </el-button>
                </template>
              </el-empty>
            </div>
          </div>

          <!-- 加载更多触发器 -->
          <div ref="sentinelRef" class="scroll-sentinel"></div>

          <!-- 加载中 / 已到底 -->
          <div v-if="mapStore.loading && mapStore.maps.length > 0" class="loading-more">
            <el-icon class="is-loading"><Loading /></el-icon>
            <span>加载中...</span>
          </div>
          <div v-else-if="!mapStore.hasMore && mapStore.maps.length > 0" class="no-more">
            已加载全部 {{ mapStore.totalMaps.toLocaleString() }} 幅地图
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
import { ref, computed, onMounted, onUnmounted, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, FormInstance, FormRules } from 'element-plus'
import { UploadFilled, Grid, List, Search, Loading } from '@element-plus/icons-vue'
import { useMapStore } from '@/stores/map'
import { useUserStore } from '@/stores/user'
import MapCard from '@/components/MapCard.vue'
import MapListItem from '@/components/MapListItem.vue'
import type { MapListItem as MapListItemType, Categories, MapQueryParams } from '@/types/map'

// 标准中国历史朝代表
const STANDARD_PERIODS = [
  { value: '先秦', label: '先秦（？—前221）' },
  { value: '秦', label: '秦（前221—前207）' },
  { value: '汉', label: '汉（前202—220）' },
  { value: '三国', label: '三国（220—280）' },
  { value: '晋', label: '晋（265—420）' },
  { value: '南北朝', label: '南北朝（420—589）' },
  { value: '隋', label: '隋（581—618）' },
  { value: '唐', label: '唐（618—907）' },
  { value: '五代十国', label: '五代十国（907—979）' },
  { value: '宋', label: '宋（960—1279）' },
  { value: '辽', label: '辽（916—1125）' },
  { value: '金', label: '金（1115—1234）' },
  { value: '元', label: '元（1271—1368）' },
  { value: '明', label: '明（1368—1644）' },
  { value: '清', label: '清（1644—1912）' },
  { value: '民国', label: '中华民国（1912—1949）' },
  { value: '现代', label: '现代（1949—）' },
]

const router = useRouter()
const mapStore = useMapStore()
const userStore = useUserStore()

// 收藏和选择状态
const collectedMaps = ref<Set<number>>(new Set())
const selectedMaps = ref<Set<number>>(new Set())

// 从后端数据同步收藏状态
const syncCollectionState = () => {
  if (!userStore.isLoggedIn) {
    collectedMaps.value = new Set()
    return
  }
  const newSet = new Set<number>()
  for (const map of mapStore.maps) {
    if (map.is_collected) {
      newSet.add(map.id)
    }
  }
  collectedMaps.value = newSet
}

// 视图模式
const viewMode = ref<'grid' | 'list'>('grid')

// 分类数据
const categories = ref<Categories | null>(null)

// 本地筛选状态
const localSearch = ref('')
const localPeriod = ref<string>('')
const localType = ref<number | undefined>(undefined)
const localOrdering = ref('-publication_date')

// 无限滚动 — IntersectionObserver
const sentinelRef = ref<HTMLElement | null>(null)
let observer: IntersectionObserver | null = null

const setupObserver = () => {
  if (observer) observer.disconnect()
  if (!sentinelRef.value) return

  observer = new IntersectionObserver(
    (entries) => {
      if (entries[0]?.isIntersecting && mapStore.hasMore && !mapStore.loading) {
        mapStore.loadMore()
      }
    },
    { rootMargin: '200px' }
  )
  observer.observe(sentinelRef.value)
}

// 防抖
let debounceTimer: ReturnType<typeof setTimeout> | null = null
const handleSearchDebounced = () => {
  if (debounceTimer) clearTimeout(debounceTimer)
  debounceTimer = setTimeout(() => applyFilters(), 300)
}

const handleSearchClear = () => {
  localSearch.value = ''
  applyFilters()
}

const doSearch = () => applyFilters()
const handlePeriodChange = () => applyFilters()
const handleTypeChange = () => applyFilters()
const handleOrderingChange = () => applyFilters()

const applyFilters = () => {
  mapStore.resetFilters()
  mapStore.filters = {
    ...mapStore.filters,
    search: localSearch.value || undefined,
    historical_period_search: localPeriod.value || undefined,
    map_type: localType.value,
    ordering: localOrdering.value,
  }
  mapStore.fetchMaps()
}

// 活动筛选
const hasActiveFilters = computed(() => {
  return !!localSearch.value || !!localPeriod.value || !!localType.value
})

const activeFilterTags = computed(() => {
  const tags: { key: string; label: string; clear: () => void }[] = []

  if (localPeriod.value) {
    tags.push({
      key: 'period',
      label: localPeriod.value,
      clear: () => { localPeriod.value = ''; applyFilters() }
    })
  }

  if (localType.value) {
    const type = categories.value?.map_types?.find(t => t.id === localType.value)
    tags.push({
      key: 'type',
      label: type?.name || String(localType.value),
      clear: () => { localType.value = undefined; applyFilters() }
    })
  }

  return tags
})

// 重置筛选
const handleResetFilters = () => {
  localSearch.value = ''
  localPeriod.value = ''
  localType.value = undefined
  localOrdering.value = '-publication_date'
  applyFilters()
}

// 收藏
const isCollected = (mapId: number): boolean => collectedMaps.value.has(mapId)
const handleCollect = (map: MapListItemType) => {
  if (collectedMaps.value.has(map.id)) {
    collectedMaps.value.delete(map.id)
  } else {
    collectedMaps.value.add(map.id)
  }
}

// 选择对比
const isSelected = (mapId: number): boolean => selectedMaps.value.has(mapId)
const handleSelect = (map: MapListItemType) => {
  if (selectedMaps.value.has(map.id)) {
    selectedMaps.value.delete(map.id)
  } else {
    if (selectedMaps.value.size >= 2) {
      ElMessage.warning('最多只能选择两张地图进行对比')
      return
    }
    selectedMaps.value.add(map.id)
    if (selectedMaps.value.size === 2) {
      const selectedIds = Array.from(selectedMaps.value)
      router.push({
        name: 'compare',
        query: { map1: selectedIds[0].toString(), map2: selectedIds[1].toString() }
      })
      selectedMaps.value.clear()
    }
  }
}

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

const uploadRules: FormRules = {
  map_file: [{ required: true, message: '请上传地图文件', trigger: 'change' }],
  title: [
    { required: true, message: '请输入标题', trigger: 'blur' },
    { min: 2, max: 100, message: '长度在2到100个字符之间', trigger: 'blur' }
  ],
  description: [
    { required: true, message: '请输入描述', trigger: 'blur' },
    { min: 10, max: 500, message: '长度在10到500个字符之间', trigger: 'blur' }
  ],
  keywords: [{ required: true, message: '请输入关键词', trigger: 'blur' }],
  historical_period: [{ required: true, message: '请选择历史时期', trigger: 'change' }],
  map_type: [{ required: true, message: '请选择地图类型', trigger: 'change' }]
}

const handleFileChange = (file: any) => {
  uploadForm.value.map_file = file.raw
}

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
  if (uploadFormRef.value) uploadFormRef.value.resetFields()
}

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
          mapStore.fetchMaps()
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

// 监听地图数据变化，同步收藏状态
watch(() => mapStore.maps, () => {
  syncCollectionState()
}, { deep: true })

// 初始化
onMounted(async () => {
  try {
    const response = await mapStore.fetchCategories()
    if (response) {
      categories.value = response
    }

    if (mapStore.maps.length === 0) {
      await mapStore.fetchMaps()
    }

    // 数据加载完后再挂 observer
    setupObserver()
  } catch (error) {
    console.error('Failed to initialize data:', error)
  }
})

onUnmounted(() => {
  if (observer) observer.disconnect()
})
</script>

<style scoped>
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

.home-main {
  flex: 1;
  padding: var(--spacing-6) var(--spacing-6) var(--spacing-8);
  display: flex;
  flex-direction: column;
  gap: var(--spacing-5);
}

/* 顶部一排：标题 + 搜索 + 筛选 + 视图切换 */
.top-bar {
  display: flex;
  align-items: center;
  gap: var(--spacing-2);
  background: var(--color-bg-primary);
  border-radius: var(--radius-lg);
  padding: var(--spacing-3) var(--spacing-4);
  box-shadow: var(--shadow-sm);
  overflow-x: auto;
}

.maps-title {
  font-size: var(--font-size-base);
  font-weight: var(--font-weight-semibold);
  color: var(--color-text-primary);
  margin: 0;
  white-space: nowrap;
  flex-shrink: 0;
}

.search-input {
  width: 140px;
  flex-shrink: 0;
}

.filter-select {
  width: 110px;
  flex-shrink: 0;
}

.period-select :deep(.el-select-dropdown) {
  min-width: 220px;
}

.view-toggle {
  margin-left: auto;
  flex-shrink: 0;
}

/* 活动筛选标签行 */
.active-filters {
  display: flex;
  gap: var(--spacing-2);
  flex-wrap: wrap;
}

.maps-section {
  animation: fadeInUp var(--transition-base) ease-out 0.3s both;
}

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

.empty-description {
  font-size: var(--font-size-base);
  color: var(--color-text-secondary);
  margin-bottom: var(--spacing-4);
  line-height: var(--line-height-relaxed);
}

.reset-filters-btn {
  font-weight: var(--font-weight-medium);
}

.maps-list {
  display: flex;
  flex-direction: column;
  gap: var(--spacing-4);
}

/* 无限滚动 */
.scroll-sentinel {
  height: 1px;
  width: 100%;
}

.loading-more {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: var(--spacing-2);
  padding: var(--spacing-6) 0;
  color: var(--color-text-secondary);
  font-size: var(--font-size-sm);
}

.loading-more .is-loading {
  animation: spin 1s linear infinite;
}

.no-more {
  text-align: center;
  padding: var(--spacing-6) 0;
  color: var(--color-text-tertiary);
  font-size: var(--font-size-sm);
}

/* 上传对话框 */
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
  from { opacity: 0; }
  to { opacity: 1; }
}

@keyframes fadeInUp {
  from { opacity: 0; transform: translateY(20px); }
  to { opacity: 1; transform: translateY(0); }
}

@keyframes spin {
  from { transform: rotate(0deg); }
  to { transform: rotate(360deg); }
}

/* 响应式 */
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
    font-size: var(--font-size-base);
  }

  .maps-grid {
    grid-template-columns: 1fr;
    gap: var(--spacing-3);
  }

  .search-input {
    width: 100%;
  }
}

@media print {
  .top-bar,
  .scroll-sentinel,
  .loading-more,
  .no-more {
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
