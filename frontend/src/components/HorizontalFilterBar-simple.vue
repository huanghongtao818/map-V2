<template>
  <div class="filter-bar">
    <div class="filter-row">
      <el-input
        v-model="searchQuery"
        placeholder="搜索地图..."
        clearable
        :prefix-icon="Search"
        class="search-input"
        @input="handleSearchDebounced"
        @clear="handleSearchClear"
        @keyup.enter="emitFilters"
      />
      <el-button type="primary" @click="emitFilters">
        <el-icon><Search /></el-icon>
      </el-button>

      <el-select
        v-model="selectedPeriod"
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
        v-model="selectedType"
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
        v-model="ordering"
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

      <el-button v-if="hasActiveFilters" @click="handleReset" size="small">
        重置
      </el-button>

      <!-- 活动筛选标签 -->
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
  </div>
</template>

<script setup lang="ts">
import { ref, computed } from 'vue'
import { Search } from '@element-plus/icons-vue'
import type { Categories, MapQueryParams } from '@/types/map'

// 标准中国历史朝代表 — 用于下拉筛选，不展示AI识别碎片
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

interface Props {
  categories?: Categories | null
  total: number
}

const props = defineProps<Props>()

const emit = defineEmits<{
  (e: 'filter-change', filters: MapQueryParams): void
}>()

// 本地筛选状态
const searchQuery = ref('')
const selectedPeriod = ref<string>('')
const selectedType = ref<number | undefined>(undefined)
const ordering = ref('-publication_date')

// 防抖
let debounceTimer: ReturnType<typeof setTimeout> | null = null
const handleSearchDebounced = () => {
  if (debounceTimer) clearTimeout(debounceTimer)
  debounceTimer = setTimeout(() => emitFilters(), 300)
}

const handleSearchClear = () => {
  searchQuery.value = ''
  emitFilters()
}

const handlePeriodChange = () => emitFilters()
const handleTypeChange = () => emitFilters()
const handleOrderingChange = () => emitFilters()

const emitFilters = () => {
  emit('filter-change', {
    search: searchQuery.value || undefined,
    historical_period_search: selectedPeriod.value || undefined,
    map_type: selectedType.value,
    ordering: ordering.value
  })
}

// 活动筛选
const hasActiveFilters = computed(() => {
  return !!searchQuery.value || !!selectedPeriod.value || !!selectedType.value
})

const activeFilterTags = computed(() => {
  const tags: { key: string; label: string; clear: () => void }[] = []

  if (selectedPeriod.value) {
    tags.push({
      key: 'period',
      label: selectedPeriod.value,
      clear: () => { selectedPeriod.value = ''; emitFilters() }
    })
  }

  if (selectedType.value) {
    const type = props.categories?.map_types?.find(t => t.id === selectedType.value)
    tags.push({
      key: 'type',
      label: type?.name || String(selectedType.value),
      clear: () => { selectedType.value = undefined; emitFilters() }
    })
  }

  return tags
})

const handleReset = () => {
  searchQuery.value = ''
  selectedPeriod.value = ''
  selectedType.value = undefined
  ordering.value = '-publication_date'
  emitFilters()
}
</script>

<style scoped>
.filter-bar {
  background: var(--color-bg-primary);
  border-radius: var(--radius-lg);
  padding: var(--spacing-3) var(--spacing-4);
  margin-bottom: var(--spacing-6);
  box-shadow: var(--shadow-sm);
}

.filter-row {
  display: flex;
  align-items: center;
  gap: var(--spacing-3);
  flex-wrap: wrap;
}

.search-input {
  width: 200px;
  flex-shrink: 0;
}

.filter-select {
  flex-shrink: 0;
}

.period-select :deep(.el-select-dropdown) {
  min-width: 220px;
}

/* 响应式 */
@media (max-width: 768px) {
  .search-input {
    width: 140px;
  }

  .filter-row {
    gap: var(--spacing-2);
  }
}

@media (max-width: 480px) {
  .search-input {
    width: 100%;
  }
}
</style>
