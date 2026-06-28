/**
 * 扫描任务相关API
 */
import api from './index'

const API_BASE = '/api'

export interface ScanTask {
  id: number
  task_id: string
  source_directory: string
  status: 'pending' | 'scanning' | 'processing' | 'completed' | 'failed' | 'paused'
  skip_existing: boolean
  auto_confirm_high_confidence: boolean
  confidence_threshold: number
  max_retries: number
  total_folders: number
  processed_count: number
  success_count: number
  failed_count: number
  skipped_count: number
  progress_percentage: number
  created_at: string
  started_at?: string
  completed_at?: string
  error_log: string
}

export interface ScanItem {
  id: number
  task: number
  folder_name: string
  folder_path: string
  image_file: string
  image_path: string
  status: 'pending' | 'processing' | 'completed' | 'failed' | 'skipped'
  ai_confidence?: number
  ai_result?: any
  error_message: string
  manually_edited: boolean
  map_record?: number
  created_at: string
}

export interface CreateScanTaskRequest {
  source_directory: string
  skip_existing?: boolean
  auto_confirm_high_confidence?: boolean
  confidence_threshold?: number
  max_retries?: number
}

export interface DirectoryValidationResponse {
  valid: boolean
  error?: string
  estimate?: {
    folder_count: number
    file_count: number
    estimated_seconds: number
    estimated_display: string
  }
}

class ScanAPI {
  /**
   * 验证目录是否可访问
   */
  async validateDirectory(directory: string): Promise<DirectoryValidationResponse> {
    const response = await api.post(`${API_BASE}/scan/tasks/validate_directory/`, {
      directory
    })
    return response
  }

  /**
   * 创建扫描任务
   */
  async createScanTask(data: CreateScanTaskRequest): Promise<ScanTask> {
    const response = await api.post(`${API_BASE}/scan/tasks/`, data)
    return response
  }

  /**
   * 获取扫描任务列表
   */
  async getScanTasks(params?: { status?: string }): Promise<{ results: ScanTask[]; count: number }> {
    const response = await api.get(`${API_BASE}/scan/tasks/`, { params })
    return response
  }

  /**
   * 获取单个扫描任务详情
   */
  async getScanTask(taskId: string): Promise<ScanTask> {
    const response = await api.get(`${API_BASE}/scan/tasks/${taskId}/`)
    return response
  }

  /**
   * 启动扫描
   */
  async startScan(taskId: string): Promise<{
    success: boolean
    task: ScanTask
    folders_found: number
    items_created: number
    errors: string[]
  }> {
    const response = await api.post(`${API_BASE}/scan/tasks/${taskId}/start_scan/`)
    return response
  }

  /**
   * 暂停任务
   */
  async pauseTask(taskId: string): Promise<{ success: boolean; task: ScanTask }> {
    const response = await api.post(`${API_BASE}/scan/tasks/${taskId}/pause/`)
    return response
  }

  /**
   * 继续任务
   */
  async resumeTask(taskId: string): Promise<{ success: boolean; task: ScanTask }> {
    const response = await api.post(`${API_BASE}/scan/tasks/${taskId}/resume/`)
    return response
  }

  /**
   * 处理下一个待识别项
   */
  async processNext(taskId: string): Promise<{
    success: boolean
    task: ScanTask
    item?: ScanItem
    error?: string
    complete?: boolean
  }> {
    const response = await api.post(`${API_BASE}/scan/tasks/${taskId}/process_next/`)
    return response
  }

  /**
   * 重试失败的项
   */
  async retryFailed(taskId: string): Promise<{ success: boolean; message: string; task: ScanTask }> {
    const response = await api.post(`${API_BASE}/scan/tasks/${taskId}/retry_failed/`)
    return response
  }

  /**
   * 获取任务的扫描项列表
   */
  async getScanItems(taskId: string, status?: string): Promise<{ items: ScanItem[]; total: number }> {
    const params = status ? { status } : {}
    const response = await api.get(`${API_BASE}/scan/tasks/${taskId}/items/`, { params })
    return response
  }

  /**
   * 获取单个扫描项详情
   */
  async getScanItem(itemId: number): Promise<ScanItem> {
    const response = await api.get(`${API_BASE}/scan/items/${itemId}/`)
    return response
  }

  /**
   * 重新处理扫描项
   */
  async reprocessItem(itemId: number): Promise<{ success: boolean; item: ScanItem; error?: string }> {
    const response = await api.post(`${API_BASE}/scan/items/${itemId}/reprocess/`)
    return response
  }

  /**
   * 获取扫描项关联的地图详情
   */
  async getScanItemMap(itemId: number): Promise<{ scan_item: ScanItem; map: any }> {
    const response = await api.get(`${API_BASE}/scan/items/${itemId}/map_detail/`)
    return response
  }

  /**
   * 删除单个任务
   */
  async deleteTask(taskId: string, options: {
    deleteItems?: boolean
    deleteMaps?: boolean
  } = {}): Promise<{
    success: boolean
    deleted: number
    itemsDeleted: number
    mapsDeleted: number
  }> {
    const response = await api.post(`${API_BASE}/scan/tasks/${taskId}/delete_task/`, {
      options
    })
    return response
  }

  /**
   * 批量清理任务
   */
  async batchClean(params: {
    taskIds?: string[]
    options?: {
      deleteItems?: boolean
      deleteMaps?: boolean
    }
    scope?: 'selected' | 'old_failed' | 'all_old'
    keepRecent?: number
  }): Promise<{
    success: boolean
    deleted: number
    itemsDeleted: number
    mapsDeleted: number
  }> {
    const response = await api.post(`${API_BASE}/scan/tasks/batch_clean/`, params)
    return response
  }
}

export const scanAPI = new ScanAPI()
