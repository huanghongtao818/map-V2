<template>
  <div class="map-import">
    <el-page-header @back="goBack" title="地图录入">
      <template #content>
        <span class="text-large font-600 mr-3">地图批量录入</span>
      </template>
    </el-page-header>

    <div class="import-container">
      <el-card class="import-card">
        <template #header>
          <div class="card-header">
            <span>选择录入方式</span>
          </div>
        </template>

        <div class="import-methods">
          <el-radio-group v-model="importMethod" @change="onMethodChange">
            <el-radio label="json">
              <div class="method-option">
                <el-icon class="method-icon"><Document /></el-icon>
                <div class="method-info">
                  <div class="method-title">JSON格式录入</div>
                  <div class="method-desc">使用标准化JSON格式批量录入</div>
                </div>
              </div>
            </el-radio>

            <el-radio label="word">
              <div class="method-option">
                <el-icon class="method-icon"><EditPen /></el-icon>
                <div class="method-info">
                  <div class="method-title">Word文档解析</div>
                  <div class="method-desc">粘贴Word文档内容自动解析</div>
                </div>
              </div>
            </el-radio>

            <el-radio label="form">
              <div class="method-option">
                <el-icon class="method-icon"><Plus /></el-icon>
                <div class="method-info">
                  <div class="method-title">表单录入</div>
                  <div class="method-desc">手动填写单个地图信息</div>
                </div>
              </div>
            </el-radio>
          </el-radio-group>
        </div>
      </el-card>

      <!-- JSON格式录入 -->
      <el-card v-if="importMethod === 'json'" class="import-card">
        <template #header>
          <div class="card-header">
            <span>JSON格式录入</span>
            <el-button type="primary" size="small" @click="downloadTemplate">下载模板</el-button>
          </div>
        </template>

        <div class="json-import">
          <el-upload
            class="upload-demo"
            drag
            :auto-upload="false"
            :on-change="handleJsonFileChange"
            accept=".json"
          >
            <el-icon class="el-icon--upload"><upload-filled /></el-icon>
            <div class="el-upload__text">
              将JSON文件拖到此处，或<em>点击上传</em>
            </div>
            <template #tip>
              <div class="el-upload__tip">
                只能上传JSON文件，且不超过10MB
              </div>
            </template>
          </el-upload>

          <div v-if="jsonContent" class="json-preview">
            <div class="preview-header">
              <span>JSON内容预览</span>
              <el-button type="text" @click="clearJson">清空</el-button>
            </div>
            <el-input
              v-model="jsonContent"
              type="textarea"
              :rows="10"
              placeholder="请输入JSON内容..."
            />
          </div>
        </div>
      </el-card>

      <!-- Word文档解析 -->
      <el-card v-if="importMethod === 'word'" class="import-card">
        <template #header>
          <div class="card-header">
            <span>Word文档内容解析</span>
            <el-button type="primary" size="small" @click="showWordExample">查看示例</el-button>
          </div>
        </template>

        <div class="word-import">
          <el-alert
            title="使用说明"
            type="info"
            description="请将Word文档中的地图信息复制粘贴到下方文本框中，系统会自动解析并提取地图信息。支持识别标题、年代、制图者、地理区域等信息。"
            :closable="false"
            show-icon
          />

          <el-input
            v-model="wordContent"
            type="textarea"
            :rows="15"
            placeholder="请粘贴Word文档内容，例如：

大清万年一统地理全图
清代康熙年间绘制的全国地图
年代：1708年
制图者：黄宗羲
类型：行政区划图
区域：全国、各省
比例尺：1:3000000

