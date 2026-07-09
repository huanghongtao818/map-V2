<template>
  <div class="map-detail" v-loading="mapStore.loading">
    <template v-if="mapStore.currentMap">
      <div class="map-header">
        <h1>{{ mapStore.currentMap.title }}</h1>
        <p v-if="mapStore.currentMap.subtitle" class="subtitle">{{ mapStore.currentMap.subtitle }}</p>
        <!-- 多图标记 -->
        <el-tag v-if="isMultiImage" type="info" size="small" class="multi-tag">
          <el-icon><Picture /></el-icon>
          共 {{ mapStore.currentMap.image_count }} 张图片
        </el-tag>
        <div v-if="isAdmin" class="admin-actions">
          <el-button
            type="warning"
            size="small"
            plain
            @click="showAiDialog = true"
          >
            <el-icon><MagicStick /></el-icon>
            AI重新识别
          </el-button>
          <el-button
            type="danger"
            size="small"
            plain
            @click="handleDelete"
          >
            <el-icon><Delete /></el-icon>
            删除地图
          </el-button>
        </div>
        <div v-if="isMultiImage && isLoggedIn" class="puzzle-action">
          <el-button
            type="success"
            size="small"
            @click="$router.push(`/map/${mapId}/puzzle`)"
          >
            <el-icon><Grid /></el-icon>
            手动拼图
          </el-button>
        </div>
      </div>

      <div class="map-content">
        <div class="map-main">
          <!-- ====== 单图模式（原有逻辑） ====== -->
          <template v-if="!isMultiImage">
            <!-- 地图图片 -->
            <div class="map-image" @click="previewImage">
              <img
                :src="mapImageUrl"
                :alt="mapStore.currentMap.title"
                style="width: 100%; height: 100%; object-fit: contain; cursor: zoom-in;"
              />
            </div>

            <!-- 全屏图片预览（单图） -->
            <transition name="fade">
              <div v-if="showPreview" class="fullscreen-preview" @wheel.prevent="onWheel">
                <div class="preview-toolbar">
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
                  <el-button @click="showPreview = false" type="danger" plain style="margin-left: auto;">关闭</el-button>
                </div>
                <div
                  class="preview-canvas"
                  ref="previewCanvasRef"
                  @mousedown.prevent="onMouseDown"
                  @mousemove="onMouseMove"
                  @mouseup="onMouseUp"
                  @mouseleave="onMouseUp"
                >
                  <img
                    ref="previewImgRef"
                    :src="mapImageUrl"
                    @load="onImageLoad"
                    :style="{
                      width: imgFitWidth + 'px',
                      height: imgFitHeight + 'px',
                      left: '50%',
                      top: '50%',
                      transform: `translate(calc(-50% + ${panX}px), calc(-50% + ${panY}px)) scale(${zoomLevel}) rotate(${rotation}deg)`,
                    }"
                    class="preview-img"
                    draggable="false"
                  />
                </div>
              </div>
            </transition>
          </template>

          <!-- ====== 多图模式（画廊 + 全屏翻页） ====== -->
          <template v-else>
            <MultiImageGallery
              :map-id="mapId"
              :images="mapStore.currentMap.images"
              :map-title="mapStore.currentMap.title"
              @open-fullscreen="openFullscreenPage"
              @page-change="onViewingPageChange"
            />
            <FullscreenMultiImageViewer
              v-model:visible="showMultiPreview"
              :map-id="mapId"
              :images="mapStore.currentMap.images"
              :initial-page="fullscreenInitialPage"
              @page-change="onViewingPageChange"
            />
          </template>

          <!-- 地图描述 -->
          <div class="map-description">
            <h2>地图描述</h2>
            <p>{{ mapStore.currentMap.description }}</p>
          </div>

          <!-- 评论区 -->
          <div class="map-comments">
            <MapComments :map-id="mapId" />
          </div>
        </div>

        <div class="map-info">
          <!-- 基本信息 -->
          <el-card class="info-card">
            <template #header>
              <div class="card-header">
                <h3>基本信息</h3>
              </div>
            </template>
            <div class="info-list">
              <div class="info-item">
                <span class="label">历史时期：</span>
                <span class="value">{{ mapStore.currentMap.historical_period?.name }}</span>
              </div>
              <div class="info-item">
                <span class="label">地图类型：</span>
                <span class="value">{{ mapStore.currentMap.map_type?.name }}</span>
              </div>
              <div class="info-item">
                <span class="label">制图者：</span>
                <span class="value">{{ mapStore.currentMap.cartographer?.name }}</span>
              </div>
              <div class="info-item">
                <span class="label">语言：</span>
                <span class="value">{{ mapStore.currentMap.language?.name }}</span>
              </div>
              <div class="info-item">
                <span class="label">投影方式：</span>
                <span class="value">{{ mapStore.currentMap.projection?.name }}</span>
              </div>
              <div class="info-item">
                <span class="label">比例尺：</span>
                <span class="value">{{ mapStore.currentMap.scale_level?.name }}</span>
              </div>
            </div>
          </el-card>

          <!-- 制图信息 -->
          <el-card class="info-card">
            <template #header>
              <div class="card-header">
                <h3>制图信息</h3>
              </div>
            </template>
            <div class="info-list">
              <div class="info-item">
                <span class="label">出版商：</span>
                <span class="value">{{ mapStore.currentMap.publisher }}</span>
              </div>
              <div class="info-item">
                <span class="label">制图日期：</span>
                <span class="value">{{ formatDate(mapStore.currentMap.publication_date) }}</span>
              </div>
              <div class="info-item">
                <span class="label">版本：</span>
                <span class="value">{{ mapStore.currentMap.version }}</span>
              </div>
              <div class="info-item">
                <span class="label">版权信息：</span>
                <span class="value">{{ mapStore.currentMap.copyright_info }}</span>
              </div>
            </div>
          </el-card>

          <!-- 地理信息 -->
          <el-card class="info-card">
            <template #header>
              <div class="card-header">
                <h3>地理信息</h3>
              </div>
            </template>
            <div class="info-list">
              <div class="info-item">
                <span class="label">覆盖区域：</span>
                <span class="value">{{ mapStore.currentMap.coverage_area }}</span>
              </div>
              <div class="info-item">
                <span class="label">经纬度范围：</span>
                <span class="value">{{ mapStore.currentMap.coordinates }}</span>
              </div>
              <div class="info-item">
                <span class="label">比例尺：</span>
                <span class="value">{{ mapStore.currentMap.scale }}</span>
              </div>
            </div>
          </el-card>

          <!-- 技术信息 -->
          <el-card class="info-card">
            <template #header>
              <div class="card-header">
                <h3>技术信息</h3>
              </div>
            </template>
            <div class="info-list">
              <div class="info-item">
                <span class="label">文件格式：</span>
                <span class="value">{{ mapStore.currentMap.file_format }}</span>
              </div>
              <div class="info-item">
                <span class="label">分辨率：</span>
                <span class="value">{{ mapStore.currentMap.resolution }}</span>
              </div>
              <div class="info-item">
                <span class="label">文件大小：</span>
                <span class="value">{{ mapStore.currentMap.file_size }}</span>
              </div>
              <div class="info-item">
                <span class="label">颜色模式：</span>
                <span class="value">{{ mapStore.currentMap.color_mode === 'color' ? '彩色' : '黑白' }}</span>
              </div>
            </div>
          </el-card>

          <!-- 统计信息 -->
          <el-card class="info-card">
            <template #header>
              <div class="card-header">
                <h3>统计信息</h3>
              </div>
            </template>
            <div class="info-list">
              <div class="info-item">
                <span class="label">浏览次数：</span>
                <span class="value">{{ mapStore.currentMap.view_count }}</span>
              </div>
              <div class="info-item">
                <span class="label">下载次数：</span>
                <span class="value">{{ mapStore.currentMap.download_count }}</span>
              </div>
              <div class="info-item">
                <span class="label">平均评分：</span>
                <span class="value">{{ mapStore.currentMap.average_rating?.toFixed(1) }}</span>
              </div>
            </div>
          </el-card>
        </div>
      </div>
    </template>

    <el-empty v-else description="未找到地图信息" />

    <!-- AI讲解员 -->
    <AiChatPanel :map-id="mapId" :viewing-page="currentViewingPage" />

    <!-- AI重新识别对话框（管理员） -->
    <AiRevalidationDialog
      v-if="isAdmin"
      v-model:visible="showAiDialog"
      :map-id="mapId"
      :is-multi-image="isMultiImage"
      :image-count="mapStore.currentMap?.image_count || 0"
      :viewing-page="currentViewingPage"
      @applied="onAiApplied"
      @detached="onAiDetached"
    />
  </div>
