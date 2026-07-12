<template>
  <div class="selection-filters">
    <el-input
      v-model="searchText"
      placeholder="搜索地图标题、描述..."
      clearable
      :prefix-icon="Search"
      class="search-input"
      @input="handleSearchInput"
      @clear="handleSearchClear"
    />
    <el-select
      v-model="periodId"
      placeholder="历史时期"
      clearable
      class="filter-select"
      @change="emitFilters"
    >
      <el-option
        v-for="p in periods"
        :key="p.id"
        :label="p.name"
        :value="p.id"
      />
    </el-select>
    <el-select
      v-model="typeId"
      placeholder="地图类型"
      clearable
      class="filter-select"
      @change="emitFilters"
    >
      <el-option
        v-for="t in types"
        :key="t.id"
        :label="t.name"
        :value="t.id"
      />
    </el-select>
    <el-button @click="handleReset" :icon="RefreshLeft">重置</el-button>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, watch } from 'vue'
import { Search, RefreshLeft } from '@element-plus/icons-vue'
import type { Categories, MapQueryParams } from '@/types/map'

const props = defineProps<{
  categories: Categories | null
}>()

const emit = defineEmits<{
  'update-filters': [filters: MapQueryParams]
}>()

const searchText = ref('')
const periodId = ref<number | undefined>()
const typeId = ref<number | undefined>()

// 防抖定时器
let debounceTimer: ReturnType<typeof setTimeout> | null = null

const periods = computed(() => props.categories?.historical_periods ?? [])
const types = computed(() => props.categories?.map_types ?? [])

const emitFilters = () => {
  const filters: MapQueryParams = {}
  if (searchText.value.trim()) filters.search = searchText.value.trim()
  if (periodId.value) filters.historical_period = periodId.value
  if (typeId.value) filters.map_type = typeId.value
  emit('update-filters', filters)
}

const handleSearchInput = () => {
  if (debounceTimer) clearTimeout(debounceTimer)
  debounceTimer = setTimeout(() => {
    emitFilters()
  }, 300)
}

const handleSearchClear = () => {
  emitFilters()
}

const handleReset = () => {
  searchText.value = ''
  periodId.value = undefined
  typeId.value = undefined
  emit('update-filters', {})
}
</script>

<style scoped>
.selection-filters {
  display: flex;
  gap: 10px;
  align-items: center;
  flex-wrap: wrap;
}
.search-input {
  width: 220px;
}
.filter-select {
  width: 150px;
}
</style>
