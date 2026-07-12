<template>
  <div class="multi-image-gallery">
    <!-- 主图区域 -->
    <div class="gallery-main">
      <div class="main-image-container" @click="$emit('open-fullscreen', currentPage)">
        <img
          :src="currentImageUrl"
          :alt="`${mapTitle} - 第${currentPage}页`"
          class="main-image"
          :style="{ transform: `rotate(${rotation}deg)` }"
        />
        <div class="click-hint">
          <el-icon :size="20"><ZoomIn /></el-icon>
          <span>点击全屏查看</span>
        </div>
      </div>

      <!-- 翻页控制 -->
      <button
        class="nav-btn nav-prev"
        :disabled="currentPage <= 1"
        @click="goToPage(currentPage - 1)"
      >
        <el-icon :size="24"><ArrowLeft /></el-icon>
      </button>
      <button
        class="nav-btn nav-next"
        :disabled="currentPage >= totalPages"
        @click="goToPage(currentPage + 1)"
      >
        <el-icon :size="24"><ArrowRight /></el-icon>
      </button>

      <!-- 工具栏：页码 + 旋转 -->
      <div class="page-info">
        <span>{{ currentPage }} / {{ totalPages }}</span>
      </div>
      <div class="image-toolbar">
        <button class="tool-btn" title="左旋90°" @click.stop="rotateLeft">
          <el-icon :size="16"><RefreshLeft /></el-icon>
        </button>
        <button class="tool-btn" title="右旋90°" @click.stop="rotateRight">
          <el-icon :size="16"><RefreshRight /></el-icon>
        </button>
        <button v-if="rotation !== 0" class="tool-btn" title="重置旋转" @click.stop="resetRotation">
          <el-icon :size="16"><Close /></el-icon>
        </button>
      </div>
    </div>

    <!-- 缩略图网格 -->
    <div class="gallery-thumbnails">
      <el-scrollbar max-height="240px" always>
        <div class="thumbnail-grid">
          <div
            v-for="img in images"
            :key="img.id"
            class="thumbnail-item"
            :class="{ active: img.page_number === currentPage }"
            @click="goToPage(img.page_number)"
          >
            <img
              :src="getMapPageThumbnailUrl(img)"
              :alt="`第${img.page_number}页`"
              loading="lazy"
            />
            <span class="thumb-label">{{ img.page_number }}</span>
          </div>
        </div>
      </el-scrollbar>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, watch, onMounted, onUnmounted } from 'vue'
import { ZoomIn, ArrowLeft, ArrowRight, RefreshLeft, RefreshRight, Close } from '@element-plus/icons-vue'
import { ElMessage } from 'element-plus'
import { getMapPageImageUrl, getMapPageThumbnailUrl } from '@/utils/imageUtils'
import api from '@/api/index'
import type { MapImageItem } from '@/types/map'

const props = defineProps<{
  mapId: number
  images: MapImageItem[]
  mapTitle: string
}>()

const emit = defineEmits<{
  (e: 'open-fullscreen', pageNumber: number): void
  (e: 'page-change', pageNumber: number): void
}>()

const currentPage = ref(1)
const rotation = ref(0)
const saving = ref(false)

const totalPages = computed(() => props.images.length)

// 当前查看页的图片数据
const currentImage = computed(() =>
  props.images.find(i => i.page_number === currentPage.value)
)

const currentImageUrl = computed(() =>
  currentImage.value ? getMapPageImageUrl(currentImage.value) : ''
)

// 翻页时从数据库读取已保存的旋转角度
const goToPage = (page: number) => {
  if (page < 1 || page > totalPages.value) return
  currentPage.value = page
  // 从图片数据中恢复已保存的旋转角度
  const img = props.images.find(i => i.page_number === page)
  rotation.value = img?.rotation || 0
  emit('page-change', page)
}

// 旋转操作 — 旋转后自动保存
const rotateLeft = async () => {
  rotation.value = ((rotation.value - 90) % 360 + 360) % 360
  await saveRotation()
}

const rotateRight = async () => {
  rotation.value = ((rotation.value + 90) % 360 + 360) % 360
  await saveRotation()
}

const resetRotation = async () => {
  rotation.value = 0
  await saveRotation()
}

// 保存旋转角度到后端（降级：保存失败只提示，不阻塞旋转操作）
const saveRotation = async () => {
  if (!currentImage.value || saving.value) return
  saving.value = true
  try {
    const res = await api.post(
      `/api/maps/${props.mapId}/images/${currentPage.value}/rotate/`,
      { rotation: rotation.value }
    )
    // 保存成功，同步本地数据
    if (res?.success && currentImage.value) {
      currentImage.value.rotation = rotation.value
    }
  } catch (err: any) {
    // 保存失败（如 migration 未执行），旋转仍然生效但不持久
    console.warn('旋转保存失败（本次旋转仅临时生效）:', err?.response?.data?.error || err)
  } finally {
    saving.value = false
  }
}

