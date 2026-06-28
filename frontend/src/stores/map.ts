import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import { mapApi } from '@/api/map'
import type {
  MapListItem,
  MapDetail,
  MapQueryParams,
  Categories,
  MapStats,
  ApiResponse
} from '@/types/map'

export const useMapStore = defineStore('map', () => {
  // 状态
  const maps = ref<MapListItem[]>([])
  const currentMap = ref<MapDetail | null>(null)
  const loading = ref(false)
  const totalMaps = ref(0)
  const currentPage = ref(1)
  const pageSize = ref(12)
  const categories = ref<Categories | null>(null)
  const mapStats = ref<MapStats | null>(null)
  
  // 筛选条件
  const filters = ref<MapQueryParams>({
    search: '',
    historical_period: undefined,
    map_type: undefined,
    ordering: '-created_at'
  })

  // 计算属性
  const hasMore = computed(() => {
    return totalMaps.value > maps.value.length
  })

  const totalPages = computed(() => {
    return Math.ceil(totalMaps.value / pageSize.value)
  })

  // 方法
  const fetchMaps = async (resetPage: boolean = false) => {
    if (resetPage) {
      currentPage.value = 1
      maps.value = []
    }

    loading.value = true
    try {
      const response = await mapApi.getMaps({
        page: currentPage.value,
        page_size: pageSize.value,
        ...filters.value
      })
      
      if (resetPage) {
        maps.value = response.data
      } else {
        maps.value = [...maps.value, ...response.data]
      }
      
      totalMaps.value = response.total || 0
      return response.data
    } catch (error) {
      console.error('Failed to fetch maps:', error)
      return []
    } finally {
      loading.value = false
    }
  }

  const fetchMapDetail = async (id: number) => {
    loading.value = true
    try {
      const response = await mapApi.getMapDetail(id)
      currentMap.value = response.data
      return response.data
    } catch (error) {
      console.error('Failed to fetch map detail:', error)
      return null
    } finally {
      loading.value = false
    }
  }

  const fetchCategories = async () => {
    try {
      // 获取各个分类的数据
      const [typesResponse, periodsResponse] = await Promise.all([
        mapApi.getMapTypes(),
        mapApi.getHistoricalPeriods()
      ])

      categories.value = {
        map_types: typesResponse.data,
        historical_periods: periodsResponse.data,
        // 这里可以根据需要添加其他分类
        geographic_regions: [],
        themes: [],
        cartographers: [],
        languages: [],
        projections: [],
        scale_levels: []
      }

      return categories.value
    } catch (error) {
      console.error('Failed to fetch categories:', error)
      return null
    }
  }

  const fetchMapStats = async () => {
    try {
      const response = await mapApi.getMapStats()
      mapStats.value = response.data
      return response.data
    } catch (error) {
      console.error('Failed to fetch map stats:', error)
      return null
    }
  }

  const searchMaps = async (query: string) => {
    filters.value.search = query
    return await fetchMaps(true)
  }

  const filterByPeriod = async (periodId: number | undefined) => {
    filters.value.historical_period = periodId
    return await fetchMaps(true)
  }

  const filterByType = async (typeId: number | undefined) => {
    filters.value.map_type = typeId
    return await fetchMaps(true)
  }

  const setOrdering = async (field: string) => {
    filters.value.ordering = field
    return await fetchMaps(true)
  }

  const loadMore = async () => {
    if (loading.value || !hasMore.value) return
    currentPage.value++
    await fetchMaps()
  }

  const resetFilters = () => {
    filters.value = {
      search: '',
      historical_period: undefined,
      map_type: undefined,
      ordering: '-created_at'
    }
  }

  const clearCache = () => {
    maps.value = []
    currentMap.value = null
    totalMaps.value = 0
    currentPage.value = 1
    categories.value = null
    mapStats.value = null
    resetFilters()
  }

  const createMap = async (formData: FormData) => {
    loading.value = true
    try {
      const response = await mapApi.createMap(formData)
      return response.data
    } catch (error) {
      console.error('Failed to create map:', error)
      throw error
    } finally {
      loading.value = false
    }
  }

  const updateMap = async (id: number, formData: FormData) => {
    loading.value = true
    try {
      const response = await mapApi.updateMap(id, formData)
      return response.data
    } catch (error) {
      console.error('Failed to update map:', error)
      throw error
    } finally {
      loading.value = false
    }
  }

  const deleteMap = async (id: number) => {
    loading.value = true
    try {
      await mapApi.deleteMap(id)
      maps.value = maps.value.filter(map => map.id !== id)
      totalMaps.value--
    } catch (error) {
      console.error('Failed to delete map:', error)
      throw error
    } finally {
      loading.value = false
    }
  }

  return {
    // 状态
    maps,
    currentMap,
    loading,
    totalMaps,
    currentPage,
    pageSize,
    filters,
    categories,
    mapStats,

    // 计算属性
    hasMore,
    totalPages,

    // 方法
    fetchMaps,
    fetchMapDetail,
    fetchCategories,
    fetchMapStats,
    searchMaps,
    filterByPeriod,
    filterByType,
    setOrdering,
    loadMore,
    resetFilters,
    clearCache,
    createMap,
    updateMap,
    deleteMap
  }
})
