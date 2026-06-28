<template>
  <div class="map-type-tabs">
    <div class="tabs-container">
      <div class="tabs-header">
        <h3 class="tabs-title">地图类型</h3>
        <div v-if="totalMaps > 0" class="tabs-info">
          <span class="total-count">{{ totalMaps }} 张地图</span>
        </div>
      </div>

      <div class="tabs-wrapper">
        <div class="tabs-scroll" ref="tabsScroll">
          <div class="tabs-list">
            <!-- 全部类型标签 -->
            <button
              :class="['tab-item', { 'is-active': selectedType === null }]"
              @click="handleTypeSelect(null)"
            >
              <span class="tab-content">
                <el-icon class="tab-icon"><Grid /></el-icon>
                <span class="tab-label">全部</span>
                <span class="tab-count">{{ totalCount }}</span>
              </span>
            </button>

            <!-- 地图类型标签 -->
            <button
              v-for="type in mapTypes"
              :key="type.id"
              :class="['tab-item', { 'is-active': selectedType === type.id }]"
              @click="handleTypeSelect(type.id)"
            >
              <span class="tab-content">
                <el-icon class="tab-icon">
                  <component :is="getTypeIcon(type.name)" />
                </el-icon>
                <span class="tab-label">{{ type.name }}</span>
                <span class="tab-count">{{ type.map_count || 0 }}</span>
              </span>
            </button>
          </div>
        </div>

        <!-- 滚动按钮 -->
        <button
          v-if="showScrollButtons"
          :class="['scroll-button', 'scroll-left', { 'is-disabled': !canScrollLeft }]"
          @click="scroll('left')"
        >
          <el-icon><ArrowLeft /></el-icon>
        </button>
        <button
          v-if="showScrollButtons"
          :class="['scroll-button', 'scroll-right', { 'is-disabled': !canScrollRight }]"
          @click="scroll('right')"
        >
          <el-icon><ArrowRight /></el-icon>
        </button>
      </div>
    </div>

    <!-- 选中类型的描述信息 -->
    <div v-if="selectedType && selectedTypeData" class="type-description">
      <div class="description-content">
        <h4 class="description-title">{{ selectedTypeData.name }}</h4>
        <p v-if="selectedTypeData.description" class="description-text">
          {{ selectedTypeData.description }}
        </p>
        <div class="description-stats">
          <span class="stat-item">
            <el-icon><Collection /></el-icon>
            {{ selectedTypeData.map_count || 0 }} 张地图
          </span>
          <span v-if="selectedTypeData.avg_rating" class="stat-item">
            <el-icon><Star /></el-icon>
            {{ selectedTypeData.avg_rating.toFixed(1) }} 分
          </span>
        </div>
      </div>
      <button
        class="clear-selection"
        @click="handleTypeSelect(null)"
        title="清除选择"
      >
        <el-icon><Close /></el-icon>
      </button>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, nextTick, watch } from 'vue'
import {
  Grid,
  ArrowLeft,
  ArrowRight,
  Collection,
  Star,
  Close,
  Location,
  Document,
  Picture,
  Setting,
  Monitor,
  Navigation
} from '@element-plus/icons-vue'
import type { MapType } from '@/types/map'

interface Props {
  mapTypes?: MapType[]
  selectedType?: number | null
  totalCount?: number
  loading?: boolean
}

const props = withDefaults(defineProps<Props>(), {
  mapTypes: () => [],
  selectedType: null,
  totalCount: 0,
  loading: false
})

const emit = defineEmits<{
  (e: 'type-select', typeId: number | null): void
}>()

// 响应式数据
const tabsScroll = ref<HTMLElement>()
const canScrollLeft = ref(false)
const canScrollRight = ref(false)

// 计算属性
const showScrollButtons = computed(() => {
  return props.mapTypes.length > 6 // 超过6个类型时显示滚动按钮
})

const selectedTypeData = computed(() => {
  if (!props.selectedType) return null
  return props.mapTypes.find(type => type.id === props.selectedType)
})

const totalMaps = computed(() => {
  return props.mapTypes.reduce((sum, type) => sum + (type.map_count || 0), 0)
})

// 方法
const handleTypeSelect = (typeId: number | null) => {
  emit('type-select', typeId)
}

const getTypeIcon = (typeName: string) => {
  const name = typeName.toLowerCase()
  if (name.includes('行政') || name.includes('政治')) return Setting
  if (name.includes('地形') || name.includes('地理')) return Picture
  if (name.includes('交通') || name.includes('道路')) return Navigation
  if (name.includes('城市') || name.includes('城镇')) return Monitor
  if (name.includes('水系') || name.includes('河流')) return Document
  if (name.includes('军事') || name.includes('战争')) return Location
  return Grid
}