// 初始化时加载第一页的旋转角度
watch(() => props.images, () => {
  if (props.images.length > 0) {
    if (currentPage.value > props.images.length) {
      currentPage.value = 1
    }
    const img = props.images.find(i => i.page_number === currentPage.value)
    rotation.value = img?.rotation || 0
  }
}, { immediate: true })

// 键盘导航
const handleKeydown = (e: KeyboardEvent) => {
  if (e.key === 'ArrowLeft') {
    goToPage(currentPage.value - 1)
  } else if (e.key === 'ArrowRight') {
    goToPage(currentPage.value + 1)
  }
}

watch(() => props.images, () => {
  if (props.images.length > 0 && currentPage.value > props.images.length) {
    currentPage.value = 1
  }
})

onMounted(() => window.addEventListener('keydown', handleKeydown))
onUnmounted(() => window.removeEventListener('keydown', handleKeydown))
</script>

<style scoped>
.multi-image-gallery {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.gallery-main {
  position: relative;
  width: 100%;
  border-radius: 8px;
  overflow: hidden;
  box-shadow: 0 2px 12px 0 rgba(0, 0, 0, 0.1);
  background: #f5f7fa;
}

.main-image-container {
  width: 100%;
  max-height: 600px;
  display: flex;
  justify-content: center;
  align-items: center;
  cursor: zoom-in;
  position: relative;
}

.main-image {
  max-width: 100%;
  max-height: 600px;
  object-fit: contain;
  display: block;
  transition: transform 0.25s ease;
}

.click-hint {
  position: absolute;
  bottom: 16px;
  right: 16px;
  background: rgba(0, 0, 0, 0.6);
  color: #fff;
  padding: 6px 12px;
  border-radius: 4px;
  font-size: 12px;
  display: flex;
  align-items: center;
  gap: 4px;
  opacity: 0;
  transition: opacity 0.2s;
}

.main-image-container:hover .click-hint {
  opacity: 1;
}

.nav-btn {
  position: absolute;
  top: 50%;
  transform: translateY(-50%);
  width: 40px;
  height: 40px;
  border: none;
  border-radius: 50%;
  background: rgba(255, 255, 255, 0.9);
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.15);
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 10;
  transition: all 0.2s;
}

.nav-btn:hover:not(:disabled) {
  background: #fff;
  box-shadow: 0 2px 12px rgba(0, 0, 0, 0.2);
}

.nav-btn:disabled {
  opacity: 0.3;
  cursor: not-allowed;
}

.nav-prev {
  left: 12px;
}

.nav-next {
  right: 12px;
}

.page-info {
  position: absolute;
  top: 12px;
  right: 12px;
  background: rgba(0, 0, 0, 0.6);
  color: #fff;
  padding: 4px 12px;
  border-radius: 12px;
  font-size: 13px;
}

/* 图片工具栏（旋转等） */
.image-toolbar {
  position: absolute;
  top: 12px;
  left: 12px;
  display: flex;
  gap: 4px;
}

.tool-btn {
  width: 32px;
  height: 32px;
  border: none;
  border-radius: 50%;
  background: rgba(0, 0, 0, 0.5);
  color: #fff;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  transition: all 0.2s;
}

.tool-btn:hover {
  background: rgba(0, 0, 0, 0.7);
  transform: scale(1.1);
}

/* ===== 缩略图网格 ===== */
.gallery-thumbnails {
  background: #fff;
  border-radius: 8px;
  box-shadow: 0 2px 12px 0 rgba(0, 0, 0, 0.1);
  padding: 10px;
}

.thumbnail-grid {
  display: grid;
  /*
   * 每个缩略图约 56px 宽 + 8px 间距 = 64px
   * 容器宽度约 1000px → 每排 ~15 个
   * min 56px / max 1fr 自适应，目标每排 10~15 个
   */
  grid-template-columns: repeat(auto-fill, minmax(64px, 1fr));
  gap: 6px;
}

.thumbnail-item {
  cursor: pointer;
  border: 2px solid transparent;
  border-radius: 4px;
  overflow: hidden;
  transition: all 0.2s;
}

.thumbnail-item:hover {
  border-color: #409EFF;
}

.thumbnail-item.active {
  border-color: #409EFF;
  box-shadow: 0 0 0 2px rgba(64, 158, 255, 0.3);
}

.thumbnail-item img {
  width: 100%;
  aspect-ratio: 4 / 3;
  object-fit: cover;
  display: block;
}

.thumb-label {
  display: block;
  text-align: center;
  font-size: 10px;
  color: #909399;
  line-height: 16px;
  background: #f5f7fa;
}

.thumbnail-item.active .thumb-label {
  color: #409EFF;
  background: #ecf5ff;
}

@media (max-width: 768px) {
  .thumbnail-grid {
    grid-template-columns: repeat(auto-fill, minmax(40px, 1fr));
    gap: 4px;
  }
  .thumb-label {
    font-size: 9px;
  }
}
</style>
