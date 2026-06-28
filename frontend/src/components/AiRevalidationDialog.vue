<template>
  <el-dialog
    v-model="dialogVisible"
    title="🤖 AI 重新识别"
    width="720px"
    :close-on-click-modal="false"
    @close="onClose"
  >
    <!-- 未识别状态 -->
    <div v-if="!aiResult" class="revalidate-init">
      <el-button
        type="primary"
        @click="startRecognition"
        :loading="recognizing"
        size="large"
        style="width: 100%"
      >
        <el-icon><MagicStick /></el-icon>
        {{ recognizing ? 'AI识别中，请耐心等待...' : '开始AI重新识别' }}
      </el-button>
      <div class="tip">
        <el-icon><InfoFilled /></el-icon>
        <span>AI将重新分析地图图片，识别标题、时期、类型等信息，并与当前数据对比</span>
      </div>
    </div>

    <!-- 识别结果对比 -->
    <div v-else class="revalidate-result">
      <el-alert
        :type="getConfidenceType(aiResult.confidence)"
        :closable="false"
        style="margin-bottom: 16px"
      >
        <template #title>
          AI识别完成，置信度: {{ (aiResult.confidence * 100).toFixed(0) }}%
          （模型: {{ aiResult.ai_model || '未知' }}）
        </template>
      </el-alert>

      <el-table :data="diffItems" style="width: 100%" max-height="400" stripe>
        <el-table-column prop="field" label="字段" width="120" />
        <el-table-column prop="oldValue" label="当前值" show-overflow-tooltip>
          <template #default="scope">
            <span :class="{ 'value-removed': scope.row.changed && scope.row.accept }">
              {{ scope.row.oldValue }}
            </span>
          </template>
        </el-table-column>
        <el-table-column prop="newValue" label="AI建议" show-overflow-tooltip>
          <template #default="scope">
            <el-tag v-if="scope.row.changed" type="success" size="small">
              {{ scope.row.newValue }}
            </el-tag>
            <span v-else class="value-unchanged">{{ scope.row.oldValue }}</span>
          </template>
        </el-table-column>
        <el-table-column label="接受" width="70" align="center">
          <template #default="scope">
            <el-checkbox
              v-if="scope.row.changed"
              v-model="scope.row.accept"
              :disabled="applying"
            />
          </template>
        </el-table-column>
      </el-table>

      <div class="revalidate-actions">
        <el-button @click="acceptAll" :disabled="applying">全部接受</el-button>
        <el-button @click="rejectAll" :disabled="applying">全部保留</el-button>
        <el-button type="primary" @click="applyChanges" :loading="applying">
          应用更改
        </el-button>
        <el-button @click="cancelResult" :disabled="applying">取消</el-button>
      </div>
    </div>
  </el-dialog>
</template>

<script setup lang="ts">
import { ref, computed } from 'vue'
import { ElMessage } from 'element-plus'
import { MagicStick, InfoFilled } from '@element-plus/icons-vue'
import api from '@/api/index'

const props = defineProps<{
  mapId: number
  visible: boolean
}>()

const emit = defineEmits<{
  'update:visible': [value: boolean]
  applied: []
}>()

const dialogVisible = computed({
  get: () => props.visible,
  set: (val) => emit('update:visible', val)
})

// AI识别相关状态
const recognizing = ref(false)
const applying = ref(false)
const aiResult = ref<any>(null)
const diffItems = ref<any[]>([])

// 字段中文映射
const fieldLabels: Record<string, string> = {
  title: '标题',
  subtitle: '副标题',
  description: '简介',
  keywords: '关键词',
  historical_period: '历史时期',
  map_type: '地图类型',
  geographic_regions: '地理区域',
  cartographer: '制图者',
  language: '语言',
  scale: '比例尺',
  publisher: '出版商',
  coverage_area: '覆盖区域',
  projection: '投影方式'
}

// 开始AI识别
async function startRecognition() {
  recognizing.value = true
  try {
    // 注意：axios 拦截器已剥 response.data，这里 response 就是后端返回的数据对象
    const response = await api.post(`/api/maps/${props.mapId}/ai-revalidate/`, {}, {
      timeout: 120000  // AI 识别耗时较长，给 120 秒
    })

    // 保存识别结果
    aiResult.value = response

    // 生成差异对比项
    generateDiffItems(response.old_data, response.new_data, response.diff)

    ElMessage.success('AI识别完成')
  } catch (err: any) {
    console.error('AI识别失败:', err)
    ElMessage.error(err.response?.data?.error || 'AI识别失败，请稍后重试')
  } finally {
    recognizing.value = false
  }
}

// 生成差异对比项
function generateDiffItems(oldData: any, newData: any, diff: any) {
  const items: any[] = []

  Object.keys(fieldLabels).forEach(field => {
    const oldValue = oldData[field]
    const newValue = newData[field]
    const changed = diff.detail?.[field] !== undefined

    items.push({
      field: fieldLabels[field] || field,
      fieldKey: field,
      oldValue: formatFieldValue(oldValue),
      newValue: formatFieldValue(newValue),
      changed: changed,
      accept: changed // 默认接受所有变更
    })
  })

  diffItems.value = items
}

// 格式化字段值显示
function formatFieldValue(value: any): string {
  if (Array.isArray(value)) {
    return value.join(', ')
  }
  return value !== null && value !== undefined ? String(value) : '-'
}

// 全部接受
function acceptAll() {
  diffItems.value.forEach(item => {
    if (item.changed) {
      item.accept = true
    }
  })
}

// 全部保留
function rejectAll() {
  diffItems.value.forEach(item => {
    item.accept = false
  })
}

// 应用AI更改
async function applyChanges() {
  const acceptedFields = diffItems.value
    .filter(item => item.accept && item.changed)
    .map(item => item.fieldKey)

  if (acceptedFields.length === 0) {
    ElMessage.warning('请选择要应用的更改')
    return
  }

  applying.value = true
  try {
    await api.post(`/api/maps/${props.mapId}/ai-apply/`, {
      history_id: aiResult.value.history_id,
      accepted_fields: acceptedFields
    }, {
      timeout: 30000
    })

    ElMessage.success(`成功应用 ${acceptedFields.length} 项更改`)

    // 清空AI结果
    cancelResult()

    // 通知父组件刷新数据
    emit('applied')
  } catch (err: any) {
    console.error('应用更改失败:', err)
    ElMessage.error(err.response?.data?.error || '应用更改失败')
  } finally {
    applying.value = false
  }
}

// 取消AI结果
function cancelResult() {
  aiResult.value = null
  diffItems.value = []
}

// 获取置信度类型
function getConfidenceType(confidence: number): 'success' | 'warning' | 'error' {
  if (confidence >= 0.8) return 'success'
  if (confidence >= 0.6) return 'warning'
  return 'error'
}

// 关闭时清理状态
function onClose() {
  cancelResult()
}
</script>

<style scoped>
.revalidate-init {
  padding: 20px 0;
  text-align: center;
}

.revalidate-init .tip {
  margin-top: 16px;
  color: #909399;
  font-size: 13px;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
}

.revalidate-result {
  /* no extra padding needed, el-dialog has its own */
}

.value-removed {
  text-decoration: line-through;
  color: #909399;
}

.value-unchanged {
  color: #909399;
}

.revalidate-actions {
  margin-top: 16px;
  display: flex;
  justify-content: flex-end;
  gap: 8px;
}
</style>
