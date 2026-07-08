import api from './index'
import type { PuzzleSessionItem, PuzzleSessionDetail } from '@/types/puzzle'

export const puzzleApi = {
  /** 列出当前用户该地图的拼图会话 */
  listSessions(mapId: number) {
    return api.get<{ data: PuzzleSessionItem[] }>(`/api/maps/${mapId}/puzzle/`)
  },

  /** 创建新拼图会话 */
  createSession(mapId: number, name = '') {
    return api.post<{ data: PuzzleSessionDetail }>(`/api/maps/${mapId}/puzzle/`, { name })
  },

  /** 加载会话详情（含碎片状态和图片URL） */
  getSession(sessionId: number) {
    return api.get<{ data: PuzzleSessionDetail }>(`/api/puzzle/${sessionId}/`)
  },

  /** 更新会话状态（自动保存） */
  updateSession(sessionId: number, data: Partial<Pick<PuzzleSessionDetail, 'state' | 'name' | 'is_completed' | 'canvas_width' | 'canvas_height'>>) {
    return api.patch<{ data: PuzzleSessionDetail }>(`/api/puzzle/${sessionId}/`, data)
  },

  /** 删除会话 */
  deleteSession(sessionId: number) {
    return api.delete(`/api/puzzle/${sessionId}/`)
  },

  /** 服务端导出（大图兜底） */
  exportImage(sessionId: number, format: 'png' | 'jpeg' = 'png') {
    return api.post(`/api/puzzle/${sessionId}/export/`, { format }, { responseType: 'blob' })
  },
}
