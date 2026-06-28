<template>
  <div class="map-comments">
    <h2>评论区</h2>

    <!-- 评论表单 -->
    <div v-if="userStore.isLoggedIn" class="comment-form">
      <el-form ref="formRef" :model="commentForm" :rules="rules">
        <el-form-item prop="content">
          <el-input
            v-model="commentForm.content"
            type="textarea"
            :rows="3"
            placeholder="写下你的评论..."
          />
        </el-form-item>
        <el-form-item prop="rating" label="评分">
          <el-rate
            v-model="commentForm.rating"
            :colors="['#99A9BF', '#F7BA2A', '#FF9900']"
          />
        </el-form-item>
        <el-form-item>
          <el-button type="primary" @click="submitComment" :loading="submitting">
            发表评论
          </el-button>
        </el-form-item>
      </el-form>
    </div>
    <el-alert
      v-else
      type="info"
      :closable="false"
      show-icon
    >
      请先登录后再发表评论
    </el-alert>

    <!-- 评论列表 -->
    <div v-loading="loading" class="comments-list">
      <template v-if="comments.length > 0">
        <div v-for="comment in comments" :key="comment.id" class="comment-item">
          <div class="comment-header">
            <div class="user-info">
              <el-avatar :size="32" :src="comment.user.avatar">
                {{ comment.user.username.charAt(0).toUpperCase() }}
              </el-avatar>
              <span class="username">{{ comment.user.username }}</span>
            </div>
            <div class="comment-meta">
              <el-rate
                v-model="comment.rating"
                disabled
                :colors="['#99A9BF', '#F7BA2A', '#FF9900']"
              />
              <span class="time">{{ formatDate(comment.created_at) }}</span>
              <el-button
                v-if="canDelete(comment)"
                type="danger"
                link
                @click="deleteComment(comment.id)"
              >
                删除
              </el-button>
            </div>
          </div>
          <div class="comment-content">
            {{ comment.content }}
          </div>
        </div>
      </template>
      <el-empty v-else description="暂无评论" />
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { ElMessage, FormInstance } from 'element-plus'
import { useUserStore } from '@/stores/user'
import { mapApi } from '@/api/map'
import type { MapComment } from '@/types/map'

const props = defineProps<{
  mapId: number
}>()

const userStore = useUserStore()
const loading = ref(false)
const submitting = ref(false)
const comments = ref<MapComment[]>([])

// 评论表单
const formRef = ref<FormInstance>()
const commentForm = ref({
  content: '',
  rating: 0
})

// 表单验证规则
const rules = {
  content: [
    { required: true, message: '请输入评论内容', trigger: 'blur' },
    { min: 2, max: 500, message: '评论长度在2到500个字符之间', trigger: 'blur' }
  ],
  rating: [
    { required: true, message: '请选择评分', trigger: 'change' },
    { type: 'number', min: 1, message: '请至少选择一颗星', trigger: 'change' }
  ]
}

// 格式化日期
const formatDate = (date: string) => {
  return new Date(date).toLocaleString('zh-CN', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit'
  })
}

// 判断是否可以删除评论
const canDelete = (comment: MapComment) => {
  return userStore.isLoggedIn && 
         (userStore.user?.id === comment.user.id || userStore.user?.is_staff)
}

// 获取评论列表
const fetchComments = async () => {
  loading.value = true
  try {
    const response = await mapApi.getMapComments(props.mapId)
    comments.value = response.data
  } catch (error) {
    console.error('Failed to fetch comments:', error)
    ElMessage.error('获取评论失败')
  } finally {
    loading.value = false
  }
}

// 提交评论
const submitComment = async () => {
  if (!formRef.value) return
  
  await formRef.value.validate(async (valid) => {
    if (valid) {
      submitting.value = true
      try {
        await mapApi.addComment(props.mapId, commentForm.value)
        ElMessage.success('评论发表成功')
        commentForm.value.content = ''
        commentForm.value.rating = 0
        await fetchComments()
      } catch (error) {
        console.error('Failed to submit comment:', error)
        ElMessage.error('评论发表失败')
      } finally {
        submitting.value = false
      }
    }
  })
}

// 删除评论
const deleteComment = async (commentId: number) => {
  try {
    await mapApi.deleteComment(commentId)
    ElMessage.success('评论删除成功')
    await fetchComments()
  } catch (error) {
    console.error('Failed to delete comment:', error)
    ElMessage.error('评论删除失败')
  }
}

onMounted(() => {
  fetchComments()
})
</script>

<style scoped>
.map-comments {
  padding: 20px;
  background: #fff;
  border-radius: 8px;
  box-shadow: 0 2px 12px 0 rgba(0, 0, 0, 0.1);
}

.map-comments h2 {
  margin: 0 0 20px;
  font-size: 20px;
  color: #303133;
}

.comment-form {
  margin-bottom: 30px;
  padding: 20px;
  background: #f5f7fa;
  border-radius: 4px;
}

.comments-list {
  display: flex;
  flex-direction: column;
  gap: 20px;
}

.comment-item {
  padding: 16px;
  border-bottom: 1px solid #ebeef5;
}

.comment-item:last-child {
  border-bottom: none;
}

.comment-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 12px;
}

.user-info {
  display: flex;
  align-items: center;
  gap: 8px;
}

.username {
  font-weight: 500;
  color: #303133;
}

.comment-meta {
  display: flex;
  align-items: center;
  gap: 16px;
}

.time {
  color: #909399;
  font-size: 14px;
}

.comment-content {
  color: #606266;
  line-height: 1.6;
  white-space: pre-wrap;
}

:deep(.el-rate) {
  display: inline-flex;
}
</style>
