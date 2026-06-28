<template>
  <div class="map-edit">
    <div class="page-header">
      <el-page-header @back="goBack" :title="map?.title || '地图详情编辑'">
        <template #content>
          <div class="header-content">
            <span class="title">编辑地图信息</span>
            <el-tag v-if="isAiGenerated" type="warning" size="small" style="margin-left: 12px">
              AI识别
            </el-tag>
          </div>
        </template>
      </el-page-header>

      <div class="header-actions">
        <el-button @click="goBack">取消</el-button>
        <el-button type="primary" @click="saveMap" :loading="saving">
          保存修改
        </el-button>
      </div>
    </div>

    <div v-if="loading" class="loading-container">
      <el-skeleton :rows="6" animated />
    </div>

    <div v-else-if="map" class="edit-content">
      <!-- AI识别卡片 -->
      <el-card class="edit-card ai-card">
        <template #header>
          <div class="ai-card-header">
            <span>🤖 AI智能识别</span>
            <el-tag v-if="map?.ai_last_check_at" size="small" type="info">
              上次校验: {{ formatDate(map.ai_last_check_at) }}
            </el-tag>
          </div>
        </template>

        <!-- 未识别状态 -->
        <div v-if="!aiResult">
          <el-descriptions :column="2" border class="ai-status">
            <el-descriptions-item label="AI模型版本">
              {{ map?.ai_model_version || '未知' }}
            </el-descriptions-item>
            <el-descriptions-item label="识别状态">
              <el-tag v-if="map?.ai_last_check_at" type="success">已校验</el-tag>
              <el-tag v-else type="info">未校验</el-tag>
            </el-descriptions-item>
          </el-descriptions>

          <el-button
            type="primary"
            @click="startAiRecognition"
            :loading="recognizing"
            style="margin-top: 16px; width: 100%"
            size="large"
          >
            <el-icon><MagicStick /></el-icon>
            {{ recognizing ? 'AI识别中...' : '开始AI重新识别' }}
          </el-button>

          <div class="ai-tip">
            <el-icon><InfoFilled /></el-icon>
            <span>AI将重新分析地图图片，识别标题、时期、类型等信息</span>
          </div>
        </div>

        <!-- 识别结果对比 -->
        <div v-else class="ai-result">
          <el-alert
            :type="getConfidenceType(aiResult.confidence)"
            :closable="false"
            style="margin-bottom: 16px"
          >
            <template #title>
              AI识别完成，置信度: {{ (aiResult.confidence * 100).toFixed(0) }}%
            </template>
          </el-alert>

          <el-table :data="diffItems" style="width: 100%" max-height="400">
            <el-table-column prop="field" label="字段" width="120" />
            <el-table-column prop="oldValue" label="当前值" show-overflow-tooltip />
            <el-table-column prop="newValue" label="AI建议" show-overflow-tooltip>
              <template #default="scope">
                <el-tag v-if="scope.row.changed" type="success" size="small">
                  {{ scope.row.newValue }}
                </el-tag>
                <span v-else class="unchanged">{{ scope.row.oldValue }}</span>
              </template>
            </el-table-column>
            <el-table-column label="接受" width="80" align="center">
              <template #default="scope">
                <el-checkbox
                  v-if="scope.row.changed"
                  v-model="scope.row.accept"
                  :disabled="applying"
                />
              </template>
            </el-table-column>
          </el-table>

          <div class="ai-actions">
            <el-button @click="acceptAll" :disabled="applying">全部接受</el-button>
            <el-button @click="rejectAll" :disabled="applying">全部保留</el-button>
            <el-button type="primary" @click="applyAiChanges" :loading="applying">
              应用更改
            </el-button>
            <el-button @click="cancelAiResult" :disabled="applying">取消</el-button>
          </div>
        </div>
      </el-card>

      <el-card class="edit-card">
        <template #header>
          <span>基本信息</span>
        </template>

        <el-form :model="form" label-width="120px" :rules="rules" ref="formRef">
          <el-form-item label="标题" prop="title">
            <el-input v-model="form.title" placeholder="请输入地图标题" />
          </el-form-item>

          <el-form-item label="副标题">
            <el-input v-model="form.subtitle" placeholder="请输入副标题（可选）" />
          </el-form-item>

          <el-form-item label="地图简介" prop="description">
            <el-input
              v-model="form.description"
              type="textarea"
              :rows="4"
              placeholder="请输入地图简介（100-200字）"
            />
          </el-form-item>

          <el-form-item label="关键词">
            <el-input v-model="form.keywords" placeholder="请输入关键词，用逗号分隔" />
            <div class="form-tip">例如：磨山,武汉,地形图,民国</div>
          </el-form-item>
        </el-form>
      </el-card>

      <el-card class="edit-card">
        <template #header>
          <span>分类信息</span>
        </template>

        <el-form :model="form" label-width="120px">
          <el-form-item label="历史时期">
            <el-select v-model="form.historical_period" placeholder="请选择历史时期">
              <el-option
                v-for="period in periods"
                :key="period.id"
                :label="period.name"
                :value="period.id"
              />
            </el-select>
          </el-form-item>

          <el-form-item label="地图类型">
            <el-select v-model="form.map_type" placeholder="请选择地图类型">
              <el-option
                v-for="type in mapTypes"
                :key="type.id"
                :label="type.name"
                :value="type.id"
              />
            </el-select>
          </el-form-item>

          <el-form-item label="地理区域">
            <el-select
              v-model="form.geographic_regions"
              multiple
              placeholder="请选择地理区域"
            >
              <el-option
                v-for="region in regions"
                :key="region.id"
                :label="region.name"
                :value="region.id"
              />
            </el-select>
          </el-form-item>

          <el-form-item label="制图者">
            <el-select
              v-model="form.cartographer"
              filterable
              allow-create
              placeholder="请选择或输入制图者"
            >
              <el-option
                v-for="cartographer in cartographers"
                :key="cartographer.id"
                :label="cartographer.name"
                :value="cartographer.id"
              />
            </el-select>
          </el-form-item>

          <el-form-item label="语言">
            <el-select v-model="form.language" placeholder="请选择语言">
              <el-option
                v-for="lang in languages"
                :key="lang.id"
                :label="lang.name"
                :value="lang.id"
              />
            </el-select>
          </el-form-item>
        </el-form>
      </el-card>

      <el-card class="edit-card">
        <template #header>
          <span>技术信息</span>
        </template>

        <el-form :model="form" label-width="120px">
          <el-form-item label="比例尺">
            <el-input v-model="form.scale" placeholder="例如：1:50000" />
          </el-form-item>

          <el-form-item label="出版商">
            <el-input v-model="form.publisher" placeholder="请输入出版商" />
          </el-form-item>

          <el-form-item label="制图日期">
            <el-date-picker
              v-model="form.publication_date"
              type="date"
              placeholder="选择日期"
              value-format="YYYY-MM-DD"
            />
          </el-form-item>

          <el-form-item label="覆盖区域">
            <el-input v-model="form.coverage_area" placeholder="请输入覆盖区域" />
          </el-form-item>

          <el-form-item label="投影方式">
            <el-select v-model="form.projection" placeholder="请选择投影方式">
              <el-option
                v-for="proj in projections"
                :key="proj.id"
                :label="proj.name"
                :value="proj.id"
              />
            </el-select>
          </el-form-item>
        </el-form>
      </el-card>

      <!-- 元数据（只读） -->
      <el-card class="edit-card readonly-card">
        <template #header>
          <span>元数据（自动生成，不可编辑）</span>
        </template>

        <el-descriptions :column="3" border>
          <el-descriptions-item label="文件格式">
            {{ map.file_format || '-' }}
          </el-descriptions-item>
          <el-descriptions-item label="分辨率">
            {{ map.resolution || '-' }}
          </el-descriptions-item>
          <el-descriptions-item label="文件大小">
            {{ map.file_size || '-' }}
          </el-descriptions-item>
          <el-descriptions-item label="颜色模式">
            {{ map.color_mode === 'color' ? '彩色' : '黑白' }}
          </el-descriptions-item>
          <el-descriptions-item label="创建时间">
            {{ formatDate(map.created_at) }}
          </el-descriptions-item>
          <el-descriptions-item label="更新时间">
            {{ formatDate(map.updated_at) }}
          </el-descriptions-item>
        </el-descriptions>
      </el-card>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, reactive, onMounted, computed } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { ElMessage, ElMessageBox, type FormInstance } from 'element-plus'
