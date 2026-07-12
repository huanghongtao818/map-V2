<template>
  <div class="compare-view">
    <el-container>
      <el-header height="auto">
        <div class="header-content">
          <h2>地图对比</h2>
          <div class="map-selectors">
            <!-- 地图1选择槽位 -->
            <div class="map-slot" @click="openSelection('map1')">
              <template v-if="map1Info">
                <img :src="getMapImageUrl(map1Info)" class="slot-thumb" @error="onThumbError($event, 1)" />
                <div class="slot-info">
                  <p class="slot-title">{{ map1Info.title }}</p>
                  <div class="slot-tags">
                    <el-tag v-if="map1Info.historical_period_name" size="small" type="info">
                      {{ map1Info.historical_period_name }}
                    </el-tag>
                    <el-tag v-if="map1Info.map_type_name" size="small">
                      {{ map1Info.map_type_name }}
                    </el-tag>
                  </div>
                </div>
                <el-button size="small" type="primary" link>更换</el-button>
              </template>
              <template v-else>
                <div class="slot-placeholder">
                  <el-icon :size="20"><Plus /></el-icon>
                  <span>选择地图1</span>
                </div>
              </template>
            </div>

            <span class="vs-divider">VS</span>

            <!-- 地图2选择槽位 -->
            <div class="map-slot" @click="openSelection('map2')">
              <template v-if="map2Info">
                <img :src="getMapImageUrl(map2Info)" class="slot-thumb" @error="onThumbError($event, 2)" />
                <div class="slot-info">
                  <p class="slot-title">{{ map2Info.title }}</p>
                  <div class="slot-tags">
                    <el-tag v-if="map2Info.historical_period_name" size="small" type="info">
                      {{ map2Info.historical_period_name }}
                    </el-tag>
                    <el-tag v-if="map2Info.map_type_name" size="small">
                      {{ map2Info.map_type_name }}
                    </el-tag>
                  </div>
                </div>
                <el-button size="small" type="primary" link>更换</el-button>
              </template>
              <template v-else>
                <div class="slot-placeholder">
                  <el-icon :size="20"><Plus /></el-icon>
                  <span>选择地图2</span>
                </div>
              </template>
            </div>
          </div>

          <div class="compare-controls">
            <el-radio-group v-model="compareMode" @change="handleModeChange">
              <el-radio-button :value="'side'">并排对比</el-radio-button>
              <el-radio-button :value="'overlay'">叠加对比</el-radio-button>
              <el-radio-button :value="'swipe'">滑动对比</el-radio-button>
            </el-radio-group>
          </div>
        </div>
      </el-header>

      <el-main>
        <div v-loading="loading" class="maps-container">
          <!-- 并排对比模式 -->
          <template v-if="compareMode === 'side'">
            <div class="map-wrapper">
              <div :id="'map1'" class="map"></div>
            </div>
            <div class="map-wrapper">
              <div :id="'map2'" class="map"></div>
            </div>
          </template>

          <!-- 叠加对比模式 -->
          <template v-else-if="compareMode === 'overlay'">
            <div class="map-wrapper full">
              <div :id="'map-overlay'" class="map"></div>
              <el-slider
                v-model="overlayOpacity"
                :min="0"
                :max="1"
                :step="0.1"
                class="opacity-slider"
                @input="updateOverlayOpacity"
              />
            </div>
          </template>

          <!-- 滑动对比模式 -->
          <template v-else-if="compareMode === 'swipe'">
            <div class="map-wrapper full">
              <div :id="'map-swipe'" class="map"></div>
              <div class="swipe-handle" ref="swipeHandle"></div>
            </div>
          </template>
        </div>
      </el-main>
    </el-container>

    <!-- 地图选择对话框 -->
    <MapSelectionDialog
      v-model="dialogVisible"
      :target-slot="selectingSlot"
      :current-map1-id="selectedMap1"
      :current-map2-id="selectedMap2"
      @map-selected="handleMapSelected"
    />
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted, onUnmounted, watch } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage } from 'element-plus'
import { Plus } from '@element-plus/icons-vue'
import { useMapStore } from '@/stores/map'
import { getMapOriginalUrl, getMapImageUrl } from '@/utils/imageUtils'
import MapSelectionDialog from '@/components/MapSelectionDialog.vue'
import type { MapListItem } from '@/types/map'
import L from 'leaflet'
import 'leaflet/dist/leaflet.css'

const route = useRoute()
const mapStore = useMapStore()
const loading = ref(false)

// 状态
const compareMode = ref('side')
const selectedMap1 = ref<number>()
const selectedMap2 = ref<number>()
const overlayOpacity = ref(0.5)

