<template>
  <div
    class="puzzle-workspace"
    ref="workspaceRef"
    @wheel.prevent="onWheel"
    @mousedown="onWorkspaceMouseDown"
  >
    <div
      class="puzzle-canvas"
      :style="canvasStyle"
      @click.self="onCanvasClick"
    >
      <PuzzlePiece
        v-for="piece in placedPieces"
        :key="piece.image_id"
        :piece="piece"
        :image="getImageForPiece(piece.image_id)"
        :is-selected="piece.image_id === selectedPieceId"
        :zoom="zoom"
        @drag-move="onPieceDragMove"
        @drag-end="onPieceDragEnd"
        @select="onPieceSelect"
        @rotate="onPieceRotate"
        @unplace="onPieceUnplace"
      />

      <!-- 画布中心十字标记 -->
      <div class="canvas-center-cross" :style="{ left: canvasWidth / 2 + 'px', top: canvasHeight / 2 + 'px' }"></div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, ref, onMounted, onUnmounted } from 'vue'
import { usePuzzleStore } from '@/stores/puzzleStore'
import PuzzlePiece from './PuzzlePiece.vue'

const store = usePuzzleStore()
const workspaceRef = ref<HTMLElement | null>(null)

// 缩放 / 平移
const zoom = computed(() => store.viewport.zoom)
const panX = computed(() => store.viewport.panX)
const panY = computed(() => store.viewport.panY)
const canvasWidth = computed(() => store.canvasWidth)
const canvasHeight = computed(() => store.canvasHeight)
const selectedPieceId = computed(() => store.selectedPieceId)

const placedPieces = computed(() => {
  const result: import('@/types/puzzle').PuzzlePieceState[] = []
  store.pieces.forEach(p => {
    if (p.placed) result.push(p)
  })
  return result.sort((a, b) => a.z_index - b.z_index)
})

const canvasStyle = computed(() => ({
  width: `${canvasWidth.value}px`,
  height: `${canvasHeight.value}px`,
  transform: `translate(${panX.value}px, ${panY.value}px) scale(${zoom.value})`,
  transformOrigin: '0 0',
}))

function getImageForPiece(imageId: number) {
  return store.images.find(img => img.id === imageId)!
}

// ── 缩放 ──
function onWheel(e: WheelEvent) {
  const delta = e.deltaY > 0 ? -0.1 : 0.1
  const newZoom = Math.min(5, Math.max(0.1, zoom.value + delta))

  // 以光标为中心缩放
  const rect = workspaceRef.value?.getBoundingClientRect()
  if (rect) {
    const mouseX = e.clientX - rect.left
    const mouseY = e.clientY - rect.top
    const scale = newZoom / zoom.value
    const newPanX = mouseX - scale * (mouseX - panX.value)
    const newPanY = mouseY - scale * (mouseY - panY.value)
    store.setViewport({ zoom: newZoom, panX: newPanX, panY: newPanY })
  } else {
    store.setViewport({ zoom: newZoom })
  }
}

// ── 平移（Alt+拖拽 / 中键拖拽）──
let isPanning = false
let panStartX = 0
let panStartY = 0
let panStartPanX = 0
let panStartPanY = 0

function onWorkspaceMouseDown(e: MouseEvent) {
  // Alt+左键 或 中键 触发平移
  if (e.altKey || e.button === 1) {
    isPanning = true
    panStartX = e.clientX
    panStartY = e.clientY
    panStartPanX = panX.value
    panStartPanY = panY.value

    const onMove = (ev: MouseEvent) => {
      if (!isPanning) return
      const dx = ev.clientX - panStartX
      const dy = ev.clientY - panStartY
      store.setViewport({ panX: panStartPanX + dx, panY: panStartPanY + dy })
    }

    const onUp = () => {
      isPanning = false
      window.removeEventListener('mousemove', onMove)
      window.removeEventListener('mouseup', onUp)
    }

    window.addEventListener('mousemove', onMove)
    window.addEventListener('mouseup', onUp)
    e.preventDefault()
  }
}

