<template>
  <div class="selection-grid">
    <!-- 加载状态 -->
    <div v-if="loading" class="grid-loading">
      <el-icon class="is-loading" :size="24"><Loading /></el-icon>
      <p>加载中...</p>
    </div>

    <!-- 空结果 -->
    <div v-else-if="maps.length === 0" class="grid-empty">
      <el-icon :size="40" color="#c0c4cc"><Picture /></el-icon>
      <p>没有找到匹配的地图</p>
    </div>

    <!-- 地图网格 -->
    <template v-else>
      <div class="card-grid">
        <div
          v-for="map in maps"
          :key="map.id"
          class="map-card"
          :class="{
            'is-selected': map.id === selectedMapId,
            'is-excluded': map.id === excludedMapId
          }"
          @click="handleSelect(map)"
        >
          <div class="card-thumb">
            <img :src="getMapImageUrl(map)" :alt="map.title" @error="onImageError" />
            <div v-if="imageErrors.has(map.id)" class="thumb-fallback">
              <el-icon :size="20"><Picture /></el-icon>
            </div>
            <div class="card-overlay">
              <span class="select-hint">
                {{ map.id === excludedMapId ? '已选' : '点击选择' }}
              </span>
            </div>
            <div v-if="map.id === selectedMapId" class="selected-badge">
              <el-icon color="#fff"><Check /></el-icon>
            </div>
          </div>
          <div class="card-info">
            <p class="card-title" :title="map.title">{{ map.title }}</p>
            <div class="card-tags">
              <el-tag v-if="map.historical_period_name" size="small" type="info">
                {{ map.historical_period_name }}
              </el-tag>
              <el-tag v-if="map.map_type_name" size="small">
                {{ map.map_type_name }}
              </el-tag>
            </div>
          </div>
        </div>
      </div>

      <!-- 分页 -->
      <div class="grid-pagination">
        <el-pagination
          v-model:current-page="currentPage"
          :page-size="12"
          :total="total"
          layout="prev, pager, next"
          small
          @current-change="handlePageChange"
        />
        <span class="total-hint">共 {{ total }} 条</span>
      </div>
    </template>
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import { Check, Picture, Loading } from '@element-plus/icons-vue'
import { getMapImageUrl } from '@/utils/imageUtils'
import type { MapListItem } from '@/types/map'

const props = defineProps<{
  maps: MapListItem[]
  total: number
  loading: boolean
  selectedMapId?: number
  excludedMapId?: number
}>()

const emit = defineEmits<{
  'select': [map: MapListItem]
  'page-change': [page: number]
}>()

const currentPage = ref(1)
const imageErrors = ref(new Set<number>())

const handleSelect = (map: MapListItem) => {
  emit('select', map)
}

const handlePageChange = (page: number) => {
  currentPage.value = page
  emit('page-change', page)
}

const onImageError = (e: Event) => {
  const img = e.target as HTMLImageElement
  img.style.display = 'none'
  // 从 map.id 推断 - 遍历卡片不太方便，用 data 属性
  const card = img.closest('.map-card')
  if (card) {
    const id = Number(card.getAttribute('data-id'))
    if (id) imageErrors.value.add(id)
  }
}

// 暴露重置页码方法给父组件
const resetPage = () => {
  currentPage.value = 1
}

defineExpose({ resetPage })
</script>

<style scoped>
.selection-grid {
  min-height: 200px;
}

.grid-loading,
.grid-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  min-height: 200px;
  color: #909399;
}
.grid-loading p,
.grid-empty p {
  margin-top: 8px;
  font-size: 13px;
}

.card-grid {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 12px;
  max-height: 360px;
  overflow-y: auto;
  padding: 4px;
}

.map-card {
  background: #fff;
  border: 2px solid #e4e7ed;
  border-radius: 6px;
  cursor: pointer;
  transition: all 0.2s;
  overflow: hidden;
}
.map-card:hover {
  border-color: #409eff;
  box-shadow: 0 2px 8px rgba(64, 158, 255, 0.15);
}
.map-card.is-selected {
  border-color: #409eff;
  background: #ecf5ff;
}
.map-card.is-excluded {
  opacity: 0.6;
}

.card-thumb {
  position: relative;
  width: 100%;
  height: 100px;
  background: #f5f7fa;
  overflow: hidden;
}
.card-thumb img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}
.thumb-fallback {
  position: absolute;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  background: #f0f2f5;
  color: #c0c4cc;
}

.card-overlay {
  position: absolute;
  inset: 0;
  background: rgba(0, 0, 0, 0.4);
  display: flex;
  align-items: center;
  justify-content: center;
  opacity: 0;
  transition: opacity 0.2s;
}
.map-card:hover .card-overlay {
  opacity: 1;
}
.select-hint {
  color: #fff;
  font-size: 13px;
  font-weight: 500;
}

.selected-badge {
  position: absolute;
  top: 4px;
  right: 4px;
  width: 22px;
  height: 22px;
  background: #409eff;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
}

.card-info {
  padding: 6px 8px;
}
.card-title {
  font-size: 12px;
  color: #303133;
  margin: 0 0 4px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.card-tags {
  display: flex;
  gap: 4px;
  flex-wrap: wrap;
}
.card-tags .el-tag {
  font-size: 10px;
}

.grid-pagination {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 12px;
  padding: 12px 0 4px;
  border-top: 1px solid #f0f2f5;
}
.total-hint {
  font-size: 12px;
  color: #909399;
}

@media (max-width: 768px) {
  .card-grid {
    grid-template-columns: repeat(2, 1fr);
  }
}
</style>