北京城图
明清北京城市布局图
年代：1630年
制图者：徐霞客
类型：城市图
区域：北京、京城
比例尺：1:50000"
          />

          <div class="word-actions">
            <el-button @click="parseWordContent" type="primary" :disabled="!wordContent.trim()">
              <el-icon><Search /></el-icon>
              解析内容
            </el-button>
            <el-button @click="clearWord">清空</el-button>
          </div>

          <!-- 解析结果预览 -->
          <div v-if="parsedMaps.length > 0" class="parsed-result">
            <div class="result-header">
              <span>解析结果 ({{ parsedMaps.length }} 个地图)</span>
              <el-button type="text" @click="toggleAllExpanded">
                {{ allExpanded ? '收起全部' : '展开全部' }}
              </el-button>
            </div>

            <el-collapse v-model="activeCollapse">
              <el-collapse-item
                v-for="(map, index) in parsedMaps"
                :key="index"
                :title="`地图 ${index + 1}: ${map.title}`"
                :name="index"
              >
                <div class="map-preview">
                  <el-descriptions :column="2" border>
                    <el-descriptions-item label="标题">{{ map.title }}</el-descriptions-item>
                    <el-descriptions-item label="副标题">{{ map.subtitle || '无' }}</el-descriptions-item>
                    <el-descriptions-item label="历史时期">{{ map.historical_period || '未识别' }}</el-descriptions-item>
                    <el-descriptions-item label="制图者">{{ map.cartographer || '未识别' }}</el-descriptions-item>
                    <el-descriptions-item label="地图类型">{{ map.map_type || '未识别' }}</el-descriptions-item>
                    <el-descriptions-item label="地理区域">{{ map.geographic_regions?.join(', ') || '未识别' }}</el-descriptions-item>
                    <el-descriptions-item label="比例尺">{{ map.scale || '未识别' }}</el-descriptions-item>
                    <el-descriptions-item label="制图日期">{{ map.publication_date || '未识别' }}</el-descriptions-item>
                  </el-descriptions>

                  <div class="map-description">
                    <strong>描述：</strong>{{ map.description }}
                  </div>
                </div>
              </el-collapse-item>
            </el-collapse>
          </div>
        </div>
      </el-card>

      <!-- 表单录入 -->
      <el-card v-if="importMethod === 'form'" class="import-card">
        <template #header>
          <div class="card-header">
            <span>表单录入</span>
            <el-button type="primary" size="small" @click="addMapForm">添加地图</el-button>
          </div>
        </template>

        <div class="form-import">
          <div v-for="(map, index) in formMaps" :key="index" class="map-form">
            <el-card class="form-card">
              <template #header>
                <div class="form-header">
                  <span>地图 {{ index + 1 }}</span>
                  <el-button type="danger" text @click="removeMapForm(index)" v-if="formMaps.length > 1">
                    <el-icon><Delete /></el-icon>
                  </el-button>
                </div>
              </template>

              <el-form :model="map" label-width="120px">
                <el-row :gutter="20">
                  <el-col :span="12">
                    <el-form-item label="标题" required>
                      <el-input v-model="map.title" placeholder="请输入地图标题" />
                    </el-form-item>
                  </el-col>
                  <el-col :span="12">
                    <el-form-item label="副标题">
                      <el-input v-model="map.subtitle" placeholder="请输入副标题" />
                    </el-form-item>
                  </el-col>
                </el-row>

                <el-row :gutter="20">
                  <el-col :span="8">
                    <el-form-item label="历史时期">
                      <el-select v-model="map.historical_period" placeholder="请选择历史时期" filterable allow-create>
                        <el-option label="明代" value="明代" />
                        <el-option label="清代" value="清代" />
                        <el-option label="民国" value="民国" />
                        <el-option label="其他" value="其他" />
                      </el-select>
                    </el-form-item>
                  </el-col>
                  <el-col :span="8">
                    <el-form-item label="制图者">
                      <el-input v-model="map.cartographer" placeholder="请输入制图者" />
                    </el-form-item>
                  </el-col>
                  <el-col :span="8">
                    <el-form-item label="制图日期">
                      <el-date-picker
                        v-model="map.publication_date"
                        type="year"
                        placeholder="选择年份"
                        format="YYYY"
                        value-format="YYYY-MM-DD"
                      />
                    </el-form-item>
                  </el-col>
                </el-row>

                <el-row :gutter="20">
                  <el-col :span="8">
                    <el-form-item label="地图类型">
                      <el-select v-model="map.map_type" placeholder="请选择地图类型" filterable allow-create>
                        <el-option label="行政区划图" value="行政区划图" />
                        <el-option label="地形图" value="地形图" />
                        <el-option label="水系图" value="水系图" />
                        <el-option label="交通图" value="交通图" />
                        <el-option label="城市图" value="城市图" />
                        <el-option label="军事地图" value="军事地图" />
                      </el-select>
                    </el-form-item>
                  </el-col>
                  <el-col :span="8">
                    <el-form-item label="比例尺">
                      <el-input v-model="map.scale" placeholder="如：1:50000" />
                    </el-form-item>
                  </el-col>
                  <el-col :span="8">
                    <el-form-item label="语言">
                      <el-select v-model="map.language" placeholder="请选择语言">
                        <el-option label="中文" value="中文" />
                        <el-option label="英文" value="英文" />
                        <el-option label="其他" value="其他" />
                      </el-select>
                    </el-form-item>
                  </el-col>
                </el-row>

                <el-form-item label="地理区域">
                  <el-input v-model="map.regions_input" placeholder="请输入地理区域，多个用逗号分隔" />
                </el-form-item>

                <el-form-item label="描述">
                  <el-input
                    v-model="map.description"
                    type="textarea"
                    :rows="3"
                    placeholder="请输入地图描述"
                  />
                </el-form-item>

                <el-form-item label="关键词">
                  <el-input v-model="map.keywords" placeholder="请输入关键词，多个用逗号分隔" />
                </el-form-item>
              </el-form>
            </el-card>
          </div>
        </div>
      </el-card>

      <!-- 导入按钮 -->
      <div class="import-actions">
        <el-button
          type="primary"
          size="large"
          @click="importMaps"
          :disabled="!canImport"
          :loading="importing"
        >
          <el-icon><Upload /></el-icon>
          {{ importing ? '导入中...' : '开始导入' }}
        </el-button>
        <el-button size="large" @click="resetAll">重置</el-button>
      </div>
    </div>

    <!-- 示例对话框 -->
    <el-dialog v-model="showExampleDialog" title="Word文档内容示例" width="60%">
      <div class="example-content">
        <pre>
