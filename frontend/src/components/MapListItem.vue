<template>
  <div class="map-list-item">
    <div class="item-header">
      <div class="item-info">
        <h3 class="item-title" @click="handleClick">
          {{ map.title }}
        </h3>
        <p v-if="map.subtitle" class="item-subtitle">{{ map.subtitle }}</p>
        <div class="item-meta">
          <span class="meta-item">
            <el-icon><Clock /></el-icon>
            {{ map.historical_period_name }}
          </span>
          <span class="meta-item">
            <el-icon><Document /></el-icon>
            {{ map.map_type_name }}
          </span>
          <span class="meta-item">
            <el-icon><Avatar /></el-icon>
            {{ map.cartographer_name }}
          </span>
        </div>
      </div>
      <div class="item-thumbnail">
        <img
          :src="getMapImageUrl(map)"
          :alt="map.title"
          class="thumbnail"
          @click="handleClick"
        />
        <div v-if="map.image_count && map.image_count > 1" class="multi-badge">
          <el-icon><Picture /></el-icon>
          {{ map.image_count }}张
        </div>
      </div>
    </div>

    <div class="item-content">
      <p class="item-description" v-if="map.description">
        {{ truncateText(map.description, 150) }}
      </p>

      <div class="item-stats">
        <div class="stats-left">
          <span class="stat-item">
            <el-icon><View /></el-icon>
            {{ formatNumber(map.view_count || 0) }} 浏览
          </span>
          <span v-if="map.average_rating" class="stat-item">
            <el-icon><Star /></el-icon>
            {{ map.average_rating.toFixed(1) }} 分
          </span>
        </div>
        <div class="stats-right">
          <el-button
            :type="isCollected ? 'success' : 'default'"
            :icon="Star"
            size="small"
            circle
            @click="handleCollect"
            title="收藏地图"
          />
          <el-button
            :type="isSelected ? 'primary' : 'default'"
            :icon="Switch"
            size="small"
            circle
            @click="handleCompare"
            title="对比地图"
          />
        </div>
      </div>
    </div>

    <div class="item-tags" v-if="map.keywords">
      <el-tag
        v-for="keyword in getKeywords(map.keywords)"
        :key="keyword"
        size="small"
        class="keyword-tag"
      >
        {{ keyword }}
      </el-tag>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { Clock, Document, Avatar, Picture, View, Star, Switch } from '@element-plus/icons-vue'
import { useUserStore } from '@/stores/user'
import { mapApi } from '@/api/map'
import type { MapListItem } from '@/types/map'

const props = defineProps<{
  map: MapListItem
  isCollected?: boolean
  isSelected?: boolean
}>()

const emit = defineEmits<{
  (e: 'collect', map: MapListItem): void
  (e: 'select', map: MapListItem): void
}>()

const router = useRouter()
const userStore = useUserStore()

const formatNumber = (num: number): string => {
  if (num >= 1000000) {
    return (num / 1000000).toFixed(1) + 'M'
  }
  if (num >= 1000) {
    return (num / 1000).toFixed(1) + 'K'
  }
  return num.toString()
}

const truncateText = (text: string, maxLength: number): string => {
  if (text.length <= maxLength) return text
  return text.substring(0, maxLength) + '...'
}

const getKeywords = (keywords: string): string[] => {
  return keywords.split(',').map(k => k.trim()).filter(k => k.length > 0).slice(0, 5)
}

const handleClick = () => {
  router.push({
    name: 'map-detail',
    params: { id: props.map.id.toString() }
  })
}

const handleCollect = async () => {
  if (!userStore.isLoggedIn) {
    ElMessage.warning('请先登录')
    return
  }

  try {
    await mapApi.toggleCollection(props.map.id)
    emit('collect', props.map)
  } catch (error) {
    console.error('Failed to toggle collection:', error)
  }
}

const handleCompare = () => {
  emit('select', props.map)
}

// 将后端绝对URL转为相对路径，走前端代理
const toRelativeUrl = (url: string): string => {
  try {
    const parsed = new URL(url, window.location.origin)
    return parsed.pathname + parsed.search
  } catch {
    return url
  }
}