</template>

<script setup lang="ts">
import { onMounted, computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Picture, ZoomIn, ZoomOut, RefreshRight, MagicStick, Delete, Grid } from '@element-plus/icons-vue'
import { useMapStore } from '@/stores/map'
import { useUserStore } from '@/stores/user'
import { ElMessage, ElMessageBox } from 'element-plus'
import { getMapOriginalUrl, isMultiImageMap } from '@/utils/imageUtils'
import MapComments from '@/components/MapComments.vue'
import AiChatPanel from '@/components/AiChatPanel.vue'
import AiRevalidationDialog from '@/components/AiRevalidationDialog.vue'
import MultiImageGallery from '@/components/MultiImageGallery.vue'
import FullscreenMultiImageViewer from '@/components/FullscreenMultiImageViewer.vue'

const route = useRoute()
const router = useRouter()
const mapStore = useMapStore()
const userStore = useUserStore()

const isAdmin = computed(() => userStore.isStaff)
const isLoggedIn = computed(() => userStore.isLoggedIn)
const showAiDialog = ref(false)

const mapId = Number(route.params.id)

// ====== 多图模式状态 ======
const isMultiImage = computed(() =>
  mapStore.currentMap ? isMultiImageMap(mapStore.currentMap) : false
)
const showMultiPreview = ref(false)
const fullscreenInitialPage = ref(1)
const currentViewingPage = ref(1)  // 共享：当前正在查看的页码

