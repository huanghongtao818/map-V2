// 基础分类类型
export interface BaseCategory {
  id: number
  name: string
  description?: string
  order?: number
}

// 历史时期
export interface HistoricalPeriod extends BaseCategory {}

// 地理区域
export interface GeographicRegion extends BaseCategory {
  parent?: GeographicRegion | null
  parent_name?: string
  children?: GeographicRegion[]
}

// 地图类型
export interface MapType extends BaseCategory {
  map_count?: number
  avg_rating?: number
  description?: string
}

// 地图主题
export interface MapTheme extends BaseCategory {}

// 制图者
export interface Cartographer {
  id: number
  name: string
  type: 'person' | 'organization'
  description?: string
  period?: string
}

// 地图语言
export interface MapLanguage {
  id: number
  name: string
  code: string
}

// 投影方式
export interface ProjectionType extends BaseCategory {}

// 比例尺级别
export interface ScaleLevel extends BaseCategory {
  range_start?: number
  range_end?: number
}

// 用户信息
export interface User {
  id: number
  username: string
  email?: string
  avatar?: string
}

// 地图评论
export interface MapComment {
  id: number
  user: User
  map: number
  content: string
  rating: number
  created_at: string
}

// 地图多图项
export interface MapImageItem {
  id: number
  page_number: number
  image_url: string | null
  thumbnail_url: string | null
  resolution: string
  file_size: string
  original_path?: string
  // AI 识别逐页结果
  page_type?: string          // cover|contents|atlas_page|text_page|back_cover
  page_description?: string   // AI识别的页面描述
  page_keywords?: string      // 页面关键词
  rotation?: number           // 图片旋转角度：0/90/180/270
  created_at: string
}

// 地图列表项
export interface MapListItem {
  id: number
  title: string
  subtitle?: string
  thumbnail_url: string | null
  map_file_url: string | null
  historical_period_name: string
  map_type_name: string
  cartographer_name: string
  view_count: number
  average_rating: number
  created_at: string
  image_count?: number
  is_collected?: boolean
}

// 地图详情
export interface MapDetail {
  id: number
  title: string
  subtitle?: string
  description: string
  keywords: string
  
  // 分类信息
  historical_period: HistoricalPeriod
  geographic_regions: GeographicRegion[]
  map_type: MapType
  themes: MapTheme[]
  cartographer: Cartographer
  language: MapLanguage
  projection?: ProjectionType
  scale_level?: ScaleLevel
  
  // 制图信息
  publisher?: string
  publication_date?: string
  version?: string
  copyright_info?: string
  
  // 地理信息
  coverage_area?: string
  coordinates?: string
  scale?: string
  
  // 历史信息
  related_events?: string
  cultural_context?: string
  
  // 技术信息
  file_format: string
  resolution: string
  file_size: string
  color_mode: 'color' | 'bw'
  
  // 文件信息
  map_file_url: string | null
  thumbnail_url?: string | null

  // 多图信息
  images: MapImageItem[]
  image_count: number

  // AI识别深度
  ai_recognition_depth?: '' | 'cover_only' | 'sampled' | 'full'

  // 统计信息
  view_count: number
  download_count: number
  average_rating: number
  is_collected?: boolean
  
  // 时间信息
  created_at: string
  updated_at: string
  
  // 关联信息
  comments: MapComment[]
}

// 地图收藏
export interface MapCollection {
  id: number
  user: number
  map: MapListItem
  collected_at: string
}

// 浏览历史
export interface MapViewHistory {
  id: number
  user: number
  map: MapListItem
  viewed_at: string
}

// 分类统计
export interface CategoryStats {
  category: string
  count: number
  percentage: number
}

// 评分分布
export interface RatingDistribution {
  rating: number
  count: number
}

// 地图统计信息
export interface MapStats {
  total_maps: number
  by_period: CategoryStats[]
  by_type: CategoryStats[]
  by_language: CategoryStats[]
  rating_distribution: RatingDistribution[]
}

// 分类数据
export interface Categories {
  historical_periods: HistoricalPeriod[]
  geographic_regions: GeographicRegion[]
  map_types: MapType[]
  themes: MapTheme[]
  cartographers: Cartographer[]
  languages: MapLanguage[]
  projections: ProjectionType[]
  scale_levels: ScaleLevel[]
}

// 查询参数
export interface MapQueryParams {
  page?: number
  page_size?: number
  search?: string
  historical_period?: number
  historical_period_search?: string
  geographic_region?: number
  map_type?: number
  theme?: number
  cartographer?: number
  language?: number
  projection?: number
  scale_level?: number
  min_rating?: number
  max_rating?: number
  start_date?: string
  end_date?: string
  ordering?: string
}

// API响应格式
export interface ApiResponse<T> {
  data: T
  total?: number
  page?: number
  page_size?: number
  message?: string
}