const checkScrollButtons = () => {
  if (!tabsScroll.value) return

  const { scrollLeft, scrollWidth, clientWidth } = tabsScroll.value
  canScrollLeft.value = scrollLeft > 0
  canScrollRight.value = scrollLeft < scrollWidth - clientWidth - 1
}

const scroll = (direction: 'left' | 'right') => {
  if (!tabsScroll.value) return

  const scrollAmount = 200 // 每次滚动的像素
  const currentScroll = tabsScroll.value.scrollLeft

  if (direction === 'left') {
    tabsScroll.value.scrollTo({
      left: Math.max(0, currentScroll - scrollAmount),
      behavior: 'smooth'
    })
  } else {
    const maxScroll = tabsScroll.value.scrollWidth - tabsScroll.value.clientWidth
    tabsScroll.value.scrollTo({
      left: Math.min(maxScroll, currentScroll + scrollAmount),
      behavior: 'smooth'
    })
  }
}

// 监听数据变化，重新检查滚动状态
watch(() => props.mapTypes, () => {
  nextTick(() => {
    checkScrollButtons()
  })
}, { deep: true })

// 组件挂载后初始化
onMounted(() => {
  nextTick(() => {
    checkScrollButtons()

    // 如果有选中的类型，滚动到对应位置
    if (props.selectedType !== null && tabsScroll.value) {
      const activeTab = tabsScroll.value.querySelector('.tab-item.is-active')
      if (activeTab) {
        activeTab.scrollIntoView({
          behavior: 'smooth',
          block: 'nearest',
          inline: 'center'
        })
      }
    }
  })
})

// 暴露方法
defineExpose({
  checkScrollButtons,
  scroll
})
</script>

<style scoped>
.map-type-tabs {
  background: var(--color-bg-primary);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-sm);
  margin-bottom: var(--spacing-6);
  overflow: hidden;
}

.tabs-container {
  padding: var(--spacing-5) var(--spacing-6);
}

.tabs-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: var(--spacing-4);
}

.tabs-title {
  font-size: var(--font-size-lg);
  font-weight: var(--font-weight-semibold);
  color: var(--color-text-primary);
  margin: 0;
}

.tabs-info {
  display: flex;
  align-items: center;
  gap: var(--spacing-3);
}

.total-count {
  font-size: var(--font-size-sm);
  color: var(--color-text-secondary);
  background: var(--color-neutral-100);
  padding: var(--spacing-1) var(--spacing-3);
  border-radius: var(--radius-full);
  font-weight: var(--font-weight-medium);
}

.tabs-wrapper {
  position: relative;
}

.tabs-scroll {
  overflow-x: auto;
  scrollbar-width: none; /* Firefox */
  -ms-overflow-style: none; /* IE/Edge */
}

.tabs-scroll::-webkit-scrollbar {
  display: none; /* Chrome/Safari/Opera */
}

.tabs-list {
  display: flex;
  gap: var(--spacing-2);
  padding: var(--spacing-1) 0;
  min-width: min-content;
}

.tab-item {
  display: flex;
  align-items: center;
  background: none;
  border: 2px solid transparent;
  border-radius: var(--radius-lg);
  padding: 0;
  cursor: pointer;
  transition: all var(--transition-fast);
  color: var(--color-text-secondary);
  font-size: var(--font-size-sm);
  font-weight: var(--font-weight-medium);
  white-space: nowrap;
  flex-shrink: 0;
}

.tab-item:hover {
  background: var(--color-primary-50);
  color: var(--color-primary-700);
  border-color: var(--color-primary-200);
}

.tab-item.is-active {
  background: var(--color-primary-600);
  color: white;
  border-color: var(--color-primary-600);
  box-shadow: var(--shadow-sm);
}

.tab-content {
  display: flex;
  align-items: center;
  gap: var(--spacing-2);
  padding: var(--spacing-3) var(--spacing-4);
}

.tab-icon {
  font-size: var(--font-size-base);
}

.tab-label {
  font-weight: var(--font-weight-medium);
}

.tab-count {
  background: rgba(255, 255, 255, 0.2);
  padding: var(--spacing-1) var(--spacing-2);
  border-radius: var(--radius-full);
  font-size: var(--font-size-xs);
  font-weight: var(--font-weight-semibold);
  min-width: 1.5rem;
  text-align: center;
}

.tab-item:hover .tab-count {
  background: rgba(255, 255, 255, 0.3);
}

