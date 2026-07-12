<template>
  <div class="ai-chat-panel" :class="{ 'expanded': isExpanded, 'minimized': !isExpanded }">
    <!-- 最小化状态 -->
    <div v-if="!isExpanded" class="chat-minimized" @click="togglePanel">
      <el-icon class="chat-icon"><ChatDotRound /></el-icon>
      <span class="chat-label">AI讲解员</span>
      <el-badge :value="unreadCount" :hidden="unreadCount === 0" class="badge" />
    </div>

    <!-- 展开状态 -->
    <div v-else class="chat-expanded">
      <!-- 头部 -->
      <div class="chat-header">
        <div class="header-left">
          <el-icon class="ai-icon"><MagicStick /></el-icon>
          <span class="title">AI讲解员</span>
          <!-- 多图页码选择：紧凑翻页器 -->
          <div v-if="isMultiImage" class="page-selector">
            <el-button
              size="small"
              :icon="ArrowLeft"
              :disabled="currentPage <= 0"
              @click="switchPage(currentPage - 1)"
              circle
              plain
            />
            <el-button
              size="small"
              :type="currentPage > 0 ? 'primary' : 'default'"
              @click="showPageInput = true"
              class="page-display-btn"
            >
              {{ currentPage > 0 ? `${currentPage}/${totalPages}` : '整册' }}
            </el-button>
            <el-button
              size="small"
              :icon="ArrowRight"
              :disabled="currentPage >= totalPages"
              @click="switchPage(currentPage <= 0 ? 1 : currentPage + 1)"
              circle
              plain
            />
            <!-- 页码跳转弹窗 -->
            <el-dialog
              v-model="showPageInput"
              title="跳转到页面"
              width="320px"
              :append-to-body="true"
              :close-on-click-modal="true"
              class="page-jump-dialog"
            >
              <div class="page-jump-content">
                <el-input-number
                  v-model="jumpPage"
                  :min="0"
                  :max="totalPages"
                  size="large"
                  controls-position="right"
                />
                <span class="page-jump-hint">
                  0 = 整册概览，1~{{ totalPages }} = 对应页码
                </span>
                <!-- 有描述的页面快捷列表 -->
                <div v-if="pagesWithDescription.length > 0" class="page-quick-list">
                  <div class="quick-list-title">有AI描述的页面：</div>
                  <el-scrollbar max-height="200px">
                    <div
                      v-for="img in pagesWithDescription"
                      :key="img.page_number"
                      class="quick-list-item"
                      @click="jumpPage = img.page_number"
                    >
                      <span class="qli-num">P{{ img.page_number }}</span>
                      <el-tag
                        v-if="img.page_type"
                        :type="pageTypeTagType(img.page_type)"
                        size="small"
                      >
                        {{ pageTypeLabels[img.page_type] || img.page_type }}
                      </el-tag>
                      <span class="qli-desc">{{ img.page_description?.substring(0, 20) }}</span>
                    </div>
                  </el-scrollbar>
                </div>
              </div>
              <template #footer>
                <el-button @click="showPageInput = false">取消</el-button>
                <el-button type="primary" @click="confirmJump">跳转</el-button>
              </template>
            </el-dialog>
          </div>
        </div>
        <div class="header-right">
          <el-button
            :icon="isMobile ? Close : ArrowDown"
            circle
            size="small"
            @click="togglePanel"
          />
        </div>
      </div>

      <!-- 内容区域 -->
      <div class="chat-content">
        <!-- 欢迎消息 -->
        <div v-if="messages.length === 0" class="welcome-message">
          <el-icon class="welcome-icon"><MagicStick /></el-icon>
          <div class="welcome-text" v-html="formatMessage(introText)"></div>
        </div>

        <!-- 对话消息 -->
        <div v-else class="messages-container" ref="messagesContainer">
          <div
            v-for="(msg, index) in messages"
            :key="index"
            class="message-item"
            :class="msg.role"
          >
            <div class="message-avatar">
              <el-icon v-if="msg.role === 'assistant'"><MagicStick /></el-icon>
              <el-icon v-else><User /></el-icon>
            </div>
            <div class="message-content">
              <div v-if="msg.page" class="message-page-tag">
                <el-tag size="small" type="info">{{ msg.page }}</el-tag>
              </div>
              <!-- 流式中：纯文本 + 闪烁光标 -->
              <div
                v-if="msg.streaming"
                class="message-bubble streaming"
              >{{ msg.content }}<span class="cursor"></span></div>
              <!-- 流结束：完整 markdown 渲染 -->
              <div
                v-else
                class="message-bubble"
                v-html="formatMessage(msg.content)"
              ></div>
              <div class="message-time" v-if="!msg.streaming">{{ msg.time }}</div>
            </div>
          </div>
        </div>

        <!-- 等待首 token 的加载动画（仅在流式连接建立中显示） -->
        <div v-if="isLoading && isWaitingFirstToken" class="loading-message">
          <div class="message-avatar">
            <el-icon><MagicStick /></el-icon>
          </div>
          <div class="message-content">
            <div class="message-bubble loading">
              <span class="dot"></span>
              <span class="dot"></span>
              <span class="dot"></span>
            </div>
          </div>
        </div>
      </div>

      <!-- 输入区域 -->
      <div class="chat-input">
        <el-input
          v-model="userInput"
          :placeholder="currentPage > 0 ? `问我关于第${currentPage}页的内容...` : '问我关于这张地图的任何问题...'"
          :disabled="isLoading"
          @keyup.enter="sendMessage"
          resize="none"
          type="textarea"
          :rows="isMobile ? 2 : 3"
        />
        <el-button
          type="primary"
          :icon="Promotion"
          :loading="isLoading"
          :disabled="!userInput.trim()"
          @click="sendMessage"
          circle
        />
      </div>

      <!-- 快捷问题 -->
      <div v-if="messages.length === 0" class="quick-questions">
        <!-- 通用问题 -->
        <el-button
          v-for="q in quickQuestions"
          :key="q"
          size="small"
          @click="askQuestion(q)"
        >
          {{ q }}
        </el-button>
        <!-- 多图：页面快捷入口 -->
        <template v-if="quickPages.length > 0">
          <el-button
            v-for="qp in quickPages"
            :key="qp.page_number"
            size="small"
            type="primary"
            plain
            @click="askAboutPage(qp.page_number, qp.label)"
          >
            {{ qp.label }}
          </el-button>
        </template>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted, computed, nextTick, watch } from 'vue'
