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
        :is-selected="selectedPieceIds.has(piece.image_id)"
        :zoom="zoom"
        :selected-count="selectedPieceIds.size"
        @drag-move="onPieceDragMove"
        @drag-end="onPieceDragEnd"
        @select="onPieceSelect"
        @rotate="onPieceRotate"
        @unplace="onPieceUnplace"
      />

      <!-- 吸附辅助线 -->
      <div
        v-for="(guide, i) in snapGuides"
        :key="'guide-' + i"
        class="snap-guide"
        :class="'snap-guide-' + guide.type"
        :style="guideStyle(guide)"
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

const zoom = computed(() => store.viewport.zoom)
const panX = computed(() => store.viewport.panX)
const panY = computed(() => store.viewport.panY)
const canvasWidth = computed(() => store.canvasWidth)
const canvasHeight = computed(() => store.canvasHeight)
const selectedPieceIds = computed(() => store.selectedPieceIds)
const snapGuides = computed(() => store.snapGuides)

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

// ── 吸附辅助线样式 ──
function guideStyle(guide: { type: 'horizontal' | 'vertical'; position: number }) {
  if (guide.type === 'vertical') {
    return { left: guide.position + 'px', top: '0', width: '1px', height: canvasHeight.value + 'px' }
  } else {
    return { top: guide.position + 'px', left: '0', height: '1px', width: canvasWidth.value + 'px' }
  }
}

// ── 缩放 ──
function onWheel(e: WheelEvent) {
  const delta = e.deltaY > 0 ? -0.1 : 0.1
  const newZoom = Math.min(5, Math.max(0.1, zoom.value + delta))
  const rect = workspaceRef.value?.getBoundingClientRect()
  if (rect) {
    const mouseX = e.clientX - rect.left
    const mouseY = e.clientY - rect.top
    const scale = newZoom / zoom.value
    store.setViewport({
      zoom: newZoom,
      panX: mouseX - scale * (mouseX - panX.value),
      panY: mouseY - scale * (mouseY - panY.value),
    })
  } else {
    store.setViewport({ zoom: newZoom })
  }
}

// ── 画布平移（空白区域直接拖拽） ──
let isPanning = false
let panStartX = 0
let panStartY = 0
let panStartPanX = 0
let panStartPanY = 0

function onWorkspaceMouseDown(e: MouseEvent) {
  const isMiddleButton = e.button === 1
  const isAltDrag = e.altKey && e.button === 0
  const isBlankArea = e.button === 0 && (e.target as HTMLElement).closest('.puzzle-piece') === null

  if (isMiddleButton || isAltDrag || isBlankArea) {
    isPanning = true
    panStartX = e.clientX
    panStartY = e.clientY
    panStartPanX = panX.value
    panStartPanY = panY.value

    if (isBlankArea && !e.altKey && !e.ctrlKey && !e.metaKey) {
      store.deselectAll()
    }

    const onMove = (ev: MouseEvent) => {
      if (!isPanning) return
      store.setViewport({
        panX: panStartPanX + ev.clientX - panStartX,
        panY: panStartPanY + ev.clientY - panStartY,
      })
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
  if (selectedPieceIds.value.size > 1 && selectedPieceIds.value.has(imageId)) {
    // 多选/成组模式：所有选中碎片一起移动
    store.moveSelectedPieces(dx, dy)
  } else {
    // 单碎片：使用吸附
    const piece = store.pieces.get(imageId)
    if (!piece) return
    store.movePieceWithSnap(imageId, piece.x + dx, piece.y + dy)
  }
}

function onPieceDragEnd(imageId: number) {
  store.bringToFront(imageId)
  store.endDrag(imageId)  // 检查相邻 → 自动成组
}

function onPieceSelect(imageId: number, multi: boolean) {
  store.toggleSelectPiece(imageId, multi)
}

function onPieceRotate(imageId: number, clockwise: boolean) {
  store.rotatePiece(imageId, clockwise)
}

function onPieceUnplace(imageId: number) {
  store.unplacePiece(imageId)
}

function onCanvasClick() {
  store.deselectAll()
}

// ── 键盘快捷键 ──
function onKeyDown(e: KeyboardEvent) {
  if (e.key === 'r' || e.key === 'R') {
    if (store.hasSelection) {
      const firstId = selectedPieceIds.value.values().next().value
      if (firstId !== undefined) store.rotatePiece(firstId, !e.shiftKey)
    }
    return
  }

  if (e.key === 'Delete' || e.key === 'Backspace') {
    if (store.hasSelection) {
      ;[...selectedPieceIds.value].forEach(id => store.unplacePiece(id))
    }
    return
  }

  // Ctrl+A: 全选
  if ((e.ctrlKey || e.metaKey) && e.key === 'a') {
    e.preventDefault()
    store.selectAll()
    return
  }

  // Ctrl+S: 保存
  if ((e.ctrlKey || e.metaKey) && e.key === 's') {
    e.preventDefault()
    store.save()
    return
  }

  // Ctrl+G: 解组
  if ((e.ctrlKey || e.metaKey) && e.key === 'g') {
    e.preventDefault()
    if (store.hasSelection) {
      const firstId = selectedPieceIds.value.values().next().value
      if (firstId !== undefined) store.ungroupAll(firstId)
    }
    return
  }

  if (e.key === 'Escape') {
    store.deselectAll()
  }
}

onMounted(() => { window.addEventListener('keydown', onKeyDown) })
onUnmounted(() => { window.removeEventListener('keydown', onKeyDown) })

defineExpose({
  zoomIn: () => store.setViewport({ zoom: Math.min(5, zoom.value + 0.2) }),
  zoomOut: () => store.setViewport({ zoom: Math.max(0.1, zoom.value - 0.2) }),
  resetView: () => store.setViewport({ zoom: 1, panX: 0, panY: 0 }),
  fitView: () => {
    const rect = workspaceRef.value?.getBoundingClientRect()
    if (!rect) return
    const z = Math.min(rect.width / canvasWidth.value, rect.height / canvasHeight.value, 1) * 0.9
    store.setViewport({ zoom: z, panX: (rect.width - canvasWidth.value * z) / 2, panY: (rect.height - canvasHeight.value * z) / 2 })
  },
  addPieceToCenter: (imageId: number) => {
    const rect = workspaceRef.value?.getBoundingClientRect()
    if (!rect) return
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
  cursor: grab;
}
.puzzle-workspace:active { cursor: grabbing; }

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
  position: absolute; width: 20px; height: 20px;
  transform: translate(-50%, -50%); pointer-events: none;
}
.canvas-center-cross::before,
.canvas-center-cross::after {
  content: ''; position: absolute; background: rgba(255, 255, 255, 0.15);
}
.canvas-center-cross::before { width: 1px; height: 100%; left: 50%; }
.canvas-center-cross::after { width: 100%; height: 1px; top: 50%; }

.snap-guide { position: absolute; pointer-events: none; z-index: 9999; }
.snap-guide-vertical { background: #ff6b6b; opacity: 0.7; }
.snap-guide-horizontal { background: #ff6b6b; opacity: 0.7; }
</style>
