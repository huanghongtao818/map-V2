<template>
  <div class="compare-view">
    <!-- 顶栏 -->
    <header class="compare-header">
      <div class="map-selectors">
        <!-- 地图1槽位 -->
        <div class="map-slot" @click="openSelection('map1')">
          <template v-if="map1Info">
            <img :src="getMapImageUrl(map1Info)" class="slot-thumb" @error="onThumbError" />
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

        <!-- 地图2槽位 -->
        <div class="map-slot" @click="openSelection('map2')">
          <template v-if="map2Info">
            <img :src="getMapImageUrl(map2Info)" class="slot-thumb" @error="onThumbError" />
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
        <el-radio-group v-model="compareMode">
          <el-radio-button value="side">并排对比</el-radio-button>
          <el-radio-button value="overlay">叠加对比</el-radio-button>
          <el-radio-button value="swipe">滑动对比</el-radio-button>
        </el-radio-group>
      </div>
    </header>

    <!-- 对比主体 -->
    <main class="compare-main">
      <div v-if="!map1Info || !map2Info" class="empty-hint">
        <el-empty description="请选择两张地图进行对比" />
      </div>

      <template v-else>
        <!-- 并排对比 -->
        <div v-if="compareMode === 'side'" class="side-by-side">
          <div class="image-panel" ref="panel1Ref">
            <div
              class="image-wrapper"
              @wheel.prevent="onWheel($event, 'panel1')"
              @mousedown="onDragStart($event, 'panel1')"
              @dblclick="resetView('panel1')"
            >
              <img
                :src="map1Url"
                class="compare-image"
                :style="panel1Style"
                @load="onImageLoad($event, 'panel1')"
                draggable="false"
              />
            </div>
            <div class="panel-label">{{ map1Info.title }}</div>
          </div>
          <div class="image-panel" ref="panel2Ref">
            <div
              class="image-wrapper"
              @wheel.prevent="onWheel($event, 'panel2')"
              @mousedown="onDragStart($event, 'panel2')"
              @dblclick="resetView('panel2')"
            >
              <img
                :src="map2Url"
                class="compare-image"
                :style="panel2Style"
                @load="onImageLoad($event, 'panel2')"
                draggable="false"
              />
            </div>
            <div class="panel-label">{{ map2Info.title }}</div>
          </div>
        </div>

        <!-- 叠加对比 -->
        <div v-else-if="compareMode === 'overlay'" class="overlay-mode">
          <div class="overlay-container">
            <img :src="map1Url" class="overlay-image base-image" draggable="false" />
            <img
              :src="map2Url"
              class="overlay-image top-image"
              :style="{ opacity: overlayOpacity / 100 }"
              draggable="false"
            />
          </div>
          <div class="overlay-controls">
            <span class="control-label">{{ map1Info.title }}</span>
            <el-slider v-model="overlayOpacity" :min="0" :max="100" :step="1" class="opacity-slider" />
            <span class="control-label">{{ map2Info.title }}</span>
          </div>
        </div>

        <!-- 滑动对比 -->
        <div v-else-if="compareMode === 'swipe'" class="swipe-mode">
          <div class="swipe-container" ref="swipeContainerRef">
            <img :src="map1Url" class="swipe-image base-image" draggable="false" />
            <img
              :src="map2Url"
              class="swipe-image top-image"
              :style="{ clipPath: `inset(0 ${100 - swipePosition}% 0 0)` }"
              draggable="false"
            />
            <div
              class="swipe-handle"
              :style="{ left: swipePosition + '%' }"
              @mousedown="onSwipeStart"
            >
              <div class="swipe-line" />
              <div class="swipe-knob">
                <el-icon><DArrowLeft /><DArrowRight /></el-icon>
              </div>
            </div>
            <div class="swipe-label left-label">{{ map1Info.title }}</div>
            <div class="swipe-label right-label">{{ map2Info.title }}</div>
          </div>
        </div>
      </template>
    </main>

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
import { ref, reactive, onMounted, computed, watch } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage } from 'element-plus'
import { Plus, DArrowLeft, DArrowRight } from '@element-plus/icons-vue'
import { useMapStore } from '@/stores/map'
import { getMapOriginalUrl, getMapImageUrl } from '@/utils/imageUtils'
import MapSelectionDialog from '@/components/MapSelectionDialog.vue'
import type { MapListItem } from '@/types/map'