import { ElMessage, ElNotification } from 'element-plus'
import {
  ChatDotRound,
  MagicStick,
  ArrowDown,
  ArrowLeft,
  ArrowRight,
  Close,
  User,
  Promotion
} from '@element-plus/icons-vue'
import { useUserStore } from '@/stores/user'
import { useMapStore } from '@/stores/map'
import api from '@/api/index'

interface ChatMessage {
  role: string
  content: string
  time: string
  page?: string
  streaming?: boolean
}

const props = defineProps<{
  mapId: number
  viewingPage?: number  // 主画面当前正在查看的页码（由 MapDetailView 同步）
}>()

const userStore = useUserStore()
const mapStore = useMapStore()

// 状态
const isExpanded = ref(false)
const isLoading = ref(false)
const isWaitingFirstToken = ref(false)  // 等待首个token时显示加载动画
const userInput = ref('')
const messages = ref<ChatMessage[]>([])
const introText = ref('')
const messagesContainer = ref<HTMLElement>()
const unreadCount = ref(0)
const hasChecked = ref(false)

// 多图相关
const isMultiImage = ref(false)
const totalPages = ref(1)
const currentPage = ref(0)  // 0=整册, N=第N页
const quickPages = ref<Array<{ page_number: number; label: string }>>([])
const showPageInput = ref(false)
const jumpPage = ref(0)

// 页面类型映射
const pageTypeLabels: Record<string, string> = {
  cover: '封面',
  contents: '目录',
  atlas_page: '舆图页',
  text_page: '文字页',
  back_cover: '封底',
}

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

