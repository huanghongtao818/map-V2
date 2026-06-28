<template>
  <div class="ai-center">
    <div class="page-header">
      <h1>🤖 AI 识别中心</h1>
      <el-button @click="loadTasks" :loading="loading" icon="Refresh">刷新</el-button>
    </div>

    <!-- 启动新任务区域 -->
    <el-card class="task-card">
      <template #header>
        <div class="card-header">
          <span>启动新的识别任务</span>
        </div>
      </template>

      <el-form :model="taskForm" label-width="120px">
        <el-form-item label="地图源目录">
          <el-input
            v-model="taskForm.directory"
            placeholder="请输入地图文件夹所在目录，如 /mnt/part2/maps"
            clearable
          >
            <template #append>
              <el-button @click="validateDirectory" :loading="validating">
                验证
              </el-button>
            </template>
          </el-input>
        </el-form-item>

        <el-alert
          v-if="validationResult"
          :type="validationResult.valid ? 'success' : 'error'"
          :closable="false"
          style="margin-bottom: 16px"
        >
          <template v-if="validationResult.valid">
            <div>目录有效</div>
            <div v-if="validationResult.estimate" class="estimate-info">
              预计: {{ validationResult.estimate.folder_count }} 个文件夹,
              约 {{ validationResult.estimate.estimated_display }}
            </div>
          </template>
          <template v-else>
            {{ validationResult.error }}
          </template>
        </el-alert>

        <el-form-item label="识别选项">
          <el-checkbox v-model="taskForm.skipExisting">
            跳过已存在的地图（按文件夹名匹配）
          </el-checkbox>
          <br>
          <el-checkbox v-model="taskForm.autoConfirm" disabled>
            自动确认高置信度结果（>90%）
          </el-checkbox>
        </el-form-item>

        <el-form-item>
          <el-button
            type="primary"
            @click="startNewTask"
            :loading="creating"
            :disabled="!taskForm.directory"
            icon="VideoPlay"
          >
            启动扫描
          </el-button>
        </el-form-item>
      </el-form>
    </el-card>

    <!-- 当前任务状态 -->
    <el-card v-if="currentTask" class="task-card current-task-card">
      <template #header>
        <div class="card-header">
          <span>当前任务状态</span>
          <el-tag :type="getStatusType(currentTask.status)">
            {{ getStatusText(currentTask.status) }}
          </el-tag>
        </div>
      </template>

      <div class="task-info">
        <div class="task-meta">
          <span class="label">任务ID:</span>
          <span class="value">{{ currentTask.task_id }}</span>
        </div>
        <div class="task-meta">
          <span class="label">源目录:</span>
          <span class="value">{{ currentTask.source_directory }}</span>
        </div>
      </div>

      <!-- 进度条 -->
      <div class="progress-section">
        <!-- 状态提示 -->
        <el-alert
          v-if="currentTask.status === 'processing' && currentTask.processed_count === 0"
          type="info"
          :closable="false"
          style="margin-bottom: 12px"
        >
          扫描已完成，等待开始AI识别
        </el-alert>
        <el-alert
          v-else-if="currentTask.status === 'processing' && currentTask.processed_count < currentTask.total_folders"
          type="success"
          :closable="false"
          style="margin-bottom: 12px"
        >
          正在AI识别中... ({{ currentTask.processed_count }}/{{ currentTask.total_folders }})
        </el-alert>
        <el-alert
          v-else-if="currentTask.status === 'completed'"
          type="success"
          :closable="false"
          style="margin-bottom: 12px"
        >
          ✅ 任务已完成
        </el-alert>

        <el-progress
          :percentage="currentTask.progress_percentage"
          :status="getProgressStatus(currentTask.status)"
        />
        <div class="progress-text">
          {{ currentTask.processed_count }} / {{ currentTask.total_folders }}
          (成功: {{ currentTask.success_count }},
          失败: {{ currentTask.failed_count }},
          跳过: {{ currentTask.skipped_count }})
        </div>
      </div>

      <!-- 控制按钮 -->
      <div class="task-controls">
        <el-button
          v-if="currentTask.status === 'processing' && currentTask.processed_count === 0"
          @click="startRecognition"
          type="primary"
          icon="VideoPlay"
        >
          开始识别
        </el-button>
        <el-button
          v-if="currentTask.status === 'processing' && currentTask.processed_count > 0 && currentTask.processed_count < currentTask.total_folders"
          @click="pauseCurrentTask"
          icon="VideoPause"
        >
          暂停
        </el-button>
        <el-button
          v-if="currentTask.status === 'paused'"
          @click="resumeCurrentTask"
          type="primary"
          icon="VideoPlay"
        >
          继续
        </el-button>
        <el-button
          v-if="currentTask.failed_count > 0"
          @click="retryFailed"
          icon="RefreshRight"
        >
          重试失败项
        </el-button>
        <el-button
          @click="showTaskDetails"
          icon="View"
        >
          查看详情
        </el-button>
        <el-button
          @click="clearCurrentTask"
          icon="Close"
        >
          关闭
        </el-button>
      </div>

      <!-- 错误日志 -->
      <el-alert
        v-if="currentTask.error_log"
        type="error"
        title="错误日志"
        :closable="false"
        class="error-log"
      >
        <pre>{{ currentTask.error_log }}</pre>
      </el-alert>
    </el-card>

    <!-- 任务历史 -->
    <el-card class="task-card">
      <template #header>
        <div class="card-header">
          <span>任务历史</span>
          <router-link to="/admin/scan-tasks" v-if="tasks.length > 5">
            <el-button type="primary" link>查看全部 →</el-button>
          </router-link>
        </div>
      </template>

      <el-table :data="tasks.slice(0, 5)" stripe>
        <el-table-column prop="task_id" label="任务ID" width="150" />
        <el-table-column label="状态" width="100">
          <template #default="{ row }">
            <el-tag :type="getStatusType(row.status)" size="small">
              {{ getStatusText(row.status) }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="进度" width="200">
          <template #default="{ row }">
            <el-progress
              :percentage="row.progress_percentage"
              :stroke-width="8"
            />
          </template>
        </el-table-column>
        <el-table-column prop="source_directory" label="源目录" show-overflow-tooltip />
        <el-table-column label="创建时间" width="100">
          <template #default="{ row }">
            {{ formatTime(row.created_at) }}
          </template>
        </el-table-column>
        <el-table-column label="操作" width="150" fixed="right">
          <template #default="{ row }">
            <el-button
              type="primary"
              link
              size="small"
              @click="openTask(row)"
            >
              详情
            </el-button>
            <el-button
              type="danger"
              link
              size="small"
              @click="deleteTask(row)"
            >
              删除
            </el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <!-- 任务详情对话框 -->
    <el-dialog
      v-model="taskDetailsVisible"
      title="扫描任务详情"
      width="80%"
      :close-on-click-modal="false"
    >
      <div v-if="currentTask" class="task-details">
        <el-descriptions :column="2" border>
          <el-descriptions-item label="任务ID">{{ currentTask.task_id }}</el-descriptions-item>
          <el-descriptions-item label="状态">
            <el-tag :type="getStatusType(currentTask.status)">
              {{ getStatusText(currentTask.status) }}
            </el-tag>
          </el-descriptions-item>
          <el-descriptions-item label="源目录" :span="2">
            {{ currentTask.source_directory }}
          </el-descriptions-item>
          <el-descriptions-item label="总文件夹数">{{ currentTask.total_folders }}</el-descriptions-item>
          <el-descriptions-item label="已处理">{{ currentTask.processed_count }}</el-descriptions-item>
          <el-descriptions-item label="成功">{{ currentTask.success_count }}</el-descriptions-item>
          <el-descriptions-item label="失败">{{ currentTask.failed_count }}</el-descriptions-item>
          <el-descriptions-item label="创建时间">{{ formatTime(currentTask.created_at) }}</el-descriptions-item>
          <el-descriptions-item label="完成时间">
            {{ currentTask.completed_at ? formatTime(currentTask.completed_at) : '-' }}
          </el-descriptions-item>
        </el-descriptions>

        <!-- 扫描项列表 -->
        <el-tabs v-model="activeItemTab" class="item-tabs">
          <el-tab-pane label="全部" name="all">
            <item-list :key="`${currentTask.task_id}-${currentTask.processed_count}`" :task-id="currentTask.task_id" />
          </el-tab-pane>
          <el-tab-pane label="待处理" name="pending">
            <item-list :key="`${currentTask.task_id}-pending-${currentTask.processed_count}`" :task-id="currentTask.task_id" status="pending" />
          </el-tab-pane>
          <el-tab-pane label="已完成" name="completed">
            <item-list :key="`${currentTask.task_id}-completed-${currentTask.processed_count}`" :task-id="currentTask.task_id" status="completed" />
          </el-tab-pane>
          <el-tab-pane label="失败" name="failed">
            <item-list :key="`${currentTask.task_id}-failed-${currentTask.processed_count}`" :task-id="currentTask.task_id" status="failed" />
          </el-tab-pane>
        </el-tabs>
      </div>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, reactive, onMounted, computed } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { useScanStore } from '@/stores/scanStore'