const route = useRoute()
const mapStore = useMapStore()

// 选中状态
const selectedMap1 = ref<number>()
const selectedMap2 = ref<number>()
const map1Info = ref<MapListItem | null>(null)
const map2Info = ref<MapListItem | null>(null)

// 对比模式
const compareMode = ref('side')

// 叠加模式透明度
const overlayOpacity = ref(50)

// 滑动模式位置
const swipePosition = ref(50)

// 对话框状态
const dialogVisible = ref(false)
const selectingSlot = ref<'map1' | 'map2'>('map1')

// 并排模式 - 每个面板的视图状态
const panel1Ref = ref<HTMLElement>()
const panel2Ref = ref<HTMLElement>()
const swipeContainerRef = ref<HTMLElement>()

interface PanelState {
  zoom: number
  panX: number
  panY: number
  naturalWidth: number
  naturalHeight: number
  isDragging: boolean
  dragStartX: number
  dragStartY: number
  panStartX: number
  panStartY: number
}

const panel1 = reactive<PanelState>(createDefaultPanel())
const panel2 = reactive<PanelState>(createDefaultPanel())

function createDefaultPanel(): PanelState {
  return {
    zoom: 1,
    panX: 0,
    panY: 0,
    naturalWidth: 0,
    naturalHeight: 0,
    isDragging: false,
    dragStartX: 0,
    dragStartY: 0,
    panStartX: 0,
    panStartY: 0,
  }
}

const panel1Style = computed(() => ({
  transform: `translate(${panel1.panX}px, ${panel1.panY}px) scale(${panel1.zoom})`,
  transformOrigin: 'center center',
  transition: panel1.isDragging ? 'none' : 'transform 0.15s ease-out',
}))

const panel2Style = computed(() => ({
  transform: `translate(${panel2.panX}px, ${panel2.panY}px) scale(${panel2.zoom})`,
  transformOrigin: 'center center',
  transition: panel2.isDragging ? 'none' : 'transform 0.15s ease-out',
}))

// 图片 URL
const map1Url = computed(() => map1Info.value ? getMapOriginalUrl(map1Info.value) : '')
const map2Url = computed(() => map2Info.value ? getMapOriginalUrl(map2Info.value) : '')

// 从路由参数初始化
onMounted(async () => {
  const { map1: map1Id, map2: map2Id } = route.query
  if (map1Id) selectedMap1.value = Number(map1Id)
  if (map2Id) selectedMap2.value = Number(map2Id)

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
  }
})

// 将 MapDetail 转为 MapListItem 格式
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
  created_at: detail.created_at || '',
})

// 缩略图加载失败
const onThumbError = (e: Event) => {
  const img = e.target as HTMLImageElement
  img.src = 'data:image/svg+xml,<svg xmlns="http://www.w3.org/2000/svg" width="60" height="60"><rect fill="%23f0f2f5" width="60" height="60"/><text x="50%" y="50%" text-anchor="middle" dy=".3em" fill="%23c0c4cc" font-size="12">无图</text></svg>'
}

// 打开选择对话框
const openSelection = (slot: 'map1' | 'map2') => {
  selectingSlot.value = slot
  dialogVisible.value = true
}

// 处理对话框选中
const handleMapSelected = (map: MapListItem, slot: 'map1' | 'map2') => {
  if (slot === 'map1') {
    if (selectedMap2.value === map.id) {
      ElMessage.warning('请选择不同的地图进行对比')
      return
    }
    selectedMap1.value = map.id
    map1Info.value = map
  } else {
    if (selectedMap1.value === map.id) {
      ElMessage.warning('请选择不同的地图进行对比')
      return
    }
    selectedMap2.value = map.id
    map2Info.value = map
  }
}

