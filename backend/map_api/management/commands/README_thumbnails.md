# 地图缩略图生成命令使用说明

## 命令位置
`map_api/management/commands/generate_thumbnails.py`

## 功能说明
批量为历史地图生成缩略图，支持：
- 批量生成所有缺少缩略图的地图
- 单个地图测试生成
- 预览模式（dry-run）
- 强制重新生成已存在的缩略图
- 进度显示和错误处理

## 使用方法

### 1. 预览模式（推荐先运行）
```bash
python manage.py generate_thumbnails --dry-run
```
查看将要处理哪些记录，不实际生成文件。

### 2. 测试单个记录
```bash
python manage.py generate_thumbnails --map-id 4
```
为ID为4的地图生成缩略图。

### 3. 批量生成所有缺少缩略图的记录
```bash
python manage.py generate_thumbnails
```
自动处理所有有 `map_file` 但没有 `thumbnail` 的记录。

### 4. 强制重新生成
```bash
python manage.py generate_thumbnails --force
```
重新生成所有缩略图，即使已存在也会覆盖。

### 5. 自定义参数
```bash
python manage.py generate_thumbnails --width 400 --quality 90
```
- `--width`: 缩略图宽度（默认300px）
- `--quality`: JPEG质量1-100（默认85）

## 技术细节

### 缩略图规格
- **宽度**: 300px（可自定义）
- **高度**: 根据原始图片宽高比自动计算
- **格式**: JPEG
- **质量**: 85（可自定义）
- **重采样算法**: LANCZOS（高质量）

### 文件命名规则
- 格式：`{id}_thumb.jpg`
- 例如：`4_thumb.jpg`, `5_thumb.jpg`
- 存储位置：`backend/media/thumbnails/`

### 路径处理
命令会自动处理 `map_file` 字段的两种格式：
1. 带 `maps/` 前缀：`maps/01武汉历史地图编年序列2024.7.29/.../xxx.jpg`
2. 不带前缀：`01武汉历史地图编年序列2024.7.29/.../xxx.jpg`

### 支持的图片格式
- JPEG (.jpg, .jpeg)
- PNG (.png)
- TIFF (.tif, .tiff)
- GIF (.gif)
- BMP (.bmp)
- WebP (.webp)

### 错误处理
- 文件不存在：记录错误，跳过
- 非图片文件：跳过，记录警告
- 图片损坏：记录错误，跳过
- 所有错误都会在最终统计中显示

## 前端显示逻辑

前端 `MapCard.vue` 组件的图片显示优先级：
1. 后端API返回的 `thumbnail_url`（如果数据库中有 `thumbnail` 字段）
2. 约定路径：`/media/thumbnails/{id}_thumb.jpg`
3. 兜底到原图：`map_file_url`

## 数据库更新

命令会自动：
1. 生成缩略图文件到 `media/thumbnails/` 目录
2. 更新数据库 `map_api_historicalmap` 表的 `thumbnail` 字段
3. 前端通过API获取 `thumbnail_url` 字段显示缩略图

## 示例输出

```
开始生成缩略图...
找到 184 条需要生成缩略图的记录

[1/184] 处理 ID=4: 九域守令图
  ✓ 成功生成缩略图

[2/184] 处理 ID=5: 华夷图
  ✓ 成功生成缩略图

...

============================================================
处理完成！
  成功: 180 条
  失败: 2 条
  跳过: 2 条
  总计: 184 条
============================================================
```

## 注意事项

1. 确保 `Pillow` 库已安装（`requirements.txt` 中已包含）
2. 确保有足够的磁盘空间存储缩略图
3. 大量图片生成可能需要较长时间，建议在服务器空闲时运行
4. 建议先使用 `--dry-run` 预览要处理的数据