import { MagicStick, InfoFilled } from '@element-plus/icons-vue'
import api from '@/api/index'

const router = useRouter()
const route = useRoute()

const mapId = route.params.id as string
const formRef = ref<FormInstance>()

const loading = ref(true)
const saving = ref(false)
const map = ref<any>(null)
const isAiGenerated = ref(false)

// AI识别相关状态
const recognizing = ref(false)
const applying = ref(false)
const aiResult = ref<any>(null)
const diffItems = ref<any[]>([])

// 分类数据
const periods = ref<any[]>([])
const mapTypes = ref<any[]>([])
const regions = ref<any[]>([])
const cartographers = ref<any[]>([])
const languages = ref<any[]>([])
const projections = ref<any[]>([])

// 表单数据
const form = reactive({
  title: '',
  subtitle: '',
  description: '',
  keywords: '',
  historical_period: null as number | null,
  map_type: null as number | null,
  geographic_regions: [] as number[],
  cartographer: null as number | null,
  language: null as number | null,
  scale: '',
  publisher: '',
  publication_date: '',
  coverage_area: '',
  projection: null as number | null
})

// 验证规则
const rules = {
  title: [{ required: true, message: '请输入标题', trigger: 'blur' }],
  description: [{ required: true, message: '请输入简介', trigger: 'blur' }]
}