// === 并排模式：缩放 / 平移 / 重置 ===

const onImageLoad = (_e: Event, panel: 'panel1' | 'panel2') => {
  const img = _e.target as HTMLImageElement
  const state = panel === 'panel1' ? panel1 : panel2
  state.naturalWidth = img.naturalWidth
  state.naturalHeight = img.naturalHeight

  // 自适应缩放：让图片 fit 容器
  const wrapper = panel === 'panel1' ? panel1Ref.value : panel2Ref.value
  if (wrapper) {
    const rect = wrapper.getBoundingClientRect()
    const scaleX = rect.width / img.naturalWidth
    const scaleY = rect.height / img.naturalHeight
    state.zoom = Math.min(scaleX, scaleY, 1) // 不超过原始大小
    state.panX = 0
    state.panY = 0
  }
}

const onWheel = (e: WheelEvent, panel: 'panel1' | 'panel2') => {
  const state = panel === 'panel1' ? panel1 : panel2
  const delta = e.deltaY > 0 ? 0.9 : 1.1
  const newZoom = Math.max(0.1, Math.min(10, state.zoom * delta))

  // 以鼠标位置为中心缩放
  const wrapper = panel === 'panel1' ? panel1Ref.value : panel2Ref.value
  if (wrapper) {
    const rect = wrapper.getBoundingClientRect()
    const mouseX = e.clientX - rect.left - rect.width / 2
    const mouseY = e.clientY - rect.top - rect.height / 2

    const ratio = newZoom / state.zoom
    state.panX = mouseX - ratio * (mouseX - state.panX)
    state.panY = mouseY - ratio * (mouseY - state.panY)
  }

  state.zoom = newZoom
}

const onDragStart = (e: MouseEvent, panel: 'panel1' | 'panel2') => {
  const state = panel === 'panel1' ? panel1 : panel2
  state.isDragging = true
  state.dragStartX = e.clientX
  state.dragStartY = e.clientY
  state.panStartX = state.panX
  state.panStartY = state.panY

  const onMove = (ev: MouseEvent) => {
    if (!state.isDragging) return
    state.panX = state.panStartX + (ev.clientX - state.dragStartX)
    state.panY = state.panStartY + (ev.clientY - state.dragStartY)
  }

  const onUp = () => {
    state.isDragging = false
    document.removeEventListener('mousemove', onMove)
    document.removeEventListener('mouseup', onUp)
  }

  document.addEventListener('mousemove', onMove)
  document.addEventListener('mouseup', onUp)
}

const resetView = (panel: 'panel1' | 'panel2') => {
  const state = panel === 'panel1' ? panel1 : panel2
  state.zoom = 1
  state.panX = 0
  state.panY = 0
}

// 切换模式时重置视图
watch(compareMode, () => {
  Object.assign(panel1, createDefaultPanel())
  Object.assign(panel2, createDefaultPanel())
  overlayOpacity.value = 50
  swipePosition.value = 50
})

// === 滑动模式：拖拽分割线 ===

const onSwipeStart = (e: MouseEvent) => {
  e.preventDefault()

  const onMove = (ev: MouseEvent) => {
    const container = swipeContainerRef.value
    if (!container) return
    const rect = container.getBoundingClientRect()
    const x = ev.clientX - rect.left
    const percent = Math.max(0, Math.min(100, (x / rect.width) * 100))
    swipePosition.value = percent
  }

  const onUp = () => {
    document.removeEventListener('mousemove', onMove)
    document.removeEventListener('mouseup', onUp)
  }

  document.addEventListener('mousemove', onMove)
  document.addEventListener('mouseup', onUp)
}
</script>

<style scoped>
.compare-view {
  height: 100vh;
  display: flex;
  flex-direction: column;
  background-color: #f5f7fa;
}

