import { defineStore } from 'pinia'
import { ref, computed, reactive } from 'vue'
import { puzzleApi } from '@/api/puzzle'
import type {
  PuzzlePieceState,
  PuzzleViewport,
  PuzzleSessionItem,
  PuzzleSessionDetail,
  PuzzleSessionState,
} from '@/types/puzzle'
import type { MapImageItem } from '@/types/map'

export const usePuzzleStore = defineStore('puzzle', () => {
  // ── 状态 ──
  const sessionId = ref<number | null>(null)
  const mapId = ref<number | null>(null)
  const mapTitle = ref('')
  // 使用 reactive Map 确保 Vue 3 深度响应式
  const pieces = reactive(new Map<number, PuzzlePieceState>())
  const images = ref<MapImageItem[]>([])
  const viewport = ref<PuzzleViewport>({ zoom: 1.0, panX: 0, panY: 0 })
  const canvasWidth = ref(5000)
  const canvasHeight = ref(5000)
  const selectedPieceId = ref<number | null>(null)
  const loading = ref(false)
  const saving = ref(false)
  const lastSavedAt = ref<Date | null>(null)
  const dirty = ref(false)
  const sessions = ref<PuzzleSessionItem[]>([])

  // ── 辅助：更新碎片属性并触发响应式 ──
  function _updatePiece(imageId: number, updates: Partial<PuzzlePieceState>) {
    const piece = pieces.get(imageId)
    if (!piece) return
    Object.assign(piece, updates)
    // 触发 Vue 响应式：delete + set 同一 key
    pieces.set(imageId, piece)
  }

  // ── 计算属性 ──
  const placedCount = computed(() => {
    let count = 0
    pieces.forEach(p => { if (p.placed) count++ })
    return count
  })

  const totalCount = computed(() => pieces.size)

  const selectedPiece = computed(() => {
    if (selectedPieceId.value === null) return null
    return pieces.get(selectedPieceId.value) ?? null
  })

  const unplacedImages = computed(() => {
    const placed = new Set<number>()
    pieces.forEach((p, id) => { if (p.placed) placed.add(id) })
    return images.value.filter(img => !placed.has(img.id))
  })

  // ── 会话管理 ──
  async function fetchSessions(mid: number) {
    loading.value = true
    try {
      const res = await puzzleApi.listSessions(mid)
      sessions.value = res.data ?? []
    } finally {
      loading.value = false
    }
  }

  async function createSession(mid: number, name = '') {
    loading.value = true
    try {
      const res = await puzzleApi.createSession(mid, name)
      const detail: PuzzleSessionDetail = res.data
      _loadSessionDetail(detail)
    } finally {
      loading.value = false
    }
  }

  async function loadSession(sid: number) {
    loading.value = true
    try {
      const res = await puzzleApi.getSession(sid)
      _loadSessionDetail(res.data)
    } finally {
      loading.value = false
    }
  }

  function _loadSessionDetail(detail: PuzzleSessionDetail) {
    sessionId.value = detail.id
    mapId.value = detail.map
    mapTitle.value = detail.map_title
    canvasWidth.value = detail.canvas_width
    canvasHeight.value = detail.canvas_height
    images.value = detail.images
    viewport.value = detail.viewport ?? { zoom: 1, panX: 0, panY: 0 }

    // 加载碎片状态
    const newPieces = new Map<number, PuzzlePieceState>()
    for (const p of detail.pieces) {
      newPieces.set(p.image_id, { ...p })
    }
    // 清空再填充 reactive Map
    pieces.clear()
    for (const [id, p] of newPieces) {
      pieces.set(id, p)
    }
    selectedPieceId.value = null
    dirty.value = false
    lastSavedAt.value = new Date()
  }

  // ── 碎片操作 ──
  function placePiece(imageId: number, x: number, y: number) {
    const piece = pieces.get(imageId)
    if (!piece) return
    let maxZ = 0
    pieces.forEach(p => { if (p.z_index > maxZ) maxZ = p.z_index })
    _updatePiece(imageId, { placed: true, x, y, z_index: maxZ + 1 })
    selectedPieceId.value = imageId
    dirty.value = true
  }

  function movePiece(imageId: number, x: number, y: number) {
    _updatePiece(imageId, { x, y })
    dirty.value = true
  }

  function rotatePiece(imageId: number, clockwise = true) {
    const piece = pieces.get(imageId)
    if (!piece) return
    const rotation = clockwise
      ? ((piece.rotation + 90) % 360) as 0 | 90 | 180 | 270
      : ((piece.rotation + 270) % 360) as 0 | 90 | 180 | 270
    _updatePiece(imageId, { rotation })
    dirty.value = true
  }

  function unplacePiece(imageId: number) {
    const defaultZ = images.value.find(i => i.id === imageId)?.page_number ?? 0
    _updatePiece(imageId, { placed: false, x: 0, y: 0, z_index: defaultZ })
    if (selectedPieceId.value === imageId) {
      selectedPieceId.value = null
    }
    dirty.value = true
  }

  function bringToFront(imageId: number) {
    let maxZ = 0
    pieces.forEach(p => { if (p.z_index > maxZ) maxZ = p.z_index })
    _updatePiece(imageId, { z_index: maxZ + 1 })
    dirty.value = true
  }

  function selectPiece(imageId: number | null) {
    selectedPieceId.value = imageId
  }

  // ── 视口 ──
  function setViewport(v: Partial<PuzzleViewport>) {
    viewport.value = { ...viewport.value, ...v }
    dirty.value = true
  }

  // ── 保存 ──
  function _buildState(): PuzzleSessionState {
    const piecesObj: Record<string, Omit<PuzzlePieceState, 'image_id'>> = {}
    pieces.forEach((p, id) => {
      piecesObj[String(id)] = {
        x: p.x,
        y: p.y,
        rotation: p.rotation,
        placed: p.placed,
        z_index: p.z_index,
      }
    })
    return {
      pieces: piecesObj,
      viewport: { ...viewport.value },
    }
  }

  async function save() {
    if (sessionId.value === null) return
    saving.value = true
    try {
      await puzzleApi.updateSession(sessionId.value, {
        state: _buildState(),
      })
      dirty.value = false
      lastSavedAt.value = new Date()
    } finally {
      saving.value = false
    }
  }

  async function deleteSession(sid: number) {
    await puzzleApi.deleteSession(sid)
    sessions.value = sessions.value.filter(s => s.id !== sid)
  }

  // ── 重置 ──
  function reset() {
    sessionId.value = null
    mapId.value = null
    mapTitle.value = ''
    pieces.clear()
    images.value = []
    viewport.value = { zoom: 1, panX: 0, panY: 0 }
    canvasWidth.value = 5000
    canvasHeight.value = 5000
    selectedPieceId.value = null
    loading.value = false
    saving.value = false
    lastSavedAt.value = null
    dirty.value = false
    sessions.value = []
  }

  return {
    // state
    sessionId, mapId, mapTitle, pieces, images, viewport,
    canvasWidth, canvasHeight, selectedPieceId,
    loading, saving, lastSavedAt, dirty, sessions,
    // computed
    placedCount, totalCount, selectedPiece, unplacedImages,
    // actions
    fetchSessions, createSession, loadSession,
    placePiece, movePiece, rotatePiece, unplacePiece,
    bringToFront, selectPiece, setViewport,
    save, deleteSession, reset,
  }
})
