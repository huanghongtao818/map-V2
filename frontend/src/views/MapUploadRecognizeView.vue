<template>
  <div class="upload-recognize">
    <div class="page-header">
      <h1>📤 上传识别入库</h1>
      <p class="subtitle">上传地图图片，AI（MiniMax-M3）自动识别并入库；重复图片可对比后选择更新</p>
    </div>

    <el-card class="upload-card">
      <el-upload
        ref="uploadRef"
        drag
        multiple
        :auto-upload="false"
        :on-change="handleFileChange"
        :on-remove="handleFileRemove"
        :file-list="fileList"
        accept="image/*"
      >
        <el-icon class="el-icon--upload"><UploadFilled /></el-icon>
        <div class="el-upload__text">拖拽文件到此处，或<em>点击上传</em></div>
        <template #tip>
          <div class="el-upload__tip">支持 JPG / PNG / TIFF / WebP，可多选</div>
        </template>
      </el-upload>

      <div class="actions">
        <el-button
          type="primary"
          size="large"
          :loading="recognizing"
          :disabled="selectedFiles.length === 0"
          @click="handleRecognize"
        >
          {{ recognizing ? '识别中...' : '开始识别入库' }}
        </el-button>
        <el-button v-if="selectedFiles.length > 0" @click="clearFiles">清空</el-button>
      </div>
    </el-card>

    <el-card v-if="result" class="result-card">
      <template #header>
        <div class="card-header">
          <span>识别结果</span>
        </div>
      </template>

      <el-row :gutter="20" class="summary">
        <el-col :span="6">
          <div class="stat">
            <div class="stat-label">总文件数</div>
            <div class="stat-value">{{ result.total }}</div>
          </div>
        </el-col>
        <el-col :span="6">
          <div class="stat">
            <div class="stat-label">成功入库</div>
            <div class="stat-value success">{{ result.created }}</div>
          </div>
        </el-col>
        <el-col :span="6">
          <div class="stat">
            <div class="stat-label">待对比</div>
            <div class="stat-value info">{{ result.needs_review || 0 }}</div>
          </div>
        </el-col>
        <el-col :span="6">
          <div class="stat">
            <div class="stat-label">失败</div>
            <div class="stat-value danger">{{ result.failed }}</div>
          </div>
        </el-col>
      </el-row>

      <el-table :data="result.results" style="margin-top: 16px">
        <el-table-column prop="filename" label="文件名" min-width="160" />
        <el-table-column prop="title" label="识别标题" min-width="200">
          <template #default="{ row }">
            <span v-if="row.title">{{ row.title }}</span>
            <span v-else class="muted">-</span>
          </template>
        </el-table-column>
        <el-table-column label="置信度" width="100">
          <template #default="{ row }">
            {{ row.confidence ? (row.confidence * 100).toFixed(0) + '%' : '-' }}
          </template>
        </el-table-column>
        <el-table-column label="状态" width="120">
          <template #default="{ row }">
            <el-tag :type="statusTagType(row.status)">{{ statusLabel(row.status) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="200">
          <template #default="{ row }">
            <el-button
              v-if="row.status === 'created' && row.map_id"
              size="small"
              type="primary"
              link
              @click="goToDetail(row.map_id)"
            >
              查看详情
            </el-button>
            <el-button
              v-if="row.status === 'needs_review'"
              size="small"
              type="primary"
              @click="openCompareDialog(row)"
            >
              📊 对比更新
            </el-button>
            <el-button
              v-if="row.status === 'updated' && row.map_id"
              size="small"
              type="primary"
              link
              @click="goToDetail(row.map_id)"
            >
              查看详情
            </el-button>
            <span v-if="row.status === 'kept_original'" class="muted">
              {{ row.reason || '保留原值' }}
            </span>
            <span v-else-if="row.error" class="error-text" :title="row.error">
              {{ row.error.length > 20 ? row.error.slice(0, 20) + '...' : row.error }}
            </span>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <!-- 新旧对比对话框 -->
    <el-dialog
      v-model="compareVisible"
      title="📊 新旧数据对比 — 选择要更新的字段"
      width="90%"
      :close-on-click-modal="false"
      top="3vh"
    >
      <div v-if="compareData" class="compare-container">
        <p class="compare-hint">
          左侧为<strong>数据库现有记录</strong>，右侧为<strong>AI新识别结果</strong>。
          勾选表示使用新值替换旧值，不勾选则保留旧值。
        </p>
        <el-table :data="compareRows" border style="width: 100%">
          <el-table-column label="字段" width="120">
            <template #default="{ row }">
              <strong>{{ row.label }}</strong>
            </template>
          </el-table-column>
          <el-table-column label="📋 现有记录（旧值）" min-width="300">
            <template #default="{ row }">
              <div :class="{ 'value-changed': row.selected }">{{ formatValue(row.oldVal) }}</div>
            </template>
          </el-table-column>
          <el-table-column label="🤖 AI识别（新值）" min-width="300">
            <template #default="{ row }">
              <div :class="{ 'value-new': row.selected }">{{ formatValue(row.newVal) }}</div>
            </template>
          </el-table-column>
          <el-table-column label="AI建议" width="100" align="center">
            <template #default="{ row }">
              <el-tag v-if="row.suggestion === 'new'" type="success" size="small">用新值</el-tag>
              <el-tag v-else-if="row.suggestion === 'old'" type="info" size="small">保留</el-tag>
              <el-tag v-else-if="row.suggestion === 'merge'" type="warning" size="small">合并</el-tag>
              <el-tag v-else size="small">相同</el-tag>
            </template>
          </el-table-column>
          <el-table-column label="使用新值" width="80" align="center">
            <template #default="{ row }">
              <el-checkbox v-if="row.differs" v-model="row.selected" />
              <span v-else class="muted">-</span>
            </template>
          </el-table-column>
        </el-table>
      </div>
      <template #footer>
        <el-button @click="compareVisible = false">取消（保留原值）</el-button>
        <el-button type="primary" :loading="confirming" @click="confirmUpdate">
          确认更新选中的字段
        </el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, computed } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { UploadFilled } from '@element-plus/icons-vue'
import api from '@/api'

interface FieldDetail {
  winner: 'old' | 'new' | 'merge' | 'equal'
  old_value: any
  new_value: any
  reason: string
}

interface UploadResult {
  filename: string
  map_id: number | null
  title: string
  confidence: number
  status: 'created' | 'updated' | 'kept_original' | 'needs_review' | 'skipped_duplicate' | 'failed'
  error: string | null
  updated_fields?: string[]
  kept_fields?: string[]
  field_details?: Record<string, FieldDetail>
  old_data?: Record<string, any>
  new_data?: Record<string, any>
  suggested_updates?: string[]
  reason?: string
}

interface UploadResponse {
  success: boolean
  total: number
  created: number
  updated: number
  kept_original: number
  needs_review: number
  skipped_duplicates: number
  failed: number
  results: UploadResult[]
}

interface UploadFile {
  name: string
  raw: File
}

interface CompareRow {
  field: string
  label: string
  oldVal: any
  newVal: any
  differs: boolean
  selected: boolean
  suggestion: 'new' | 'old' | 'merge' | 'same'
}

const router = useRouter()
const uploadRef = ref()
const fileList = ref<any[]>([])
const selectedFiles = ref<UploadFile[]>([])
const recognizing = ref(false)
const result = ref<UploadResponse | null>(null)

// 对比对话框状态
const compareVisible = ref(false)
const confirming = ref(false)
const compareData = ref<UploadResult | null>(null)
const compareRows = ref<CompareRow[]>([])

const fieldLabelMap: Record<string, string> = {
  title: '标题', description: '描述', keywords: '关键词',
  historical_period: '历史时期', map_type: '地图类型', cartographer: '制图者',
  scale: '比例尺', coverage_area: '覆盖区域', publisher: '出版者',
  geographic_regions: '地理区域',
}

// 可对比的字段及顺序
const comparableFields = [
  'title', 'historical_period', 'map_type', 'description', 'keywords',
  'cartographer', 'scale', 'geographic_regions', 'coverage_area', 'publisher',
]

function handleFileChange(file: any) {
  if (file.raw) {
    selectedFiles.value.push({ name: file.name, raw: file.raw })
  }
}

function handleFileRemove(file: any) {
  const idx = selectedFiles.value.findIndex(f => f.name === file.name)
  if (idx >= 0) selectedFiles.value.splice(idx, 1)
}

function clearFiles() {
  selectedFiles.value = []
  fileList.value = []
  result.value = null
}

async function handleRecognize() {
  if (selectedFiles.value.length === 0) return

  recognizing.value = true
  result.value = null

  const formData = new FormData()
  selectedFiles.value.forEach(f => {
    formData.append('files', f.raw, f.name)
  })

  try {
    const data = await api.post('/api/ai/upload-recognize/', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
      timeout: 120000
    }) as unknown as UploadResponse

    result.value = data

    if (data.failed > 0 && data.created === 0 && (data.needs_review || 0) === 0) {
      ElMessage.error(`识别失败：${data.failed} 个文件`)
    } else if ((data.needs_review || 0) > 0) {
      ElMessage.info(`完成：入库 ${data.created}，${data.needs_review} 张需要对比确认`)
    } else {
      ElMessage.success(`成功入库 ${data.created} 张地图`)
    }

    // 自动弹出第一个需要对比的结果
    const firstReview = data.results?.find(r => r.status === 'needs_review')
    if (firstReview) {
      setTimeout(() => openCompareDialog(firstReview), 500)
    }
  } catch (err: any) {
    const msg = err?.response?.data?.error || err?.message || '识别请求失败'
    ElMessage.error(msg)
  } finally {
    recognizing.value = false
  }
}