大清万年一统地理全图
清代康熙年间绘制的全国地图，展现了清朝鼎盛时期的疆域版图。包括京城、各省、重要地理标志等详细信息。
年代：1708年
制图者：黄宗羲
类型：行政区划图
区域：全国、京城、各省
比例尺：1:3000000
相关事件：康熙帝统一台湾，平定准噶尔

北京城图
详细描绘明清时期北京城的城市布局，包括皇宫、街道、重要建筑等。
年代：1630年
制图者：徐霞客
类型：城市图
区域：北京、京城
比例尺：1:50000
相关事件：明代北京城市建设和完善

长江水系图
描绘长江流域的水系分布，包括干流、支流、湖泊等。
年代：1820年
制图者：郦道元
类型：水系图
区域：长江流域
比例尺：1:1000000
        </pre>
      </div>
      <template #footer>
        <el-button type="primary" @click="useExample">使用示例</el-button>
        <el-button @click="showExampleDialog = false">关闭</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, computed } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  Document,
  EditPen,
  Plus,
  UploadFilled,
  Search,
  Delete,
  Upload
} from '@element-plus/icons-vue'
import { mapApi } from '@/api/map'

const router = useRouter()

// 导入方式
const importMethod = ref('word')

// JSON相关
const jsonContent = ref('')

// Word相关
const wordContent = ref('')
const parsedMaps = ref<any[]>([])
const activeCollapse = ref<number[]>([])
const allExpanded = computed({
  get: () => activeCollapse.value.length === parsedMaps.value.length,
  set: (val) => {
    if (val) {
      activeCollapse.value = parsedMaps.value.map((_, index) => index)
    } else {
      activeCollapse.value = []
    }
  }
})

// 表单相关
const formMaps = ref([createEmptyMapForm()])

// 其他状态
const importing = ref(false)
const showExampleDialog = ref(false)

