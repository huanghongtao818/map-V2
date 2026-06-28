<template>
  <div class="map-type-tabs-simple">
    <h3>地图类型（简化版）</h3>
    <div v-if="loading">加载中...</div>
    <div v-else>
      <button
        :class="['type-btn', { active: selectedType === null }]"
        @click="$emit('type-select', null)"
      >
        全部 ({{ totalCount }})
      </button>
      <button
        v-for="type in mapTypes"
        :key="type.id"
        :class="['type-btn', { active: selectedType === type.id }]"
        @click="$emit('type-select', type.id)"
      >
        {{ type.name }}
      </button>
    </div>
  </div>
</template>

<script setup lang="ts">
import type { MapType } from '@/types/map'

interface Props {
  mapTypes?: MapType[]
  selectedType?: number | null
  totalCount?: number
  loading?: boolean
}

defineProps<Props>()
defineEmits<{
  (e: 'type-select', typeId: number | null): void
}>()
</script>

<style scoped>
.map-type-tabs-simple {
  background: var(--color-bg-primary);
  border-radius: var(--radius-lg);
  padding: var(--spacing-4);
  margin-bottom: var(--spacing-6);
}

.type-btn {
  margin: var(--spacing-2);
  padding: var(--spacing-2) var(--spacing-3);
  border: 1px solid var(--color-border-light);
  border-radius: var(--radius-md);
  background: var(--color-bg-primary);
  cursor: pointer;
}

.type-btn:hover {
  background: var(--color-primary-50);
}

.type-btn.active {
  background: var(--color-primary-600);
  color: white;
  border-color: var(--color-primary-600);
}
</style>