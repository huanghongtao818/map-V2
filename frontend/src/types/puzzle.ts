// 拼图功能相关类型定义

/** 单张碎片在工作区中的状态 */
export interface PuzzlePieceState {
  image_id: number
  x: number
  y: number
  rotation: number  // 0 | 90 | 180 | 270
  placed: boolean
  z_index: number
  group_id: number | null  // 吸附/相邻自动成组，同组碎片一起移动
}

/** 视口状态 */
export interface PuzzleViewport {
  zoom: number
  panX: number
  panY: number
}

/** 拼图会话（列表项） */
export interface PuzzleSessionItem {
  id: number
  name: string
  map: number
  map_title: string
  is_completed: boolean
  placed_count: number
  total_count: number
  created_at: string
  updated_at: string
}

/** 拼图会话（详情） */
export interface PuzzleSessionDetail {
  id: number
  name: string
  map: number
  map_title: string
  state: PuzzleSessionState
  canvas_width: number
  canvas_height: number
  is_completed: boolean
  pieces: PuzzlePieceState[]
  images: import('./map').MapImageItem[]
  viewport: PuzzleViewport
  created_at: string
  updated_at: string
}

/** state JSONField 完整结构 */
export interface PuzzleSessionState {
  pieces: Record<string, Omit<PuzzlePieceState, 'image_id'>>
  viewport: PuzzleViewport
}

/** 导出选项 */
export interface PuzzleExportOptions {
  format: 'png' | 'jpeg'
  background: 'white' | 'transparent'
}
