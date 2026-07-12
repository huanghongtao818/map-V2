<template>
  <transition name="fade">
    <div v-if="visible" class="fullscreen-viewer" @wheel.prevent="onWheel">
      <!-- 顶部工具栏 -->
      <div class="viewer-toolbar">
        <el-button-group>
          <el-button :icon="ZoomIn" @click="zoomIn" :disabled="zoomLevel >= 10" type="primary" plain>放大</el-button>
          <el-button @click="resetZoom" type="primary" plain>{{ Math.round(zoomLevel * 100) }}%</el-button>
          <el-button :icon="ZoomOut" @click="zoomOut" :disabled="zoomLevel <= 0.2" type="primary" plain>缩小</el-button>
        </el-button-group>
        <el-button :icon="RefreshRight" @click="resetZoom" type="primary" plain>重置</el-button>
        <el-button-group style="margin-left: 10px;">
          <el-button @click="rotateLeft" type="primary" plain>左旋90°</el-button>
          <el-button @click="rotateRight" type="primary" plain>右旋90°</el-button>
        </el-button-group>

        <!-- 翻页控制 -->
        <div class="page-nav">
          <el-button :icon="ArrowLeft" @click="prevPage" :disabled="currentPage <= 1" type="primary" plain size="small">上一页</el-button>
          <span class="page-text">第 {{ currentPage }} 页 / 共 {{ totalPages }} 页</span>
          <el-button @click="nextPage" :disabled="currentPage >= totalPages" type="primary" plain size="small">下一页<el-icon class="el-icon--right"><ArrowRight /></el-icon></el-button>
        </div>

        <el-button @click="close" type="danger" plain style="margin-left: auto;">关闭</el-button>
      </div>

      <!-- 图片画布 -->
      <div
        class="viewer-canvas"
        @mousedown.prevent="onMouseDown"
        @mousemove="onMouseMove"
        @mouseup="onMouseUp"
        @mouseleave="onMouseUp"
      >
        <!-- 加载中提示 -->
        <div v-if="imageLoading" class="image-loading">
          <el-icon class="is-loading" :size="32"><Loading /></el-icon>
          <span>图片加载中...</span>
        </div>
        <!-- 加载失败提示 -->
        <div v-if="imageError" class="image-loading">
          <span>图片加载失败</span>
        </div>
        <img
          v-show="!imageError"
          :src="currentImageUrl"
          @load="onImageLoaded"
          @error="onImageError"
          :style="imageStyle"
          class="viewer-img"
          draggable="false"
        />
      </div>
    </div>
  </transition>
</template>

<script setup lang="ts">
import { ref, computed, watch, onMounted, onUnmounted } from 'vue'
import { ZoomIn, ZoomOut, RefreshRight, ArrowLeft, ArrowRight, Loading } from '@element-plus/icons-vue'
import { ElMessage } from 'element-plus'
import { getMapPageImageUrl } from '@/utils/imageUtils'
import api from '@/api/index'
import type { MapImageItem } from '@/types/map'

const props = defineProps<{
  mapId: number
  images: MapImageItem[]
  initialPage: number
  visible: boolean
}>()

const emit = defineEmits<{
  (e: 'update:visible', val: boolean): void
  (e: 'page-change', pageNumber: number): void
}>()

// 状态
const currentPage = ref(1)
const imageLoading = ref(false)
const imageError = ref(false)

// 缩放/平移/旋转
const zoomLevel = ref(1)
const panX = ref(0)
const panY = ref(0)
const rotation = ref(0)
const isDragging = ref(false)
const dragStartX = ref(0)
const dragStartY = ref(0)
const panStartX = ref(0)
const panStartY = ref(0)

const totalPages = computed(() => props.images.length)

const currentImageUrl = computed(() => {
  const img = props.images.find(i => i.page_number === currentPage.value)
  return img ? getMapPageImageUrl(img) : ''
})

// 图片样式：用 CSS 控制，不依赖 JS 计算
const imageStyle = computed(() => {
  // 初始加载时用 object-fit: contain 的自然尺寸
  const scale = zoomLevel.value
  return {
    transform: `translate(${panX.value}px, ${panY.value}px) scale(${scale}) rotate(${rotation.value}deg)`,
  }
})

// 当前页图片数据
const currentImageData = computed(() =>
  props.images.find(i => i.page_number === currentPage.value)
)

// 图片操作
const zoomIn = () => {
  if (zoomLevel.value < 10) zoomLevel.value = Math.min(10, zoomLevel.value + 0.3)
}
const zoomOut = () => {
  if (zoomLevel.value > 0.2) zoomLevel.value = Math.max(0.2, zoomLevel.value - 0.3)
}
const resetZoom = () => {
  zoomLevel.value = 1
  panX.value = 0
  panY.value = 0
  // 重置时不改 rotation，只重置缩放平移
}
const rotateLeft = async () => {
  rotation.value = ((rotation.value - 90) % 360 + 360) % 360
  await saveRotation()
}
const rotateRight = async () => {
  rotation.value = ((rotation.value + 90) % 360 + 360) % 360
  await saveRotation()
}

