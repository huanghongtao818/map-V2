<template>
  <div class="advanced-filter-panel">
    <div class="panel-header">
      <h3 class="panel-title">高级筛选</h3>
      <el-button
        type="text"
        size="small"
        @click="$emit('toggle')"
        class="toggle-btn"
      >
        <el-icon><Close /></el-icon>
      </el-button>
    </div>

    <div class="panel-content">
      <!-- 这里可以添加更多高级筛选选项 -->
      <div class="filter-section">
        <label class="section-label">评分筛选</label>
        <el-slider
          v-model="ratingFilter"
          :max="5"
          :step="0.5"
          show-stops
          show-input
          @change="handleRatingChange"
        />
      </div>

      <div class="filter-section">
        <label class="section-label">发布年份</label>
        <el-date-picker
          v-model="yearRange"
          type="yearrange"
          range-separator="至"
          start-placeholder="开始年份"
          end-placeholder="结束年份"
          @change="handleYearChange"
        />
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import { Close } from '@element-plus/icons-vue'

const emit = defineEmits<{
  (e: 'toggle'): void
  (e: 'rating-change', rating: number): void
  (e: 'year-change', years: [Date, Date]): void
}>()

const ratingFilter = ref(0)
const yearRange = ref<[Date, Date] | null>(null)

const handleRatingChange = (value: number) => {
  emit('rating-change', value)
}

const handleYearChange = (value: [Date, Date] | null) => {
  if (value) {
    emit('year-change', value)
  }
}
</script>

<style scoped>
.advanced-filter-panel {
  background: var(--color-bg-primary);
  border: 1px solid var(--color-border-light);
  border-radius: var(--radius-lg);
  padding: var(--spacing-4);
  margin-top: var(--spacing-4);
}

.panel-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: var(--spacing-4);
}

.panel-title {
  font-size: var(--font-size-base);
  font-weight: var(--font-weight-semibold);
  color: var(--color-text-primary);
  margin: 0;
}

.panel-content {
  display: flex;
  flex-direction: column;
  gap: var(--spacing-4);
}

.filter-section {
  display: flex;
  flex-direction: column;
  gap: var(--spacing-2);
}

.section-label {
  font-size: var(--font-size-sm);
  font-weight: var(--font-weight-medium);
  color: var(--color-text-secondary);
}
</style>