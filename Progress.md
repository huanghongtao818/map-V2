# 地图批量导入流程文档

## 概述

本文档描述了使用AI识别功能批量导入历史地图的完整流程，包括目录扫描、图片处理、AI分析和数据入库。

## 系统架构

```
原始图片 → 扫描任务 → 扫描项创建 → 图片处理 → AI识别 → 数据入库
   ↓            ↓           ↓             ↓           ↓          ↓
 文件夹    MapScanTask  MapScanItem   压缩处理    GLM-4.6V   HistoricalMap
```

## 核心组件

### 1. 图片处理服务 (`map_image_processor.py`)

负责图片的预处理和压缩：

- **存储处理**：将原始图片转换为高清JPG
- **AI压缩**：为AI识别优化图片尺寸和质量
- **缩略图生成**：生成前端展示用的缩略图

**当前配置**（2024年4月优化）：
```python
# AI识别配置
AI_MAX_SIZE_MB = 4.0       # 最大4MB
AI_TARGET_DIMENSION = 2800 # 目标尺寸2800px
AI_MIN_DIMENSION = 1900    # 最小尺寸1900px
AI_JPG_QUALITY = 95        # JPG质量95
```

**压缩策略**：
1. 短边 < 2000px：不压缩（保持原分辨率）
2. 文件 ≤ 4MB：不压缩
3. 长边 > 2800px 且文件 > 4MB：按比例压缩至2800px
4. 确保压缩后短边 ≥ 1900px

### 2. 目录扫描服务 (`scanner.py`)

负责扫描目录并发现地图文件夹：

**支持的图片格式**：.jpg, .jpeg, .png, .gif, .bmp, .tiff, .tif, .webp

**功能**：
- 递归扫描指定目录
- 自动检测地图文件夹
- 防重复检测（基于文件哈希）
- 切割地图自动跳过（基于文件名模式和尺寸相似度）
- 多图模式：为文件夹中每张图片创建独立记录

**切割地图检测规则**：
- 文件名模式：连续编号(1)(2)(3)、坐标格式_0_0、tile前缀
- 尺寸检测：3张以上高度相似且宽高比一致
- 文件夹名检测：含"图册"、"县志"等关键词时判定为图册

### 3. AI分析服务 (`ai_analyzer.py`)

负责使用GLM-4.6V模型进行地图识别：

**识别内容**：
- 地图标题
- 历史时期
- 地理区域
- 地图类型（优先检查角落标注）
- 制图者
- 比例尺
- 地图简介
- 关键词

**提示词优化**：
- 强调检查所有四个角落的小字标注
- 优先使用角落标注判断地图类型
- 支持的角落标注：城池图、名山图、政区图、县境图、水道图等

**地图类型选项**：
地形图、政区图、交通图、军事图、城市图、水系图、航海图、专题地图、舆图

## 完整导入流程

### 方法一：使用批量扫描命令

```bash
# 进入后端目录
cd backend

# 激活虚拟环境
source venv/bin/activate  # 或 venv_new/bin/activate

# 执行批量扫描
python manage.py batch_scan_maps '/path/to/map/folder' --auto-start
```

**参数说明**：
- `directory`: 地图文件夹路径（必填）
- `--skip-existing`: 跳过已存在的地图（默认True）
- `--delay`: 每次AI识别之间的延迟（默认3秒）
- `--auto-start`: 自动开始识别（不等待确认）