// 地图展示信息（用于槽位显示标题/缩略图）
const map1Info = ref<MapListItem | null>(null)
const map2Info = ref<MapListItem | null>(null)

// 对话框状态
const dialogVisible = ref(false)
const selectingSlot = ref<'map1' | 'map2'>('map1')

// 地图实例
let map1: L.Map | null = null
let map2: L.Map | null = null
let overlayMap: L.Map | null = null
let swipeMap: L.Map | null = null
let map1Layer: L.ImageOverlay | null = null
let map2Layer: L.ImageOverlay | null = null

// 事件监听器引用
let mouseMoveHandler: ((e: MouseEvent) => void) | null = null
let mouseUpHandler: (() => void) | null = null

// 打开选择对话框
const openSelection = (slot: 'map1' | 'map2') => {
  selectingSlot.value = slot
  dialogVisible.value = true
}

// 处理对话框选中地图
const handleMapSelected = (map: MapListItem, slot: 'map1' | 'map2') => {
  if (slot === 'map1') {
    selectedMap1.value = map.id
    map1Info.value = map
  } else {
    selectedMap2.value = map.id
    map2Info.value = map
  }
  handleMapChange()
}

// 缩略图加载失败处理
const onThumbError = (e: Event, slot: number) => {
  const img = e.target as HTMLImageElement
  img.src = 'data:image/svg+xml,<svg xmlns="http://www.w3.org/2000/svg" width="60" height="60"><rect fill="%23f0f2f5" width="60" height="60"/><text x="50%" y="50%" text-anchor="middle" dy=".3em" fill="%23c0c4cc" font-size="12">无图</text></svg>'
}

// 从路由参数获取初始地图选择
onMounted(async () => {
  const { map1: map1Id, map2: map2Id } = route.query
  if (map1Id) selectedMap1.value = Number(map1Id)
  if (map2Id) selectedMap2.value = Number(map2Id)

  // 如果 URL 带有地图 ID，获取信息并初始化对比
  if (selectedMap1.value || selectedMap2.value) {
    const promises: Promise<any>[] = []
    if (selectedMap1.value) {
      promises.push(
        mapStore.fetchMapDetail(selectedMap1.value).then(detail => {
          map1Info.value = mapDetailToListItem(detail)
        })
      )
    }
    if (selectedMap2.value) {
      promises.push(
        mapStore.fetchMapDetail(selectedMap2.value).then(detail => {
          map2Info.value = mapDetailToListItem(detail)
        })
      )
    }
    await Promise.all(promises)

    if (selectedMap1.value && selectedMap2.value) {
      await initializeMaps()
    }
  }
})

// 将 MapDetail 转为 MapListItem 格式（用于槽位展示）
const mapDetailToListItem = (detail: any): MapListItem => ({
  id: detail.id,
  title: detail.title,
  subtitle: detail.subtitle,
  thumbnail_url: detail.thumbnail_url,
  map_file_url: detail.map_file_url,
  historical_period_name: detail.historical_period?.name || '',
  map_type_name: detail.map_type?.name || '',
  cartographer_name: detail.cartographer?.name || '',
  view_count: detail.view_count || 0,
  average_rating: detail.average_rating || 0,
  created_at: detail.created_at || ''
})

// 清理地图实例和事件监听器
onUnmounted(() => {
  cleanupMaps()
  cleanupEventListeners()
})

// 清理事件监听器
const cleanupEventListeners = () => {
  if (mouseMoveHandler) {
    document.removeEventListener('mousemove', mouseMoveHandler)
    mouseMoveHandler = null
  }
  if (mouseUpHandler) {
    document.removeEventListener('mouseup', mouseUpHandler)
    mouseUpHandler = null
  }
}

// 清理地图实例的函数
const cleanupMaps = () => {
  if (map1) map1.remove()
  if (map2) map2.remove()
  if (overlayMap) overlayMap.remove()
  if (swipeMap) swipeMap.remove()

  map1 = null
  map2 = null
  overlayMap = null
  swipeMap = null
  map1Layer = null
  map2Layer = null
}

// 监听对比模式变化
watch(compareMode, async () => {
  if (selectedMap1.value && selectedMap2.value) {
    await initializeMaps()
  }
})

// 创建基础地图配置
const createBaseMapOptions = () => ({
  center: [20, 0],
  zoom: 2,
  maxZoom: 8,
  minZoom: 2,
  zoomControl: true,
  attributionControl: false,
  zoomDelta: 0.5,
  zoomSnap: 0.5,
  worldCopyJump: true,
  maxBoundsViscosity: 1.0
})

