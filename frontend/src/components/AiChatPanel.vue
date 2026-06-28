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
              <div class="message-bubble" v-html="formatMessage(msg.content)"></div>
              <div class="message-time">{{ msg.time }}</div>
            </div>
          </div>
        </div>

        <!-- 加载中 -->
        <div v-if="isLoading" class="loading-message">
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
          placeholder="问我关于这张地图的任何问题..."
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
        <el-button
          v-for="q in quickQuestions"
          :key="q"
          size="small"
          @click="askQuestion(q)"
        >
          {{ q }}
        </el-button>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted, computed, nextTick } from 'vue'
import { ElMessage, ElNotification } from 'element-plus'
import {
  ChatDotRound,
  MagicStick,
  ArrowDown,
  Close,
  User,
  Promotion
} from '@element-plus/icons-vue'
import { useUserStore } from '@/stores/user'
import api from '@/api/index'

const props = defineProps<{
  mapId: number
}>()

const userStore = useUserStore()

// 状态
const isExpanded = ref(false)
const isLoading = ref(false)
const userInput = ref('')
const messages = ref<Array<{ role: string; content: string; time: string }>>([])
const introText = ref('')
const messagesContainer = ref<HTMLElement>()
const unreadCount = ref(0)
const hasChecked = ref(false) // 是否已执行过自动校验

// 响应式
const isMobile = computed(() => window.innerWidth < 768)

// 快捷问题
const quickQuestions = ref([
  '📜 这张地图的历史背景是什么？',
  '🎯 当年为什么要绘制这张地图？',
  '🔍 地图上有哪些值得注意的细节？',
  '🌉 和现在相比有什么变化？',
  '💎 这张地图的研究价值是什么？',
])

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

// 静默AI校验
async function triggerSilentCheck() {
  // 检查用户是否登录（管理员或登录用户才能触发校验）
  if (!userStore.isLoggedIn) {
    return
  }

  try {
    const response = await api.post(`/api/maps/${props.mapId}/ai-silent-check/`, {}, {
      timeout: 120000
    })
    const result = response.data

    if (result.has_changes) {
      if (result.auto_applied) {
        // 自动应用成功，显示轻量级通知
        ElNotification({
          title: 'AI数据优化',
          message: result.message,
          type: 'success',
          duration: 3000,
          position: 'bottom-right'
        })
      } else {
        // 需要人工审核，显示可操作通知
        ElNotification({
          title: '发现AI优化建议',
          message: `发现${result.diff?.changed_fields?.length || 0}处可优化的数据`,
          type: 'info',
          duration: 0,
          position: 'bottom-right',
          onClick: () => {
            // 跳转到编辑页面查看AI建议
            window.location.href = `/map/${props.mapId}/edit?ai_review=true`
          }
        })
      }
    }
  } catch (err: any) {
    // 静默失败，不打扰用户
    console.log('AI静默校验完成，无数据更新')
  }
}

// 加载欢迎语
async function loadIntro() {
  try {
    const response = await api.get(`/api/maps/${props.mapId}/ai-chat/intro/`)
    introText.value = response.intro
  } catch (err: any) {
    console.error('加载欢迎语失败:', err)
  }
}

// 发送消息
async function sendMessage() {
  const question = userInput.value.trim()
  if (!question || isLoading.value) return

  // 添加用户消息
  const userMessage = {
    role: 'user',
    content: question,
    time: formatTime(new Date())
  }
  messages.value.push(userMessage)
  userInput.value = ''
  isLoading.value = true

  // 滚动到底部
  nextTick(() => scrollToBottom())

  try {
    // 构建历史记录（最近10轮）
    const history = messages.value
      .slice(-10, -1)
      .map(msg => ({
        question: msg.role === 'user' ? msg.content : '',
        answer: msg.role === 'assistant' ? msg.content : ''
      }))
      .filter(h => h.question && h.answer)

    // 调用AI API（AI 讲解需要较长时间，给 120 秒超时）
    const response = await api.post(`/api/maps/${props.mapId}/ai-chat/`, {
      question,
      history
    }, {
      timeout: 120000
    })

    // 添加AI回复
    messages.value.push({
      role: 'assistant',
      content: response.answer,
      time: formatTime(new Date())
    })

    // 滚动到底部
    nextTick(() => scrollToBottom())

  } catch (err: any) {
    ElMessage.error(err.response?.data?.error || 'AI回复失败，请稍后重试')
  } finally {
    isLoading.value = false
  }
}

// 快捷提问
function askQuestion(question: string) {
  userInput.value = question
  sendMessage()
}

// 格式化消息（完整 Markdown → HTML 转换）
function formatMessage(text: string) {
  return text
    // 标题：### → h3, ## → h2, # → h1
    .replace(/^### (.+)$/gm, '<h4>$1</h4>')
    .replace(/^## (.+)$/gm, '<h3>$1</h3>')
    .replace(/^# (.+)$/gm, '<h2>$1</h2>')
    // 加粗：**text** 或 __text__
    .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
    .replace(/__(.+?)__/g, '<strong>$1</strong>')
    // 斜体：*text* 或 _text_（避免与加粗冲突，只匹配单符号）
    .replace(/(?<!\*)\*(?!\*)(.+?)(?<!\*)\*(?!\*)/g, '<em>$1</em>')
    .replace(/(?<!_)_(?!_)(.+?)(?<!_)_(?!_)/g, '<em>$1</em>')
    // 删除线：~~text~~
    .replace(/~~(.+?)~~/g, '<del>$1</del>')
    // 无序列表：- item 或 * item
    .replace(/^[-*] (.+)$/gm, '<li>$1</li>')
    // 有序列表：1. item
    .replace(/^\d+\. (.+)$/gm, '<li>$1</li>')
    // 将连续的 <li> 包裹在 <ul> 中
    .replace(/((?:<li>.*<\/li>\n?)+)/g, '<ul>$1</ul>')
    // 水平线：--- 或 ***
    .replace(/^[-*_]{3,}$/gm, '<hr>')
    // 换行：两个以上换行 → 段落分隔，单个换行 → <br>
    .replace(/\n{2,}/g, '</p><p>')
    .replace(/\n/g, '<br>')
    // 清理首尾残留标签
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
  padding: 16px 20px;
  background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
  color: white;
}

.header-left {
  display: flex;
  align-items: center;
  gap: 10px;
}

.ai-icon {
  font-size: 24px;
}

.title {
  font-size: 18px;
  font-weight: 600;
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

.message-bubble {
  padding: 12px 16px;
  border-radius: 12px;
  line-height: 1.6;
  font-size: 14px;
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
