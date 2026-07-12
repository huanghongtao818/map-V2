<template>
  <div class="puzzle-page">
    <!-- 加载中 -->
    <div v-if="store.loading" class="puzzle-loading">
      <el-icon class="is-loading" :size="32"><Loading /></el-icon>
      <p>加载拼图数据...</p>
    </div>

    <!-- 会话选择对话框 -->
    <el-dialog v-model="showSessionDialog" title="选择拼图会话" width="480px" :close-on-click-modal="false">
      <div class="session-list" v-if="store.sessions.length > 0">
        <div
          v-for="s in store.sessions"
          :key="s.id"
          class="session-item"
          @click="resumeSession(s.id)"
        >
          <div class="session-info">
            <div class="session-name">{{ s.name || '未命名会话' }}</div>
            <div class="session-meta">
              {{ s.placed_count }}/{{ s.total_count }} 已放置 · {{ formatTime(s.updated_at) }}
            </div>
          </div>
          <el-button size="small" type="primary" text>继续</el-button>
        </div>
      </div>
      <el-empty v-else description="暂无保存的会话" />
      <template #footer>
        <el-button @click="startNewSession">新建拼图</el-button>
      </template>
    </el-dialog>

    <!-- 导出对话框 -->
    <el-dialog v-model="showExportDialog" title="导出拼合结果" width="400px">
      <el-form label-width="80px">
        <el-form-item label="格式">
          <el-radio-group v-model="exportFormat">
            <el-radio value="png">PNG</el-radio>
            <el-radio value="jpeg">JPEG</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="背景">
          <el-radio-group v-model="exportBg">
            <el-radio value="white">白色</el-radio>
            <el-radio value="transparent">透明</el-radio>
          </el-radio-group>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="showExportDialog = false">取消</el-button>
        <el-button type="primary" :loading="exporting" @click="doExport">导出</el-button>
      </template>
    </el-dialog>

    <!-- 主界面 -->
    <template v-if="!store.loading && store.sessionId">
      <PuzzleToolbar
        :map-title="store.mapTitle"
        :zoom="store.viewport.zoom"
        :placed-count="store.placedCount"
        :total-count="store.totalCount"
        :selected-count="store.selectedPieceIds.size"
        :has-selection="store.hasSelection"
        :saving="store.saving"
        :dirty="store.dirty"
        :snap-enabled="store.snapEnabled"
        @zoom-in="workspaceRef?.zoomIn()"
        @zoom-out="workspaceRef?.zoomOut()"
        @reset-view="workspaceRef?.resetView()"
        @fit-view="workspaceRef?.fitView()"
        @rotate-left="onRotateLeft"
        @rotate-right="onRotateRight"
        @select-all="store.selectAll()"
        @deselect-all="store.deselectAll()"
        @toggle-snap="store.snapEnabled = !store.snapEnabled"
        @ungroup="onUngroup"
        @save="store.save()"
        @export="showExportDialog = true"
      />

      <div class="puzzle-main">
        <!-- 碎片托盘 -->
        <div class="piece-tray">
          <div class="tray-header">
            <span>碎片 ({{ store.unplacedImages.length }})</span>
          </div>
          <el-scrollbar class="tray-scroll">
            <div class="tray-grid">
              <div
                v-for="img in store.unplacedImages"
                :key="img.id"
                class="tray-item"
                @click="addPieceToWorkspace(img.id)"
                @mousedown.prevent.stop="startTrayDrag(img.id, $event)"
              >
                <img
                  :src="getThumbnailUrl(img)"
                  loading="lazy"
                  draggable="false"
                />
                <div class="tray-item-label">第{{ img.page_number }}页</div>
              </div>
            </div>
          </el-scrollbar>
        </div>

        <!-- 工作区 -->
        <PuzzleWorkspace ref="workspaceRef" />
      </div>

      <!-- 状态栏 -->
      <div class="puzzle-statusbar">
        <span v-if="store.lastSavedAt">上次保存: {{ formatTime(store.lastSavedAt.toISOString()) }}</span>
        <span v-else-if="store.dirty" class="unsaved">● 未保存</span>
        <span class="shortcuts-hint">
          拖拽空白区平移 · Ctrl/Shift+点击多选 · Ctrl+A 全选 · Ctrl+G 解组 · R 旋转 · Delete 放回 · Ctrl+S 保存
        </span>
      </div>
    </template>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted, onUnmounted } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage } from 'element-plus'
import { Loading } from '@element-plus/icons-vue'
import { usePuzzleStore } from '@/stores/puzzleStore'
import { getMapPageThumbnailUrl } from '@/utils/imageUtils'
import PuzzleToolbar from '@/components/puzzle/PuzzleToolbar.vue'
import PuzzleWorkspace from '@/components/puzzle/PuzzleWorkspace.vue'
import { puzzleApi } from '@/api/puzzle'