function openCompareDialog(row: UploadResult) {
  if (!row.old_data || !row.new_data) {
    ElMessage.warning('缺少对比数据')
    return
  }

  compareData.value = row
  const suggestedUpdates = row.suggested_updates || []
  const fieldDetails = row.field_details || {}

  compareRows.value = comparableFields.map(field => {
    const oldVal = row.old_data![field]
    const newVal = row.new_data![field]
    const differs = !valuesEqual(oldVal, newVal)
    const detail = fieldDetails[field]
    const suggestion = differs
      ? (detail?.winner === 'new' ? 'new' : detail?.winner === 'merge' ? 'merge' : 'old')
      : 'same'

    return {
      field,
      label: fieldLabelMap[field] || field,
      oldVal,
      newVal,
      differs,
      // 默认勾选AI建议用新值的字段，用户可自行调整
      selected: differs && suggestedUpdates.includes(field),
      suggestion,
    }
  })

  compareVisible.value = true
}

function valuesEqual(a: any, b: any): boolean {
  if (Array.isArray(a) && Array.isArray(b)) {
    return JSON.stringify([...a].sort()) === JSON.stringify([...b].sort())
  }
  return String(a || '').trim() === String(b || '').trim()
}

function formatValue(val: any): string {
  if (val === null || val === undefined || val === '') return '（空）'
  if (Array.isArray(val)) {
    return val.length > 0 ? val.join('、') : '（空）'
  }
  return String(val)
}

