<template>
  <el-dialog
    v-model="dialogVisible"
    title="🤖 AI 重新识别"
    width="780px"
    :close-on-click-modal="false"
    @close="onClose"
  >
    <!-- 未识别状态：选择深度 + 开始 -->
    <div v-if="!aiResult && !pageResult" class="revalidate-init">
      <!-- 发现上次未处理的识别结果 -->
      <div v-if="pendingRecord" class="pending-notice">
        <el-icon class="pending-icon"><Bell /></el-icon>
        <div class="pending-info">
          <span class="pending-title">发现上次未处理的AI识别结果</span>
          <span class="pending-meta">
            {{ pendingRecord.ai_model || 'AI' }}
            · 置信度 {{ ((pendingRecord.confidence || 0) * 100).toFixed(0) }}%
            · {{ pendingRecord.changedCount || 0 }} 处变更
            <template v-if="pendingRecord.recognizedAt">
              · {{ formatTime(pendingRecord.recognizedAt) }}
            </template>
          </span>
        </div>
        <el-button type="primary" size="small" @click="viewPendingRecord">
          查看结果
        </el-button>
        <el-button size="small" @click="dismissPending">
          重新识别
        </el-button>
      </div>

      <!-- 多图深度选择 -->
      <div v-if="isMultiImage" class="depth-selector">
        <div class="depth-title">
          <el-icon><Reading /></el-icon>
          <span>这是多图记录（共 {{ imageCount }} 页），请选择识别方式：</span>
        </div>
        <el-radio-group v-model="selectedDepth" class="depth-group">
          <el-radio-button label="current_page">识别当前页</el-radio-button>
          <el-radio-button label="cover_only">仅封面</el-radio-button>
          <el-radio-button label="sampled">抽样识别</el-radio-button>
          <el-radio-button label="full">逐页识别</el-radio-button>
        </el-radio-group>
        <div class="depth-hint">
          <template v-if="selectedDepth === 'current_page'">
            只识别当前正在查看的第 {{ viewingPage || 1 }} 页，约10秒，1次AI调用
          </template>
          <template v-else-if="selectedDepth === 'cover_only'">
            仅识别第1页封面，约10秒，1次AI调用
          </template>
          <template v-else-if="selectedDepth === 'sampled'">
            智能选取3-5个关键页面识别，约30-60秒，3-5次AI调用
          </template>
          <template v-else>
            逐页识别全部 {{ imageCount }} 页，约5-8分钟，{{ imageCount }}次AI调用
          </template>
        </div>
      </div>

      <el-button
        type="primary"
        @click="startRecognition"
        :loading="recognizing"
        size="large"
        style="width: 100%"
      >
        <el-icon><MagicStick /></el-icon>
        {{ recognizing ? recognizingText : '开始AI重新识别' }}
      </el-button>
      <div class="tip">
        <el-icon><InfoFilled /></el-icon>
        <span>AI将重新分析地图图片，识别标题、时期、类型等信息，并与当前数据对比</span>
      </div>
    </div>

    <!-- 单页识别结果（记录级 + 页面级两组 diff） -->
    <div v-else-if="pageResult" class="page-result-card">
      <el-alert
        :type="getConfidenceType(pageResult.confidence)"
        :closable="false"
        style="margin-bottom: 16px"
      >
        <template #title>
          第 {{ pageResult.page_number }} 页识别完成
          （置信度: {{ (pageResult.confidence * 100).toFixed(0) }}%，模型: {{ pageResult.ai_model || '未知' }}）
        </template>
      </el-alert>

      <!-- 总览 -->
      <div class="summary-banner">
        <span class="summary-icon">📋</span>
        <span>
          发现 <strong>{{ pageRecordChangedCount }}</strong> 处记录变更
          <template v-if="pageFieldChangedCount > 0">
            + <strong>{{ pageFieldChangedCount }}</strong> 处页面变更
          </template>
        </span>
        <span v-if="pageRecordChangedCount === 0 && pageFieldChangedCount === 0" class="summary-no-change">
          ，数据一致无需更新
        </span>
      </div>

      <!-- 地名信息（只读展示） -->
      <div v-if="pageResult.place_names?.length" class="place-names-hint">
        <el-icon><InfoFilled /></el-icon>
        <span>识别到地名：{{ pageResult.place_names.join('、') }}</span>
      </div>

      <template v-if="pageRecordChangedCount > 0 || pageFieldChangedCount > 0">
        <!-- 记录级变更 -->
        <template v-if="pageRecordChangedCount > 0">
          <h4 class="section-title">
            记录级变更
            <el-tag size="small" type="danger" style="margin-left: 8px">{{ pageRecordChangedCount }} 处</el-tag>
          </h4>
          <el-table :data="pageRecordDiffItems.filter(i => i.changed)" style="width: 100%" stripe>
            <el-table-column prop="field" label="字段" width="120" />
            <el-table-column prop="oldValue" label="当前值" show-overflow-tooltip>
              <template #default="scope">
                <span class="value-removed">{{ scope.row.oldValue }}</span>
              </template>
            </el-table-column>
            <el-table-column prop="newValue" label="AI建议" show-overflow-tooltip>
              <template #default="scope">
                <el-tag type="success" size="small">{{ scope.row.newValue }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="接受" width="70" align="center">
              <template #default="scope">
                <el-checkbox v-model="scope.row.accept" :disabled="applying" />
              </template>
            </el-table-column>
          </el-table>
        </template>

        <!-- 页面级变更 -->
        <template v-if="pageFieldChangedCount > 0">
          <h4 class="section-title">
            页面级变更
            <el-tag size="small" type="warning" style="margin-left: 8px">{{ pageFieldChangedCount }} 处</el-tag>
          </h4>
          <el-table :data="pageDiffItems.filter(i => i.changed)" style="width: 100%" stripe>
            <el-table-column prop="field" label="字段" width="120" />
            <el-table-column prop="oldValue" label="当前值" show-overflow-tooltip>
              <template #default="scope">
                <span class="value-removed">{{ scope.row.oldValue }}</span>
              </template>
            </el-table-column>
            <el-table-column prop="newValue" label="AI建议" show-overflow-tooltip>
              <template #default="scope">
                <el-tag type="success" size="small">{{ scope.row.newValue }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="接受" width="70" align="center">
              <template #default="scope">
                <el-checkbox v-model="scope.row.accept" :disabled="applying" />
              </template>
            </el-table-column>
          </el-table>
        </template>

        <div class="revalidate-actions">
          <el-button @click="pageAcceptAll" :disabled="applying">全部接受</el-button>
          <el-button @click="pageRejectAll" :disabled="applying">全部保留</el-button>
          <el-button type="primary" @click="pageApplyChanges" :loading="applying">
            应用更改
          </el-button>
          <el-button
            v-if="isMultiImage && imageCount > 1"
            type="warning"
            @click="pageSaveAsNew"
            :loading="detaching"
          >
            <el-icon><DocumentAdd /></el-icon>
            另存为新记录
          </el-button>
          <el-button @click="pageCancelResult" :disabled="applying || detaching">稍后处理</el-button>
        </div>
      </template>

      <div v-else class="no-changes-hint">
        <el-icon><CircleCheck /></el-icon>
        <span>AI识别结果与当前数据一致，无需更新</span>
        <el-button type="primary" size="small" @click="pageCancelResult" style="margin-left: 12px">
          关闭
        </el-button>
      </div>
    </div>

    <!-- 整册识别结果对比 -->
    <div v-else-if="aiResult" class="revalidate-result">
      <el-alert
        :type="getConfidenceType(aiResult.confidence)"
        :closable="false"
        style="margin-bottom: 16px"
      >
        <template #title>
          AI识别完成，置信度: {{ (aiResult.confidence * 100).toFixed(0) }}%
          （模型: {{ aiResult.ai_model || '未知' }}
          <template v-if="aiResult.depth && aiResult.depth !== 'cover_only'">
            ，深度: {{ depthLabels[aiResult.depth] || aiResult.depth }}
          </template>）
        </template>
      </el-alert>

      <!-- 总览 -->
      <div class="summary-banner">
        <span class="summary-icon">📋</span>
        <span>
          发现 <strong>{{ recordChangedCount }}</strong> 处记录变更
          <template v-if="pageResults.length > 0">
            ，识别 <strong>{{ pageResults.length }}</strong> 页结果
          </template>
        </span>
      </div>

      <!-- 记录级变更（只显示有差异的字段） -->
      <template v-if="recordChangedCount > 0">
        <h4 class="section-title">
          记录级变更
          <el-tag size="small" type="danger" style="margin-left: 8px">{{ recordChangedCount }} 处</el-tag>
        </h4>
        <el-table :data="diffItems.filter(i => i.changed)" style="width: 100%" stripe>
          <el-table-column prop="field" label="字段" width="120" />
          <el-table-column prop="oldValue" label="当前值" show-overflow-tooltip>
            <template #default="scope">
              <span class="value-removed">{{ scope.row.oldValue }}</span>
            </template>
          </el-table-column>
          <el-table-column prop="newValue" label="AI建议" show-overflow-tooltip>
            <template #default="scope">
              <el-tag type="success" size="small">{{ scope.row.newValue }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column label="接受" width="70" align="center">
            <template #default="scope">
              <el-checkbox v-model="scope.row.accept" :disabled="applying" />
            </template>
          </el-table-column>
        </el-table>
      </template>
      <div v-else class="no-changes-hint" style="margin-bottom: 12px;">
        <el-icon><CircleCheck /></el-icon>
        <span>记录级数据一致，无需更新</span>
      </div>

      <!-- 逐页识别结果 -->
      <div v-if="pageResults.length > 0" class="page-results">
        <h4 class="section-title">
          📄 逐页识别结果
          <el-tag size="small" type="info" style="margin-left: 8px">
            {{ pageResults.length }} 页
          </el-tag>
          <el-checkbox
            v-model="acceptAllPages"
            style="margin-left: auto"
            :disabled="applying"
          >
            接受全部页面结果
          </el-checkbox>
        </h4>
        <el-collapse>
          <el-collapse-item
            v-for="page in pageResults"
            :key="page.page_number"
          >
            <template #title>
              <div class="page-title">
                <span class="page-num">P{{ page.page_number }}</span>
                <el-tag
                  :type="pageTypeTagType(page.page_type)"
                  size="small"
                >
                  {{ pageTypeLabels[page.page_type] || '未分类' }}
                </el-tag>
                <span class="page-desc-preview">
                  {{ page.page_description ? page.page_description.substring(0, 40) + '...' : '—' }}
                </span>
              </div>
            </template>
            <el-descriptions :column="1" border size="small">
              <el-descriptions-item label="页面类型">
                {{ pageTypeLabels[page.page_type] || page.page_type || '—' }}
              </el-descriptions-item>
              <el-descriptions-item label="页面描述">
                {{ page.page_description || '—' }}
              </el-descriptions-item>
              <el-descriptions-item label="关键词">
                <template v-if="page.page_keywords">
                  <el-tag
                    v-for="kw in page.page_keywords.split(',').filter(Boolean)"
                    :key="kw"
                    size="small"
                    style="margin: 2px"
                  >
                    {{ kw.trim() }}
                  </el-tag>
                </template>
                <span v-else>—</span>
              </el-descriptions-item>
              <el-descriptions-item v-if="page.place_names?.length" label="地名">
                {{ page.place_names.join('、') }}
              </el-descriptions-item>
            </el-descriptions>
          </el-collapse-item>
        </el-collapse>
      </div>

      <div class="revalidate-actions">
        <el-button @click="acceptAll" :disabled="applying">全部接受</el-button>
        <el-button @click="rejectAll" :disabled="applying">全部保留</el-button>
        <el-button type="primary" @click="applyChanges" :loading="applying">
          应用更改
        </el-button>
        <el-button @click="cancelResult" :disabled="applying">稍后处理</el-button>
      </div>
    </div>
  </el-dialog>
</template>

<script setup lang="ts">
import { ref, computed, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { MagicStick, InfoFilled, Reading, CircleCheck, Bell, DocumentAdd } from '@element-plus/icons-vue'
import api from '@/api/index'

const props = defineProps<{
  mapId: number
  visible: boolean
  isMultiImage?: boolean
  imageCount?: number
  viewingPage?: number  // 当前正在查看的页码
}>()

const emit = defineEmits<{
  'update:visible': [value: boolean]
  applied: []
  detached: [newMapId: number]
}>()

const dialogVisible = computed({
  get: () => props.visible,
  set: (val) => emit('update:visible', val)
})

// AI识别相关状态
const recognizing = ref(false)
const applying = ref(false)
const detaching = ref(false)
const aiResult = ref<any>(null)
const diffItems = ref<any[]>([])
const pageResults = ref<any[]>([])
const selectedDepth = ref<string>('sampled')
const acceptAllPages = ref(true)
const recognizingText = ref('AI识别中，请耐心等待...')

// 单页识别结果
const pageResult = ref<any>(null)
const pageRecordDiffItems = ref<any[]>([])  // 单页识别中的记录级 diff
const pageDiffItems = ref<any[]>([])        // 单页识别中的页面级 diff

// 上次未处理的识别记录（弹窗打开时检测到，但不自动展示）
const pendingRecord = ref<any>(null)

// 深度中文标签
const depthLabels: Record<string, string> = {
  current_page: '当前页',
  cover_only: '仅封面',
  sampled: '抽样识别',
  full: '逐页识别',
}

// 页面类型中文标签
const pageTypeLabels: Record<string, string> = {
  cover: '封面',
  contents: '目录',
  atlas_page: '舆图页',
  text_page: '文字页',
  back_cover: '封底',
}

// 页面级字段中文映射
const pageFieldLabels: Record<string, string> = {
  page_type: '页面类型',
  page_description: '页面描述',
  page_keywords: '关键词',
}

// 页面类型 → Tag 颜色
function pageTypeTagType(pt: string): '' | 'success' | 'warning' | 'info' | 'danger' {
  const map: Record<string, '' | 'success' | 'warning' | 'info' | 'danger'> = {
    cover: '',
    contents: 'info',
    atlas_page: 'success',
    text_page: 'warning',
    back_cover: 'info',
  }
  return map[pt] || 'info'
}

// 记录级字段中文映射（对齐 HistoricalMap 数据库模型）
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
  projection: '投影方式',
  publication_date: '制图日期',
  version: '版本',
  related_events: '相关历史事件',
  cultural_context: '文化背景',
  color_mode: '颜色模式',
}

// ============ Pending 记录操作 ============

/** 用户主动选择查看上次未处理的结果 */
function viewPendingRecord() {
  if (!pendingRecord.value) return
  loadPendingRecord(pendingRecord.value)
  pendingRecord.value = null  // 消耗掉提示
}

/** 用户选择忽略上次结果，重新识别 */
function dismissPending() {
  pendingRecord.value = null
}

/** 格式化时间显示 */
function formatTime(isoStr: string) {
  if (!isoStr) return ''
  try {
    const d = new Date(isoStr)
    const now = new Date()
    const diffMs = now.getTime() - d.getTime()
    const diffMin = Math.floor(diffMs / 60000)
    if (diffMin < 1) return '刚刚'
    if (diffMin < 60) return `${diffMin}分钟前`
    const diffHr = Math.floor(diffMin / 60)
    if (diffHr < 24) return `${diffHr}小时前`
    return d.toLocaleDateString('zh-CN')
  } catch {
    return ''
  }
}

/** 整册识别 — 记录级变更数量 */
const recordChangedCount = computed(() =>
  diffItems.value.filter(i => i.changed).length
)

/** 单页识别 — 记录级变更数量 */
const pageRecordChangedCount = computed(() =>
  pageRecordDiffItems.value.filter(i => i.changed).length
)

/** 单页识别 — 页面级变更数量 */
const pageFieldChangedCount = computed(() =>
  pageDiffItems.value.filter(i => i.changed).length
)

// ============ 弹窗打开时 ============

watch(() => props.visible, async (val) => {
  if (!val) return

  // 先清空内存中的旧状态
  aiResult.value = null
  diffItems.value = []
  pageResults.value = []
  pageResult.value = null
  pageRecordDiffItems.value = []
  pageDiffItems.value = []
  pendingRecord.value = null

  // 默认深度选择
  if (!props.isMultiImage) {
    selectedDepth.value = 'cover_only'
  } else {
    selectedDepth.value = 'current_page'
  }

  // 检查是否有 pending 的识别记录 — 仅存储，不自动展示
  try {
    const res = await api.get(`/api/maps/${props.mapId}/ai-pending-check/`)
    if (res.has_pending && res.record) {
      const r = res.record
      pendingRecord.value = {
        ...r,
        changedCount: r.diff?.changed_fields?.length || 0,
        recognizedAt: r.recognized_at,
      }
    }
  } catch {
    // 查询失败不影响正常流程
  }
})

// 加载未处理的识别记录，直接展示对比
function loadPendingRecord(record: any) {
  // 使用后端 diff_summary 中的 recognition_type 字段区分类型（不再依赖 old_data 内容猜测）
  const recognitionType = record.diff?.recognition_type

  if (recognitionType === 'page') {
    // 单页识别结果
    const pageNum = record.diff?.page_number || record.old_data?.page_number || props.viewingPage || 1
    pageResult.value = {
      page_number: pageNum,
      history_id: record.history_id,
      old_data: record.old_data,
      new_data: record.new_data,
      diff: record.diff,
      place_names: record.new_data?.place_names || [],
      confidence: record.confidence,
      ai_model: record.ai_model,
    }
    generatePageDiffItems(record.old_data, record.new_data, record.diff)
  } else {
    // 整册识别结果（recognition_type === 'record' 或旧记录兼容）
    aiResult.value = {
      history_id: record.history_id,
      confidence: record.confidence,
      ai_model: record.ai_model,
      depth: record.diff?.depth || 'cover_only',
    }
    generateDiffItems(record.old_data, record.new_data, record.diff)
    // 从 diff_summary 恢复逐页结果（已落库）
    pageResults.value = record.diff?.page_results || []
  }
}

// 开始AI识别
async function startRecognition() {
  recognizing.value = true
  recognizingText.value = 'AI识别中，请耐心等待...'
  pageResult.value = null
  pageRecordDiffItems.value = []
  pageDiffItems.value = []

  // 单页识别走独立端点
  if (selectedDepth.value === 'current_page' && props.isMultiImage && props.viewingPage) {
    try {
      const response = await api.post(
        `/api/maps/${props.mapId}/ai-revalidate-page/${props.viewingPage}/`,
        {},
        { timeout: 120000 }
      )
      pageResult.value = response
      generatePageDiffItems(response.old_data, response.new_data, response.diff)
      ElMessage.success(`第${props.viewingPage}页识别完成`)
    } catch (err: any) {
      console.error('单页识别失败:', err)
      ElMessage.error(err.response?.data?.error || 'AI识别失败，请稍后重试')
    } finally {
      recognizing.value = false
    }
    return
  }

  // 整册识别走原有端点
  const timeout = selectedDepth.value === 'full' ? 600000 : 120000

  try {
    const depth = selectedDepth.value === 'current_page' ? 'cover_only' : selectedDepth.value
    const response = await api.post(`/api/maps/${props.mapId}/ai-revalidate/`, {
      depth,
    }, { timeout })

    // 保存识别结果
    aiResult.value = response

    // 生成差异对比项
    generateDiffItems(response.old_data, response.new_data, response.diff)

    // 提取逐页结果
    pageResults.value = response.page_results || []

    ElMessage.success('AI识别完成')
  } catch (err: any) {
    console.error('AI识别失败:', err)
    ElMessage.error(err.response?.data?.error || 'AI识别失败，请稍后重试')
  } finally {
    recognizing.value = false
  }
}

// 生成差异对比项（整册识别用）
function generateDiffItems(oldData: any, newData: any, diff: any) {
  const items: any[] = []

  // 只遍历 diff 中实际发生变更的字段，而非 fieldLabels 中写死的列表
  const changedFields = diff?.changed_fields || []

  for (const field of changedFields) {
    const oldValue = oldData?.[field]
    const newValue = newData?.[field]
    const detail = diff?.detail?.[field]

    items.push({
      field: fieldLabels[field] || field,
      fieldKey: field,
      oldValue: formatFieldValue(oldValue ?? detail?.old),
      newValue: formatFieldValue(newValue ?? detail?.new),
      changed: true,
      accept: true, // 默认接受所有变更
    })
  }

  diffItems.value = items
}

// 生成单页识别的差异对比项（拆分为记录级 + 页面级两组）
function generatePageDiffItems(oldData: any, newData: any, diff: any) {
  // 记录级 diff（来自 diff.record_diff 或从 changed_fields 中非 page: 前缀的字段提取）
  const recordDiff = diff?.record_diff
  const recordFields = recordDiff?.changed_fields || []
  const recordItems: any[] = []
  for (const field of recordFields) {
    const detail = recordDiff?.detail?.[field]
    recordItems.push({
      field: fieldLabels[field] || field,
      fieldKey: field,
      oldValue: formatFieldValue(oldData?.[field] ?? detail?.old),
      newValue: formatFieldValue(newData?.[field] ?? detail?.new),
      changed: true,
      accept: true,
    })
  }
  pageRecordDiffItems.value = recordItems

  // 页面级 diff
  const pageDiff = diff?.page_diff
  const pageFields = pageDiff?.changed_fields || []
  const pageItems: any[] = []
  for (const field of pageFields) {
    const detail = pageDiff?.detail?.[field]
    pageItems.push({
      field: pageFieldLabels[field] || field,
      fieldKey: field,
      oldValue: formatFieldValue(oldData?.[field] ?? detail?.old),
      newValue: formatFieldValue(newData?.[field] ?? detail?.new),
      changed: true,
      accept: true,
    })
  }
  pageDiffItems.value = pageItems
}

// 格式化字段值显示
function formatFieldValue(value: any): string {
  if (Array.isArray(value)) {
    return value.join(', ')
  }
  return value !== null && value !== undefined && value !== '' ? String(value) : '（空）'
}

// ============ 整册识别操作 ============

// 全部接受
function acceptAll() {
  diffItems.value.forEach(item => {
    if (item.changed) {
      item.accept = true
    }
  })
  acceptAllPages.value = true
}

// 全部保留
function rejectAll() {
  diffItems.value.forEach(item => {
    item.accept = false
  })
  acceptAllPages.value = false
}

// 应用AI更改
async function applyChanges() {
  const acceptedFields = diffItems.value
    .filter(item => item.accept && item.changed)
    .map(item => item.fieldKey)

  // 如果有逐页结果且用户接受，加上 page_results
  const shouldApplyPages = pageResults.value.length > 0 && acceptAllPages.value
  if (shouldApplyPages) {
    acceptedFields.push('page_results')
  }

  if (acceptedFields.length === 0) {
    ElMessage.warning('请选择要应用的更改')
    return
  }

  applying.value = true
  try {
    const payload: any = {
      history_id: aiResult.value.history_id,
      accepted_fields: acceptedFields,
    }

    // 传递逐页结果和深度
    if (shouldApplyPages) {
      payload.page_results = pageResults.value
      payload.depth = aiResult.value.depth || 'cover_only'
    }

    await api.post(`/api/maps/${props.mapId}/ai-apply/`, payload, {
      timeout: 30000
    })

    // 计算实际更新的记录字段数（排除 page_results）
    const recordFieldCount = acceptedFields.filter(f => f !== 'page_results').length
    const msg = shouldApplyPages
      ? `成功应用 ${recordFieldCount} 项记录更新 + ${pageResults.value.length} 页结果`
      : `成功应用 ${recordFieldCount} 项更改`
    ElMessage.success(msg)

    // 清空AI结果（已应用，不再需要保留）
    aiResult.value = null
    diffItems.value = []
    pageResults.value = []
    acceptAllPages.value = true

    // 通知父组件刷新数据
    emit('applied')
  } catch (err: any) {
    console.error('应用更改失败:', err)
    ElMessage.error(err.response?.data?.error || '应用更改失败')
  } finally {
    applying.value = false
  }
}

// ============ 单页识别操作 ============

function pageAcceptAll() {
  pageRecordDiffItems.value.forEach(item => {
    if (item.changed) item.accept = true
  })
  pageDiffItems.value.forEach(item => {
    if (item.changed) item.accept = true
  })
}

function pageRejectAll() {
  pageRecordDiffItems.value.forEach(item => {
    if (item.changed) item.accept = false
  })
  pageDiffItems.value.forEach(item => {
    if (item.changed) item.accept = false
  })
}

async function pageApplyChanges() {
  // 收集记录级接受字段
  const acceptedRecordFields = pageRecordDiffItems.value
    .filter(item => item.accept && item.changed)
    .map(item => item.fieldKey)

  // 收集页面级接受字段
  const acceptedPageFields = pageDiffItems.value
    .filter(item => item.accept && item.changed)
    .map(item => item.fieldKey)

  // 构建 accepted_fields：记录级字段 + page_results（如果有页面级变更）
  const acceptedFields = [...acceptedRecordFields]
  const hasPageChanges = acceptedPageFields.length > 0
  if (hasPageChanges) {
    acceptedFields.push('page_results')
  }

  if (acceptedFields.length === 0) {
    ElMessage.warning('请选择要应用的更改')
    return
  }

  applying.value = true
  try {
    const payload: any = {
      history_id: pageResult.value.history_id,
      accepted_fields: acceptedFields,
      depth: 'current_page',
    }

    // 如果有页面级变更，构造 page_results
    if (hasPageChanges) {
      const newPageData: any = { page_number: pageResult.value.page_number }
      acceptedPageFields.forEach((field: string) => {
        newPageData[field] = pageResult.value.new_data[field]
      })
      payload.page_results = [newPageData]
    }

    await api.post(`/api/maps/${props.mapId}/ai-apply/`, payload, { timeout: 30000 })

    const msgParts: string[] = []
    if (acceptedRecordFields.length > 0) {
      msgParts.push(`${acceptedRecordFields.length} 项记录更新`)
    }
    if (hasPageChanges) {
      msgParts.push(`第${pageResult.value.page_number}页数据更新`)
    }
    ElMessage.success(`成功应用 ${msgParts.join(' + ')}`)

    // 清空单页结果
    pageResult.value = null
    pageRecordDiffItems.value = []
    pageDiffItems.value = []
    emit('applied')
  } catch (err: any) {
    console.error('应用更改失败:', err)
    ElMessage.error(err.response?.data?.error || '应用更改失败')
  } finally {
    applying.value = false
  }
}

async function pageSaveAsNew() {
  /** AI识别结果另存为新记录：将该页从原记录分离，创建独立新记录 */
  if (!pageResult.value) return

  try {
    await ElMessageBox.confirm(
      '将该页从当前记录分离，并用AI识别的元数据创建一条新记录。原记录不受影响（仅移除该页图片）。',
      '另存为新记录',
      { confirmButtonText: '确认另存', cancelButtonText: '取消', type: 'warning' },
    )
  } catch {
    return  // 用户取消
  }

  detaching.value = true
  try {
    const res: any = await api.post(
      `/api/maps/${props.mapId}/images/${pageResult.value.page_number}/ai-revalidate-and-detach/`,
      { history_id: pageResult.value.history_id },
      { timeout: 120000 },
    )
    if (res.success) {
      ElMessage.success(`已另存为新记录：${res.new_map_title}`)
      pageResult.value = null
      pageRecordDiffItems.value = []
      pageDiffItems.value = []
      emit('detached', res.new_map_id)
      emit('update:visible', false)
    } else {
      ElMessage.error(res.error || '另存为新记录失败')
    }
  } catch (err: any) {
    ElMessage.error(err?.response?.data?.error || '另存为新记录失败，请稍后重试')
  } finally {
    detaching.value = false
  }
}

function pageCancelResult() {
  // 稍后处理：只关闭弹窗，后端 pending 记录保留，下次打开还能看到
  emit('update:visible', false)
}

// ============ 通用 ============

// 稍后处理：只关闭弹窗，不清空数据
function cancelResult() {
  emit('update:visible', false)
}

// 获取置信度类型
function getConfidenceType(confidence: number): 'success' | 'warning' | 'error' {
  if (confidence >= 0.8) return 'success'
  if (confidence >= 0.6) return 'warning'
  return 'error'
}

// 关闭时：不清空数据，后端 pending 记录保留，下次打开自动加载
function onClose() {
  // 无需清理，数据在 AIRecognitionHistory 里持久化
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

.depth-selector {
  margin-bottom: 20px;
  text-align: left;
}

/* 上次未处理结果提示 */
.pending-notice {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 14px 16px;
  margin-bottom: 20px;
  background: #fdf6ec;
  border: 1px solid #faecd8;
  border-radius: 8px;
  text-align: left;
}

.pending-notice .pending-icon {
  font-size: 22px;
  color: #e6a23c;
  flex-shrink: 0;
}

.pending-notice .pending-info {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.pending-notice .pending-title {
  font-size: 14px;
  font-weight: 500;
  color: #303133;
}

.pending-notice .pending-meta {
  font-size: 12px;
  color: #909399;
}

.depth-title {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-bottom: 12px;
  font-size: 14px;
  color: #303133;
}

.depth-group {
  width: 100%;
  margin-bottom: 10px;
}

.depth-group :deep(.el-radio-button__inner) {
  width: 100%;
}

.depth-hint {
  color: #909399;
  font-size: 12px;
  padding: 4px 0;
}

.revalidate-result {
  /* no extra padding needed */
}

.section-title {
  display: flex;
  align-items: center;
  margin: 16px 0 8px;
  font-size: 14px;
  color: #303133;
}

.page-results {
  margin-top: 8px;
}

.page-title {
  display: flex;
  align-items: center;
  gap: 8px;
  width: 100%;
}

.page-num {
  font-weight: 600;
  color: #409EFF;
  min-width: 30px;
}

.page-desc-preview {
  color: #909399;
  font-size: 12px;
  flex: 1;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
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

.page-result-card {
  padding: 0;
}

.place-names-hint {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 8px 12px;
  margin-bottom: 12px;
  background: #f0f9eb;
  border-radius: 4px;
  color: #67c23a;
  font-size: 13px;
}

.no-changes-hint {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 20px;
  color: #67c23a;
  font-size: 14px;
  justify-content: center;
}

/* 总览横幅 */
.summary-banner {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 12px 16px;
  margin-bottom: 12px;
  background: linear-gradient(135deg, #ecf5ff 0%, #f0f9eb 100%);
  border-radius: 8px;
  border-left: 4px solid #409EFF;
  font-size: 14px;
  color: #303133;
}

.summary-banner .summary-icon {
  font-size: 18px;
}

.summary-banner strong {
  color: #409EFF;
  font-size: 18px;
}

.summary-no-change {
  color: #67c23a;
}
</style>
