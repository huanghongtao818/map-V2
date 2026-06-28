<template>
  <div class="horizontal-filter-bar">
    <div class="filter-container">
      <!-- 搜索框 -->
      <div class="search-section">
        <el-input
          v-model="searchQuery"
          placeholder="搜索地图..."
          clearable
          class="search-input"
          @input="handleSearch"
          @clear="handleSearchClear"
        >
          <template #prefix>
            <el-icon class="search-icon"><Search /></el-icon>
          </template>
        </el-input>
      </div>

      <!-- 主要筛选器 -->
      <div class="primary-filters">
        <!-- 历史时期筛选 -->
        <div class="filter-group">
          <label class="filter-label">历史时期</label>
          <el-select
            v-model="selectedPeriod"
            placeholder="选择时期"
            clearable
            class="filter-select"
            @change="handlePeriodChange"
          >
            <el-option
              v-for="period in categories?.historical_periods"
              :key="period.id"
              :label="period.name"
              :value="period.id"
            />
          </el-select>
        </div>

        <!-- 排序方式 -->
        <div class="filter-group">
          <label class="filter-label">排序方式</label>
          <el-select
            v-model="ordering"
            placeholder="排序"
            class="filter-select"
            @change="handleOrderingChange"
          >
            <el-option label="最新上传" value="-created_at" />
            <el-option label="最多浏览" value="-view_count" />
            <el-option label="最高评分" value="-average_rating" />
            <el-option label="最早发布" value="publication_date" />
          </el-select>
        </div>
      </div>

      <!-- 高级筛选触发按钮 -->
      <div class="filter-actions">
        <el-button
          type="text"
          class="advanced-filter-btn"
          @click="toggleAdvancedFilters"
        >
          <el-icon class="mr-1">
            <component :is="showAdvanced ? 'ArrowUp' : 'ArrowDown'" />
          </el-icon>
          高级筛选
        </el-button>

        <!-- 重置按钮 -->
        <el-button
          v-if="hasActiveFilters"
          type="text"
          class="reset-btn"
          @click="handleReset"
        >
          <el-icon class="mr-1"><RefreshRight /></el-icon>
          重置
        </el-button>
      </div>
    </div>

    <!-- 活动筛选指示器 -->
    <div v-if="hasActiveFilters" class="active-filters">
      <div class="active-filters-label">已选条件：</div>
      <div class="active-filter-tags">
        <el-tag
          v-if="searchQuery"
          closable
          @close="clearSearch"
          class="filter-tag"
        >
          搜索: {{ searchQuery }}
        </el-tag>
        <el-tag
          v-if="selectedPeriod"
          closable
          @close="clearPeriod"
          class="filter-tag"
        >
          {{ getPeriodName(selectedPeriod) }}
        </el-tag>
        <el-tag
          v-if="selectedType"
          closable
          @close="clearType"
          class="filter-tag"
        >
          {{ getTypeName(selectedType) }}
        </el-tag>
      </div>
    </div>

    <!-- 高级筛选面板 -->
    <transition name="slide-down">
      <div v-if="showAdvanced" class="advanced-filters-panel">
        <div class="advanced-filters-content">
          <div class="advanced-filter-section">
            <h4 class="section-title">地图统计</h4>
            <div v-if="mapStats" class="stats-grid">
              <div class="stat-item">
                <div class="stat-value">{{ mapStats.total_maps }}</div>
                <div class="stat-label">总地图数</div>
              </div>
              <div class="stat-item">
                <div class="stat-value">
                  {{ calculateAverageRating(mapStats.rating_distribution) }}
                </div>
                <div class="stat-label">平均评分</div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </transition>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { Search, ArrowDown, ArrowUp, RefreshRight } from '@element-plus/icons-vue'
import { useMapStore } from '@/stores/map'
import type { Categories, MapStats } from '@/types/map'

interface Props {
  categories?: Categories | null
  mapStats?: MapStats | null
}

const props = defineProps<Props>()

