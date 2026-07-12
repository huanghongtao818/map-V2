<template>
  <el-dialog
    :model-value="modelValue"
    @update:model-value="$emit('update:modelValue', $event)"
    :title="dialogTitle"
    width="900px"
    destroy-on-close
    class="selection-dialog"
  >
    <MapSelectionFilters
      :categories="categories"
      @update-filters="handleFiltersChange"
    />

    <MapSelectionGrid
      ref="gridRef"
      :maps="dialogMaps"
      :total="dialogTotal"
      :loading="dialogLoading"
      :selected-map-id="currentSelectedId"
      :excluded-map-id="excludedId"
      @select="handleMapSelect"
      @page-change="handlePageChange"
    />
  </el-dialog>
</template>

<script setup lang="ts">
import { ref, computed, watch } from 'vue'
import { mapApi } from '@/api/map'
import MapSelectionFilters from './MapSelectionFilters.vue'
import MapSelectionGrid from './MapSelectionGrid.vue'
import type { MapListItem, MapQueryParams, Categories } from '@/types/map'

const props = defineProps<{
  modelValue: boolean
  targetSlot: 'map1' | 'map2'
  currentMap1Id?: number
  currentMap2Id?: number
}>()

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  'map-selected': [map: MapListItem, slot: 'map1' | 'map2']
}>()

const dialogMaps = ref<MapListItem[]>([])
const dialogTotal = ref(0)
const dialogLoading = ref(false)
const dialogPage = ref(1)
const dialogFilters = ref<MapQueryParams>({})
const categories = ref<Categories | null>(null)
const gridRef = ref<InstanceType<typeof MapSelectionGrid> | null>(null)

const dialogTitle = computed(() =>
  props.targetSlot === 'map1' ? '选择地图 - 地图1' : '选择地图 - 地图2'
)

const currentSelectedId = computed(() =>
  props.targetSlot === 'map1' ? props.currentMap1Id : props.currentMap2Id
)

const excludedId = computed(() =>
  props.targetSlot === 'map1' ? props.currentMap2Id : props.currentMap1Id
)

// 对话框打开时初始化
watch(() => props.modelValue, async (visible) => {
  if (!visible) return

  // 重置状态
  dialogPage.value = 1
  dialogFilters.value = {}

  // 加载分类数据（仅首次）
  if (!categories.value) {
    try {
      const [typesRes, periodsRes] = await Promise.all([
        mapApi.getMapTypes(),
        mapApi.getHistoricalPeriods()
      ])
      categories.value = {
        historical_periods: periodsRes.data,
        geographic_regions: [],
        map_types: typesRes.data,
        themes: [],
        cartographers: [],
        languages: [],
        projections: [],
        scale_levels: []
      }
    } catch (e) {
      console.error('Failed to load categories:', e)
    }
  }

  // 加载第一页地图
  await fetchDialogMaps()
})

const fetchDialogMaps = async () => {
  dialogLoading.value = true
  try {
    const response = await mapApi.getMaps({
      page: dialogPage.value,
      page_size: 12,
      ordering: '-created_at',
      ...dialogFilters.value
    })
    dialogMaps.value = response.data
    dialogTotal.value = response.total || 0
  } catch (e) {
    console.error('Failed to fetch maps:', e)
    dialogMaps.value = []
    dialogTotal.value = 0
  } finally {
    dialogLoading.value = false
  }
}

const handleFiltersChange = (filters: MapQueryParams) => {
  dialogFilters.value = filters
  dialogPage.value = 1
  if (gridRef.value) gridRef.value.resetPage()
  fetchDialogMaps()
}

const handlePageChange = (page: number) => {
  dialogPage.value = page
  fetchDialogMaps()
}

const handleMapSelect = (map: MapListItem) => {
  emit('map-selected', map, props.targetSlot)
  emit('update:modelValue', false)
}
</script>

<style scoped>
.selection-dialog :deep(.el-dialog__body) {
  padding: 16px 20px;
}
</style>
