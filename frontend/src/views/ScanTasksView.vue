<!--
扫描任务历史管理页面
-->
<template>
  <div class="scan-tasks-page">
    <div class="page-header">
      <h1>扫描任务管理</h1>
      <div class="actions">
        <el-button @click="loadTasks" :loading="loading" :icon="Refresh">刷新</el-button>
        <el-button
          type="danger"
          :icon="Delete"
          @click="showCleanDialog = true"
          :disabled="selectedTasks.length === 0"
        >
          清理选中 ({{ selectedTasks.length }})
        </el-button>
      </div>
    </div>

    <!-- 过滤器 -->
    <el-card class="filter-card">
      <el-form :inline="true" :model="filters">
        <el-form-item label="状态">
          <el-select v-model="filters.status" placeholder="全部状态" clearable @change="loadTasks">
            <el-option label="全部" value="" />
            <el-option label="待处理" value="pending" />
            <el-option label="扫描中" value="scanning" />
            <el-option label="识别中" value="processing" />
            <el-option label="已完成" value="completed" />
            <el-option label="失败" value="failed" />
            <el-option label="已暂停" value="paused" />
          </el-select>
        </el-form-item>
        <el-form-item>
          <el-button type="primary" @click="loadTasks">查询</el-button>
        </el-form-item>
        <el-form-item>
          <el-button @click="filters.status = ''; loadTasks()">重置</el-button>
        </el-form-item>
      </el-form>
    </el-card>

    <!-- 统计信息 -->
    <el-row :gutter="20" class="stats-row">
      <el-col :span="6">
        <el-card class="stat-card">
          <el-statistic title="总任务数" :value="taskStats.total" />
        </el-card>
      </el-col>
      <el-col :span="6">
        <el-card class="stat-card">
          <el-statistic title="待处理" :value="taskStats.pending" />
        </el-card>
      </el-col>
      <el-col :span="6">
        <el-card class="stat-card">
          <el-statistic title="已完成" :value="taskStats.completed" />
        </el-card>
      </el-col>
      <el-col :span="6">
        <el-card class="stat-card">
          <el-statistic title="失败" :value="taskStats.failed" />
        </el-card>
      </el-col>
    </el-row>

    <!-- 任务表格 -->
    <el-card class="table-card">
      <el-table
        :data="tasks"
        v-loading="loading"
        @selection-change="handleSelectionChange"
        stripe
      >
        <el-table-column type="selection" width="55" />
        <el-table-column prop="task_id" label="任务ID" width="160" />

        <el-table-column label="状态" width="100">
          <template #default="{ row }">
            <el-tag :type="getStatusType(row.status)" size="small">
              {{ getStatusText(row.status) }}
            </el-tag>
          </template>
        </el-table-column>

        <el-table-column label="进度" width="150">
          <template #default="{ row }">
            <el-progress
              :percentage="row.progress_percentage"
              :stroke-width="8"
            />
            <span class="progress-text">{{ row.processed_count }}/{{ row.total_folders }}</span>
          </template>
        </el-table-column>

        <el-table-column prop="source_directory" label="源目录" show-overflow-tooltip />

        <el-table-column label="扫描项" width="100">
          <template #default="{ row }">
            <el-tag size="small">{{ row.items_count }}</el-tag>
          </template>
        </el-table-column>

        <el-table-column label="创建时间" width="160">
          <template #default="{ row }">
            {{ formatTime(row.created_at) }}
          </template>
        </el-table-column>

        <el-table-column label="操作" width="180" fixed="right">
          <template #default="{ row }">
            <el-button type="primary" link size="small" @click="viewItems(row)">
              扫描项
            </el-button>
            <el-button
              v-if="row.status === 'pending' || row.status === 'failed'"
              type="success"
              link
              size="small"
              @click="resumeTask(row)"
            >
              重新处理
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

    <!-- 扫描项对话框 -->
    <el-dialog
      v-model="itemsDialogVisible"
      :title="`任务扫描项 - ${currentTask?.task_id}`"
      width="80%"
      @close="itemsDialogVisible = false"
    >
      <el-table :data="items" v-loading="loadingItems" stripe>
        <el-table-column prop="folder_name" label="文件夹" width="200" />
        <el-table-column label="状态" width="100">
          <template #default="{ row }">
            <el-tag :type="getStatusType(row.status)" size="small">
              {{ getStatusText(row.status) }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="AI置信度" width="120">
          <template #default="{ row }">
            <span v-if="row.ai_confidence !== null">
              {{ (row.ai_confidence * 100).toFixed(0) }}%
            </span>
          </template>
        </el-table-column>
        <el-table-column label="图片文件" width="200" show-overflow-tooltip />
        <el-table-column label="识别时间" width="160">
          <template #default="{ row }">
            {{ row.ai_processed_at ? formatTime(row.ai_processed_at) : '-' }}
          </template>
        </el-table-column>
        <el-table-column label="操作" width="120">
          <template #default="{ row }">
            <el-button
              v-if="row.status === 'completed' && row.map_record_id"
              type="primary"
              link
              size="small"
              @click="viewMap(row)"
            >
              查看地图
            </el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-dialog>

    <!-- 清理对话框 -->
    <el-dialog
      v-model="showCleanDialog"
      title="清理扫描任务"
      width="600px"
    >
      <el-alert type="warning" show-icon :closable="false" style="margin-bottom: 20px">
        此操作将永久删除选中的扫描任务及其相关数据，请谨慎操作！
      </el-alert>

      <el-form label-position="top">
        <el-form-item label="清理选项">
          <el-checkbox-group v-model="cleanOptions">
            <el-checkbox label="删除扫描任务本身" />
            <el-checkbox label="删除相关的扫描项" />
            <el-checkbox label="删除已创建的地图记录" />
          </el-checkbox-group>
        </el-form-item>

        <el-form-item label="清理范围">
          <el-radio-group v-model="cleanScope">
            <el-radio label="selected">仅选中的任务</el-radio>
            <el-radio label="old_failed">所有失败任务（30天前）</el-radio>
            <el-radio label="all_old">所有旧任务（7天前）</el-radio>
          </el-radio-group>
        </el-form-item>

        <el-form-item label="保留最近任务数">
          <el-input-number
            v-model="keepRecent"
            :min="0"
            :max="100"
            placeholder="保留最近N个任务"
          />
        </el-form-item>
      </el-form>

      <template #footer>
        <el-button @click="showCleanDialog = false">取消</el-button>
        <el-button type="danger" @click="executeClean" :loading="cleaning">
          确认清理
        </el-button>
      </template>
    </el-dialog>

    <!-- 地图详情对话框 -->
    <el-dialog
      v-model="mapDialogVisible"
      title="地图详情"
      width="80%"
    >
      <div v-if="currentMap">
        <el-descriptions :column="2" border>
          <el-descriptions-item label="地图ID">{{ currentMap.id }}</el-descriptions-item>
          <el-descriptions-item label="标题">{{ currentMap.title }}</el-descriptions-item>
          <el-descriptions-item label="历史时期">
            {{ currentMap.historical_period?.period || '-' }}
          </el-descriptions-item>
          <el-descriptions-item label="地图类型">
            {{ currentMap.map_type?.name || '-' }}
          </el-descriptions-item>
          <el-descriptions-item label="制图者">
            {{ currentMap.cartographer?.name || '-' }}
          </el-descriptions-item>
          <el-descriptions-item label="关键词">{{ currentMap.keywords }}</el-descriptions-item>
          <el-descriptions-item label="创建时间" :span="2">
            {{ currentMap.created_at ? formatTime(currentMap.created_at) : '-' }}
          </el-descriptions-item>
        </el-descriptions>

        <el-descriptions :column="1" border v-if="currentMap.description">
          <el-descriptions-item label="简介">
            {{ currentMap.description || '无' }}
          </el-descriptions-item>
        </el-descriptions>
      </div>

      <template #footer>
        <el-button @click="mapDialogVisible = false">关闭</el-button>
        <el-button type="primary" @click="goToMap(currentMap.id)">查看完整地图</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, reactive, onMounted, computed } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Refresh, Delete } from '@element-plus/icons-vue'
