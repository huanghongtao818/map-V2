<template>
  <el-card
    class="map-card"
    :body-style="{ padding: '0' }"
  >
    <div class="map-image-container" @click="handleClick">
      <img
        :src="getMapImageUrl(map)"
        :alt="map.title"
        class="map-image"
        @error="onImageError"
      />
      <div v-if="imageError" class="image-error">
        <el-icon><Picture /></el-icon>
      </div>
      <div class="map-overlay">
        <div class="map-type">
          <el-tag size="small">{{ map.map_type_name }}</el-tag>
        </div>
        <div class="map-actions" @click.stop>
          <el-tooltip
            content="收藏地图"
            placement="top"
            :hide-after="300"
          >
            <el-button
              :type="isCollected ? 'success' : 'default'"
              :icon="Star"
              circle
              @click="handleCollect"
            />
          </el-tooltip>
          <el-tooltip
            content="对比地图"
            placement="top"
            :hide-after="300"
          >
            <el-button
              :type="isSelected ? 'primary' : 'default'"
              :icon="Switch"
              circle
              @click="handleCompare"
            />
          </el-tooltip>
        </div>
      </div>
    </div>

    <div class="map-content">
      <div class="map-title" :title="map.title" @click="handleClick">
        {{ map.title }}
      </div>
      <p class="map-subtitle" v-if="map.subtitle">{{ map.subtitle }}</p>
      <div class="map-info">
        <span class="period">{{ map.historical_period_name }}</span>
        <div class="stats">
          <span class="stat">
            <el-icon><View /></el-icon>
            {{ formatNumber(map.view_count || 0) }}
          </span>
          <span class="stat" v-if="map.average_rating">
            <el-icon><Star /></el-icon>
            {{ map.average_rating.toFixed(1) }}
          </span>
        </div>
      </div>
    </div>
  </el-card>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { Picture, Star, View, Switch } from '@element-plus/icons-vue'
import { useUserStore } from '@/stores/user'
import { mapApi } from '@/api/map'
import { getMapImageUrl } from '@/utils/imageUtils'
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
const imageError = ref(false)

const onImageError = () => {
  imageError.value = true
}

const formatNumber = (num: number): string => {
  if (num >= 1000000) {
    return (num / 1000000).toFixed(1) + 'M'
  }
  if (num >= 1000) {
    return (num / 1000).toFixed(1) + 'K'
  }
  return num.toString()
}

const handleClick = () => {
  console.log('Navigating to map detail:', props.map.id)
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

// 图片URL获取已移至 utils/imageUtils.ts
// 使用导入的 getMapImageUrl 函数
</script>

<style scoped>
.map-card {
  height: 100%;
  transition: transform 0.2s;
  cursor: pointer;
}

.map-card:hover {
  transform: translateY(-5px);
}

.map-image-container {
  position: relative;
  height: 200px;
  overflow: hidden;
}

.map-image {
  width: 100%;
  height: 100%;
}

.image-error {
  display: flex;
  justify-content: center;
  align-items: center;
  width: 100%;
  height: 100%;
  background-color: #f5f7fa;
  color: #909399;
  font-size: 24px;
}

.map-overlay {
  position: absolute;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  background: linear-gradient(
    to bottom,
    rgba(0, 0, 0, 0.2) 0%,
    rgba(0, 0, 0, 0) 30%,
    rgba(0, 0, 0, 0) 70%,
    rgba(0, 0, 0, 0.4) 100%
  );
  opacity: 0;
  transition: opacity 0.3s;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  padding: 12px;
}

.map-image-container:hover .map-overlay {
  opacity: 1;
}

.map-type {
  align-self: flex-start;
}

.map-actions {
  align-self: flex-end;
  display: flex;
  gap: 8px;
}

.map-content {
  padding: 16px;
}

.map-title {
  margin: 0;
  font-size: 16px;
  font-weight: 500;
  line-height: 1.4;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: #303133;
  cursor: pointer;
}

.map-title:hover {
  color: #409EFF;
}

.map-subtitle {
  margin: 4px 0 0;
  font-size: 14px;
  color: #909399;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.map-info {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-top: 12px;
}

.period {
  font-size: 14px;
  color: #606266;
}

.stats {
  display: flex;
  gap: 12px;
}

.stat {
  display: flex;
  align-items: center;
  gap: 4px;
  font-size: 14px;
  color: #909399;
}

.el-icon {
  vertical-align: middle;
}
</style>