**输出示例**：
```
============================================================
批量地图扫描工具
============================================================
扫描目录: /mnt/part2/map-V2/武汉历史地图集2024.10.18/1869-1881？江夏县志6
跳过已存在: True
识别延迟: 3.0秒
============================================================

步骤 1: 创建扫描任务...
✓ 任务ID: SCAN-B20C33D1B21F

步骤 2: 扫描目录...
✓ 发现 1 个地图文件夹

步骤 3: 创建扫描项...
[扫描] 处理文件夹: 1869-1881？江夏县志6 (8张图片)
[扫描] 创建ScanItem: CM1U2678.JPG
...
✓ 创建了 8 个扫描项

步骤 4: 开始AI识别...
[1/8] 处理: 1869-1881？江夏县志6...
[AI图片] 压缩至: 2850x1900
[AI图片] 压缩结果: 7.68MB → 0.77MB
[1/8] ✓ 1869-1881？江夏县志6 - 置信度: 0.50
...
============================================================
批量扫描完成！
============================================================
总处理数: 8
成功: 8
失败: 0
耗时: 140.7 秒 (2.3 分钟)
============================================================
```

### 方法二：分步执行

```bash
# 1. 创建扫描任务（Django Shell）
python manage.py shell

from map_api.models_scan import MapScanTask
from map_api.services.scanner import MapDirectoryScanner

task = MapScanTask.objects.create(
    source_directory='/path/to/map/folder',
    skip_existing=True
)

# 2. 扫描目录
scanner = MapDirectoryScanner(task)
total, folders = scanner.scan()
print(f'发现 {total} 个文件夹')

# 3. 创建扫描项
items_created = scanner.create_scan_items()
print(f'创建 {items_created} 个扫描项')

# 4. 执行AI识别
from map_api.services.ai_analyzer import MapAIAnalyzer
analyzer = MapAIAnalyzer()

for item in task.items.filter(status='pending'):
    success, error = analyzer.process_scan_item(item)
    if success:
        print(f'✓ {item.folder_name}')
    else:
        print(f'✗ {item.folder_name} - {error}')
```

### 方法三：使用进程命令

```bash
# 先创建扫描任务（方法二）

# 然后使用进程命令处理
python manage.py process_scan_task SCAN-B20C33D1B21F
```

## 数据模型

### MapScanTask（扫描任务）

| 字段 | 说明 |
|------|------|
| task_id | 任务唯一ID |
| source_directory | 源目录路径 |
| status | 状态：pending/processing/completed/failed |
| total_folders | 发现的文件夹数量 |
| processed_count | 已处理数量 |
| success_count | 成功数量 |
| failed_count | 失败数量 |

### MapScanItem（扫描项）

| 字段 | 说明 |
|------|------|
| folder_name | 文件夹名称 |
| folder_path | 文件夹路径 |
| image_file | 图片文件名 |
| image_path | 图片完整路径 |
| original_file_hash | 文件MD5哈希 |
| processed_jpg_path | 处理后的JPG路径 |
| status | 状态：pending/skipped/processing/completed/failed |
| ai_confidence | AI识别置信度 |

### HistoricalMap（地图记录）

| 字段 | 说明 |
|------|------|
| title | 地图标题 |
| map_type | 地图类型（外键） |
| historical_period | 历史时期（外键） |
| description | 地图简介 |
| keywords | 关键词 |
| map_file | 地图文件 |
| thumbnail | 缩略图 |
| file_hash | 文件哈希 |
| source_folder | 来源文件夹 |

## 防重复机制

系统使用MD5文件哈希进行防重复检测：

1. 扫描时计算每张图片的哈希值
2. 查询数据库是否存在相同哈希
3. 如果存在，跳过该图片并记录
4. 如果不存在，正常处理

## 清理数据

```bash
# 使用清理脚本
python /tmp/cleanup_data.py

# 或在Django Shell中
python manage.py shell

from map_api.models import HistoricalMap
from map_api.models_scan import MapScanTask, MapScanItem

HistoricalMap.objects.all().delete()
MapScanItem.objects.all().delete()
MapScanTask.objects.all().delete()
```

## 常见问题

### Q: 为什么有些图片被跳过？

A: 可能原因：
1. 文件哈希已存在（防重复）
2. 检测为切割地图（文件名模式+尺寸一致）
3. 图片格式不支持

### Q: AI识别不准确怎么办？