// ── 碎片交互 ──
function onPieceDragMove(imageId: number, dx: number, dy: number) {
  const piece = store.pieces.get(imageId)
  if (!piece) return
  store.movePiece(imageId, piece.x + dx, piece.y + dy)
}

function onPieceDragEnd(imageId: number) {
  store.bringToFront(imageId)
}

function onPieceSelect(imageId: number) {
  store.selectPiece(imageId)
}

function onPieceRotate(imageId: number, clockwise: boolean) {
  store.rotatePiece(imageId, clockwise)
}

function onPieceUnplace(imageId: number) {
  store.unplacePiece(imageId)
}

function onCanvasClick() {
  store.selectPiece(null)
}

// ── 键盘快捷键 ──
function onKeyDown(e: KeyboardEvent) {
  // R: 旋转
  if (e.key === 'r' || e.key === 'R') {
    if (selectedPieceId.value !== null) {
      store.rotatePiece(selectedPieceId.value, !e.shiftKey)
    }
    return
  }

  // Delete: 放回托盘
  if (e.key === 'Delete' || e.key === 'Backspace') {
    if (selectedPieceId.value !== null) {
      store.unplacePiece(selectedPieceId.value)
    }
    return
  }

  // Ctrl+S: 保存
  if ((e.ctrlKey || e.metaKey) && e.key === 's') {
    e.preventDefault()
    store.save()
    return
  }

  // Escape: 取消选中
  if (e.key === 'Escape') {
    store.selectPiece(null)
  }
}

onMounted(() => {
  window.addEventListener('keydown', onKeyDown)
})

onUnmounted(() => {
  window.removeEventListener('keydown', onKeyDown)
})

// 暴露方法给父组件
defineExpose({
  zoomIn: () => store.setViewport({ zoom: Math.min(5, zoom.value + 0.2) }),
  zoomOut: () => store.setViewport({ zoom: Math.max(0.1, zoom.value - 0.2) }),
  resetView: () => store.setViewport({ zoom: 1, panX: 0, panY: 0 }),
  fitView: () => {
    const rect = workspaceRef.value?.getBoundingClientRect()
    if (!rect) return
    const zx = rect.width / canvasWidth.value
    const zy = rect.height / canvasHeight.value
    const z = Math.min(zx, zy, 1) * 0.9
    store.setViewport({
      zoom: z,
      panX: (rect.width - canvasWidth.value * z) / 2,
      panY: (rect.height - canvasHeight.value * z) / 2,
    })
  },
  addPieceToCenter: (imageId: number) => {
    const rect = workspaceRef.value?.getBoundingClientRect()
    if (!rect) return
    // 计算视口中心在画布坐标系中的位置
    const centerX = (-panX.value + rect.width / 2) / zoom.value
    const centerY = (-panY.value + rect.height / 2) / zoom.value
    store.placePiece(imageId, centerX - 100, centerY - 100)
  },
})
</script>

<style scoped>
.puzzle-workspace {
  flex: 1;
  overflow: hidden;
  background: #1a1a2e;
  position: relative;
  cursor: default;
}

.puzzle-canvas {
  position: relative;
  background:
    linear-gradient(45deg, #222 25%, transparent 25%),
    linear-gradient(-45deg, #222 25%, transparent 25%),
    linear-gradient(45deg, transparent 75%, #222 75%),
    linear-gradient(-45deg, transparent 75%, #222 75%);
  background-size: 20px 20px;
  background-position: 0 0, 0 10px, 10px -10px, -10px 0;
  background-color: #1e1e1e;
  border: 1px dashed #444;
}

.canvas-center-cross {
  position: absolute;
  width: 20px;
  height: 20px;
  transform: translate(-50%, -50%);
  pointer-events: none;
}

.canvas-center-cross::before,
.canvas-center-cross::after {
  content: '';
  position: absolute;
  background: rgba(255, 255, 255, 0.15);
}

.canvas-center-cross::before {
  width: 1px;
  height: 100%;
  left: 50%;
}

.canvas-center-cross::after {
  width: 100%;
  height: 1px;
  top: 50%;
}
</style>