const openFullscreenPage = (pageNumber: number) => {
  fullscreenInitialPage.value = pageNumber
  showMultiPreview.value = true
}

// 画廊/全屏翻页时同步当前查看页码
const onViewingPageChange = (pageNumber: number) => {
  currentViewingPage.value = pageNumber
}

// ====== 单图模式状态（保留原有逻辑） ======
const showPreview = ref(false)
const zoomLevel = ref(1)
const panX = ref(0)
const panY = ref(0)
const isDragging = ref(false)
const dragStartX = ref(0)
const dragStartY = ref(0)
const panStartX = ref(0)
const panStartY = ref(0)
const previewCanvasRef = ref<HTMLElement | null>(null)
const previewImgRef = ref<HTMLImageElement | null>(null)
const imgFitWidth = ref(0)
const imgFitHeight = ref(0)
const rotation = ref(0)

const previewImage = () => {
  resetZoom()
  showPreview.value = true
}

const calcFitSize = () => {
  const img = previewImgRef.value
  const canvas = previewCanvasRef.value
  if (!img || !canvas) return
  const natW = img.naturalWidth
  const natH = img.naturalHeight
  if (!natW || !natH) return
  const cw = canvas.clientWidth
  const ch = canvas.clientHeight
  const ratio = Math.min(cw / natW, ch / natH)
  imgFitWidth.value = natW * ratio
  imgFitHeight.value = natH * ratio
}

const onImageLoad = () => {
  calcFitSize()
}

const resetZoom = () => {
  zoomLevel.value = 1
  panX.value = 0
  panY.value = 0
  rotation.value = 0
  setTimeout(calcFitSize, 50)
}

const rotateLeft = () => {
  rotation.value -= 90
}

const rotateRight = () => {
  rotation.value += 90
}

const zoomIn = () => {
  if (zoomLevel.value < 10) {
    zoomLevel.value = Math.min(10, zoomLevel.value + 0.3)
  }
}

const zoomOut = () => {
  if (zoomLevel.value > 0.2) {
    zoomLevel.value = Math.max(0.2, zoomLevel.value - 0.3)
  }
}