/* === 顶栏 === */
.compare-header {
  background: #fff;
  border-bottom: 1px solid #dcdfe6;
  padding: 16px 20px;
  flex-shrink: 0;
}

.map-selectors {
  display: flex;
  align-items: center;
  gap: 16px;
  margin-bottom: 12px;
}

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

/* === 对比主体 === */
.compare-main {
  flex: 1;
  overflow: hidden;
  position: relative;
}

.empty-hint {
  display: flex;
  align-items: center;
  justify-content: center;
  height: 100%;
}

/* === 并排对比 === */
.side-by-side {
  display: flex;
  height: 100%;
  gap: 2px;
  background: #e4e7ed;
}

.image-panel {
  flex: 1;
  display: flex;
  flex-direction: column;
  background: #fff;
  position: relative;
  overflow: hidden;
}

.image-wrapper {
  flex: 1;
  display: flex;
  align-items: center;
  justify-content: center;
  overflow: hidden;
  cursor: grab;
  user-select: none;
}

.image-wrapper:active {
  cursor: grabbing;
}

.compare-image {
  max-width: 100%;
  max-height: 100%;
  object-fit: contain;
  pointer-events: none;
}

.panel-label {
  padding: 6px 12px;
  background: rgba(0, 0, 0, 0.65);
  color: #fff;
  font-size: 12px;
  text-align: center;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  flex-shrink: 0;
}

/* === 叠加对比 === */
.overlay-mode {
  height: 100%;
  display: flex;
  flex-direction: column;
  padding: 16px;
  box-sizing: border-box;
}

.overlay-container {
  flex: 1;
  position: relative;
  background: #fff;
  border-radius: 8px;
  overflow: hidden;
  display: flex;
  align-items: center;
  justify-content: center;
}

.overlay-image {
  position: absolute;
  max-width: 100%;
  max-height: 100%;
  object-fit: contain;
}

.top-image {
  z-index: 1;
}

.overlay-controls {
  display: flex;
  align-items: center;
  gap: 16px;
  padding: 12px 20px;
  background: #fff;
  border-radius: 8px;
  margin-top: 12px;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.08);
}

.control-label {
  font-size: 13px;
  color: #606266;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  max-width: 200px;
}

.opacity-slider {
  flex: 1;
}

/* === 滑动对比 === */
.swipe-mode {
  height: 100%;
  padding: 16px;
  box-sizing: border-box;
}

.swipe-container {
  position: relative;
  width: 100%;
  height: 100%;
  background: #fff;
  border-radius: 8px;
  overflow: hidden;
  display: flex;
  align-items: center;
  justify-content: center;
}

.swipe-image {
  position: absolute;
  max-width: 100%;
  max-height: 100%;
  object-fit: contain;
}

.top-image {
  z-index: 1;
}

.swipe-handle {
  position: absolute;
  top: 0;
  height: 100%;
  z-index: 10;
  cursor: ew-resize;
  transform: translateX(-50%);
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
}

.swipe-line {
  position: absolute;
  top: 0;
  left: 50%;
  width: 2px;
  height: 100%;
  background: #409eff;
  transform: translateX(-50%);
}

.swipe-knob {
  position: relative;
  z-index: 1;
  width: 36px;
  height: 36px;
  background: #409eff;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  color: #fff;
  font-size: 14px;
  box-shadow: 0 2px 8px rgba(64, 158, 255, 0.4);
}

.swipe-knob .el-icon {
  font-size: 12px;
}

.swipe-label {
  position: absolute;
  bottom: 12px;
  padding: 4px 10px;
  background: rgba(0, 0, 0, 0.6);
  color: #fff;
  font-size: 12px;
  border-radius: 4px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  max-width: 45%;
  z-index: 2;
}

.left-label {
  left: 12px;
}

.right-label {
  right: 12px;
}

/* === 响应式 === */
@media (max-width: 768px) {
  .map-selectors {
    flex-direction: column;
  }

  .map-slot {
    max-width: none;
  }

  .side-by-side {
    flex-direction: column;
  }
}
</style>
