<template>
  <div class="item-list">
    <el-table
      :data="items"
      v-loading="loading"
      stripe
      max-height="400"
    >
      <el-table-column prop="folder_name" label="文件夹名称" width="200" />
      <el-table-column label="状态" width="100">
        <template #default="{ row }">
          <el-tag :type="getStatusType(row.status)" size="small">
            {{ getStatusText(row.status) }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column label="置信度" width="100">
        <template #default="{ row }">
          <span v-if="row.ai_confidence !== null && row.ai_confidence !== undefined">
            {{ (row.ai_confidence * 100).toFixed(0) }}%
          </span>
          <span v-else>-</span>
        </template>
      </el-table-column>
      <el-table-column prop="image_file" label="图片文件" />
      <el-table-column label="地图记录" width="100">
        <template #default="{ row }">
          <el-button
            v-if="row.map_record"
            type="primary"
            link
            @click="viewMap(row.map_record)"
          >
            查看
          </el-button>
          <span v-else>-</span>
        </template>
      </el-table-column>
      <el-table-column label="操作" width="150" fixed="right">
        <template #default="{ row }">
          <el-button
            v-if="row.status === 'failed'"
            type="warning"
            link
            @click="reprocess(row)"
          >
            重试
          </el-button>
          <el-button
            v-if="row.status === 'completed' && row.map_record"
            type="primary"
            link
            @click="editMap(row.map_record)"
          >
            编辑
          </el-button>
          <el-button
            type="info"
            link
            @click="showDetails(row)"
          >
            详情
          </el-button>
        </template>
      </el-table-column>
    </el-table>

    <!-- 详情对话框 -->
    <el-dialog
      v-model="detailsVisible"
      :title="`扫描项详情 - ${currentItem?.folder_name}`"
      width="60%"
    >
      <div v-if="currentItem" class="item-details">
        <el-descriptions :column="2" border>
          <el-descriptions-item label="文件夹名称">{{ currentItem.folder_name }}</el-descriptions-item>
          <el-descriptions-item label="状态">
            <el-tag :type="getStatusType(currentItem.status)">
              {{ getStatusText(currentItem.status) }}
            </el-tag>
          </el-descriptions-item>
          <el-descriptions-item label="图片文件">{{ currentItem.image_file }}</el-descriptions-item>
          <el-descriptions-item label="置信度">
            {{ currentItem.ai_confidence !== null ? (currentItem.ai_confidence * 100).toFixed(1) + '%' : '-' }}
          </el-descriptions-item>
          <el-descriptions-item label="文件夹路径" :span="2">{{ currentItem.folder_path }}</el-descriptions-item>
        </el-descriptions>

        <!-- AI识别结果 -->
        <div v-if="currentItem.ai_result" class="ai-result">
          <h4>AI 识别结果</h4>
          <el-descriptions :column="2" border>
            <el-descriptions-item label="标题">{{ currentItem.ai_result.title || '-' }}</el-descriptions-item>
            <el-descriptions-item label="历史时期">{{ currentItem.ai_result.historical_period || '-' }}</el-descriptions-item>
            <el-descriptions-item label="地图类型">{{ currentItem.ai_result.map_type || '-' }}</el-descriptions-item>
            <el-descriptions-item label="制图者">{{ currentItem.ai_result.cartographer || '-' }}</el-descriptions-item>
            <el-descriptions-item label="地理区域" :span="2">
              {{ Array.isArray(currentItem.ai_result.geographic_regions)
                ? currentItem.ai_result.geographic_regions.join(', ')
                : currentItem.ai_result.geographic_regions || '-' }}
            </el-descriptions-item>
            <el-descriptions-item label="简介" :span="2">
              {{ currentItem.ai_result.description || '-' }}
            </el-descriptions-item>
            <el-descriptions-item label="关键词" :span="2">
              {{ currentItem.ai_result.keywords || '-' }}
            </el-descriptions-item>
          </el-descriptions>
        </div>

        <!-- 错误信息 -->
        <el-alert
          v-if="currentItem.error_message"
          type="error"
          title="错误信息"
          :closable="false"
        >
          {{ currentItem.error_message }}
        </el-alert>
      </div>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, watch, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import { scanAPI, type ScanItem } from '@/api/scan'
import { useRouter } from 'vue-router'

const props = defineProps<{
  taskId: string
  status?: string
}>()

const router = useRouter()

const items = ref<ScanItem[]>([])
const loading = ref(false)
const detailsVisible = ref(false)
const currentItem = ref<ScanItem | null>(null)

async function loadItems() {
  loading.value = true
  try {
    const result = await scanAPI.getScanItems(props.taskId, props.status)
    items.value = result.items
  } catch (err: any) {
    ElMessage.error(err.message || '加载扫描项失败')
  } finally {
    loading.value = false
  }
}

async function reprocess(item: ScanItem) {
  try {
    await scanAPI.reprocessItem(item.id)
    ElMessage.success('已提交重新处理')
    await loadItems()
  } catch (err: any) {
    ElMessage.error(err.message || '重新处理失败')
  }
}

function viewMap(mapId: number) {
  router.push(`/map/${mapId}`)
}

function editMap(mapId: number) {
  router.push(`/map/${mapId}/edit`)
}

function showDetails(item: ScanItem) {
  currentItem.value = item
  detailsVisible.value = true
}

function getStatusType(status: string) {
  const types: Record<string, any> = {
    pending: 'info',
    processing: 'warning',
    completed: 'success',
    failed: 'danger',
    skipped: 'info'
  }
  return types[status] || 'info'
}

function getStatusText(status: string) {
  const texts: Record<string, string> = {
    pending: '待处理',
    processing: '处理中',
    completed: '已完成',
    failed: '失败',
    skipped: '已跳过'
  }
  return texts[status] || status
}

watch(() => props.status, () => {
  loadItems()
})

watch(() => props.taskId, () => {
  loadItems()
})

onMounted(() => {
  loadItems()
})
</script>

<style scoped>
.item-list {
  padding: 16px 0;
}

.ai-result {
  margin-top: 20px;
}

.ai-result h4 {
  margin: 0 0 12px 0;
  font-size: 16px;
  font-weight: 600;
}

.item-details {
  padding: 16px 0;
}
</style>