const emit = defineEmits<{
  (e: 'search', query: string): void
  (e: 'period-change', period: number | undefined): void
  (e: 'type-change', type: number | undefined): void
  (e: 'ordering-change', ordering: string): void
  (e: 'reset'): void
}>()

const mapStore = useMapStore()

// 状态
const searchQuery = ref('')
const selectedPeriod = ref<number>()
const selectedType = ref<number>()
const ordering = ref('-created_at')
const showAdvanced = ref(false)

// 计算属性
const hasActiveFilters = computed(() => {
  return searchQuery.value || selectedPeriod.value || selectedType.value
})

// 方法
const handleSearch = () => {
  emit('search', searchQuery.value)
}

const handleSearchClear = () => {
  searchQuery.value = ''
  emit('search', '')
}

const handlePeriodChange = () => {
  emit('period-change', selectedPeriod.value)
}

const handleTypeChange = (type: number | undefined) => {
  selectedType.value = type
  emit('type-change', type)
}

const handleOrderingChange = () => {
  emit('ordering-change', ordering.value)
}

const toggleAdvancedFilters = () => {
  showAdvanced.value = !showAdvanced.value
}

const handleReset = () => {
  searchQuery.value = ''
  selectedPeriod.value = undefined
  selectedType.value = undefined
  ordering.value = '-created_at'
  showAdvanced.value = false
  emit('reset')
}

const clearSearch = () => {
  searchQuery.value = ''
  emit('search', '')
}

const clearPeriod = () => {
  selectedPeriod.value = undefined
  emit('period-change', undefined)
}

const clearType = () => {
  selectedType.value = undefined
  emit('type-change', undefined)
}

const getPeriodName = (periodId: number): string => {
  const period = props.categories?.historical_periods?.find(p => p.id === periodId)
  return period?.name || `时期 ${periodId}`
}

const getTypeName = (typeId: number): string => {
  const type = props.categories?.map_types?.find(t => t.id === typeId)
  return type?.name || `类型 ${typeId}`
}

const calculateAverageRating = (distribution: { rating: number; count: number }[]) => {
  if (!distribution || distribution.length === 0) return '0.0'
  const total = distribution.reduce((sum, item) => sum + item.rating * item.count, 0)
  const count = distribution.reduce((sum, item) => sum + item.count, 0)
  return count > 0 ? (total / count).toFixed(1) : '0.0'
}

// 暴露方法供父组件调用
defineExpose({
  setTypeFilter: handleTypeChange,
  clearAllFilters: handleReset
})
</script>

<style scoped>
.horizontal-filter-bar {
  background: var(--color-bg-primary);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-sm);
  padding: var(--spacing-4);
  margin-bottom: var(--spacing-6);
}

.filter-container {
  display: flex;
  align-items: center;
  gap: var(--spacing-6);
  flex-wrap: wrap;
}

.search-section {
  flex: 1;
  min-width: 280px;
}

.search-input {
  width: 100%;
}

.search-icon {
  color: var(--color-text-tertiary);
}

.primary-filters {
  display: flex;
  gap: var(--spacing-4);
  flex-wrap: wrap;
}

.filter-group {
  display: flex;
  flex-direction: column;
  gap: var(--spacing-2);
  min-width: 140px;
}

.filter-label {
  font-size: var(--font-size-xs);
  font-weight: var(--font-weight-medium);
  color: var(--color-text-secondary);
  text-transform: uppercase;
  letter-spacing: 0.05em;
}

.filter-select {
  width: 100%;
}

.filter-actions {
  display: flex;
  gap: var(--spacing-3);
  align-items: center;
}

.advanced-filter-btn,
.reset-btn {
  height: var(--filter-height);
  padding: 0 var(--spacing-3);
  font-size: var(--font-size-sm);
  color: var(--color-primary-600);
  border: 1px solid var(--color-primary-200);
  border-radius: var(--radius-md);
  background: var(--color-primary-50);
  transition: all var(--transition-fast);
}