import { useScanStore } from '@/stores/scanStore'
import { scanAPI } from '@/api/scan'
import type { ScanTask } from '@/api/scan'

const router = useRouter()

// 响应式数据
const loading = ref(false)
const loadingItems = ref(false)
const tasks = ref<ScanTask[]>([])
const currentTask = ref<ScanTask | null>(null)
const items = ref<any[]>([])
const currentMap = ref<any>(null)

// 过滤器
const filters = reactive({
  status: ''
})

// 统计信息
const taskStats = computed(() => {
  const total = tasks.value.length
  const pending = tasks.value.filter(t => t.status === 'pending').length
  const completed = tasks.value.filter(t => t.status === 'completed').length
  const failed = tasks.value.filter(t => t.status === 'failed').length

  return { total, pending, completed, failed }
})

// 对话框
const itemsDialogVisible = ref(false)
const mapDialogVisible = ref(false)
const showCleanDialog = ref(false)
const cleaning = ref(false)

// 清理选项
const cleanOptions = reactive({
  deleteTask: true,
  deleteItems: true,
  deleteMaps: false
})

const cleanScope = ref<'selected' | 'old_failed' | 'all_old'>('selected')
const keepRecent = ref(10)

// 选中的任务
const selectedTasks = ref<ScanTask[]>([])