// 加载地图数据
async function loadMap() {
  loading.value = true
  try {
    const response = await api.get(`/api/maps/${mapId}/`)
    console.log('API Response:', response)

    // 修复：访问 response.data 获取实际数据
    map.value = response.data

    console.log('Map value:', map.value)
    console.log('Map title:', map.value?.title)

    // 填充表单 - 修复：对象字段提取 id
    form.title = map.value.title || ''
    form.subtitle = map.value.subtitle || ''
    form.description = map.value.description || ''
    form.keywords = map.value.keywords || ''
    form.historical_period = map.value.historical_period?.id || null  // 修复
    form.map_type = map.value.map_type?.id || null  // 修复
    form.geographic_regions = map.value.geographic_regions?.map((r: any) => r.id) || []
    form.cartographer = map.value.cartographer?.id || null  // 修复
    form.language = map.value.language?.id || null  // 修复
    form.scale = map.value.scale || ''
    form.publisher = map.value.publisher || ''
    form.publication_date = map.value.publication_date || ''
    form.coverage_area = map.value.coverage_area || ''
    form.projection = map.value.projection?.id || null  // 修复

    // 检查是否是AI生成的
    isAiGenerated.value = map.value.scan_item !== undefined && map.value.scan_item !== null

  } catch (err: any) {
    console.error('Load error:', err)
    ElMessage.error(err.response?.data?.error || err.message || '加载地图数据失败')
    router.back()
  } finally {
    loading.value = false
  }
}

// 加载分类数据
async function loadCategories() {
  try {
    const [periodsRes, typesRes, regionsRes, cartographersRes, languagesRes, projectionsRes] =
      await Promise.all([
        api.get('/api/periods/'),
        api.get('/api/types/'),
        api.get('/api/regions/'),
        api.get('/api/cartographers/'),
        api.get('/api/languages/'),
        api.get('/api/projections/')
      ])

    // 修复：拦截器返回 {data: [...]}，需要访问 .data
    periods.value = periodsRes.data || []
    mapTypes.value = typesRes.data || []
    regions.value = regionsRes.data || []
    cartographers.value = cartographersRes.data || []
    languages.value = languagesRes.data || []
    projections.value = projectionsRes.data || []
  } catch (err) {
    console.error('Failed to load categories:', err)
  }
}

// 保存地图
async function saveMap() {
  const valid = await formRef.value?.validate().catch(() => false)
  if (!valid) return

  saving.value = true
  try {
    const data = {
      title: form.title,
      subtitle: form.subtitle,
      description: form.description,
      keywords: form.keywords,
      historical_period: form.historical_period,
      map_type: form.map_type,
      geographic_regions: form.geographic_regions,
      cartographer: form.cartographer,
      language: form.language,
      scale: form.scale,
      publisher: form.publisher,
      publication_date: form.publication_date || null,
      coverage_area: form.coverage_area,
      projection: form.projection
    }

    await api.patch(`/api/maps/${mapId}/`, data)
    ElMessage.success('保存成功')
    router.push(`/map/${mapId}`)
  } catch (err: any) {
    ElMessage.error(err.response?.data?.error || '保存失败')
  } finally {
    saving.value = false
  }
}