.advanced-filter-btn:hover,
.reset-btn:hover {
  background: var(--color-primary-100);
  border-color: var(--color-primary-300);
  color: var(--color-primary-700);
}

.reset-btn {
  color: var(--color-error);
  border-color: var(--color-error);
  background: rgba(239, 68, 68, 0.05);
}

.reset-btn:hover {
  background: rgba(239, 68, 68, 0.1);
  border-color: var(--color-error);
  color: var(--color-error);
}

.active-filters {
  display: flex;
  align-items: center;
  gap: var(--spacing-3);
  margin-top: var(--spacing-4);
  padding-top: var(--spacing-4);
  border-top: 1px solid var(--color-border-light);
}

.active-filters-label {
  font-size: var(--font-size-sm);
  color: var(--color-text-secondary);
  font-weight: var(--font-weight-medium);
  white-space: nowrap;
}

.active-filter-tags {
  display: flex;
  gap: var(--spacing-2);
  flex-wrap: wrap;
}

.filter-tag {
  font-size: var(--font-size-xs);
  background: var(--color-primary-50);
  color: var(--color-primary-700);
  border: 1px solid var(--color-primary-200);
}

.advanced-filters-panel {
  margin-top: var(--spacing-4);
  border-top: 1px solid var(--color-border-light);
  padding-top: var(--spacing-4);
}

.advanced-filters-content {
  display: grid;
  gap: var(--spacing-6);
}

.advanced-filter-section {
  background: var(--color-bg-secondary);
  padding: var(--spacing-4);
  border-radius: var(--radius-md);
  border: 1px solid var(--color-border-light);
}

.section-title {
  font-size: var(--font-size-sm);
  font-weight: var(--font-weight-semibold);
  color: var(--color-text-primary);
  margin: 0 0 var(--spacing-3) 0;
  text-transform: uppercase;
  letter-spacing: 0.05em;
}

.stats-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(120px, 1fr));
  gap: var(--spacing-4);
}

.stat-item {
  text-align: center;
  padding: var(--spacing-3);
  background: var(--color-bg-primary);
  border-radius: var(--radius-md);
  border: 1px solid var(--color-border-light);
}

.stat-value {
  font-size: var(--font-size-2xl);
  font-weight: var(--font-weight-bold);
  color: var(--color-primary-600);
  margin-bottom: var(--spacing-1);
}

.stat-label {
  font-size: var(--font-size-xs);
  color: var(--color-text-tertiary);
  font-weight: var(--font-weight-medium);
  text-transform: uppercase;
  letter-spacing: 0.05em;
}

/* 动画 */
.slide-down-enter-active,
.slide-down-leave-active {
  transition: all var(--transition-base);
  overflow: hidden;
}

.slide-down-enter-from,
.slide-down-leave-to {
  max-height: 0;
  opacity: 0;
  transform: translateY(-10px);
}

.slide-down-enter-to,
.slide-down-leave-from {
  max-height: 300px;
  opacity: 1;
  transform: translateY(0);
}

/* 响应式设计 */
@media (max-width: 768px) {
  .filter-container {
    flex-direction: column;
    align-items: stretch;
    gap: var(--spacing-4);
  }

  .search-section {
    min-width: auto;
  }

  .primary-filters {
    flex-direction: column;
    gap: var(--spacing-3);
  }

  .filter-group {
    min-width: auto;
  }

  .filter-actions {
    justify-content: space-between;
  }

  .active-filters {
    flex-direction: column;
    align-items: flex-start;
    gap: var(--spacing-2);
  }

  .stats-grid {
    grid-template-columns: repeat(2, 1fr);
  }
}

@media (max-width: 480px) {
  .horizontal-filter-bar {
    padding: var(--spacing-3);
    margin-bottom: var(--spacing-4);
  }

  .filter-actions {
    flex-direction: column;
    gap: var(--spacing-2);
  }

  .advanced-filter-btn,
  .reset-btn {
    width: 100%;
    justify-content: center;
  }

  .stats-grid {
    grid-template-columns: 1fr;
  }
}
</style>