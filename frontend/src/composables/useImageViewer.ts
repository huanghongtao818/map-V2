/**
 * 图片查看器 composable — 缩放/平移/旋转
 * 从 MapDetailView.vue 提取为可复用逻辑
 */
import { ref } from 'vue'

export function useImageViewer() {
  const zoomLevel = ref(1)
  const panX = ref(0)
  const panY = ref(0)
  const rotation = ref(0)
  const isDragging = ref(false)
  const dragStartX = ref(0)
  const dragStartY = ref(0)
  const panStartX = ref(0)
  const panStartY = ref(0)
  const imgFitWidth = ref(0)
  const imgFitHeight = ref(0)

  const previewCanvasRef = ref<HTMLElement | null>(null)
  const previewImgRef = ref<HTMLImageElement | null>(null)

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

  return {
    zoomLevel, panX, panY, rotation, isDragging,
    imgFitWidth, imgFitHeight,
    previewCanvasRef, previewImgRef,
    calcFitSize, onImageLoad, resetZoom,
    rotateLeft, rotateRight, zoomIn, zoomOut,
    onWheel, onMouseDown, onMouseMove, onMouseUp,
  }
}