const route = useRoute()
const store = usePuzzleStore()
const workspaceRef = ref<InstanceType<typeof PuzzleWorkspace> | null>(null)

const showSessionDialog = ref(false)
const showExportDialog = ref(false)
const exportFormat = ref<'png' | 'jpeg'>('png')
const exportBg = ref<'white' | 'transparent'>('white')
const exporting = ref(false)

let autoSaveTimer: ReturnType<typeof setInterval> | null = null

// ── 初始化 ──
onMounted(async () => {
  const mapId = Number(route.params.id)
  if (!mapId) return

  try {
    await store.fetchSessions(mapId)
    if (store.sessions.length > 0) {
      showSessionDialog.value = true
    } else {
      await store.createSession(mapId)
    }
  } catch (e: any) {
    ElMessage.error('加载拼图数据失败: ' + (e?.message || '未知错误'))
  }

  // 自动保存定时器
  autoSaveTimer = setInterval(() => {
    if (store.dirty && store.sessionId) {
      store.save()
    }
  }, 5000)
})

onUnmounted(() => {
  if (autoSaveTimer) clearInterval(autoSaveTimer)
  store.reset()
})

// ── 会话操作 ──
async function resumeSession(sessionId: number) {
  showSessionDialog.value = false
  await store.loadSession(sessionId)
}

async function startNewSession() {
  showSessionDialog.value = false
  const mapId = Number(route.params.id)
  await store.createSession(mapId)
}

// ── 碎片操作 ──
function getThumbnailUrl(img: any) {
  return getMapPageThumbnailUrl(img)
}

function addPieceToWorkspace(imageId: number) {
  workspaceRef.value?.addPieceToCenter(imageId)
}

// 从托盘拖拽到工作区
function startTrayDrag(imageId: number, e: MouseEvent) {
  // 先添加到工作区中央
  addPieceToWorkspace(imageId)
}

function onRotateLeft() {
  if (store.hasSelection) {
    const firstId = store.selectedPieceIds.values().next().value
    if (firstId !== undefined) store.rotatePiece(firstId, false)
  }
}

function onRotateRight() {
  if (store.hasSelection) {
    const firstId = store.selectedPieceIds.values().next().value
    if (firstId !== undefined) store.rotatePiece(firstId, true)
  }
}

function onUngroup() {
  if (store.hasSelection) {
    const firstId = store.selectedPieceIds.values().next().value
    if (firstId !== undefined) store.ungroupAll(firstId)
  }
}

// ── 导出 ──
async function doExport() {
  exporting.value = true
  try {
    // 客户端 Canvas 导出
    await exportWithCanvas()
    showExportDialog.value = false
  } catch (err: any) {
    console.warn('客户端导出失败，尝试服务端导出:', err)
    try {
      // 服务端兜底
      const res = await puzzleApi.exportImage(store.sessionId!, exportFormat.value)
      const blob = res as unknown as Blob
      downloadBlob(blob, `puzzle_${store.mapId}.${exportFormat.value === 'jpeg' ? 'jpg' : 'png'}`)
      showExportDialog.value = false
      ElMessage.success('导出成功（服务端合成）')
    } catch (e2: any) {
      ElMessage.error('导出失败: ' + (e2?.message || err?.message || '未知错误'))
    }
  } finally {
    exporting.value = false
  }
}

