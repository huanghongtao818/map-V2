import api from './index'
import type { 
  MapQueryParams, 
  ApiResponse, 
  MapListItem, 
  MapDetail,
  MapComment,
  Categories,
  MapStats
} from '@/types/map'

export const mapApi = {
  // 获取地图列表
  getMaps(params: MapQueryParams): Promise<ApiResponse<MapListItem[]>> {
    console.log('Fetching maps with params:', params)
    return api.get('/api/maps/', { params })
  },

  // 获取地图详情
  getMapDetail(id: number): Promise<ApiResponse<MapDetail>> {
    console.log('Fetching map detail:', id)
    return api.get(`/api/maps/${id}/`)
  },

  // 获取地图评论
  getMapComments(mapId: number, page: number = 1): Promise<ApiResponse<MapComment[]>> {
    console.log('Fetching map comments:', mapId, page)
    return api.get(`/api/maps/${mapId}/comments/`, { params: { page } })
  },

  // 添加评论
  addComment(mapId: number, data: { content: string; rating: number }): Promise<ApiResponse<MapComment>> {
    console.log('Adding comment:', mapId, data)
    return api.post(`/api/maps/${mapId}/comments/`, data)
  },

  // 收藏地图
  toggleCollection(mapId: number): Promise<ApiResponse<{ status: string }>> {
    console.log('Toggling collection:', mapId)
    return api.post(`/api/maps/${mapId}/toggle_collection/`)
  },

  // 记录下载
  recordDownload(mapId: number): Promise<ApiResponse<{ status: string }>> {
    console.log('Recording download:', mapId)
    return api.post(`/api/maps/${mapId}/download/`)
  },

  // 获取所有分类信息
  getCategories(): Promise<ApiResponse<Categories>> {
    console.log('Fetching categories')
    return api.get('/api/maps/categories/')
  },

  // 获取地图统计信息
  getMapStats(): Promise<ApiResponse<MapStats>> {
    console.log('Fetching map stats')
    return api.get('/api/maps/stats/')
  },

  // 获取历史时期列表
  getPeriods(): Promise<ApiResponse<Categories['historical_periods']>> {
    console.log('Fetching periods')
    return api.get('/api/periods/')
  },

  // 获取地理区域列表
  getRegions(): Promise<ApiResponse<Categories['geographic_regions']>> {
    console.log('Fetching regions')
    return api.get('/api/regions/')
  },

  // 获取历史时期列表
  getHistoricalPeriods(): Promise<ApiResponse<Categories['historical_periods']>> {
    console.log('Fetching historical periods')
    return api.get('/api/periods/')
  },

  // 获取地图类型列表
  getMapTypes(): Promise<ApiResponse<Categories['map_types']>> {
    console.log('Fetching map types')
    return api.get('/api/types/')
  },

  // 获取主题列表
  getThemes(): Promise<ApiResponse<Categories['themes']>> {
    console.log('Fetching themes')
    return api.get('/api/themes/')
  },

  // 获取制图者列表
  getCartographers(): Promise<ApiResponse<Categories['cartographers']>> {
    console.log('Fetching cartographers')
    return api.get('/api/cartographers/')
  },

  // 获取语言列表
  getLanguages(): Promise<ApiResponse<Categories['languages']>> {
    console.log('Fetching languages')
    return api.get('/api/languages/')
  },

  // 获取投影方式列表
  getProjections(): Promise<ApiResponse<Categories['projections']>> {
    console.log('Fetching projections')
    return api.get('/api/projections/')
  },

  // 获取比例尺级别列表
  getScaleLevels(): Promise<ApiResponse<Categories['scale_levels']>> {
    console.log('Fetching scale levels')
    return api.get('/api/scales/')
  },

  // 创建新地图
  createMap(data: FormData): Promise<ApiResponse<MapDetail>> {
    console.log('Creating map')
    return api.post('/api/maps/', data, {
      headers: {
        'Content-Type': 'multipart/form-data'
      }
    })
  },

  // 更新地图
  updateMap(id: number, data: FormData): Promise<ApiResponse<MapDetail>> {
    console.log('Updating map:', id)
    return api.patch(`/api/maps/${id}/`, data, {
      headers: {
        'Content-Type': 'multipart/form-data'
      }
    })
  },

  // 删除地图
  deleteMap(id: number): Promise<void> {
    console.log('Deleting map:', id)
    return api.delete(`/api/maps/${id}/`)
  },

  // 删除评论
  deleteComment(id: number): Promise<void> {
    console.log('Deleting comment:', id)
    return api.delete(`/api/comments/${id}/`)
  },

  // 地图导入相关API
  importMapData(data: any): Promise<ApiResponse<{ count: number; maps: any[] }>> {
    console.log('Importing map data:', data)
    return api.post('/api/maps/import/', data)
  },

  // 获取导入模板
  getImportTemplate(): Promise<ApiResponse<any[]>> {
    console.log('Getting import template')
    return api.get('/api/maps/import/template/')
  },

  // 解析Word内容
  parseWordContent(content: string): Promise<ApiResponse<{ maps: any[] }>> {
    console.log('Parsing word content')
    return api.post('/api/maps/parse-word/', { word_content: content })
  }
}