async function confirmUpdate() {
  if (!compareData.value) return

  const selectedFields = compareRows.value.filter(r => r.selected)
  if (selectedFields.length === 0) {
    ElMessage.info('未选择任何字段，保留原值')
    compareVisible.value = false
    return
  }

  // 构建更新字段数据
  const fields: Record<string, any> = {}
  for (const row of selectedFields) {
    fields[row.field] = row.newVal
  }

  confirming.value = true
  try {
    const resp = await api.post('/api/ai/confirm-update/', {
      map_id: compareData.value.map_id,
      fields,
      ai_model: 'MiniMax-M3',
      confidence: compareData.value.confidence,
    }) as any

    // 更新结果列表中的状态
    if (result.value) {
      const idx = result.value.results.findIndex(
        r => r.filename === compareData.value!.filename && r.status === 'needs_review'
      )
      if (idx >= 0) {
        result.value.results[idx] = {
          ...result.value.results[idx],
          status: 'updated',
          updated_fields: resp.updated_fields,
        }
        result.value.needs_review = Math.max(0, (result.value.needs_review || 0) - 1)
        result.value.updated = (result.value.updated || 0) + 1
      }
    }

    ElMessage.success(`已更新 ${resp.updated_fields?.length || 0} 个字段`)
    compareVisible.value = false

    // 如果还有其他需要对比的，自动弹出下一个
    const nextReview = result.value?.results?.find(r => r.status === 'needs_review')
    if (nextReview) {
      setTimeout(() => openCompareDialog(nextReview), 300)
    }
  } catch (err: any) {
    const msg = err?.response?.data?.error || err?.message || '更新失败'
    ElMessage.error(msg)
  } finally {
    confirming.value = false
  }
}

