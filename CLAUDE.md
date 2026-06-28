# OpenSpec Instructions

These instructions are for AI assistants working in this project.

Always open `@/openspec/AGENTS.md` when the request:
- Mentions planning or proposals (words like proposal, spec, change, plan)
- Introduces new capabilities, breaking changes, architecture shifts, or big performance/security work
- Sounds ambiguous and you need the authoritative spec before coding

Use `@/openspec/AGENTS.md` to learn:
- How to create and apply change proposals
- Spec format and conventions
- Project structure and guidelines

Keep this managed block so 'openspec update' can refresh the instructions.

---

# 项目已知问题和解决方案

## 重要：从详情页返回首页空白页问题

### 问题描述
当从地图详情页（`/map/:id`）通过导航栏点击"首页"返回时，首页会变成空白页，无法正常加载。

### 根本原因
**Vue Router transition动画问题**：
- `App.vue`中的 `transition name="fade" mode="out-in"` 导致组件挂载问题
- `mode="out-in"` 会先移除旧组件，再插入新组件
- 当组件间有共享状态（如 `mapStore.currentMap`）时，会产生竞态条件
- 这导致新组件（HomeView）无法正常挂载

### 解决方案
**移除有问题的transition动画**：
- 在 `frontend/src/App.vue` 中移除 `transition` 包装
- 保持原有的所有功能不变
- 简化为：
```vue
<router-view v-slot="{ Component }">
  <component :is="Component" />
</router-view>
```

### 相关文件
- `frontend/src/App.vue` (已修复)
- `frontend/src/views/HomeView.vue` (保持完整功能)
- `frontend/src/views/MapDetailView.vue` (优化了组件卸载逻辑)

### 调试经验
- 问题不在HomeView组件本身
- 问题不在mapStore状态管理
- 问题在于Vue Router的transition动画配置
- 通过逐步排除法确定问题根源

### 注意事项
- 添加transition时避免使用 `mode="out-in"`
- 特别是当组件间有共享状态时
- 如果需要动画，考虑使用简单的淡入淡出效果或CSS transitions
- 确保组件挂载逻辑在复杂动画环境中正常工作

---

# 功能变更记录

## 上传识别入库（/upload-recognize）

### 功能概述
前端页面 `/upload-recognize`，支持用户拖拽上传地图图片，后端自动执行 AI 识别并直接入库，无需手动填写元数据。

### 数据流
```
用户上传图片 → POST /api/ai/upload-recognize/
  → 落盘临时目录 → MapAIAnalyzer.analyze_map_image() → AI识别(MiniMax-M3)
  → 防重复检测(file_hash) → 创建/对比 HistoricalMap
  → MapImageProcessor 转JPG + 存储到 media/maps/
  → 多对多关联地理区域 → 返回结果
```

### 重复处理机制
- 新图（file_hash 无匹配）：自动创建 `HistoricalMap` 记录，状态 `created`
- 重复图（file_hash 已存在）：返回新旧数据对比，状态 `needs_review`
  - 后端使用 `SmartMapComparator` 生成逐字段对比和合并建议
  - 前端展示对比弹窗，用户勾选需要更新的字段
  - 用户确认后调用 `POST /api/ai/confirm-update/` 执行更新
- 识别失败：状态 `failed`，返回错误信息

### 相关文件
- **前端**: `frontend/src/views/MapUploadRecognizeView.vue` — 拖拽上传 + 进度追踪 + 对比弹窗
- **前端路由**: `frontend/src/router/index.ts` — path: `/upload-recognize`, 需登录
- **后端视图**: `backend/map_api/ai_views.py` — `ai_upload_and_recognize()` + `ai_confirm_update()`
- **后端路由**: `backend/map_api/urls.py` — `ai/upload-recognize/` + `ai/confirm-update/`
- **AI识别服务**: `backend/map_api/services/ai_analyzer.py` — `MapAIAnalyzer`（当前使用）
- **智能对比**: `backend/map_api/services/smart_comparator.py` — `SmartMapComparator`
- **图片处理**: `backend/map_api/services/map_image_processor.py` — `MapImageProcessor`

### API 端点
| 端点 | 方法 | 说明 |
|------|------|------|
| `/api/ai/upload-recognize/` | POST | 上传图片 + AI识别 + 入库 |
| `/api/ai/confirm-update/` | POST | 确认重复地图的字段更新 |