// 示例内容
const exampleWordContent = `大清万年一统地理全图
清代康熙年间绘制的全国地图，展现了清朝鼎盛时期的疆域版图。包括京城、各省、重要地理标志等详细信息。
年代：1708年
制图者：黄宗羲
类型：行政区划图
区域：全国、京城、各省
比例尺：1:3000000
相关事件：康熙帝统一台湾，平定准噶尔

北京城图
详细描绘明清时期北京城的城市布局，包括皇宫、街道、重要建筑等。
年代：1630年
制图者：徐霞客
类型：城市图
区域：北京、京城
比例尺：1:50000
相关事件：明代北京城市建设和完善

长江水系图
描绘长江流域的水系分布，包括干流、支流、湖泊等。
年代：1820年
制图者：郦道元
类型：水系图
区域：长江流域
比例尺：1:1000000`

// 创建空的地图表单
function createEmptyMapForm() {
  return {
    title: '',
    subtitle: '',
    description: '',
    keywords: '',
    historical_period: '',
    regions_input: '',
    map_type: '',
    cartographer: '',
    language: '中文',
    projection: '',
    scale_level: '',
    publisher: '',
    publication_date: '',
    version: '',
    copyright_info: '',
    coverage_area: '',
    coordinates: '',
    scale: '',
    related_events: '',
    cultural_context: ''
  }
}

// 返回上一页
function goBack() {
  router.back()
}

// 切换录入方式
function onMethodChange() {
  resetAll()
}

// 处理JSON文件变化
function handleJsonFileChange(file: any) {
  const reader = new FileReader()
  reader.onload = (e) => {
    try {
      const content = e.target?.result as string
      JSON.parse(content) // 验证JSON格式
      jsonContent.value = content
      ElMessage.success('JSON文件读取成功')
    } catch (error) {
      ElMessage.error('JSON文件格式错误')
    }
  }
  reader.readAsText(file.raw)
}

// 清空JSON内容
function clearJson() {
  jsonContent.value = ''
}

// 解析Word内容
function parseWordContent() {
  if (!wordContent.value.trim()) {
    ElMessage.warning('请输入Word文档内容')
    return
  }

  mapApi.parseWordContent(wordContent.value).then(response => {
    parsedMaps.value = response.data.maps || []
    activeCollapse.value = parsedMaps.value.map((_, index) => index)
    ElMessage.success(`成功解析 ${parsedMaps.value.length} 个地图`)
  }).catch(error => {
    console.error('解析失败:', error)
    ElMessage.error('解析失败，请检查内容格式')
  })
}

// 清空Word内容
function clearWord() {
  wordContent.value = ''
  parsedMaps.value = []
  activeCollapse.value = []
}

// 显示Word示例
function showWordExample() {
  showExampleDialog.value = true
}

// 使用示例
function useExample() {
  wordContent.value = exampleWordContent
  showExampleDialog.value = false
  parseWordContent()
}

// 切换全部展开/收起
function toggleAllExpanded() {
  allExpanded.value = !allExpanded.value
}

// 添加地图表单
function addMapForm() {
  formMaps.value.push(createEmptyMapForm())
}

// 移除地图表单
function removeMapForm(index: number) {
  if (formMaps.value.length > 1) {
    formMaps.value.splice(index, 1)
  }
}

// 检查是否可以导入
const canImport = computed(() => {
  if (importMethod.value === 'json') {
    return jsonContent.value.trim() !== ''
  } else if (importMethod.value === 'word') {
    return parsedMaps.value.length > 0
  } else if (importMethod.value === 'form') {
    return formMaps.value.some(map => map.title.trim() !== '')
  }
  return false
})

// 导入地图数据
async function importMaps() {
  importing.value = true

  try {
    let importData = {}

    if (importMethod.value === 'json') {
      const mapsData = JSON.parse(jsonContent.value)
      importData = { maps: mapsData }
    } else if (importMethod.value === 'word') {
      importData = { maps: parsedMaps.value }
    } else if (importMethod.value === 'form') {
      // 处理表单数据
      const mapsData = formMaps.value.map(map => ({
        ...map,
        geographic_regions: map.regions_input ? map.regions_input.split(',').map(r => r.trim()) : []
      }))
      importData = { maps: mapsData }
    }

    // 调用导入API
    const response = await mapApi.importMapData(importData)

    ElMessage.success(`成功导入 ${response.data.count} 个地图`)

    // 询问是否继续导入
    try {
      await ElMessageBox.confirm(
        '导入成功！是否继续导入更多地图？',
        '提示',
        {
          confirmButtonText: '继续导入',
          cancelButtonText: '完成',
          type: 'success'
        }
      )
      resetAll()
    } catch {
      // 用户选择完成，跳转到地图列表
      router.push({ name: 'home' })
    }

  } catch (error) {
    console.error('导入失败:', error)
    ElMessage.error('导入失败，请检查数据格式')
  } finally {
    importing.value = false
  }
}