// 添加基础图层
const addBaseLayer = (map: L.Map) => {
  L.tileLayer('https://{s}.basemaps.cartocdn.com/rastertiles/voyager/{z}/{x}/{y}{r}.png', {
    maxZoom: 8,
    opacity: 0.3,
    subdomains: 'abcd'
  }).addTo(map)
}

// 获取地图边界
const getMapBounds = () => {
  return [[-65, -180], [85, 180]]
}

// 初始化地图
const initializeMaps = async () => {
  if (!selectedMap1.value || !selectedMap2.value) return

  loading.value = true
  try {
    const [map1Data, map2Data] = await Promise.all([
      mapStore.fetchMapDetail(selectedMap1.value),
      mapStore.fetchMapDetail(selectedMap2.value)
    ])

    if (!map1Data || !map2Data) {
      ElMessage.error('无法加载地图信息')
      return
    }

    const map1Url = getMapOriginalUrl(map1Data)
    const map2Url = getMapOriginalUrl(map2Data)

    if (!map1Url || !map2Url) {
      ElMessage.error('无法加载地图文件')
      return
    }

    // 清理现有地图实例和事件监听器
    cleanupMaps()
    cleanupEventListeners()

    // 根据模式初始化地图
    switch (compareMode.value) {
      case 'side':
        await initializeSideBySide(map1Data, map2Data, map1Url, map2Url)
        break
      case 'overlay':
        await initializeOverlay(map1Data, map2Data, map1Url, map2Url)
        break
      case 'swipe':
        await initializeSwipe(map1Data, map2Data, map1Url, map2Url)
        break
    }
  } catch (error) {
    console.error('Failed to initialize maps:', error)
    ElMessage.error('初始化地图失败')
  } finally {
    loading.value = false
  }
}

// 初始化并排对比
const initializeSideBySide = async (map1Data: any, map2Data: any, map1Url: string, map2Url: string) => {
  await new Promise(resolve => setTimeout(resolve, 0))

  map1 = L.map('map1', createBaseMapOptions())
  addBaseLayer(map1)

  map2 = L.map('map2', createBaseMapOptions())
  addBaseLayer(map2)

  const bounds = getMapBounds()

  map1Layer = L.imageOverlay(map1Url, bounds, {
    opacity: 0.9,
    interactive: true
  }).addTo(map1)

  map2Layer = L.imageOverlay(map2Url, bounds, {
    opacity: 0.9,
    interactive: true
  }).addTo(map2)

  const syncMaps = (sourceMap: L.Map, targetMap: L.Map) => {
    if (!sourceMap || !targetMap) return
    const center = sourceMap.getCenter()
    const zoom = sourceMap.getZoom()
    targetMap.setView(center, zoom, { animate: false })
  }

  if (map1 && map2) {
    map1.on('move', () => syncMaps(map1!, map2!))
    map1.on('zoom', () => syncMaps(map1!, map2!))
    map2.on('move', () => syncMaps(map2!, map1!))
    map2.on('zoom', () => syncMaps(map2!, map1!))
  }
}

// 初始化叠加对比
const initializeOverlay = async (map1Data: any, map2Data: any, map1Url: string, map2Url: string) => {
  await new Promise(resolve => setTimeout(resolve, 0))

  overlayMap = L.map('map-overlay', createBaseMapOptions())
  addBaseLayer(overlayMap)

  const bounds = getMapBounds()

  L.imageOverlay(map1Url, bounds, {
    opacity: 0.9,
    interactive: true
  }).addTo(overlayMap)

  map2Layer = L.imageOverlay(map2Url, bounds, {
    opacity: overlayOpacity.value * 0.9,
    interactive: true
  }).addTo(overlayMap)
}

// 初始化滑动对比
const initializeSwipe = async (map1Data: any, map2Data: any, map1Url: string, map2Url: string) => {
  await new Promise(resolve => setTimeout(resolve, 0))

  swipeMap = L.map('map-swipe', createBaseMapOptions())
  addBaseLayer(swipeMap)

  const bounds = getMapBounds()

  L.imageOverlay(map1Url, bounds, {
    opacity: 0.9,
    interactive: true
  }).addTo(swipeMap)

  map2Layer = L.imageOverlay(map2Url, bounds, {
    opacity: 0.9,
    interactive: true
  }).addTo(swipeMap)

  const handle = document.querySelector('.swipe-handle') as HTMLElement
  if (handle && map2Layer) {
    let isDown = false
    let startX: number

    const updateClipPath = (percentage: number) => {
      if (!handle || !map2Layer) return
      handle.style.left = `${percentage}%`
      const element = map2Layer.getElement()
      if (element) {
        element.style.clipPath = `polygon(0 0, ${percentage}% 0, ${percentage}% 100%, 0 100%)`
      }
    }

    handle.addEventListener('mousedown', (e) => {
      isDown = true
      startX = e.pageX - handle.offsetLeft
    })

    mouseMoveHandler = (e) => {
      if (!isDown) return
      e.preventDefault()
      const x = e.pageX - startX
      const containerWidth = handle.parentElement?.offsetWidth || 0
      const percentage = Math.max(0, Math.min(100, (x / containerWidth) * 100))
      updateClipPath(percentage)
    }

    mouseUpHandler = () => {
      isDown = false
    }

    document.addEventListener('mousemove', mouseMoveHandler)
    document.addEventListener('mouseup', mouseUpHandler)

    // 初始化滑动位置
    updateClipPath(50)
  }
}

