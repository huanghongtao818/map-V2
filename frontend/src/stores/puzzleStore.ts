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

/** 吸附检测阈值（px） */
const SNAP_THRESHOLD = 5
/** 边缘相邻阈值，用于自动成组（px） */
const ADJACENCY_THRESHOLD = 3

export const usePuzzleStore = defineStore('puzzle', () => {
  // ── 状态 ──
  const sessionId = ref<number | null>(null)
  const mapId = ref<number | null>(null)
  const mapTitle = ref('')
  const pieces = reactive(new Map<number, PuzzlePieceState>())
  const images = ref<MapImageItem[]>([])
  const viewport = ref<PuzzleViewport>({ zoom: 1.0, panX: 0, panY: 0 })
  const canvasWidth = ref(5000)
  const canvasHeight = ref(5000)
  const selectedPieceIds = reactive(new Set<number>())
  const loading = ref(false)
  const saving = ref(false)
  const lastSavedAt = ref<Date | null>(null)
  const dirty = ref(false)
  const sessions = ref<PuzzleSessionItem[]>([])
  const snapEnabled = ref(true)
  const snapGuides = ref<{ type: 'horizontal' | 'vertical'; position: number }[]>([])

  // 碎片显示尺寸（由 PuzzlePiece 在图片加载/旋转时更新）
  const pieceDimensions = reactive(new Map<number, { width: number; height: number }>())

  // 组管理
  let nextGroupId = 1

  // ── 辅助 ──
  function _updatePiece(imageId: number, updates: Partial<PuzzlePieceState>) {
    const piece = pieces.get(imageId)
    if (!piece) return
    Object.assign(piece, updates)
    pieces.set(imageId, piece)
  }

  function _getDisplayWidth(piece: PuzzlePieceState): number {
    return pieceDimensions.get(piece.image_id)?.width ?? 200
  }

  function _getDisplayHeight(piece: PuzzlePieceState): number {
    return pieceDimensions.get(piece.image_id)?.height ?? 200
  }

  /** PuzzlePiece 调用：更新碎片显示尺寸 */
  function setPieceDimensions(imageId: number, width: number, height: number) {
    pieceDimensions.set(imageId, { width, height })
  }

  // ── 计算属性 ──
  const placedCount = computed(() => {
    let count = 0
    pieces.forEach(p => { if (p.placed) count++ })
    return count
  })

  const totalCount = computed(() => pieces.size)

  const selectedPiece = computed(() => {
    const firstId = selectedPieceIds.values().next().value
    if (firstId === undefined) return null
    return pieces.get(firstId) ?? null
  })

  const hasSelection = computed(() => selectedPieceIds.size > 0)

  const unplacedImages = computed(() => {
    const placed = new Set<number>()
    pieces.forEach((p, id) => { if (p.placed) placed.add(id) })
    return images.value.filter(img => !placed.has(img.id))
  })

  // ── 组管理 ──

  /** 获取碎片所在组的所有成员 ID（包括自身） */
  function getGroupMembers(imageId: number): number[] {
    const piece = pieces.get(imageId)
    if (!piece || !piece.placed || piece.group_id === null) return [imageId]
    const members: number[] = []
    pieces.forEach((p, id) => {
      if (p.group_id === piece.group_id && p.placed) members.push(id)
    })
    return members.length > 0 ? members : [imageId]
  }

  /** 碎片是否属于某个组（有同伴） */
  function isInGroup(imageId: number): boolean {
    const piece = pieces.get(imageId)
    if (!piece || piece.group_id === null) return false
    let count = 0
    pieces.forEach(p => {
      if (p.group_id === piece.group_id && p.placed) count++
    })
    return count > 1
  }

  /** 合并两个碎片到同一组 */
  function mergeIntoGroup(a: number, b: number) {
    const pieceA = pieces.get(a)
    const pieceB = pieces.get(b)
    if (!pieceA || !pieceB) return
    if (pieceA.group_id !== null && pieceB.group_id !== null) {
      if (pieceA.group_id === pieceB.group_id) return
      // 把 B 的组合并到 A 的组
      const targetGid = pieceA.group_id
      pieces.forEach((p, id) => {
        if (p.group_id === pieceB.group_id) {
          _updatePiece(id, { group_id: targetGid })
        }
      })
    } else if (pieceA.group_id !== null) {
      _updatePiece(b, { group_id: pieceA.group_id })
    } else if (pieceB.group_id !== null) {
      _updatePiece(a, { group_id: pieceB.group_id })
    } else {
      const gid = nextGroupId++
      _updatePiece(a, { group_id: gid })
      _updatePiece(b, { group_id: gid })
    }
    dirty.value = true
  }

  /** 解散碎片所在组 */
  function ungroupAll(imageId: number) {
    const piece = pieces.get(imageId)
    if (!piece || piece.group_id === null) return
    const gid = piece.group_id
    pieces.forEach((p, id) => {
      if (p.group_id === gid) {
        _updatePiece(id, { group_id: null })
      }
    })
    dirty.value = true
  }

  /** 判断两碎片边缘是否相邻 */
  function _areAdjacent(a: PuzzlePieceState, b: PuzzlePieceState): boolean {
    const aw = _getDisplayWidth(a), ah = _getDisplayHeight(a)
    const bw = _getDisplayWidth(b), bh = _getDisplayHeight(b)
    const ar = { l: a.x, r: a.x + aw, t: a.y, b: a.y + ah }
    const br = { l: b.x, r: b.x + bw, t: b.y, b: b.y + bh }

    // 垂直相邻（A右边≈B左边 或反过来），需有垂直重叠
    const hOverlap = Math.min(ar.b, br.b) - Math.max(ar.t, br.t)
    if (hOverlap > 10) {
      if (Math.abs(ar.r - br.l) < ADJACENCY_THRESHOLD) return true
      if (Math.abs(br.r - ar.l) < ADJACENCY_THRESHOLD) return true
    }
    // 水平相邻（A下边≈B上边 或反过来），需有水平重叠
    const vOverlap = Math.min(ar.r, br.r) - Math.max(ar.l, br.l)
    if (vOverlap > 10) {
      if (Math.abs(ar.b - br.t) < ADJACENCY_THRESHOLD) return true
      if (Math.abs(br.b - ar.t) < ADJACENCY_THRESHOLD) return true
    }
    return false
  }

  /** 检查所有已放置碎片的相邻关系并合并组 */
  function _checkAndMergeAdjacent() {
    const placed: PuzzlePieceState[] = []
    pieces.forEach(p => { if (p.placed) placed.push(p) })
    for (let i = 0; i < placed.length; i++) {
      for (let j = i + 1; j < placed.length; j++) {
        if (_areAdjacent(placed[i], placed[j])) {
          mergeIntoGroup(placed[i].image_id, placed[j].image_id)
        }
      }
    }
  }

  // ── 选择操作 ──

  /** 选中/取消选中碎片（Ctrl/Shift 多选，自动包含组内成员） */
  function toggleSelectPiece(imageId: number, multi: boolean) {
    const groupMembers = getGroupMembers(imageId)
    if (multi) {
      const allSelected = groupMembers.every(id => selectedPieceIds.has(id))
      if (allSelected) {
        groupMembers.forEach(id => selectedPieceIds.delete(id))
      } else {
        groupMembers.forEach(id => selectedPieceIds.add(id))
      }
    } else {
      selectedPieceIds.clear()
      groupMembers.forEach(id => selectedPieceIds.add(id))
    }
  }

  function selectAll() {
    selectedPieceIds.clear()
    pieces.forEach((p, id) => {
      if (p.placed) selectedPieceIds.add(id)
    })
  }

  function deselectAll() {
    selectedPieceIds.clear()
  }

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

    const newPieces = new Map<number, PuzzlePieceState>()
    for (const p of detail.pieces) {
      newPieces.set(p.image_id, { group_id: null, ...p })
    }
    pieces.clear()
    for (const [id, p] of newPieces) {
      pieces.set(id, p)
    }
    selectedPieceIds.clear()
    dirty.value = false
    lastSavedAt.value = new Date()

    // 加载后重算 nextGroupId（避免与已有 group_id 冲突）
    let maxGid = 0
    pieces.forEach(p => { if (p.group_id !== null && p.group_id > maxGid) maxGid = p.group_id })
    nextGroupId = maxGid + 1
  }

  // ── 碎片操作 ──
  function placePiece(imageId: number, x: number, y: number) {
    const piece = pieces.get(imageId)
    if (!piece) return
    let maxZ = 0
    pieces.forEach(p => { if (p.z_index > maxZ) maxZ = p.z_index })
    _updatePiece(imageId, { placed: true, x, y, z_index: maxZ + 1 })
    selectedPieceIds.clear()
    selectedPieceIds.add(imageId)
    _checkAndMergeAdjacent()
    dirty.value = true
  }

  function movePiece(imageId: number, x: number, y: number) {
    _updatePiece(imageId, { x, y })
    dirty.value = true
  }

  /** 移动所有选中碎片（dx/dy 增量） */
  function moveSelectedPieces(dx: number, dy: number) {
    selectedPieceIds.forEach(id => {
      const piece = pieces.get(id)
      if (piece && piece.placed) {
        _updatePiece(id, { x: piece.x + dx, y: piece.y + dy })
      }
    })
    dirty.value = true
  }

  /** 带吸附的碎片移动（单碎片拖动时使用） */
  function movePieceWithSnap(imageId: number, x: number, y: number) {
    if (!snapEnabled.value) {
      _updatePiece(imageId, { x, y })
      dirty.value = true
      snapGuides.value = []
      return
    }

    const piece = pieces.get(imageId)
    if (!piece) return

    const w = _getDisplayWidth(piece)
    const h = _getDisplayHeight(piece)
    const movingEdges = {
      left: x, right: x + w, top: y, bottom: y + h,
      centerX: x + w / 2, centerY: y + h / 2,
    }

    let snappedX = x
    let snappedY = y
    const guides: { type: 'horizontal' | 'vertical'; position: number }[] = []

    pieces.forEach((other, otherId) => {
      if (otherId === imageId || !other.placed) return
      // 跳过同组碎片（同组之间不需要吸附）
      if (piece.group_id !== null && piece.group_id === other.group_id) return

      const ow = _getDisplayWidth(other)
      const oh = _getDisplayHeight(other)
      const otherEdges = {
        left: other.x, right: other.x + ow, top: other.y, bottom: other.y + oh,
        centerX: other.x + ow / 2, centerY: other.y + oh / 2,
      }

      // 垂直方向对齐
      const vChecks: { moving: number; fixed: number }[] = [
        { moving: movingEdges.left, fixed: otherEdges.left },
        { moving: movingEdges.right, fixed: otherEdges.right },
        { moving: movingEdges.left, fixed: otherEdges.right },
        { moving: movingEdges.right, fixed: otherEdges.left },
        { moving: movingEdges.centerX, fixed: otherEdges.centerX },
      ]
      for (const check of vChecks) {
        const diff = check.moving - check.fixed
        if (Math.abs(diff) < SNAP_THRESHOLD) {
          snappedX = x - diff
          guides.push({ type: 'vertical', position: check.fixed })
          break
        }
      }

      // 水平方向对齐
      const hChecks: { moving: number; fixed: number }[] = [
        { moving: movingEdges.top, fixed: otherEdges.top },
        { moving: movingEdges.bottom, fixed: otherEdges.bottom },
        { moving: movingEdges.top, fixed: otherEdges.bottom },
        { moving: movingEdges.bottom, fixed: otherEdges.top },
        { moving: movingEdges.centerY, fixed: otherEdges.centerY },
      ]
      for (const check of hChecks) {
        const diff = check.moving - check.fixed
        if (Math.abs(diff) < SNAP_THRESHOLD) {
          snappedY = y - diff
          guides.push({ type: 'horizontal', position: check.fixed })
          break
        }
      }
    })

    _updatePiece(imageId, { x: snappedX, y: snappedY })
    snapGuides.value = guides
    dirty.value = true
  }

  /** 清除吸附辅助线 */
  function clearSnapGuides() {
    snapGuides.value = []
  }

  /** 拖拽结束：检查相邻并合并组 */
  function endDrag(imageId: number) {
    _checkAndMergeAdjacent()
    clearSnapGuides()
  }

  function rotatePiece(imageId: number, clockwise = true) {
    const targets = selectedPieceIds.has(imageId) ? [...selectedPieceIds] : [imageId]
    for (const id of targets) {
      const piece = pieces.get(id)
      if (!piece) continue
      const rotation = clockwise
        ? ((piece.rotation + 90) % 360) as 0 | 90 | 180 | 270
        : ((piece.rotation + 270) % 360) as 0 | 90 | 180 | 270
      _updatePiece(id, { rotation })
    }
    dirty.value = true
  }

  function unplacePiece(imageId: number) {
    const defaultZ = images.value.find(i => i.id === imageId)?.page_number ?? 0
    _updatePiece(imageId, { placed: false, x: 0, y: 0, z_index: defaultZ, group_id: null })
    selectedPieceIds.delete(imageId)
    dirty.value = true
  }

  function bringToFront(imageId: number) {
    let maxZ = 0
    pieces.forEach(p => { if (p.z_index > maxZ) maxZ = p.z_index })
    const targets = selectedPieceIds.has(imageId) ? [...selectedPieceIds] : [imageId]
    targets.forEach((id, i) => {
      _updatePiece(id, { z_index: maxZ + 1 + i })
    })
    dirty.value = true
  }

  function selectPiece(imageId: number | null) {
    selectedPieceIds.clear()
    if (imageId !== null) {
      const groupMembers = getGroupMembers(imageId)
      groupMembers.forEach(id => selectedPieceIds.add(id))
    }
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
        group_id: p.group_id,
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
    selectedPieceIds.clear()
    loading.value = false
    saving.value = false
    lastSavedAt.value = null
    dirty.value = false
    sessions.value = []
    snapGuides.value = []
    pieceDimensions.clear()
    nextGroupId = 1
  }

  return {
    // state
    sessionId, mapId, mapTitle, pieces, images, viewport,
    canvasWidth, canvasHeight, selectedPieceIds,
    loading, saving, lastSavedAt, dirty, sessions,
    snapEnabled, snapGuides, pieceDimensions,
    // computed
    placedCount, totalCount, selectedPiece, hasSelection, unplacedImages,
    // actions
    fetchSessions, createSession, loadSession,
    placePiece, movePiece, moveSelectedPieces, movePieceWithSnap,
    rotatePiece, unplacePiece,
    bringToFront, selectPiece, toggleSelectPiece, selectAll, deselectAll,
    setViewport, clearSnapGuides, setPieceDimensions,
    endDrag, getGroupMembers, isInGroup, ungroupAll,
    mergeIntoGroup,
    save, deleteSession, reset,
  }
})