const onWheel = (e: WheelEvent) => {
  const delta = e.deltaY > 0 ? -0.15 : 0.15
  const newZoom = Math.min(10, Math.max(0.2, zoomLevel.value + delta))
  const rect = (e.currentTarget as HTMLElement).getBoundingClientRect()
  const mouseX = e.clientX - rect.left
  const mouseY = e.clientY - rect.top
  const scale = newZoom / zoomLevel.value
  panX.value = mouseX - scale * (mouseX - panX.value)
  panY.value = mouseY - scale * (mouseY - panY.value)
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

const onMouseUp = () => {
  isDragging.value = false
}

// 获取原图URL
const mapImageUrl = computed(() => {
  if (mapStore.currentMap) {
    return getMapOriginalUrl(mapStore.currentMap)
  }
  return ''
})

const formatDate = (date: string | undefined) => {
  if (!date) return ''
  return new Date(date).toLocaleDateString('zh-CN')
}

onMounted(async () => {
  await mapStore.fetchMapDetail(mapId)
})

async function onAiApplied() {
  showAiDialog.value = false
  await mapStore.fetchMapDetail(mapId)
}

async function onAiDetached(newMapId: number) {
  showAiDialog.value = false
  await mapStore.fetchMapDetail(mapId)
  // 跳转到新记录
  router.push(`/map/${newMapId}`)
}

async function handleDelete() {
  try {
    await ElMessageBox.confirm(
      `确定要删除地图「${mapStore.currentMap?.title}」吗？此操作不可恢复。`,
      '删除确认',
      { confirmButtonText: '删除', cancelButtonText: '取消', type: 'warning' }
    )
    await mapStore.deleteMap(mapId)
    ElMessage.success('地图已删除')
    router.push('/')
  } catch (e: any) {
    if (e !== 'cancel') {
      ElMessage.error(e?.response?.data?.error || '删除失败')
    }
  }
}
</script>

<style scoped>
.map-detail {
  padding: 20px;
  max-width: 1400px;
  margin: 0 auto;
}

.map-header {
  margin-bottom: 30px;
  text-align: center;
}

.map-header h1 {
  margin: 0;
  font-size: 28px;
  color: #303133;
}

.subtitle {
  margin: 10px 0 0;
  font-size: 16px;
  color: #909399;
}

.multi-tag {
  margin-top: 8px;
}

.admin-actions {
  margin-top: 10px;
  display: flex;
  justify-content: center;
  gap: 10px;
}

.puzzle-action {
  margin-top: 6px;
  display: flex;
  justify-content: center;
}

.map-content {
  display: grid;
  grid-template-columns: 1fr 350px;
  gap: 20px;
}

.map-main {
  display: flex;
  flex-direction: column;
  gap: 30px;
}

.map-image {
  width: 100%;
  max-height: 600px;
  border-radius: 8px;
  overflow: hidden;
  box-shadow: 0 2px 12px 0 rgba(0, 0, 0, 0.1);
}

.image-error {
  display: flex;
  flex-direction: column;
  justify-content: center;
  align-items: center;
  height: 400px;
  background-color: #f5f7fa;
  color: #909399;
}

.image-error .el-icon {
  font-size: 48px;
  margin-bottom: 10px;
}

/* 全屏图片预览 */
.fullscreen-preview {
  position: fixed;
  inset: 0;
  z-index: 9999;
  background: rgba(0, 0, 0, 0.92);
  display: flex;
  flex-direction: column;
}

.preview-toolbar {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 12px 20px;
  background: rgba(0, 0, 0, 0.6);
  flex-shrink: 0;
}

.preview-canvas {
  flex: 1;
  overflow: hidden;
  cursor: grab;
  position: relative;
}

.preview-canvas:active {
  cursor: grabbing;
}

.preview-img {
  position: absolute;
  max-width: none;
  max-height: none;
  transition: transform 0.1s ease-out;
  user-select: none;
  -webkit-user-drag: none;
}

/* 全屏预览淡入淡出 */
.fade-enter-active,
.fade-leave-active {
  transition: opacity 0.2s ease;
}

.fade-enter-from,
.fade-leave-to {
  opacity: 0;
}

.map-description {
  padding: 20px;
  background: #fff;
  border-radius: 8px;
  box-shadow: 0 2px 12px 0 rgba(0, 0, 0, 0.1);
}

.map-description h2 {
  margin: 0 0 16px;
  font-size: 20px;
  color: #303133;
}

.map-description p {
  margin: 0;
  line-height: 1.6;
  color: #606266;
}

.map-info {
  display: flex;
  flex-direction: column;
  gap: 20px;
}

.info-card {
  border-radius: 8px;
}

.card-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.card-header h3 {
  margin: 0;
  font-size: 16px;
  font-weight: 500;
}

.info-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.info-item {
  display: flex;
  align-items: flex-start;
}

.info-item .label {
  width: 100px;
  color: #909399;
  flex-shrink: 0;
}

.info-item .value {
  color: #303133;
  word-break: break-all;
}

@media (max-width: 1200px) {
  .map-content {
    grid-template-columns: 1fr;
  }

  .map-info {
    order: -1;
  }
}
</style>
