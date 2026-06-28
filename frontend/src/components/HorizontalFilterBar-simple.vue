<template>
  <div class="horizontal-filter-bar-simple">
    <div class="filter-row">
      <input
        v-model="searchQuery"
        placeholder="搜索地图..."
        @input="handleSearch"
        class="search-input"
      />

      <select v-model="selectedType" @change="handleTypeChange" class="filter-select">
        <option value="">全部类型</option>
        <option v-for="type in categories?.map_types" :key="type.id" :value="type.id">
          {{ type.name }}
        </option>
      </select>

      <select v-model="ordering" @change="handleOrderingChange" class="filter-select">
        <option value="-publication_date">历史年代（新到旧）</option>
        <option value="-created_at">最新上传</option>
        <option value="-view_count">最多浏览</option>
        <option value="-average_rating">最高评分</option>
        <option value="created_at">最早上传</option>
        <option value="publication_date">历史年代（旧到新）</option>
      </select>

      <button @click="handleReset" class="reset-btn">重置</button>
    </div>

    <div v-if="hasActiveFilters" class="active-filters">
      活动筛选: {{ activeFiltersText }}
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed } from 'vue'
import type { Categories } from '@/types/map'

interface Props {
  categories?: Categories | null
}

const props = defineProps<Props>()

const emit = defineEmits<{
  (e: 'search', query: string): void
  (e: 'type-change', type: number | undefined): void
  (e: 'ordering-change', ordering: string): void
  (e: 'reset'): void
}>()

const searchQuery = ref('')
const selectedType = ref<string>('')
const ordering = ref('-publication_date')

const hasActiveFilters = computed(() => {
  return searchQuery.value || selectedType.value
})

const activeFiltersText = computed(() => {
  const filters = []
  if (searchQuery.value) filters.push(`搜索: ${searchQuery.value}`)
  if (selectedType.value) {
    const typeId = parseInt(selectedType.value)
    const type = props.categories?.map_types?.find(t => t.id === typeId)
    if (type) filters.push(`类型: ${type.name}`)
  }
  return filters.join(', ')
})

const handleSearch = () => {
  emit('search', searchQuery.value)
}

const handleTypeChange = () => {
  const typeId = selectedType.value ? parseInt(selectedType.value) : undefined
  emit('type-change', typeId)
}

const handleOrderingChange = () => {
  emit('ordering-change', ordering.value)
}

const handleReset = () => {
  searchQuery.value = ''
  selectedType.value = ''
  ordering.value = '-publication_date'
  emit('reset')
}
</script>

<style scoped>
.horizontal-filter-bar-simple {
  background: var(--color-bg-primary);
  border-radius: var(--radius-lg);
  padding: var(--spacing-4);
  margin-bottom: var(--spacing-6);
  box-shadow: var(--shadow-sm);
}

.filter-row {
  display: flex;
  gap: var(--spacing-3);
  align-items: center;
  flex-wrap: wrap;
}

.search-input {
  flex: 1;
  min-width: 200px;
  padding: var(--spacing-2) var(--spacing-3);
  border: 1px solid var(--color-border-light);
  border-radius: var(--radius-md);
  font-size: var(--font-size-sm);
}

.filter-select {
  padding: var(--spacing-2) var(--spacing-3);
  border: 1px solid var(--color-border-light);
  border-radius: var(--radius-md);
  font-size: var(--font-size-sm);
  background: var(--color-bg-primary);
}

.reset-btn {
  padding: var(--spacing-2) var(--spacing-4);
  background: var(--color-error);
  color: white;
  border: none;
  border-radius: var(--radius-md);
  cursor: pointer;
  font-size: var(--font-size-sm);
}

.reset-btn:hover {
  background: var(--color-error);
  opacity: 0.8;
}

.active-filters {
  margin-top: var(--spacing-3);
  padding: var(--spacing-2);
  background: var(--color-primary-50);
  border-radius: var(--radius-md);
  font-size: var(--font-size-sm);
  color: var(--color-primary-700);
}

@media (max-width: 768px) {
  .filter-row {
    flex-direction: column;
    align-items: stretch;
  }

  .search-input {
    min-width: auto;
  }
}
</style>