A: 可以：
1. 提高压缩分辨率（修改`AI_TARGET_DIMENSION`）
2. 优化AI提示词（修改`ai_analyzer.py`中的`RECOGNITION_PROMPT`）
3. 手动编辑地图记录进行修正

### Q: 如何处理大量图片？

A: 建议：
1. 使用`--delay`参数控制API请求频率
2. 分批处理，避免一次性处理过多图片
3. 监控任务状态，及时处理失败项

## 配置文件

### API密钥配置

```bash
# 设置环境变量
export ANTHROPIC_AUTH_TOKEN='your-api-key'
```

或在Django settings中配置：
```python
# historical_map/settings.py
ANTHROPIC_API_KEY = 'your-api-key'
```

## 更新日志

### 2026年6月26日 — AI 识别模型切换到 MiniMax-M3 + 新增上传识别入库接口
- AI 识别模型从 GLM-4.6V 整体切换到 **MiniMax-M3**（Anthropic 兼容端点 `api.minimaxi.com/anthropic`，支持 4096×4096 图片输入）
- 改动文件：
  - `services/ai_analyzer.py` / `services/ai_analyzer_v2.py`：`API_BASE_URL` 默认值与 `MODEL_NAME` 切换；docstring 中 GLM-OCR 改为 AI-OCR
  - `services/word_importer.py` / `ai_chat_views.py`：同步切换模型与端点
  - `ai_views.py`：移除硬编码的智谱 API Key；`recognize_map_with_ai` 重写为委托 `MapAIAnalyzer.analyze_map_image()`
  - `models.py`：`HistoricalMap.ai_model_version` 默认值改为 `MiniMax-M3`；`AIRecognitionHistory.ai_model` help_text 更新
  - 新增迁移 `0015_switch_default_to_minimax_m3.py`
- 新增接口 `POST /api/ai/upload-recognize/`：上传图片 → AI 识别 → **直接创建 HistoricalMap 并入库**（支持单/批量，基于 file_hash 防重，AllowAny 权限）
- 部署：运行前需设置环境变量 `ANTHROPIC_BASE_URL=https://api.minimaxi.com/anthropic` 和 `ANTHROPIC_AUTH_TOKEN=<MiniMax key>`
- 已知遗留（本次未处理）：V1/V2/ai_views 三套代码漂移问题、`_apply_ai_changes` 字段覆盖不全、前端 UI 集成

### 2026年4月12日 — AI 重新识别（AI Revalidate）功能
- 新增 `AIRecognitionHistory` 模型，记录每次识别的 old/new/diff/applied_fields
- HistoricalMap 新增 `ai_last_check_at`、`ai_model_version` 字段（迁移 0014）
- 新增 4 个 API：`ai-revalidate` / `ai-apply` / `ai-history` / `ai-silent-check`
- 前端编辑页（MapEditView）新增 AI 识别卡片，支持按字段勾选应用
- AI 讲解员（AiChatPanel）接入静默校验，置信度 ≥ 0.85 自动应用
- 配套前后端单元测试：`test_ai_revalidate.py` / `aiRevalidate.spec.ts`
- 已知遗留：`_apply_ai_changes` 字段覆盖小于手动路径，待补全

### 2026年4月8日
- 修改 `ai_analyzer.py`（实际为 `ai_analyzer_v2.py`）的 `process_scan_item()` 方法
- 添加图片复制到 `media/maps/` 目录的逻辑
- HistoricalMap 添加 `status` / `error_message` / `preview_path` 字段
- 修复迁移冲突与 NOT NULL 约束问题（0007 / 0008）
- 全部 8 个 TDD 测试通过

### 2024年4月9日
- 提高AI压缩分辨率：2800px目标，1900px最小
- 提高JPG质量：95
- 优化AI提示词，强调检查角落小字标注
- 修复JSON解析中文引号问题

### 2024年4月8日
- 实现切割地图自动跳过
- 多图模式支持
- 文件哈希防重复检测