// 重置所有内容
function resetAll() {
  jsonContent.value = ''
  wordContent.value = ''
  parsedMaps.value = []
  activeCollapse.value = []
  formMaps.value = [createEmptyMapForm()]
}

// 下载模板
function downloadTemplate() {
  const template = [
    {
      "title": "示例地图标题",
      "subtitle": "副标题（可选）",
      "description": "地图描述信息",
      "keywords": "关键词1，关键词2，关键词3",
      "historical_period": "历史时期",
      "geographic_regions": ["区域1", "区域2"],
      "map_type": "地图类型",
      "themes": ["主题1", "主题2"],
      "cartographer": "制图者",
      "language": "中文",
      "projection": "投影方式",
      "scale_level": "比例尺级别",
      "publisher": "出版商",
      "publication_date": "2024-01-01",
      "version": "版本",
      "copyright_info": "版权信息",
      "coverage_area": "覆盖区域",
      "coordinates": "经纬度范围",
      "scale": "1:50000",
      "related_events": "相关事件",
      "cultural_context": "文化背景"
    }
  ]

  const blob = new Blob([JSON.stringify(template, null, 2)], { type: 'application/json' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = '地图录入模板.json'
  a.click()
  URL.revokeObjectURL(url)
}
</script>

<style scoped>
.map-import {
  padding: 20px;
}

.import-container {
  max-width: 1200px;
  margin: 0 auto;
}

.import-card {
  margin-bottom: 20px;
}

.card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.import-methods {
  padding: 20px 0;
}

.method-option {
  display: flex;
  align-items: center;
  padding: 20px;
  border: 2px solid #e4e7ed;
  border-radius: 8px;
  margin-bottom: 15px;
  transition: all 0.3s;
  cursor: pointer;
}

.method-option:hover {
  border-color: #409eff;
  background-color: #f5f7ff;
}

.method-icon {
  font-size: 24px;
  margin-right: 15px;
  color: #409eff;
}

.method-info {
  flex: 1;
}

.method-title {
  font-size: 16px;
  font-weight: 600;
  margin-bottom: 5px;
}

.method-desc {
  font-size: 14px;
  color: #909399;
}

.json-preview {
  margin-top: 20px;
}

.preview-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 10px;
}

.word-import {
  margin-top: 20px;
}

.word-actions {
  margin: 20px 0;
  text-align: center;
}

.parsed-result {
  margin-top: 20px;
}

.result-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 15px;
  font-weight: 600;
}

.map-preview {
  padding: 15px;
  background-color: #f8f9fa;
  border-radius: 6px;
}

.map-description {
  margin-top: 15px;
  padding: 10px;
  background-color: white;
  border-radius: 4px;
  line-height: 1.6;
}

.form-import {
  margin-top: 20px;
}

.map-form {
  margin-bottom: 20px;
}

.form-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.import-actions {
  text-align: center;
  padding: 30px 0;
}

.example-content {
  max-height: 400px;
  overflow-y: auto;
}

.example-content pre {
  white-space: pre-wrap;
  word-wrap: break-word;
  background-color: #f5f7fa;
  padding: 15px;
  border-radius: 6px;
  font-family: 'Courier New', monospace;
  font-size: 14px;
  line-height: 1.6;
}

/* 响应式调整 */
@media (max-width: 768px) {
  .method-option {
    padding: 15px;
  }

  .method-icon {
    font-size: 20px;
    margin-right: 10px;
  }

  .method-title {
    font-size: 14px;
  }

  .method-desc {
    font-size: 12px;
  }
}
</style>