// 保存旋转角度到后端
const saving = ref(false)
const saveRotation = async () => {
  if (!currentImageData.value || saving.value) return
  saving.value = true
  try {
    await api.post(
      `/api/maps/${props.mapId}/images/${currentPage.value}/rotate/`,
      { rotation: rotation.value }
    )
    const res = await api.post(
      `/api/maps/${props.mapId}/images/${currentPage.value}/rotate/`,
      { rotation: rotation.value }
    )
    // 保存成功，同步本地数据
    if (res?.success && currentImageData.value) {
      currentImageData.value.rotation = rotation.value
    }
  } catch (err: any) {
    // 保存失败（如 migration 未执行），旋转仍然生效但不持久
    console.warn('旋转保存失败（本次旋转仅临时生效）:', err?.response?.data?.error || err)
  } finally {
    saving.value = false
  }
}

const onWheel = (e: WheelEvent) => {
  const delta = e.deltaY > 0 ? -0.15 : 0.15
  const newZoom = Math.min(10, Math.max(0.2, zoomLevel.value + delta))
  panX.value = panX.value * (newZoom / zoomLevel.value)
  panY.value = panY.value * (newZoom / zoomLevel.value)
  zoomLevel.value = newZoom
}

const onMouseDown = (e: MouseEvent) => {
  isDragging.value = true
  dragStartX.value = e.clientX
  dragStartY.value = e.clientY
  panStartX.value = panX.value
  panStartY.value = panY.value
}
const onMouseMove = (e: MouseEvent) => {
  if (!isDragging.value) return
  panX.value = panStartX.value + (e.clientX - dragStartX.value)
  panY.value = panStartY.value + (e.clientY - dragStartY.value)
}
const onMouseUp = () => { isDragging.value = false }

// 图片加载事件
const onImageLoaded = () => {
  imageLoading.value = false
  imageError.value = false
}
const onImageError = () => {
  imageLoading.value = false
  imageError.value = true
  console.error('全屏查看：图片加载失败', currentImageUrl.value)
}

// 翻页
const prevPage = () => {
  if (currentPage.value > 1) {
    currentPage.value--
    imageLoading.value = true
    imageError.value = false
    zoomLevel.value = 1
    panX.value = 0
    panY.value = 0
    // 恢复该页已保存的旋转角度
    const img = props.images.find(i => i.page_number === currentPage.value)
    rotation.value = img?.rotation || 0
    emit('page-change', currentPage.value)
  }
}
const nextPage = () => {
  if (currentPage.value < totalPages.value) {
    currentPage.value++
    imageLoading.value = true
    imageError.value = false
    zoomLevel.value = 1
    panX.value = 0
    panY.value = 0
    // 恢复该页已保存的旋转角度
    const img = props.images.find(i => i.page_number === currentPage.value)
    rotation.value = img?.rotation || 0
    emit('page-change', currentPage.value)
  }
}

const close = () => {
  emit('update:visible', false)
}

// 打开时同步初始页码 + 恢复旋转
watch(() => props.visible, (val) => {
  if (val) {
    currentPage.value = props.initialPage
    imageLoading.value = true
    imageError.value = false
    zoomLevel.value = 1
    panX.value = 0
    panY.value = 0
    const img = props.images.find(i => i.page_number === props.initialPage)
    rotation.value = img?.rotation || 0
  }
})

// 键盘导航
const handleKeydown = (e: KeyboardEvent) => {
  if (!props.visible) return
  if (e.key === 'ArrowLeft') prevPage()
  else if (e.key === 'ArrowRight') nextPage()
  else if (e.key === 'Escape') close()
}

onMounted(() => window.addEventListener('keydown', handleKeydown))
onUnmounted(() => window.removeEventListener('keydown', handleKeydown))
</script>

<style scoped>
.fullscreen-viewer {
  position: fixed;
  inset: 0;
  z-index: 9999;
  background: rgba(0, 0, 0, 0.92);
  display: flex;
  flex-direction: column;
}

.viewer-toolbar {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 12px 20px;
  background: rgba(0, 0, 0, 0.6);
  flex-shrink: 0;
}

.page-nav {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-left: 16px;
}

.page-text {
  color: #fff;
  font-size: 14px;
  white-space: nowrap;
}

.viewer-canvas {
  flex: 1;
  overflow: hidden;
  cursor: grab;
  position: relative;
  display: flex;
  justify-content: center;
  align-items: center;
}

.viewer-canvas:active {
  cursor: grabbing;
}

.viewer-img {
  max-width: 100%;
  max-height: 100%;
  object-fit: contain;
  user-select: none;
  -webkit-user-drag: none;
  transition: transform 0.1s ease-out;
}

.image-loading {
  position: absolute;
  top: 50%;
  left: 50%;
  transform: translate(-50%, -50%);
  color: #fff;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 12px;
  font-size: 14px;
  opacity: 0.7;
  z-index: 1;
}

.fade-enter-active,
.fade-leave-active {
  transition: opacity 0.2s ease;
}

.fade-enter-from,
.fade-leave-to {
  opacity: 0;
}
</style>