async function exportWithCanvas() {
  const placedPieces: { imageId: number; x: number; y: number; rotation: number; img: HTMLImageElement }[] = []
  let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity

  // 加载所有已放置碎片的图片
  store.pieces.forEach(p => {
    if (!p.placed) return
    const mapImg = store.images.find(i => i.id === p.image_id)
    if (!mapImg?.image_url) return

    const img = new Image()
    // same-origin 图片不需要 crossOrigin，设了反而触发 CORS 预检
    // img.crossOrigin = 'anonymous'
    img.src = getMapPageImageUrl(mapImg)
    placedPieces.push({ imageId: p.image_id, x: p.x, y: p.y, rotation: p.rotation, img })
  })

  // 等待所有图片加载
  await Promise.all(placedPieces.map(p => new Promise<void>((resolve, reject) => {
    p.img.onload = () => {
      let w = p.img.naturalWidth
      let h = p.img.naturalHeight
      if (p.rotation === 90 || p.rotation === 270) { [w, h] = [h, w] }
      minX = Math.min(minX, p.x)
      minY = Math.min(minY, p.y)
      maxX = Math.max(maxX, p.x + w)
      maxY = Math.max(maxY, p.y + h)
      resolve()
    }
    p.img.onerror = () => reject(new Error(`图片加载失败: ${p.img.src}`))
  })))

  if (placedPieces.length === 0) {
    ElMessage.warning('没有已放置的碎片可导出')
    return
  }

  const offsetX = -minX + 10
  const offsetY = -minY + 10
  let canvasW = maxX - minX + 20
  let canvasH = maxY - minY + 20

  // Canvas 尺寸上限：浏览器通常支持最大 16384×16384 或更小
  const MAX_CANVAS = 16384
  let scale = 1
  if (canvasW > MAX_CANVAS || canvasH > MAX_CANVAS) {
    scale = Math.min(MAX_CANVAS / canvasW, MAX_CANVAS / canvasH)
    canvasW = Math.floor(canvasW * scale)
    canvasH = Math.floor(canvasH * scale)
  }

  const canvas = document.createElement('canvas')
  canvas.width = canvasW
  canvas.height = canvasH
  const ctx = canvas.getContext('2d')!

  if (scale !== 1) {
    ctx.scale(scale, scale)
  }

  if (exportBg.value === 'white') {
    ctx.fillStyle = '#ffffff'
    ctx.fillRect(0, 0, canvasW, canvasH)
  }

  // 按 z_index 排序绘制
  const sorted = [...placedPieces].sort((a, b) => {
    const pa = store.pieces.get(a.imageId)
    const pb = store.pieces.get(b.imageId)
    return (pa?.z_index ?? 0) - (pb?.z_index ?? 0)
  })

  for (const p of sorted) {
    ctx.save()
    let w = p.img.naturalWidth
    let h = p.img.naturalHeight
    const cx = p.x + w / 2 + offsetX
    const cy = p.y + h / 2 + offsetY
    ctx.translate(cx, cy)
    ctx.rotate((p.rotation * Math.PI) / 180)
    ctx.drawImage(p.img, -w / 2, -h / 2, w, h)
    ctx.restore()
  }

  canvas.toBlob(blob => {
    if (blob) {
      downloadBlob(blob, `puzzle_${store.mapId}.${exportFormat.value === 'jpeg' ? 'jpg' : 'png'}`)
      ElMessage.success('导出成功')
    } else {
      ElMessage.error('Canvas 导出失败，图片可能过大')
    }
  }, exportFormat.value === 'jpeg' ? 'image/jpeg' : 'image/png', 0.92)
}

function downloadBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  document.body.appendChild(a)
  a.click()
  document.body.removeChild(a)
  URL.revokeObjectURL(url)
}

function getMapPageImageUrl(image: any) {
  const url = image.image_url
  if (!url) return ''
  try {
    const parsed = new URL(url, window.location.origin)
    return parsed.pathname
  } catch {
    return url
  }
}

function formatTime(iso: string) {
  if (!iso) return ''
  const d = new Date(iso)
  return d.toLocaleString('zh-CN', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' })
}
</script>

<style scoped>
.puzzle-page {
  display: flex;
  flex-direction: column;
  height: 100vh;
  background: #1a1a2e;
  color: #e0e0e0;
}

.puzzle-loading {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  height: 100vh;
  gap: 16px;
  color: #909399;
}

.puzzle-main {
  display: flex;
  flex: 1;
  overflow: hidden;
}

/* 碎片托盘 */
.piece-tray {
  width: 200px;
  background: #252540;
  border-right: 1px solid #363654;
  display: flex;
  flex-direction: column;
  flex-shrink: 0;
}

.tray-header {
  padding: 8px 12px;
  font-size: 13px;
  font-weight: 600;
  color: #c0c4cc;
  border-bottom: 1px solid #363654;
}

.tray-scroll {
  flex: 1;
}

.tray-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 4px;
  padding: 6px;
}

.tray-item {
  cursor: pointer;
  border-radius: 4px;
  overflow: hidden;
  background: #2a2a4a;
  transition: all 0.15s;
  position: relative;
}

.tray-item:hover {
  background: #3a3a5a;
  transform: scale(1.05);
}

.tray-item img {
  width: 100%;
  aspect-ratio: 1;
  object-fit: cover;
  display: block;
}

.tray-item-label {
  position: absolute;
  bottom: 0;
  left: 0;
  right: 0;
  background: rgba(0, 0, 0, 0.65);
  color: #fff;
  font-size: 10px;
  text-align: center;
  padding: 1px 0;
}

/* 状态栏 */
.puzzle-statusbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 4px 12px;
  background: #252540;
  border-top: 1px solid #363654;
  font-size: 12px;
  color: #909399;
  flex-shrink: 0;
}

.puzzle-statusbar .unsaved {
  color: #e6a23c;
}

.shortcuts-hint {
  color: #606266;
  font-size: 11px;
}

/* 会话选择 */
.session-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.session-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 10px 12px;
  border: 1px solid #e4e7ed;
  border-radius: 6px;
  cursor: pointer;
  transition: all 0.15s;
}

.session-item:hover {
  border-color: #409eff;
  background: #ecf5ff;
}

.session-name {
  font-weight: 600;
  color: #303133;
}

.session-meta {
  font-size: 12px;
  color: #909399;
  margin-top: 2px;
}
</style>