import { scanAPI } from '@/api/scan'
import ItemList from '@/components/ItemList.vue'

const scanStore = useScanStore()

// 表单数据
const taskForm = reactive({
  directory: '',
  skipExisting: true,
  autoConfirm: false
})

// 验证结果
const validationResult = ref<any>(null)
const validating = ref(false)
const creating = ref(false)

// 对话框
const taskDetailsVisible = ref(false)
const activeItemTab = ref('all')

// 加载任务列表
const { loading, error } = scanStore
const currentTask = computed(() => scanStore.currentTask)
const tasks = computed(() => scanStore.tasks)

async function loadTasks() {
  try {
    await scanStore.loadTasks()
  } catch (err: any) {
    ElMessage.error(err.message || '加载任务列表失败')
  }
}

// 验证目录
async function validateDirectory() {
  if (!taskForm.directory) {
    ElMessage.warning('请输入目录路径')
    return
  }

  validating.value = true
  validationResult.value = null

  try {
    const result = await scanAPI.validateDirectory(taskForm.directory)
    validationResult.value = result

    if (result.valid) {
      ElMessage.success('目录验证通过')
    }
  } catch (err: any) {
    validationResult.value = {
      valid: false,
      error: err.response?.data?.error || err.message || '目录验证失败'
    }
  } finally {
    validating.value = false
  }
}

