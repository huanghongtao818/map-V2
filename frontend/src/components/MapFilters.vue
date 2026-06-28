<template>
  <div class="map-filters">
    <el-card>
      <template #header>
        <div class="filter-header">
          <h3>筛选条件</h3>
          <el-button text @click="resetFilters">重置</el-button>
        </div>
      </template>

      <!-- 搜索框 -->
      <el-input
        v-model="searchQuery"
        placeholder="搜索地图..."
        clearable
        @input="handleSearch"
      >
        <template #prefix>
          <el-icon><Search /></el-icon>
        </template>
      </el-input>

      <!-- 历史时期 -->
      <div class="filter-section">
        <h4>历史时期</h4>
        <el-radio-group v-model="selectedPeriod" @change="handlePeriodChange">
          <el-radio-button :label="undefined">全部</el-radio-button>
          <el-radio-button
            v-for="period in categories?.historical_periods"
            :key="period.id"
            :label="period.id"
          >
            {{ period.name }}
          </el-radio-button>
        </el-radio-group>
      </div>

      <!-- 地图类型 -->
      <div class="filter-section">
        <h4>地图类型</h4>
        <el-radio-group v-model="selectedType" @change="handleTypeChange">
          <el-radio-button :label="undefined">全部</el-radio-button>
          <el-radio-button
            v-for="type in categories?.map_types"
            :key="type.id"
            :label="type.id"
          >
            {{ type.name }}
          </el-radio-button>
        </el-radio-group>
      </div>

      <!-- 排序方式 -->
      <div class="filter-section">
        <h4>排序方式</h4>
        <el-select v-model="ordering" placeholder="选择排序方式" @change="handleOrderingChange">
          <el-option label="最新上传" value="-created_at" />
          <el-option label="最多浏览" value="-view_count" />
          <el-option label="最高评分" value="-average_rating" />
          <el-option label="最早发布" value="publication_date" />
        </el-select>
      </div>

      <!-- 统计信息 -->
      <div v-if="mapStats" class="stats-section">
        <h4>统计信息</h4>
        <div class="stat-item">
          <span>总地图数：</span>
          <span>{{ mapStats.total_maps }}</span>
        </div>
        <div class="stat-item">
          <span>平均评分：</span>
          <span>{{ calculateAverageRating(mapStats.rating_distribution) }}</span>
        </div>
      </div>
    </el-card>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { Search } from '@element-plus/icons-vue'
import { useMapStore } from '@/stores/map'
import type { Categories, MapStats } from '@/types/map'

const mapStore = useMapStore()

// 状态
const searchQuery = ref('')
const selectedPeriod = ref<number>()
const selectedType = ref<number>()
const ordering = ref('-created_at')

// 获取分类数据
const categories = ref<Categories | null>(null)
const mapStats = ref<MapStats | null>(null)

// 计算平均评分
const calculateAverageRating = (distribution: { rating: number; count: number }[]) => {
  if (!distribution || distribution.length === 0) return '暂无评分'
  const total = distribution.reduce((sum, item) => sum + item.rating * item.count, 0)
  const count = distribution.reduce((sum, item) => sum + item.count, 0)
  return count > 0 ? (total / count).toFixed(1) : '暂无评分'
}

// 处理搜索
const handleSearch = () => {
  mapStore.searchMaps(searchQuery.value)
}

// 处理历史时期变化
const handlePeriodChange = () => {
  mapStore.filterByPeriod(selectedPeriod.value)
}

// 处理地图类型变化
const handleTypeChange = () => {
  mapStore.filterByType(selectedType.value)
}

// 处理排序方式变化
const handleOrderingChange = () => {
  mapStore.setOrdering(ordering.value)
}

// 重置筛选条件
const resetFilters = () => {
  searchQuery.value = ''
  selectedPeriod.value = undefined
  selectedType.value = undefined
  ordering.value = '-created_at'
  mapStore.resetFilters()
  mapStore.fetchMaps(true)
}

// 初始化数据
onMounted(async () => {
  try {
    const [categoriesData, statsData] = await Promise.all([
      mapStore.fetchCategories(),
      mapStore.fetchMapStats()
    ])
    categories.value = categoriesData
    mapStats.value = statsData
  } catch (error) {
    console.error('Failed to fetch filter data:', error)
  }
})
</script>

<style scoped>
.map-filters {
  width: 100%;
}

.filter-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.filter-header h3 {
  margin: 0;
  font-size: 16px;
  font-weight: 500;
}

.filter-section {
  margin-top: 20px;
}

.filter-section h4 {
  margin: 0 0 12px;
  font-size: 14px;
  color: #606266;
}

.el-radio-group {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.el-radio-button {
  margin-right: 8px;
  margin-bottom: 8px;
}

.el-select {
  width: 100%;
}

.stats-section {
  margin-top: 20px;
  padding-top: 20px;
  border-top: 1px solid #ebeef5;
}

.stats-section h4 {
  margin: 0 0 12px;
  font-size: 14px;
  color: #606266;
}

.stat-item {
  display: flex;
  justify-content: space-between;
  margin-bottom: 8px;
  font-size: 14px;
  color: #606266;
}

:deep(.el-radio-button__inner) {
  padding: 8px 16px;
}

:deep(.el-input) {
  margin-bottom: 16px;
}
</style>
