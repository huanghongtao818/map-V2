## Why
优化用户界面体验，特别是首页左侧选项栏占据了过多空间、排列顺序混乱、存在乱码问题，以及地图类型选择方式需要重新设计。

## What Changes
- 重新设计左侧筛选器布局，减少空间占用
- 修复文本编码和显示问题，消除乱码
- 优化地图类型选择方式，从侧边栏移至更合适的位置
- 改进筛选器的排列顺序和视觉层次
- 提升整体响应式设计和用户体验
- **BREAKING**: 完全重构首页布局和筛选器组件结构

## Impact
- Affected specs: ui-design, user-experience (new capabilities)
- Affected code:
  - `frontend/src/views/HomeView.vue` (主要布局)
  - `frontend/src/components/MapFilters.vue` (筛选器组件)
  - `frontend/src/components/MapCard.vue` (地图卡片)
  - `frontend/src/assets/main.css` (全局样式)
  - `frontend/src/stores/map.ts` (状态管理)