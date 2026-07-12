<template>
  <div class="puzzle-toolbar">
    <div class="toolbar-left">
      <el-button :icon="Back" @click="$router.back()" size="small">返回</el-button>
      <span class="map-title">{{ mapTitle }}</span>
    </div>

    <div class="toolbar-center">
      <el-button-group>
        <el-button :icon="ZoomIn" @click="$emit('zoomIn')" size="small" />
        <el-button size="small" @click="$emit('resetView')">
          {{ Math.round(zoom * 100) }}%
        </el-button>
        <el-button :icon="ZoomOut" @click="$emit('zoomOut')" size="small" />
      </el-button-group>

      <el-divider direction="vertical" />

      <el-button-group>
        <el-button :icon="RefreshLeft" @click="$emit('rotateLeft')" size="small" :disabled="!hasSelection">左转</el-button>
        <el-button :icon="RefreshRight" @click="$emit('rotateRight')" size="small" :disabled="!hasSelection">右转</el-button>
      </el-button-group>

      <el-divider direction="vertical" />

      <el-button-group>
        <el-button @click="$emit('selectAll')" size="small">全选</el-button>
        <el-button @click="$emit('deselectAll')" size="small" :disabled="!hasSelection">取消选中</el-button>
      </el-button-group>

      <el-divider direction="vertical" />

      <el-button
        size="small"
        :type="snapEnabled ? 'primary' : 'default'"
        @click="$emit('toggleSnap')"
      >
        {{ snapEnabled ? '吸附开' : '吸附关' }}
      </el-button>

      <el-button
        size="small"
        :disabled="!hasSelection"
        @click="$emit('ungroup')"
      >
        解组
      </el-button>
    </div>

    <div class="toolbar-right">
      <el-tag type="info" size="small">{{ placedCount }} / {{ totalCount }}</el-tag>
      <el-tag v-if="selectedCount > 0" type="success" size="small">已选 {{ selectedCount }}</el-tag>

      <el-button
        :icon="Check"
        :loading="saving"
        @click="$emit('save')"
        size="small"
        :type="dirty ? 'warning' : 'default'"
      >
        {{ dirty ? '未保存' : '已保存' }}
      </el-button>

      <el-button :icon="Download" @click="$emit('export')" size="small" type="primary">导出</el-button>
    </div>
  </div>
</template>

<script setup lang="ts">
import {
  Back, ZoomIn, ZoomOut, RefreshLeft, RefreshRight,
  Check, Download,
} from '@element-plus/icons-vue'

defineProps<{
  mapTitle: string
  zoom: number
  placedCount: number
  totalCount: number
  selectedCount: number
  hasSelection: boolean
  saving: boolean
  dirty: boolean
  snapEnabled: boolean
}>()

defineEmits<{
  zoomIn: []
  zoomOut: []
  resetView: []
  fitView: []
  rotateLeft: []
  rotateRight: []
  selectAll: []
  deselectAll: []
  toggleSnap: []
  ungroup: []
  save: []
  export: []
}>()
</script>

<style scoped>
.puzzle-toolbar {
  display: flex; align-items: center; justify-content: space-between;
  padding: 6px 12px; background: #fff; border-bottom: 1px solid #e4e7ed;
  gap: 8px; flex-shrink: 0;
}
.toolbar-left, .toolbar-center, .toolbar-right {
  display: flex; align-items: center; gap: 8px;
}
.map-title {
  font-size: 14px; font-weight: 600; color: #303133;
  max-width: 200px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
</style>