// 统一缩略图取图规则
const getMapImageUrl = (m: MapListItem): string => {
  if (m.thumbnail_url) return toRelativeUrl(m.thumbnail_url)
  return `/media/thumbnails/${m.id}_thumb.jpg`
}
</script>

<style scoped>
.map-list-item {
  background: var(--color-bg-primary);
  border: 1px solid var(--color-border-light);
  border-radius: var(--radius-lg);
  padding: var(--spacing-4);
  margin-bottom: var(--spacing-4);
  transition: all var(--transition-fast);
  cursor: pointer;
}

.map-list-item:hover {
  border-color: var(--color-primary-300);
  box-shadow: var(--shadow-md);
}

.item-header {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: var(--spacing-4);
  margin-bottom: var(--spacing-3);
}

.item-info {
  flex: 1;
}

.item-title {
  font-size: var(--font-size-lg);
  font-weight: var(--font-weight-semibold);
  color: var(--color-text-primary);
  margin: 0 0 var(--spacing-2) 0;
  line-height: var(--line-height-tight);
  cursor: pointer;
  transition: color var(--transition-fast);
}

.item-title:hover {
  color: var(--color-primary-600);
}

.item-subtitle {
  font-size: var(--font-size-sm);
  color: var(--color-text-secondary);
  margin: 0 0 var(--spacing-3) 0;
  line-height: var(--line-height-normal);
}

.item-meta {
  display: flex;
  flex-wrap: wrap;
  gap: var(--spacing-3);
}

.meta-item {
  display: flex;
  align-items: center;
  gap: var(--spacing-1);
  font-size: var(--font-size-xs);
  color: var(--color-text-tertiary);
}

.item-thumbnail {
  width: 120px;
  height: 80px;
  flex-shrink: 0;
  border-radius: var(--radius-md);
  overflow: hidden;
  position: relative;
}

.multi-badge {
  position: absolute;
  top: 4px;
  right: 4px;
  background: rgba(0, 0, 0, 0.7);
  color: #fff;
  font-size: 10px;
  padding: 2px 6px;
  border-radius: 8px;
  display: flex;
  align-items: center;
  gap: 2px;
  z-index: 1;
}

.thumbnail {
  width: 100%;
  height: 100%;
  cursor: pointer;
  transition: transform var(--transition-fast);
}

.thumbnail:hover {
  transform: scale(1.05);
}

.image-error {
  display: flex;
  justify-content: center;
  align-items: center;
  width: 100%;
  height: 100%;
  background-color: var(--color-bg-tertiary);
  color: var(--color-text-tertiary);
  font-size: var(--font-size-lg);
}

.item-content {
  margin-bottom: var(--spacing-3);
}

.item-description {
  font-size: var(--font-size-sm);
  color: var(--color-text-secondary);
  margin: 0 0 var(--spacing-3) 0;
  line-height: var(--line-height-relaxed);
}

.item-stats {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.stats-left {
  display: flex;
  gap: var(--spacing-4);
}

.stat-item {
  display: flex;
  align-items: center;
  gap: var(--spacing-1);
  font-size: var(--font-size-xs);
  color: var(--color-text-tertiary);
}

.stats-right {
  display: flex;
  gap: var(--spacing-2);
}

.item-tags {
  display: flex;
  flex-wrap: wrap;
  gap: var(--spacing-2);
}

.keyword-tag {
  font-size: var(--font-size-xs);
}

/* 响应式设计 */
@media (max-width: 768px) {
  .item-header {
    flex-direction: column;
    gap: var(--spacing-3);
  }

  .item-thumbnail {
    width: 100%;
    height: 160px;
  }

  .item-meta {
    gap: var(--spacing-2);
  }

  .item-stats {
    flex-direction: column;
    align-items: flex-start;
    gap: var(--spacing-2);
  }
}

@media (max-width: 480px) {
  .map-list-item {
    padding: var(--spacing-3);
  }

  .item-title {
    font-size: var(--font-size-base);
  }

  .item-meta {
    flex-direction: column;
    gap: var(--spacing-1);
  }

  .stats-left {
    flex-direction: column;
    gap: var(--spacing-1);
  }
}
</style>