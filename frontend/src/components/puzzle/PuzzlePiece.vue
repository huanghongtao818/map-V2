<template>
  <div
    class="puzzle-piece"
    :class="{
      selected: isSelected,
      placed: piece.placed,
      'in-group': inGroup,
    }"
    :style="pieceStyle"
    @mousedown.prevent="onMouseDown"
    @touchstart.prevent="onTouchStart"
    @contextmenu.prevent="onRightClick"
  >
    <img
      :src="imageSrc"
      :width="displayWidth"
      :height="displayHeight"
      draggable="false"
      @load="onImageLoad"
    />
    <div v-if="isSelected" class="piece-selection-border"></div>
    <div class="piece-rotation-badge" v-if="piece.rotation !== 0">
      {{ piece.rotation }}°
    </div>
    <div v-if="isSelected && selectedCount > 1" class="multi-select-badge">
      ×{{ selectedCount }}
    </div>
    <div v-if="inGroup && !isSelected" class="group-indicator"></div>
  </div>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import type { PuzzlePieceState } from '@/types/puzzle'
import type { MapImageItem } from '@/types/map'
import { getMapPageImageUrl } from '@/utils/imageUtils'
import { usePuzzleStore } from '@/stores/puzzleStore'

const store = usePuzzleStore()

const props = defineProps<{
  piece: PuzzlePieceState
  image: MapImageItem
  isSelected: boolean
  zoom: number
  selectedCount: number
}>()

const emit = defineEmits<{
  dragMove: [imageId: number, dx: number, dy: number]
  dragEnd: [imageId: number]
  select: [imageId: number, multi: boolean]
  rotate: [imageId: number, clockwise: boolean]
  unplace: [imageId: number]
}>()

const naturalWidth = ref(0)
const naturalHeight = ref(0)
const isDragging = ref(false)
let dragStartX = 0
let dragStartY = 0

const imageSrc = computed(() => getMapPageImageUrl(props.image))

const inGroup = computed(() => store.isInGroup(props.piece.image_id))

const displayWidth = computed(() => {
  if (!naturalWidth.value) return 200
  return (props.piece.rotation === 90 || props.piece.rotation === 270)
    ? naturalHeight.value
    : naturalWidth.value
})

const displayHeight = computed(() => {
  if (!naturalHeight.value) return 200
  return (props.piece.rotation === 90 || props.piece.rotation === 270)
    ? naturalWidth.value
    : naturalHeight.value
})

const pieceStyle = computed(() => ({
  transform: `translate(${props.piece.x}px, ${props.piece.y}px)`,
  zIndex: props.piece.z_index,
  width: `${displayWidth.value}px`,
  height: `${displayHeight.value}px`,
  cursor: isDragging.value ? 'grabbing' : 'grab',
}))

// 图片加载或旋转变化时，同步显示尺寸到 store（供吸附/组计算使用）
watch([displayWidth, displayHeight], ([w, h]) => {
  if (w > 0 && h > 0) {
    store.setPieceDimensions(props.piece.image_id, w, h)
  }
})

function onImageLoad(e: Event) {
  const img = e.target as HTMLImageElement
  naturalWidth.value = img.naturalWidth
  naturalHeight.value = img.naturalHeight
}

function onMouseDown(e: MouseEvent) {
  if (e.button === 2) return // 右键由 contextmenu 处理

  const multi = e.ctrlKey || e.metaKey || e.shiftKey

  // ★ 关键修复：点击已选中碎片时不重置选择，这样多选后才能一起拖动
  if (!multi && props.isSelected) {
    // 保持当前选择不变，直接开始拖动
  } else {
    emit('select', props.piece.image_id, multi)
  }

  startDrag(e.clientX, e.clientY)
  isDragging.value = true

  const onMove = (ev: MouseEvent) => {
    const dx = (ev.clientX - dragStartX) / props.zoom
    const dy = (ev.clientY - dragStartY) / props.zoom
    dragStartX = ev.clientX
    dragStartY = ev.clientY
    emit('dragMove', props.piece.image_id, dx, dy)
  }

  const onUp = () => {
    isDragging.value = false
    emit('dragEnd', props.piece.image_id)
    window.removeEventListener('mousemove', onMove)
    window.removeEventListener('mouseup', onUp)
  }

  window.addEventListener('mousemove', onMove)
  window.addEventListener('mouseup', onUp)
}

function onTouchStart(e: TouchEvent) {
  const touch = e.touches[0]
  emit('select', props.piece.image_id, false)
  startDrag(touch.clientX, touch.clientY)
  isDragging.value = true

  const onMove = (ev: TouchEvent) => {
    const t = ev.touches[0]
    const dx = (t.clientX - dragStartX) / props.zoom
    const dy = (t.clientY - dragStartY) / props.zoom
    dragStartX = t.clientX
    dragStartY = t.clientY
    emit('dragMove', props.piece.image_id, dx, dy)
  }

  const onEnd = () => {
    isDragging.value = false
    emit('dragEnd', props.piece.image_id)
    window.removeEventListener('touchmove', onMove)
    window.removeEventListener('touchend', onEnd)
  }

  window.addEventListener('touchmove', onMove, { passive: false })
  window.addEventListener('touchend', onEnd)
}

function startDrag(x: number, y: number) {
  dragStartX = x
  dragStartY = y
}

function onRightClick() {
  emit('unplace', props.piece.image_id)
}
</script>

<style scoped>
.puzzle-piece {
  position: absolute;
  top: 0;
  left: 0;
  will-change: transform;
  contain: layout;
  user-select: none;
  transition: box-shadow 0.15s;
}

.puzzle-piece img {
  width: 100%;
  height: 100%;
  object-fit: contain;
  pointer-events: none;
  display: block;
}

.puzzle-piece.placed {
  opacity: 1;
}

.puzzle-piece:not(.placed) {
  opacity: 0;
  pointer-events: none;
}

/* 选中边框 */
.puzzle-piece.selected .piece-selection-border {
  position: absolute;
  inset: -3px;
  border: 3px solid #409eff;
  border-radius: 4px;
  pointer-events: none;
  box-shadow: 0 0 12px rgba(64, 158, 255, 0.5);
}

/* 组内但未选中：微弱虚线指示 */
.puzzle-piece.in-group .group-indicator {
  position: absolute;
  inset: -2px;
  border: 2px dashed rgba(64, 158, 255, 0.3);
  border-radius: 4px;
  pointer-events: none;
}

.piece-rotation-badge {
  position: absolute;
  top: 4px;
  right: 4px;
  background: rgba(0, 0, 0, 0.6);
  color: #fff;
  font-size: 11px;
  padding: 1px 5px;
  border-radius: 3px;
  pointer-events: none;
}

.multi-select-badge {
  position: absolute;
  bottom: 4px;
  left: 4px;
  background: #409eff;
  color: #fff;
  font-size: 11px;
  padding: 1px 5px;
  border-radius: 3px;
  pointer-events: none;
}
</style>
