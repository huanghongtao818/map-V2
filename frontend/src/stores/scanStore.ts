/**
 * 扫描任务状态管理
 */
import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import { scanAPI, type ScanTask, type ScanItem } from '@/api/scan'

export const useScanStore = defineStore('scan', () => {
  // 状态
  const tasks = ref<ScanTask[]>([])
  const currentTask = ref<ScanTask | null>(null)
  const items = ref<ScanItem[]>([])
  const loading = ref(false)
  const error = ref<string | null>(null)

  // 是否正在处理中
  const isProcessing = computed(() => {
    return currentTask.value?.status === 'processing' ||
           currentTask.value?.status === 'scanning'
  })

  // 任务进度
  const progress = computed(() => {
    if (!currentTask.value) return 0
    return currentTask.value.progress_percentage
  })

  // 统计信息
  const statistics = computed(() => {
    if (!currentTask.value) return null
    return {
      total: currentTask.value.total_folders,
      processed: currentTask.value.processed_count,
      success: currentTask.value.success_count,
      failed: currentTask.value.failed_count,
      skipped: currentTask.value.skipped_count
    }
  })

  /**
   * 加载任务列表
   */
  async function loadTasks(statusFilter?: string) {
    loading.value = true
    error.value = null
    try {
      const result = await scanAPI.getScanTasks(statusFilter ? { status: statusFilter } : undefined)
      tasks.value = result.results
    } catch (err: any) {
      error.value = err.response?.data?.error || err.message || '加载任务列表失败'
      throw err
    } finally {
      loading.value = false
    }
  }

  /**
   * 加载单个任务详情
   */
  async function loadTask(taskId: string) {
    loading.value = true
    error.value = null
    try {
      currentTask.value = await scanAPI.getScanTask(taskId)
      return currentTask.value
    } catch (err: any) {
      error.value = err.response?.data?.error || err.message || '加载任务详情失败'
      throw err
    } finally {
      loading.value = false
    }
  }

  /**
   * 创建扫描任务
   */
  async function createTask(data: { source_directory: string; skip_existing?: boolean }) {
    loading.value = true
    error.value = null
    try {
      const task = await scanAPI.createScanTask({
        source_directory: data.source_directory,
        skip_existing: data.skip_existing ?? true,
        auto_confirm_high_confidence: false,
        confidence_threshold: 0.9,
        max_retries: 3
      })
      tasks.value.unshift(task)
      return task
    } catch (err: any) {
      error.value = err.response?.data?.error || err.message || '创建任务失败'
      throw err
    } finally {
      loading.value = false
    }
  }

  /**
   * 启动扫描
   */
  async function startScan(taskId: string) {
    loading.value = true
    error.value = null
    try {
      const result = await scanAPI.startScan(taskId)
      if (currentTask.value?.task_id === taskId) {
        currentTask.value = result.task
      }
      // 更新任务列表中的对应任务
      const index = tasks.value.findIndex(t => t.task_id === taskId)
      if (index !== -1) {
        tasks.value[index] = result.task
      }
      return result
    } catch (err: any) {
      error.value = err.response?.data?.error || err.message || '启动扫描失败'
      throw err
    } finally {
      loading.value = false
    }
  }

  /**
   * 暂停任务
   */
  async function pauseTask(taskId: string) {
    loading.value = true
    error.value = null
    try {
      const result = await scanAPI.pauseTask(taskId)
      if (currentTask.value?.task_id === taskId) {
        currentTask.value = result.task
      }
      const index = tasks.value.findIndex(t => t.task_id === taskId)
      if (index !== -1) {
        tasks.value[index] = result.task
      }
      return result
    } catch (err: any) {
      error.value = err.response?.data?.error || err.message || '暂停任务失败'
      throw err
    } finally {
      loading.value = false
    }
  }

  /**
   * 继续任务
   */
  async function resumeTask(taskId: string) {
    loading.value = true
    error.value = null
    try {
      const result = await scanAPI.resumeTask(taskId)
      if (currentTask.value?.task_id === taskId) {
        currentTask.value = result.task
      }
      const index = tasks.value.findIndex(t => t.task_id === taskId)
      if (index !== -1) {
        tasks.value[index] = result.task
      }
      return result
    } catch (err: any) {
      error.value = err.response?.data?.error || err.message || '继续任务失败'
      throw err
    } finally {
      loading.value = false
    }
  }

  /**
   * 处理下一项
   */
  async function processNext(taskId: string) {
    error.value = null
    try {
      const result = await scanAPI.processNext(taskId)
      if (currentTask.value?.task_id === taskId) {
        currentTask.value = result.task
      }
      const index = tasks.value.findIndex(t => t.task_id === taskId)
      if (index !== -1) {
        tasks.value[index] = result.task
      }
      return result
    } catch (err: any) {
      error.value = err.response?.data?.error || err.message || '处理失败'
      throw err
    }
  }

  /**
   * 加载扫描项列表
   */
  async function loadItems(taskId: string, statusFilter?: string) {
    loading.value = true
    error.value = null
    try {
      const result = await scanAPI.getScanItems(taskId, statusFilter)
      items.value = result.items
      return result
    } catch (err: any) {
      error.value = err.response?.data?.error || err.message || '加载扫描项失败'
      throw err
    } finally {
      loading.value = false
    }
  }

  /**
   * 刷新当前任务状态
   */
  async function refreshCurrentTask() {
    if (!currentTask.value) return
    await loadTask(currentTask.value.task_id)
  }

  /**
   * 清除当前任务
   */
  function clearCurrentTask() {
    currentTask.value = null
    items.value = []
  }

  return {
    // 状态
    tasks,
    currentTask,
    items,
    loading,
    error,
    // 计算属性
    isProcessing,
    progress,
    statistics,
    // 方法
    loadTasks,
    loadTask,
    createTask,
    startScan,
    pauseTask,
    resumeTask,
    processNext,
    loadItems,
    refreshCurrentTask,
    clearCurrentTask
  }
})