---

## AI 识别服务 V2（ai_analyzer_v2.py）

### 功能概述
增强版 AI 地图识别服务 `MapAIAnalyzerV2`，相比 V1 的主要改进：

### V2 vs V1 对比
| 维度 | V1 (`ai_analyzer.py`) | V2 (`ai_analyzer_v2.py`) |
|------|----------------------|--------------------------|
| 图片预处理 | 基础压缩 | 集成 `ImagePreprocessor` + `TiffConverter` |
| 大文件支持 | 有限 | 最大 20MB / 8000px，超限自动切片 |
| TIFF格式 | 不支持 | 自动转 JPEG 后识别 |
| 切片地图 | 不支持 | 大图自动分块识别 + 智能合并结果 |
| 文件名上下文 | 基础 | 增强提示词：文件夹名/文件名作为识别线索 |
| 繁简转换 | 无 | 自动繁体→简体（zhconv） |
| 标题相关性检测 | 无 | 检测AI标题与文件名是否匹配，不匹配降低置信度 |
| MiniMax深度思考 | 无 | 自动添加 `thinking: adaptive` 参数 |
| 临时文件清理 | 无 | 识别后自动清理预处理文件和切片 |

### 关键方法
- `analyze_map_image(image_path, folder_name)` — 主入口，返回 `(result_dict, confidence, error)`
- `_preprocess_image()` — TIFF转换 + ImagePreprocessor预处理
- `_analyze_tiled_map()` — 大图切片分别识别后合并
- `_merge_tile_results()` — 合并多切片结果（区域取并集、关键词取前5、描述拼接限300字）
- `_is_title_relevant()` — 标题与文件名相关性检测
- `batch_analyze()` — 批量分析，支持进度回调
- `process_scan_item()` — 兼容旧版 MapScanItem 接口

### 当前状态
- ⚠️ V2 已实现但**尚未集成**到 upload-recognize 流程，该流程仍使用 V1 (`MapAIAnalyzer`)
- V2 主要通过命令行 `batch_scan_maps` 等方式使用

### 相关文件
- **V2实现**: `backend/map_api/services/ai_analyzer_v2.py`
- **V1实现**: `backend/map_api/services/ai_analyzer.py`（upload-recognize 当前使用）
- **图片预处理**: `backend/map_api/services/image_processor.py` — `ImagePreprocessor`, `TiffConverter`
- **环境变量**: `AI_RECOGNITION_API_KEY`, `AI_RECOGNITION_API_BASE_URL`, `AI_RECOGNITION_MODEL`

---

## 地图详情页 AI 重新识别功能

### 功能概述
在地图详情页（`/map/:id`）为管理员用户添加"AI 重新识别"按钮，支持对已有地图记录重新执行 AI 分析，对比新旧数据后选择性应用更新。

### 数据流
```
管理员点击"AI重新识别" → AiRevalidationDialog 弹窗
  → POST /api/maps/{id}/ai-revalidate/ (IsAdminUser 权限)
  → MapAIAnalyzerV2 重新识别 → 返回新旧数据对比
  → 管理员勾选要接受的字段 → POST /api/maps/{id}/ai-apply/
  → 更新 HistoricalMap 记录 + AIRecognitionHistory 审计记录
  → 刷新详情页数据
```

### 权限控制
- **后端**: `ai_revalidate_map` 和 `ai_apply_revalidation` 使用 `IsAdminUser`（仅 Django is_staff 用户）
- **前端**: 详情页按钮通过 `userStore.isStaff` 计算属性控制可见性
- **用户序列化**: 登录和用户信息接口返回 `is_staff` 字段

### 相关文件
- **前端对话框组件**: `frontend/src/components/AiRevalidationDialog.vue` — 封装完整 diff 对比+应用流程
- **前端详情页**: `frontend/src/views/MapDetailView.vue` — 集成按钮+对话框
- **后端 API**: `backend/map_api/ai_revalidate_views.py` — 4 个端点（revalidate/apply/history/silent-check）
- **用户 Store**: `frontend/src/stores/user.ts` — 新增 `isStaff` 计算属性和 `user` 别名
- **用户类型**: `frontend/src/types/user.ts` — 新增 `is_staff` 可选字段
- **用户序列化**: `backend/map_api/auth_views.py` + `serializers.py` — 返回 `is_staff`