// 启动新任务
async function startNewTask() {
  if (!taskForm.directory) {
    ElMessage.warning('请输入目录路径')
    return
  }

  creating.value = true

  try {
    // 先创建任务
    const task = await scanStore.createTask({
      source_directory: taskForm.directory,
      skipExisting: taskForm.skipExisting
    })

    ElMessage.success(`任务创建成功: ${task.task_id}`)

    // 启动扫描
    const result = await scanStore.startScan(task.task_id)

    if (result.errors.length > 0) {
      ElMessage.warning(`扫描完成，但有 ${result.errors.length} 个错误`)
    } else {
      ElMessage.success(`扫描完成，发现 ${result.folders_found} 个文件夹，创建 ${result.items_created} 个扫描项`)
    }

    // 设置为当前任务
    await scanStore.loadTask(task.task_id)

    // 重置表单
    taskForm.directory = ''
    validationResult.value = null

    // 如果有扫描项，自动开始连续AI处理
    if (result.items_created > 0) {
      await autoProcessAllItems(task.task_id)
    }

  } catch (err: any) {
    ElMessage.error(err.response?.data?.error || err.message || '启动任务失败')
  } finally {
    creating.value = false
  }
}

// 暂停任务
async function pauseCurrentTask() {
  if (!currentTask.value) return

  try {
    await scanStore.pauseTask(currentTask.value.task_id)
    ElMessage.success('任务已暂停')
  } catch (err: any) {
    ElMessage.error(err.message || '暂停任务失败')
  }
}

// 继续任务
async function resumeCurrentTask() {
  if (!currentTask.value) return

  try {
    await scanStore.resumeTask(currentTask.value.task_id)
    // 继续后自动开始AI处理
    await autoProcessAllItems(currentTask.value.task_id)
  } catch (err: any) {
    ElMessage.error(err.message || '继续任务失败')
  }
}