.tab-item.is-active .tab-count {
  background: rgba(255, 255, 255, 0.9);
  color: var(--color-primary-600);
}

.scroll-button {
  position: absolute;
  top: 50%;
  transform: translateY(-50%);
  width: 2rem;
  height: 2rem;
  border-radius: var(--radius-full);
  background: var(--color-bg-primary);
  border: 1px solid var(--color-border-medium);
  box-shadow: var(--shadow-md);
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  transition: all var(--transition-fast);
  z-index: 1;
}

.scroll-button:hover:not(.is-disabled) {
  background: var(--color-primary-50);
  border-color: var(--color-primary-300);
  color: var(--color-primary-600);
}

.scroll-button.is-disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.scroll-left {
  left: -0.5rem;
}

.scroll-right {
  right: -0.5rem;
}

.type-description {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  padding: var(--spacing-4) var(--spacing-6);
  background: var(--color-primary-50);
  border-top: 1px solid var(--color-primary-200);
}

.description-content {
  flex: 1;
}

.description-title {
  font-size: var(--font-size-base);
  font-weight: var(--font-weight-semibold);
  color: var(--color-primary-700);
  margin: 0 0 var(--spacing-2) 0;
}

.description-text {
  font-size: var(--font-size-sm);
  color: var(--color-text-secondary);
  margin: 0 0 var(--spacing-3) 0;
  line-height: var(--line-height-relaxed);
}

.description-stats {
  display: flex;
  gap: var(--spacing-4);
}

.stat-item {
  display: flex;
  align-items: center;
  gap: var(--spacing-1);
  font-size: var(--font-size-xs);
  color: var(--color-text-tertiary);
  font-weight: var(--font-weight-medium);
}

.clear-selection {
  width: 2rem;
  height: 2rem;
  border-radius: var(--radius-full);
  background: var(--color-bg-primary);
  border: 1px solid var(--color-border-medium);
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  transition: all var(--transition-fast);
  color: var(--color-text-tertiary);
  margin-left: var(--spacing-3);
  flex-shrink: 0;
}

.clear-selection:hover {
  background: var(--color-error);
  border-color: var(--color-error);
  color: white;
}

/* 加载状态 */
.map-type-tabs.loading {
  opacity: 0.6;
  pointer-events: none;
}

.map-type-tabs.loading .tabs-list {
  gap: var(--spacing-2);
}

/* 响应式设计 */
@media (max-width: 768px) {
  .tabs-container {
    padding: var(--spacing-4) var(--spacing-4);
  }

  .tabs-header {
    flex-direction: column;
    align-items: flex-start;
    gap: var(--spacing-2);
  }

  .tabs-title {
    font-size: var(--font-size-base);
  }

  .tab-content {
    padding: var(--spacing-2) var(--spacing-3);
    gap: var(--spacing-1);
  }

  .tab-icon {
    font-size: var(--font-size-sm);
  }

  .tab-label {
    font-size: var(--font-size-xs);
  }

  .tab-count {
    font-size: 10px;
    min-width: 1.2rem;
    padding: 2px var(--spacing-1);
  }

  .scroll-button {
    width: 1.5rem;
    height: 1.5rem;
  }

  .scroll-left {
    left: -0.25rem;
  }

  .scroll-right {
    right: -0.25rem;
  }

  .type-description {
    flex-direction: column;
    padding: var(--spacing-3) var(--spacing-4);
    gap: var(--spacing-3);
  }

  .description-stats {
    gap: var(--spacing-3);
  }

  .clear-selection {
    position: absolute;
    top: var(--spacing-3);
    right: var(--spacing-4);
    margin-left: 0;
  }
}

@media (max-width: 480px) {
  .tabs-container {
    padding: var(--spacing-3);
  }

  .tabs-list {
    gap: var(--spacing-1);
  }

  .tab-item {
    font-size: 11px;
  }

  .tab-content {
    padding: var(--spacing-2);
  }

  .tab-label {
    display: none; /* 在极小屏幕上隐藏标签，只显示图标和数量 */
  }

  .scroll-button {
    display: none; /* 在极小屏幕上隐藏滚动按钮，依赖原生滚动 */
  }

  .tabs-scroll {
    scrollbar-width: auto;
    -ms-overflow-style: auto;
  }

  .tabs-scroll::-webkit-scrollbar {
    display: block;
    height: 4px;
  }

  .tabs-scroll::-webkit-scrollbar-track {
    background: var(--color-neutral-200);
    border-radius: 2px;
  }

  .tabs-scroll::-webkit-scrollbar-thumb {
    background: var(--color-neutral-400);
    border-radius: 2px;
  }
}
</style>