// 方法
async function loadTasks() {
  loading.value = true
  try {
    const result = await scanAPI.getScanTasks(filters.status ? { status: filters.status } : undefined)
    tasks.value = result.results
  } catch (err: any) {
    ElMessage.error(err.response?.data?.error || err.message || '加载任务列表失败')
  } finally {
    loading.value = false
  }
}

function handleSelectionChange(selection: any[]) {
  selectedTasks.value = selection
}

function getStatusType(status: string): string {
  const typeMap: Record<string, string> = {
    'pending': 'info',
    'scanning': 'warning',
    'processing': 'primary',
    'completed': 'success',
    'failed': 'danger',
    'paused': 'info'
  }
  return typeMap[status] || 'info'
}

function getStatusText(status: string): string {
  const textMap: Record<string, string> = {
    'pending': '待处理',
    'scanning': '扫描中',
    'processing': '识别中',
    'completed': '已完成',
    'failed': '失败',
    'paused': '已暂停'
  }
  return textMap[status] || status
}

function formatTime(dateStr: string): string {
  if (!dateStr) return '-'
  const date = new Date(dateStr)
  const now = new Date()
  const diff = now.getTime() - date.getTime()

  if (diff < 60000) return '刚刚'
  if (diff < 3600000) return `${Math.floor(diff / 60000)} 分钟前`
  if (diff < 86400000) return `${Math.floor(diff / 3600000)} 小时前`
  return date.toLocaleDateString()
}

async function viewItems(task: ScanTask) {
  currentTask.value = task
  itemsDialogVisible.value = true
  await loadItems(task.task_id)
}

async function loadItems(taskId: string) {
  loadingItems.value = true
  try {
    const result = await scanAPI.getScanItems(taskId)
    items.value = result.items
  } catch (err: any) {
    ElMessage.error('加载扫描项失败')
  } finally {
    loadingItems.value = false
  }
}

async function resumeTask(task: ScanTask) {
  try {
    await ElMessageBox.confirm('确认重新处理此任务？')

    // 重置失败项状态
    await scanAPI.retryFailed(task.task_id)

    // 继续处理
    await scanAPI.resumeTask(task.task_id)

    ElMessage.success('任务已重新启动')
    await loadTasks()
  } catch (err: any) {
    if (err !== 'cancel') {
      ElMessage.error(err.response?.data?.error || err.message || '操作失败')
    }
  }
}

async function deleteTask(task: ScanTask) {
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

async function viewMap(item: any) {
  if (item.map_record_id) {
    try {
      // 从 scan item 获取地图详情
      const result = await scanAPI.getScanItemMap(item.id)
      currentMap.value = result.map
      mapDialogVisible.value = true
    } catch (err: any) {
      ElMessage.error('加载地图详情失败')
    }
  } else {
    ElMessage.warning('该扫描项未关联地图记录')
  }
}

function goToMap(mapId: number) {
  router.push(`/map/${mapId}`)
  mapDialogVisible.value = false
}

async function executeClean() {
  cleaning.value = true
  try {
    const taskIds = selectedTasks.value.map(t => t.task_id)

    const result = await scanAPI.batchClean({
      taskIds,
      options: {
        deleteItems: cleanOptions.deleteItems,
        deleteMaps: cleanOptions.deleteMaps
      },
      scope: cleanScope.value,
      keepRecent: keepRecent.value
    })

    ElMessage.success(`清理完成：删除了 ${result.deleted} 个任务，${result.itemsDeleted} 个扫描项${result.mapsDeleted ? `，${result.mapsDeleted} 个地图` : ''}`)
    showCleanDialog.value = false
    selectedTasks.value = []
    await loadTasks()
  } catch (err: any) {
    ElMessage.error(err.response?.data?.error || err.message || '清理失败')
  } finally {
    cleaning.value = false
  }
}

onMounted(() => {
  loadTasks()
})
</script>

<style scoped>
.scan-tasks-page {
  padding: 20px;
}

.page-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 20px;
}

.page-header h1 {
  margin: 0;
}

.actions {
  display: flex;
  gap: 10px;
}

.filter-card {
  margin-bottom: 20px;
}

.stats-row {
  margin-bottom: 20px;
}

.stat-card {
  text-align: center;
}

.table-card {
  margin-bottom: 20px;
}

.progress-text {
  margin-left: 10px;
  font-size: 12px;
  color: #909399;
}
</style>