// 自动连续处理所有扫描项
async function autoProcessAllItems(taskId: string) {
  ElMessage.info('开始AI识别...')

  let processedCount = 0
  let successCount = 0
  let failCount = 0

  try {
    while (true) {
      const result = await scanStore.processNext(taskId)

      if (result.complete) {
        // 所有项都处理完成
        ElMessage.success(`识别完成！成功: ${successCount}, 失败: ${failCount}`)
        await scanStore.loadTask(taskId) // 刷新任务状态
        break
      }

      if (result.error) {
        failCount++
        ElMessage.error(`识别失败: ${result.error}`)
      } else if (result.item) {
        processedCount++
        successCount++
        // 刷新当前任务状态
        await scanStore.loadTask(taskId)
      }

      // 防止无限循环
      if (processedCount > 100) {
        ElMessage.warning('处理数量过多，暂停自动处理')
        break
      }
    }
  } catch (err: any) {
    ElMessage.error(err.response?.data?.error || err.message || '自动处理失败')
  }
}

// 重试失败项
async function retryFailed() {
  if (!currentTask.value) return

  try {
    const result = await scanAPI.retryFailed(currentTask.value.task_id)
    ElMessage.success(result.message)
    // 重试后自动开始处理
    await autoProcessAllItems(currentTask.value.task_id)
  } catch (err: any) {
    ElMessage.error(err.message || '重试失败')
  }
}

// 开始AI识别
async function startRecognition() {
  if (!currentTask.value) return
  await autoProcessAllItems(currentTask.value.task_id)
}

// 显示任务详情
function showTaskDetails() {
  taskDetailsVisible.value = true
}

// 打开任务
async function openTask(task: any) {
  await scanStore.loadTask(task.task_id)
  taskDetailsVisible.value = true
}

// 清除当前任务
function clearCurrentTask() {
  scanStore.clearCurrentTask()
}

// 删除任务
async function deleteTask(task: any) {
  try {
    await ElMessageBox.confirm(
      `确定删除任务 ${task.task_id} 吗？此操作不可恢复。`,
      '警告'
    )

    await scanAPI.deleteTask(task.task_id, {
      deleteItems: true,
      deleteMaps: false
    })

    ElMessage.success('删除成功')
    await loadTasks()
  } catch (err: any) {
    if (err !== 'cancel') {
      ElMessage.error(err.response?.data?.error || err.message || '删除失败')
    }
  }
}

// 状态相关
function getStatusType(status: string) {
  const types: Record<string, any> = {
    pending: 'info',
    scanning: 'warning',
    processing: 'warning',
    completed: 'success',
    failed: 'danger',
    paused: 'info'
  }
  return types[status] || 'info'
}

function getStatusText(status: string) {
  const texts: Record<string, string> = {
    pending: '待处理',
    scanning: '扫描中',
    processing: '识别中',
    completed: '已完成',
    failed: '失败',
    paused: '已暂停'
  }
  return texts[status] || status
}

function getProgressStatus(status: string) {
  if (status === 'completed') return 'success'
  if (status === 'failed') return 'exception'
  return undefined
}

function formatTime(timeStr: string) {
  if (!timeStr) return '-'
  const date = new Date(timeStr)
  const now = new Date()
  const diff = now.getTime() - date.getTime()

  if (diff < 60000) return '刚刚'
  if (diff < 3600000) return `${Math.floor(diff / 60000)} 分钟前`
  if (diff < 86400000) return `${Math.floor(diff / 3600000)} 小时前`
  return date.toLocaleDateString()
}

onMounted(() => {
  loadTasks()
})
</script>

<style scoped>
.ai-center {
  max-width: 1400px;
  margin: 0 auto;
  padding: 24px;
}

.page-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 24px;
}

.page-header h1 {
  margin: 0;
  font-size: 24px;
}

.task-card {
  margin-bottom: 24px;
}

.card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  font-weight: 600;
}

.estimate-info {
  margin-top: 8px;
  font-size: 12px;
  color: #606266;
}

.current-task-card {
  border: 2px solid #409eff;
}

.task-info {
  margin-bottom: 20px;
}

.task-meta {
  margin-bottom: 8px;
}

.task-meta .label {
  font-weight: 600;
  margin-right: 8px;
  color: #606266;
}

.progress-section {
  margin-bottom: 20px;
}

.progress-text {
  text-align: center;
  margin-top: 8px;
  font-size: 14px;
  color: #606266;
}

.task-controls {
  display: flex;
  gap: 12px;
  flex-wrap: wrap;
}

.error-log {
  margin-top: 20px;
}

.error-log pre {
  margin: 0;
  white-space: pre-wrap;
  word-break: break-all;
}

.item-tabs {
  margin-top: 20px;
}

.task-details {
  padding: 16px 0;
}
</style>