// 页面列表（从 mapStore 获取）
const pageList = computed(() => {
  const map = mapStore.currentMap
  if (!map || !map.images) return []
  return map.images
})

// 有 AI 描述的页面（跳转弹窗中的快捷列表）
const pagesWithDescription = computed(() => {
  return pageList.value.filter(img => img.page_description || img.page_type === 'atlas_page')
})

// 响应式
const isMobile = computed(() => window.innerWidth < 768)

// 快捷问题（根据当前页面动态调整）
const quickQuestions = computed(() => {
  if (currentPage.value > 0) {
    return [
      `🔍 第${currentPage.value}页有哪些地名？`,
      `📜 这一页的历史背景是什么？`,
      `🌉 这一页和今天有什么不同？`,
    ]
  }
  return [
    '📜 这张地图的历史背景是什么？',
    '🎯 当年为什么要绘制这张地图？',
    '🔍 地图上有哪些值得注意的细节？',
    '🌉 和现在相比有什么变化？',
    '💎 这张地图的研究价值是什么？',
  ]
})

// 切换面板
function togglePanel() {
  isExpanded.value = !isExpanded.value
  if (isExpanded.value) {
    unreadCount.value = 0
    nextTick(() => {
      scrollToBottom()
    })

    // 首次打开时触发AI自动校验
    if (!hasChecked.value) {
      triggerSilentCheck()
      hasChecked.value = true
    }
  }
}

// 切换页面
function switchPage(pageNum: number) {
  currentPage.value = pageNum
}

// 确认跳转页码
function confirmJump() {
  switchPage(jumpPage.value)
  showPageInput.value = false
}

// 监听主画面页码变化，自动同步到 AI 讲解员
watch(() => props.viewingPage, (newPage) => {
  if (newPage && newPage > 0 && isMultiImage.value) {
    currentPage.value = newPage
  }
}, { immediate: true })

// 静默AI校验
async function triggerSilentCheck() {
  if (!userStore.isLoggedIn) return

  try {
    const response = await api.post(`/api/maps/${props.mapId}/ai-silent-check/`, {}, {
      timeout: 120000
    })
    const result = response.data

    if (result.has_changes) {
      if (result.auto_applied) {
        ElNotification({
          title: 'AI数据优化',
          message: result.message,
          type: 'success',
          duration: 3000,
          position: 'bottom-right'
        })
      } else {
        ElNotification({
          title: '发现AI优化建议',
          message: `发现${result.diff?.changed_fields?.length || 0}处可优化的数据`,
          type: 'info',
          duration: 0,
          position: 'bottom-right',
          onClick: () => {
            window.location.href = `/map/${props.mapId}/edit?ai_review=true`
          }
        })
      }
    }
  } catch (err: any) {
    console.log('AI静默校验完成，无数据更新')
  }
}

// 加载欢迎语
async function loadIntro() {
  try {
    const response = await api.get(`/api/maps/${props.mapId}/ai-chat/intro/`)
    introText.value = response.intro

    // 解析多图信息
    if (response.is_multi_image) {
      isMultiImage.value = true
      totalPages.value = response.total_pages || 1
      quickPages.value = response.quick_pages || []
    }
  } catch (err: any) {
    console.error('加载欢迎语失败:', err)
  }
}

// 从用户问题中自动检测页码
function detectPageFromQuestion(question: string): number | null {
  if (!isMultiImage.value) return null
  // 匹配 "第X页" "第X张" "第X幅" "P27" "p27" 等模式
  const patterns = [
    /第\s*(\d+)\s*[页张幅]/,
    /[Pp]\s*(\d+)/,
    /第\s*(\d+)\s*/,
    /(\d+)\s*页/,
  ]
  for (const pattern of patterns) {
    const match = question.match(pattern)
    if (match) {
      const num = parseInt(match[1], 10)
      if (num >= 1 && num <= totalPages.value) {
        return num
      }
    }
  }
  return null
}

// 节流滚动
let scrollPending = false
function requestScroll() {
  if (!scrollPending) {
    scrollPending = true
    requestAnimationFrame(() => {
      scrollToBottom()
      scrollPending = false
    })
  }
}