function goToDetail(mapId: number) {
  router.push('/map/' + mapId)
}

function statusTagType(status: string): 'success' | 'warning' | 'danger' | 'info' | 'primary' {
  switch (status) {
    case 'created': return 'success'
    case 'updated': return 'primary'
    case 'needs_review': return 'warning'
    case 'kept_original': return 'info'
    case 'skipped_duplicate': return 'warning'
    case 'failed': return 'danger'
    default: return 'info'
  }
}

function statusLabel(status: string): string {
  switch (status) {
    case 'created': return '已入库'
    case 'updated': return '已更新'
    case 'needs_review': return '待对比'
    case 'kept_original': return '保留原值'
    case 'skipped_duplicate': return '重复跳过'
    case 'failed': return '失败'
    default: return status
  }
}

defineExpose({ handleFileChange, handleFileRemove, selectedFiles, result, recognizing, goToDetail })
</script>

<style scoped>
.upload-recognize {
  max-width: 1200px;
  margin: 0 auto;
  padding: 20px;
}

.page-header {
  margin-bottom: 24px;
}

.page-header h1 {
  margin: 0 0 8px 0;
  font-size: 28px;
}

.subtitle {
  color: #666;
  margin: 0;
}

.upload-card {
  margin-bottom: 24px;
}

.actions {
  margin-top: 20px;
  display: flex;
  gap: 12px;
}

.result-card .summary {
  margin-bottom: 8px;
}

.stat {
  text-align: center;
  padding: 12px;
  background: #f5f7fa;
  border-radius: 4px;
}

.stat-label {
  color: #909399;
  font-size: 14px;
  margin-bottom: 4px;
}

.stat-value {
  font-size: 28px;
  font-weight: bold;
  color: #303133;
}

.stat-value.success { color: #67c23a; }
.stat-value.warning { color: #e6a23c; }
.stat-value.danger  { color: #f56c6c; }
.stat-value.info    { color: #409eff; }

.error-text {
  color: #f56c6c;
  font-size: 13px;
}

.muted {
  color: #c0c4cc;
}

.card-header {
  font-weight: bold;
}

/* 对比对话框 */
.compare-container {
  max-height: 60vh;
  overflow-y: auto;
}

.compare-hint {
  color: #666;
  margin-bottom: 16px;
  padding: 10px;
  background: #f0f9eb;
  border-radius: 4px;
  font-size: 14px;
}

.value-changed {
  color: #f56c6c;
  text-decoration: line-through;
  opacity: 0.6;
}

.value-new {
  color: #67c23a;
  font-weight: 500;
}
</style>
