<template>
  <div class="compare-view">
    <el-container>
      <el-header height="auto">
        <div class="header-content">
          <h2>地图对比</h2>
          <div class="map-selectors">
            <div class="map-selector">
              <span>地图1：</span>
              <el-select
                v-model="selectedMap1"
                placeholder="选择地图"
                @change="handleMapChange"
              >
                <el-option
                  v-for="map in mapStore.maps"
                  :key="map.id"
                  :label="map.title"
                  :value="map.id"
                />
              </el-select>
            </div>
            <div class="map-selector">
              <span>地图2：</span>
              <el-select
                v-model="selectedMap2"
                placeholder="选择地图"
                @change="handleMapChange"
              >
                <el-option
                  v-for="map in mapStore.maps"
                  :key="map.id"
                  :label="map.title"
                  :value="map.id"
                />
              </el-select>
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
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted, onUnmounted, watch } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage } from 'element-plus'
import { useMapStore } from '@/stores/map'
import { getMapOriginalUrl } from '@/utils/imageUtils'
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

// 从路由参数获取初始地图选择
onMounted(async () => {
  const { map1: map1Id, map2: map2Id } = route.query
  if (map1Id) selectedMap1.value = Number(map1Id)
  if (map2Id) selectedMap2.value = Number(map2Id)

  // 加载地图列表
  if (mapStore.maps.length === 0) {
    await mapStore.fetchMaps()
  }

  // 初始化地图
  if (selectedMap1.value && selectedMap2.value) {
    await initializeMaps()
  }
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
/* 保持原有样式不变 */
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
  margin: 0 0 20px;
  font-size: 24px;
  color: #303133;
}

.map-selectors {
  display: flex;
  gap: 20px;
  margin-bottom: 20px;
}

.map-selector {
  display: flex;
  align-items: center;
  gap: 10px;
}

.map-selector span {
  white-space: nowrap;
  color: #606266;
}

.map-selector .el-select {
  width: 240px;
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
}
</style>