// 更新叠加模式的透明度
const updateOverlayOpacity = () => {
  if (map2Layer) {
    map2Layer.setOpacity(overlayOpacity.value * 0.9)
  }
}

// 处理地图选择变化
const handleMapChange = () => {
  if (selectedMap1.value && selectedMap2.value) {
    if (selectedMap1.value === selectedMap2.value) {
      ElMessage.warning('请选择不同的地图进行对比')
      return
    }
    initializeMaps()
  }
}

// 处理对比模式变化
const handleModeChange = () => {
  if (selectedMap1.value && selectedMap2.value) {
    initializeMaps()
  }
}
</script>

<style scoped>
.compare-view {
  height: 100vh;
  background-color: #f5f7fa;
}

.el-container {
  height: 100%;
}

.el-main {
  height: calc(100% - 180px);
  padding: 0;
}

.header-content {
  padding: 20px;
  background-color: #fff;
  border-bottom: 1px solid #dcdfe6;
}

.header-content h2 {
  margin: 0 0 16px;
  font-size: 24px;
  color: #303133;
}

.map-selectors {
  display: flex;
  align-items: center;
  gap: 16px;
  margin-bottom: 16px;
}

/* 地图选择槽位 */
.map-slot {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 8px 14px;
  border: 2px dashed #dcdfe6;
  border-radius: 8px;
  cursor: pointer;
  transition: all 0.2s;
  min-height: 56px;
  flex: 1;
  max-width: 400px;
}
.map-slot:hover {
  border-color: #409eff;
  background: #f5f9ff;
}

.slot-thumb {
  width: 44px;
  height: 44px;
  border-radius: 4px;
  object-fit: cover;
  flex-shrink: 0;
  background: #f0f2f5;
}

.slot-info {
  flex: 1;
  min-width: 0;
}
.slot-title {
  font-size: 13px;
  color: #303133;
  margin: 0 0 2px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.slot-tags {
  display: flex;
  gap: 4px;
}

.slot-placeholder {
  display: flex;
  align-items: center;
  gap: 6px;
  color: #909399;
  font-size: 13px;
  width: 100%;
  justify-content: center;
}

.vs-divider {
  font-size: 16px;
  font-weight: bold;
  color: #c0c4cc;
  flex-shrink: 0;
}

.compare-controls {
  display: flex;
  justify-content: center;
}

.maps-container {
  height: 100%;
  display: flex;
  gap: 20px;
  padding: 20px;
  box-sizing: border-box;
}

.map-wrapper {
  flex: 1;
  height: 100%;
  background: #fff;
  border-radius: 8px;
  overflow: hidden;
  box-shadow: 0 2px 12px 0 rgba(0, 0, 0, 0.1);
  position: relative;
}

.map-wrapper.full {
  width: 100%;
}

.map {
  width: 100%;
  height: 100%;
  background-color: #fff;
}

.opacity-slider {
  position: absolute;
  top: 20px;
  right: 20px;
  width: 200px;
  background: #fff;
  padding: 10px;
  border-radius: 4px;
  box-shadow: 0 2px 12px 0 rgba(0, 0, 0, 0.1);
  z-index: 1000;
}

.swipe-handle {
  position: absolute;
  top: 0;
  left: 50%;
  width: 4px;
  height: 100%;
  background-color: #409eff;
  cursor: ew-resize;
  z-index: 1000;
}

.swipe-handle::before,
.swipe-handle::after {
  content: '';
  position: absolute;
  left: 50%;
  width: 40px;
  height: 40px;
  background-color: #409eff;
  border-radius: 50%;
  transform: translateX(-50%);
}

.swipe-handle::before {
  top: 20px;
}

.swipe-handle::after {
  bottom: 20px;
}

@media (max-width: 768px) {
  .maps-container {
    flex-direction: column;
  }

  .map-wrapper {
    height: 50vh;
  }

  .map-selectors {
    flex-direction: column;
  }

  .map-slot {
    max-width: none;
  }
}
</style>