// 发送消息（SSE 流式）
async function sendMessage() {
  const question = userInput.value.trim()
  if (!question || isLoading.value) return

  // 多图记录：自动检测问题中的页码并切换
  if (isMultiImage.value && currentPage.value === 0) {
    const detectedPage = detectPageFromQuestion(question)
    if (detectedPage && detectedPage !== currentPage.value) {
      currentPage.value = detectedPage
    }
  }

  // 添加用户消息
  const pageLabel = currentPage.value > 0 ? `第${currentPage.value}页` : ''
  messages.value.push({
    role: 'user',
    content: question,
    time: formatTime(new Date()),
    page: pageLabel || undefined,
  })
  userInput.value = ''
  isLoading.value = true
  isWaitingFirstToken.value = true

  // 添加占位 assistant 消息（流式填充）
  messages.value.push({
    role: 'assistant',
    content: '',
    time: '',
    page: pageLabel || undefined,
    streaming: true,
  })
  // 记住占位消息的索引，后续通过 messages.value[idx] 访问以触发 Vue 响应式
  const assistantIdx = messages.value.length - 1

  nextTick(() => scrollToBottom())

  try {
    // 构建历史记录（最近5轮对话，配对 user/assistant）
    const allButCurrent = messages.value.slice(0, -2)  // 排除刚添加的 user + 占位 assistant
    const history: Array<{ question: string; answer: string }> = []
    for (let i = 0; i < allButCurrent.length; i++) {
      if (
        allButCurrent[i].role === 'user' &&
        i + 1 < allButCurrent.length &&
        allButCurrent[i + 1].role === 'assistant'
      ) {
        history.push({
          question: allButCurrent[i].content,
          answer: allButCurrent[i + 1].content
        })
        i++  // 跳过已配对的 assistant 消息
      }
    }
    const recentHistory = history.slice(-5)

    // 构建请求参数
    const payload: any = { question, history: recentHistory }
    if (currentPage.value > 0) {
      payload.page_number = currentPage.value
    }

    // 用 fetch 发起 SSE 流式请求
    const headers: Record<string, string> = {
      'Content-Type': 'application/json',
    }
    const token = localStorage.getItem('token')
    if (token) {
      headers['Authorization'] = `Token ${token}`
    }
    const csrfToken = document.cookie.match(/csrftoken=([^;]+)/)?.[1]
    if (csrfToken) {
      headers['X-CSRFToken'] = csrfToken
    }

    const response = await fetch(`/api/maps/${props.mapId}/ai-chat/stream/`, {
      method: 'POST',
      headers,
      body: JSON.stringify(payload),
      credentials: 'include',
    })

    // 如果流式端点不可用（404等），回退到非流式
    if (!response.ok || !response.body) {
      // 尝试解析错误 JSON
      let errorMsg = `请求失败 (${response.status})`
      try {
        const errData = await response.json()
        errorMsg = errData.error || errorMsg
      } catch {}
      throw new Error(errorMsg)
    }

    // 读取 SSE 流
    const reader = response.body.getReader()
    const decoder = new TextDecoder()
    let buffer = ''
    let currentEvent = ''

    while (true) {
      const { done, value } = await reader.read()
      if (done) break

      buffer += decoder.decode(value, { stream: true })
      const lines = buffer.split('\n')
      buffer = lines.pop() || ''  // 保留不完整的最后一行

      for (const line of lines) {
        if (line.startsWith('event:')) {
          currentEvent = line.slice(6).trim()
        } else if (line.startsWith('data:')) {
          const dataStr = line.slice(5).trim()
          if (!dataStr) continue

          if (currentEvent === 'delta') {
            try {
              const data = JSON.parse(dataStr)
              if (data.text) {
                // 首个 token 到达，隐藏加载动画
                if (isWaitingFirstToken.value) {
                  isWaitingFirstToken.value = false
                }
                messages.value[assistantIdx].content += data.text
                requestScroll()
              }
            } catch { /* 忽略 JSON 解析错误 */ }

          } else if (currentEvent === 'done') {
            // 流结束
            break

          } else if (currentEvent === 'error') {
            try {
              const data = JSON.parse(dataStr)
              throw new Error(data.error || 'AI服务错误')
            } catch (e) {
              throw e
            }
          }
        }
      }
    }

    // 流完成，标记结束
    messages.value[assistantIdx].streaming = false
    messages.value[assistantIdx].time = formatTime(new Date())

  } catch (err: any) {
    // 如果 assistant 消息仍为空，删除占位消息
    if (!messages.value[assistantIdx].content) {
      messages.value.splice(assistantIdx, 1)
      ElMessage.error(err.message || 'AI回复失败，请稍后重试')
    } else {
      // 已收到部分内容，保留并标记中断
      messages.value[assistantIdx].streaming = false
      messages.value[assistantIdx].time = formatTime(new Date())
      messages.value[assistantIdx].content += '\n\n⚠️ 回复中断，请重新提问'
    }
  } finally {
    isLoading.value = false
    isWaitingFirstToken.value = false
  }
}