function goBack() {
  router.back()
}

function formatDate(dateStr: string) {
  if (!dateStr) return '-'
  return new Date(dateStr).toLocaleString('zh-CN')
}

// ==================== AI识别相关方法 ====================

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
async function startAiRecognition() {
  recognizing.value = true
  try {
    // 注意：axios 拦截器已剥 response.data，这里 response 就是后端返回的数据对象
    const response = await api.post(`/api/maps/${mapId}/ai-revalidate/`, {}, {
      timeout: 120000  // AI 识别耗时较长，给 120 秒
    })

    // 保存识别结果
    aiResult.value = response

    // 生成差异对比项
    generateDiffItems(response.old_data, response.new_data, response.diff)

    ElMessage.success('AI识别完成')
  } catch (err: any) {
    console.error('AI识别失败:', err)
    ElMessage.error(err.response?.data?.error || 'AI识别失败')
  } finally {
    recognizing.value = false
  }
}

// 生成差异对比项
function generateDiffItems(oldData: any, newData: any, diff: any) {
  const items: any[] = []

  // 遍历所有可能的字段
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
async function applyAiChanges() {
  const acceptedFields = diffItems.value
    .filter(item => item.accept && item.changed)
    .map(item => item.fieldKey)

  if (acceptedFields.length === 0) {
    ElMessage.warning('请选择要应用的更改')
    return
  }

  applying.value = true
  try {
    await api.post(`/api/maps/${mapId}/ai-apply/`, {
      history_id: aiResult.value.history_id,
      accepted_fields: acceptedFields
    }, {
      timeout: 30000
    })

    ElMessage.success(`成功应用 ${acceptedFields.length} 项更改`)

    // 重新加载地图数据
    await loadMap()

    // 清空AI结果
    cancelAiResult()
  } catch (err: any) {
    console.error('应用更改失败:', err)
    ElMessage.error(err.response?.data?.error || '应用更改失败')
  } finally {
    applying.value = false
  }
}

// 取消AI结果
function cancelAiResult() {
  aiResult.value = null
  diffItems.value = []
}

// 获取置信度类型
function getConfidenceType(confidence: number): 'success' | 'warning' | 'error' {
  if (confidence >= 0.8) return 'success'
  if (confidence >= 0.6) return 'warning'
  return 'error'
}

onMounted(() => {
  loadMap()
  loadCategories()
})
</script>

<style scoped>
.map-edit {
  max-width: 1000px;
  margin: 0 auto;
  padding: 24px;
}

.page-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 24px;
}

.header-content {
  display: flex;
  align-items: center;
}

.header-content .title {
  font-size: 18px;
  font-weight: 600;
}

.header-actions {
  display: flex;
  gap: 12px;
}

.loading-container {
  padding: 40px;
}

.edit-content {
  display: flex;
  flex-direction: column;
  gap: 24px;
}

.edit-card {
  margin: 0;
}

.readonly-card {
  background-color: #f5f7fa;
}

.form-tip {
  font-size: 12px;
  color: #909399;
  margin-top: 4px;
}

/* AI识别卡片样式 */
.ai-card {
  border: 2px solid #409EFF;
  background: linear-gradient(135deg, #f0f9ff 0%, #ffffff 100%);
}

.ai-card-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.ai-status {
  margin-bottom: 12px;
}

.ai-tip {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-top: 12px;
  padding: 8px 12px;
  background-color: #f0f9ff;
  border-radius: 4px;
  font-size: 13px;
  color: #606266;
}

.ai-result {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.unchanged {
  color: #909399;
}

.ai-actions {
  display: flex;
  gap: 12px;
  justify-content: flex-end;
  padding-top: 12px;
  border-top: 1px solid #ebeef5;
}

.ai-actions .el-button {
  min-width: 100px;
}
</style>