// 非流式回退发送
async function sendMessageFallback(question: string, history: Array<{ question: string; answer: string }>, pageLabel: string) {
  const payload: any = { question, history }
  if (currentPage.value > 0) {
    payload.page_number = currentPage.value
  }

  const response = await api.post(`/api/maps/${props.mapId}/ai-chat/`, payload, {
    timeout: 120000
  })

  messages.value.push({
    role: 'assistant',
    content: response.answer,
    time: formatTime(new Date()),
    page: pageLabel || undefined,
  })

  nextTick(() => scrollToBottom())
}

// 快捷提问
function askQuestion(question: string) {
  userInput.value = question
  sendMessage()
}

// 关于某一页提问
function askAboutPage(pageNumber: number, label: string) {
  currentPage.value = pageNumber
  userInput.value = `请详细讲解第${pageNumber}页的内容`
  sendMessage()
}

// 格式化消息
function formatMessage(text: string) {
  return text
    .replace(/^### (.+)$/gm, '<h4>$1</h4>')
    .replace(/^## (.+)$/gm, '<h3>$1</h3>')
    .replace(/^# (.+)$/gm, '<h2>$1</h2>')
    .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
    .replace(/__(.+?)__/g, '<strong>$1</strong>')
    .replace(/(?<!\*)\*(?!\*)(.+?)(?<!\*)\*(?!\*)/g, '<em>$1</em>')
    .replace(/(?<!_)_(?!_)(.+?)(?<!_)_(?!_)/g, '<em>$1</em>')
    .replace(/~~(.+?)~~/g, '<del>$1</del>')
    .replace(/^[-*] (.+)$/gm, '<li>$1</li>')
    .replace(/^\d+\. (.+)$/gm, '<li>$1</li>')
    .replace(/((?:<li>.*<\/li>\n?)+)/g, '<ul>$1</ul>')
    .replace(/^[-*_]{3,}$/gm, '<hr>')
    .replace(/\n{2,}/g, '</p><p>')
    .replace(/\n/g, '<br>')
    .replace(/^<br>/, '')
    .replace(/<br>$/, '')
}

// 滚动到底部
function scrollToBottom() {
  if (messagesContainer.value) {
    messagesContainer.value.scrollTop = messagesContainer.value.scrollHeight
  }
}

// 格式化时间
function formatTime(date: Date) {
  return date.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' })
}

onMounted(() => {
  loadIntro()
})
</script>

<style scoped>
.ai-chat-panel {
  position: fixed;
  right: 20px;
  bottom: 20px;
  z-index: 1000;
  font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
}

/* 最小化状态 */
.chat-minimized {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 12px 20px;
  background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
  color: white;
  border-radius: 50px;
  cursor: pointer;
  box-shadow: 0 4px 20px rgba(102, 126, 234, 0.4);
  transition: all 0.3s ease;
}

.chat-minimized:hover {
  transform: translateY(-2px);
  box-shadow: 0 6px 25px rgba(102, 126, 234, 0.5);
}

.chat-icon {
  font-size: 20px;
}

.chat-label {
  font-weight: 600;
}

.badge {
  margin-left: auto;
}

/* 展开状态 */
.chat-expanded {
  width: 460px;
  height: 700px;
  background: white;
  border-radius: 16px;
  box-shadow: 0 10px 40px rgba(0, 0, 0, 0.15);
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

/* 头部 */
.chat-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 12px 20px;
  background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
  color: white;
}

.header-left {
  display: flex;
  align-items: center;
  gap: 10px;
  flex: 1;
  min-width: 0;
}

.ai-icon {
  font-size: 24px;
}

.title {
  font-size: 18px;
  font-weight: 600;
  flex-shrink: 0;
}

/* 页码选择器 — 紧凑翻页器 */
.page-selector {
  display: flex;
  align-items: center;
  gap: 4px;
  margin-left: 6px;
}

.page-selector :deep(.el-button.is-circle) {
  width: 26px;
  height: 26px;
  padding: 0;
}

.page-selector :deep(.el-button.is-circle .el-icon) {
  font-size: 12px;
}

.page-display-btn {
  font-size: 12px !important;
  padding: 4px 8px !important;
  height: 26px !important;
  min-width: 52px;
  cursor: pointer;
}

/* 页码跳转弹窗 */
.page-jump-content {
  display: flex;
  flex-direction: column;
  gap: 12px;
  align-items: center;
}

.page-jump-content :deep(.el-input-number) {
  width: 180px;
}

.page-jump-hint {
  font-size: 12px;
  color: #909399;
  text-align: center;
}

.page-quick-list {
  width: 100%;
  border-top: 1px solid #ebeef5;
  padding-top: 10px;
}

.quick-list-title {
  font-size: 12px;
  color: #606266;
  margin-bottom: 6px;
}

.quick-list-item {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 5px 8px;
  border-radius: 4px;
  cursor: pointer;
  font-size: 12px;
  transition: background 0.15s;
}

.quick-list-item:hover {
  background: #f5f7fa;
}

.qli-num {
  font-weight: 600;
  color: #409EFF;
  min-width: 26px;
}

.qli-desc {
  color: #909399;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  flex: 1;
}

/* 内容区域 */
.chat-content {
  flex: 1;
  overflow-y: auto;
  padding: 20px;
  background: #f8f9fa;
}

/* 欢迎消息 */
.welcome-message {
  text-align: left;
  padding: 20px;
}

.welcome-icon {
  font-size: 48px;
  color: #667eea;
  margin-bottom: 16px;
  display: block;
  text-align: center;
}

.welcome-text {
  color: #333;
  line-height: 1.8;
  font-size: 14px;
  text-align: left;
}

.welcome-text :deep(strong) {
  color: #667eea;
  font-weight: 600;
}

.welcome-text :deep(h2) {
  font-size: 16px;
  font-weight: 700;
  margin: 10px 0 6px;
  color: #303133;
}

.welcome-text :deep(h3) {
  font-size: 15px;
  font-weight: 700;
  margin: 8px 0 4px;
  color: #303133;
}

.welcome-text :deep(h4) {
  font-size: 14px;
  font-weight: 700;
  margin: 6px 0 4px;
  color: #303133;
}

.welcome-text :deep(ul) {
  padding-left: 18px;
  margin: 6px 0;
}

.welcome-text :deep(li) {
  margin: 3px 0;
  line-height: 1.5;
}

.welcome-text :deep(hr) {
  border: none;
  border-top: 1px solid #e8e8e8;
  margin: 8px 0;
}

.welcome-text :deep(p) {
  margin: 4px 0;
}

/* 消息列表 */
.messages-container {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.message-item {
  display: flex;
  gap: 10px;
}

.message-item.user {
  flex-direction: row-reverse;
}

.message-avatar {
  width: 36px;
  height: 36px;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.message-item.assistant .message-avatar {
  background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
  color: white;
}

.message-item.user .message-avatar {
  background: #e0e0e0;
  color: #666;
}

.message-content {
  max-width: 340px;
}

/* 页码标签 */
.message-page-tag {
  margin-bottom: 4px;
}

.message-bubble {
  padding: 12px 16px;
  border-radius: 12px;
  line-height: 1.6;
  font-size: 14px;
  white-space: pre-wrap;
  word-break: break-word;
}

.message-item.assistant .message-bubble {
  background: white;
  color: #333;
  border-top-left-radius: 4px;
}

/* AI 消息内 Markdown 样式 */
.message-item.assistant .message-bubble :deep(h2) {
  font-size: 16px;
  font-weight: 700;
  margin: 10px 0 6px;
  color: #303133;
}

.message-item.assistant .message-bubble :deep(h3) {
  font-size: 15px;
  font-weight: 700;
  margin: 8px 0 4px;
  color: #303133;
}

.message-item.assistant .message-bubble :deep(h4) {
  font-size: 14px;
  font-weight: 700;
  margin: 6px 0 4px;
  color: #303133;
}

.message-item.assistant .message-bubble :deep(strong) {
  color: #667eea;
  font-weight: 600;
}

.message-item.assistant .message-bubble :deep(em) {
  font-style: italic;
  color: #555;
}

.message-item.assistant .message-bubble :deep(ul) {
  padding-left: 18px;
  margin: 6px 0;
}

.message-item.assistant .message-bubble :deep(li) {
  margin: 3px 0;
  line-height: 1.5;
}

.message-item.assistant .message-bubble :deep(hr) {
  border: none;
  border-top: 1px solid #e8e8e8;
  margin: 8px 0;
}

.message-item.assistant .message-bubble :deep(del) {
  color: #999;
  text-decoration: line-through;
}

.message-item.assistant .message-bubble :deep(p) {
  margin: 4px 0;
}

.message-item.user .message-bubble {
  background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
  color: white;
  border-top-right-radius: 4px;
}

.message-time {
  font-size: 11px;
  color: #999;
  margin-top: 4px;
  padding: 0 4px;
}

/* 流式打字光标 */
.message-bubble.streaming {
  background: white;
  color: #333;
}

.message-bubble.streaming .cursor {
  display: inline-block;
  width: 2px;
  height: 1em;
  background: #667eea;
  margin-left: 1px;
  vertical-align: text-bottom;
  animation: cursor-blink 0.8s steps(1) infinite;
}

@keyframes cursor-blink {
  0%, 100% { opacity: 1; }
  50% { opacity: 0; }
}

/* 加载动画 */
.loading-message {
  display: flex;
  gap: 10px;
}

.message-bubble.loading {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 12px 20px;
}

.dot {
  width: 8px;
  height: 8px;
  background: #667eea;
  border-radius: 50%;
  animation: bounce 1.4s infinite ease-in-out;
}

.dot:nth-child(1) { animation-delay: -0.32s; }
.dot:nth-child(2) { animation-delay: -0.16s; }

@keyframes bounce {
  0%, 80%, 100% { transform: scale(0.8); opacity: 0.5; }
  40% { transform: scale(1); opacity: 1; }
}

/* 输入区域 */
.chat-input {
  display: flex;
  gap: 10px;
  padding: 16px 20px;
  background: white;
  border-top: 1px solid #e0e0e0;
}

.chat-input .el-textarea {
  flex: 1;
}

.chat-input .el-textarea :deep(textarea) {
  border-radius: 20px;
  resize: none;
}

.chat-input .el-button {
  flex-shrink: 0;
  width: 44px;
  height: 44px;
}

/* 快捷问题 */
.quick-questions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  padding: 0 20px 16px;
  background: white;
  border-top: 1px solid #e0e0e0;
}

.quick-questions .el-button {
  border-radius: 20px;
  border: 1px solid #e0e0e0;
  background: #f5f5f5;
}

.quick-questions .el-button:hover {
  border-color: #667eea;
  color: #667eea;
}

/* 移动端适配 */
@media (max-width: 768px) {
  .ai-chat-panel {
    right: 10px;
    bottom: 10px;
  }

  .chat-expanded {
    width: calc(100vw - 20px);
    height: calc(100vh - 100px);
    max-width: 400px;
  }
}
</style>
