# 武汉历史地图集入库方案 v1.1

> 范围：`/mnt/part2/map-V2/武汉历史地图集2024.10.18/`
> 数据画像：209 GB / 6,673 张图片 / 70 顶层文件夹（含 `01编年序列` 子目录 277 项）/ 44 个 Word 元数据
> 目标：每张地图**只入库一次**，切片型地图**先拼合后入库**，元数据准确
>
> v1.1 变更：重排任务顺序（去重→TIF→JPG‖拼合→AI），TIF→JPG 与拼合并行，新增每任务测试方案与并行编排

---

## 0. 任务依赖与执行顺序

### 0.1 四个核心任务的真实依赖

| 任务 | 输入 | 输出 | 依赖 | 阻塞 |
|---|---|---|---|---|
| ① 去重审计 | 原始文件 | canonical 清单 + 重复清单 + 切片清单 | 无 | 全部下游 |
| ② TIF→JPG 转换 | canonical TIF 文件 | HD JPG | ① 去重 | AI、入库 |
| ③ 切片拼合 | canonical 切片文件夹（多为 JPG）| 单张拼合 JPG | ① 去重 | A 类的 AI |
| ④ AI 识别 | 每图一张代表 JPG | 元数据 | ②+③ | 入库 |

### 0.2 关键洞察：② 与 ③ 可并行

- **TIF→JPG 主要服务 B/C 类**（单图 TIF，如 1883.tif 405MB）
- **切片拼合主要服务 A 类**（切片几乎全是 JPG：IMG_xxx.JPG、CM1Uxxx.JPG）
- 两者作用在**不相交的文件夹集合**上，无资源竞争，可并行执行

### 0.3 依赖图

```
                    ① 去重审计 (gate, ~20min)
                         │
          ┌──────────────┴──────────────┐
          ▼                             ▼
   ② TIF→JPG (B/C类, 快)        ③ 切片拼合 (A类, 慢·高风险)
   ~30min, 低风险                 3-5h, 失败率20-30%
          │                             │
          ▼                             ▼
   ④a AI识别(B/C类)              ④b AI识别(A类拼合图)
   可先启动，不等③                等③逐个完成
          │                             │
          └──────────────┬──────────────┘
                         ▼
                    入库 + 验收
```

### 0.4 为什么这个顺序

1. **去重必须最先**：编年序列 132GB 中大量是顶层副本（已 MD5 验证）。不先去重 = 拼合/AI 工作量翻倍 + 入库重复记录。成本低（只读 MD5）、风险低、收益最大。

2. **TIF→JPG 排第二但与拼合并行**：转换器已存在（`MapImageProcessor._convert_to_hd_jpg`），只需硬化大文件处理。它不是拼合的前置（拼合的输入是 JPG 切片），所以不必串行等待。

3. **切片拼合同步启动（长 pole）**：耗时最长（3-5h）、风险最高（手绘地图边缘特征少）。越早启动越能尽早暴露失败、留出人工兜底时间。不等 TIF→JPG。

4. **AI 识别最后**：依赖每张地图的"代表图"就绪。B/C 类的代表图由 TIF→JPG 产出，A 类由拼合产出。AI 可分批启动——B/C 类图就绪即可先跑，不等拼合全部完成。

---

## 1. 去重策略（任务①，D 类处理）

### 1.1 已验证的重复关系

```
1933汉口市全图3/IMG_8181.JPG  md5 = 31747dd5...
01.../1933汉口市全图3/IMG_8181.JPG  md5 = 31747dd5...  ✓ 字节级一致
```

`01武汉历史地图编年序列2024.7.29/` 与顶层多个文件夹内容完全相同，**编年序列是顶层的编年索引副本**。

### 1.2 去重规则

采用 **"MD5 主键 + 路径优先级"** 双重策略：

| 优先级 | 扫描源 | 说明 |
|---|---|---|
| P0（最高）| `01武汉历史地图编年序列2024.7.29/` | 277 个子文件夹，按年代编排，元数据最完整 |
| P1 | 顶层非编年文件夹 | `新编武汉历史地图集/`、`胡晋鄂发来图片/`、`田联申提供地图/`、`武漢博物館/` 等独有来源 |
| P2（最低）| 顶层与编年序列重复的文件夹 | 跳过 |

### 1.3 审计命令 `scan_dup_audit`

新增 `backend/map_api/management/commands/scan_dup_audit.py`，**只读不写库**：

1. 递归遍历所有图片文件（jpg/jpeg/png/tif/tiff/bmp），计算 MD5（按原始字节流）
2. 对每个 MD5 记录所有出现路径
3. 按"先编年序列后顶层"的路径优先级排序，首个标记 `canonical`，其余 `duplicate`
4. 同时用 3.1 规则识别 A 类切片文件夹
5. 输出四份 CSV 到 `logs/dup_audit/`：
   - `canonical.csv` — 唯一图片清单
   - `duplicates.csv` — 重复清单（带对应 canonical 路径）
   - `tile_folders.csv` — 疑似切片文件夹清单（带图片数、平均尺寸）
   - `summary.json` — 统计汇总（各类数量、总大小）

### 1.4 入库时去重

`ScanItem.original_file_hash` 字段已存在，入库前查询：
- 命中 → 标记 `status='duplicate'`，写入 `duplicate_of_id`，**不创建新 HistoricalMap**
- 未命中 → 正常入库

切片文件夹去重：拼合后的整图单独计算 MD5。

---

## 2. TIF → JPG 转换（任务②）

### 2.1 现状

`map_api/services/map_image_processor.py` 已实现：
- `process_for_storage(image_path, output_filename)` — 自动识别 TIF/PNG/BMP/WEBP 并转 HD JPG
- `_convert_to_hd_jpg()` — PIL 转，RGB 模式，JPEG 质量 95
- `compress_for_ai()` — 长边压缩到 1568px 供 AI 调用

**TIF 占 1512 张，是最大的格式迁移工作，但工具已存在，只需硬化。**

### 2.2 转换规则

| 场景 | 处理 | 产物 |
|---|---|---|
| 单张 TIF（如 1883.tif 405MB）| `process_for_storage` 转换 | HD JPG（长边≤8000px）+ 缩略图 |
| 切片 TIF（罕见）| 交给拼合器，拼合产物即 JPG | 不保留中间 TIF |
| 巨幅 TIF（>100MB）| 先 `Image.draft()` 降采样到长边 16000px 再转 | 避免内存溢出 |
| CMYK/16-bit TIF | `img.convert('RGB')` 前先检测模式 | 颜色空间正确转换 |

### 2.3 存储布局

```
backend/media/maps/
├── {map_id}_hd.jpg          # 高清主图（来自转换或拼合）
├── {map_id}_thumb.jpg       # 300px 缩略图
└── {map_id}_source_path.txt # 记录原始 TIF 路径，便于回溯
```

**原始 TIF 不删除、不移动**，仅在 DB 记录 `source_image_path`。

### 2.4 硬化点（相对现有代码的增量）

1. `Image.MAX_IMAGE_PIXELS = None` 解除大图限制（防 DecompressionBombWarning）
2. 巨幅 TIF 用 `Image.open()` 后先 `img.draft('RGB', (16000, 16000))` 降采样
3. 转换失败记入 `failed_conversions.csv`，不阻塞批次
4. 转换是 CPU 密集，用 `multiprocessing.Pool` 并行（4 worker）

---

## 3. 切片合并（任务③，核心新增）

### 3.1 切片识别规则（分类器 A）

文件夹满足**全部**条件判定为 A 类：

1. 图片数量 ≥ 8
2. 同尺寸比例 ≥ 80%（读前 5 张 + 最后 1 张尺寸比对）
3. 文件名匹配连续编号模式之一：`IMG_\d+`、`CM1U\d+`、纯数字序号、`tile_\d+_\d+`
4. 文件夹名不含 "图册/图集/合集" 等多图集合关键词

**已确认的 A 类文件夹**（来自遍历，由任务①审计最终确认）：

| 文件夹 | 切片数 | 主图尺寸 | 类型 |
|---|---|---|---|
| `1933汉口市全图3/` | 164 | 5616×3744 | 规则分幅 |
| `1925江汉堤防志道光江汉记程40/` | 328 | - | 规则分幅 |
| `1946最新汉口市街道详图（市档）1/1946汉口市街详图/` | 93 | - | 规则分幅 |
| `1933工赈汇刊8/` | 81 | - | 规则分幅 |
| `1935湖口宜昌间兵要地志34/` | 246 | - | 规则分幅 |
| `1901湖北分府分县详图分幅176/` | 178 | - | 规则分幅 |
| `1911武漢戰事現勢详圖2/` | 147 | - | 鸟瞰图分幅 |
| `1931汉口街市水灾区域图（备用）1/` | 192 | - | 规则分幅 |
| `1931湖北省县水灾区域图7/` | 191 | - | 规则分幅 |
| `1909日制汉口全图素材1/` | 141 | - | 规则分幅 |

预估 A 类共 **15-20 个文件夹，约 4000-4500 张切片**。

### 3.2 拼合策略（三级降级）

新增 `backend/map_api/services/tile_stitcher.py`，提供 `TileStitcher.stitch(folder_path, output_path)` 方法，按以下顺序尝试，**任一成功即返回**：

#### 策略 1：有序网格拼接（首选，最快）

适用于规则分幅扫描（按行/列排列的连续编号照片）。

```python
# 算法
1. 按文件名编号排序得到 image_list
2. 推断行列数：
   - 若文件名含坐标 (tile_r_c) → 直接解析
   - 否则用相邻图边缘 SIFT 匹配点数推断列数：
     for cols in candidate_range(2..20):
       对每行相邻图计算右边缘/左边缘匹配点数
       取平均匹配点最高的 cols 作为列数
3. 按网格 cv2.vconcat([cv2.hconcat(row_imgs) for row in rows])
4. 输出长边 ≤ 20000px 的 JPG（超限按比例 downsample）
```

- 工具：OpenCV `cv2.detail` + SIFT
- 预估耗时：每个文件夹 30 秒 - 3 分钟
- 成功率预估：60-70%

#### 策略 2：OpenCV Stitcher 自动拼接（兜底）

策略 1 失败时启用：

```python
stitcher = cv2.Stitcher_create(cv2.Stitcher_SCANS)  # SCANS 模式适合扫描件
status, pano = stitcher.stitch([img1, img2, ...])
```

- `SCANS` 模式假设图片平面排列，比 `PANORAMA` 更适合地图分幅
- 内存控制：每次最多喂 30 张图，分批拼合后再二次拼接
- 预估耗时：每个文件夹 5-15 分钟
- 成功率预估：50-60%

#### 策略 3：人工兜底（最终降级）

策略 1、2 都失败时：

- `ScanItem.status = 'stitch_failed'`
- 切片目录路径写入 `tile_folders_failed.csv`
- 入库流程继续，**不阻塞**其他文件夹
- 提供 `python manage.py retry_stitch <folder>` 与 `manual_stitch <folder> --rows R --cols C`

### 3.3 拼合产物与记录

拼合成功后：

```python
output_path = f'/backend/media/maps/stitched/{folder_name}_stitched.jpg'
# 长边限制 20000px，JPEG quality=85，文件大小目标 < 50MB

HistoricalMap.source_type = 'tile_stitched'
HistoricalMap.source_tiles_dir = folder_path
HistoricalMap.tile_count = len(image_list)
HistoricalMap.stitch_method = 'grid' | 'opencv' | 'manual'
HistoricalMap.image_file = output_path
```

### 3.4 拼合质量校验

拼合完成后做两项自动检查：

1. **尺寸合理性**：拼合图面积应为 `单图面积 × 切片数 × 0.7~0.95`（扣除重叠）
   - 落在区间外 → 标记 `stitch_suspicious`，仍入库但需人工复核
2. **黑边检测**：拼合图边缘黑像素比例 > 30% → 标记 `stitch_suspicious`

---

## 4. AI 识别策略（任务④）

### 4.1 现状

`map_api/services/ai_analyzer.py` 已实现：
- 模型：MiniMax-M3 或 智谱 glm-4.7（Anthropic 兼容接口）
- OCR 预处理：glm-ocr 提取图中文字，增强识别准确率
- 接口：`analyze_map_image(image_path, folder_name) → (parsed_data, confidence, error)`

### 4.2 调用规则

| 场景 | 调用对象 | 说明 |
|---|---|---|
| B 单图 / C 多图 | 原图压缩版 | `compress_for_ai()` 压到 1568px 后调用 |
| A 切片拼合后 | 拼合图 | **必须拼合后再调 AI**，避免对几百张碎片逐张调 |
| 有 .docx 文件 | **不调 AI 取标题** | 走 `WordMapImporter`，AI 仅识别分类 |

### 4.3 Word 优先原则

```
if folder 有 .docx:
    title, description = WordMapImporter.read_word_doc(docx_path)
    # AI 仅识别 map_type / historical_period / geographic_regions
    ai_data = analyzer.analyze_map_image_for_classification_only(image_path)
else:
    ai_data = analyzer.analyze_map_image(image_path, folder_name)
    title = ai_data['title'] or 从文件夹名解析
```

### 4.4 文件夹名解析规则（兜底标题）

无 Word 且 AI 失败时，从文件夹名提取结构化标题：

```python
import re
m = re.match(r'^(\d{4})\s*(.+?)(\d*)$', folder_name)
year, title, _ = m.groups()
title = re.sub(r'[（(][^)）]*[)）]', '', title).strip()
# "1933汉口市全图3" → title="汉口市全图", year=1933
# "1735武昌（法）1" → title="武昌", year=1735
```

### 4.5 AI 成本控制

- 全量预估约 **330 次 API 调用**（编年序列 277 + 顶层独有约 50）
- `--delay 2` 秒间隔，总耗时约 11 分钟
- AI 失败标记 `status='ai_failed'`，用 `process_scan_task --retry` 重试
- OCR 仅在 AI 置信度 < 0.7 时启用二次增强（OCR 比 main 调用贵）

---

## 5. 四类分流分类器

### 5.1 分类决策树

```
对每个叶子文件夹 folder:
  images = [图片文件]
  docx   = [.docx 或 .doc]

  # 1. 重复检查（基于 MD5 集合签名，抽样前5张）
  folder_md5_set = {md5(f) for f in images[:5]}
  if folder_md5_set ⊂ 已入库 MD5 集合:
      → D 类（跳过）

  # 2. 切片检查（见 3.1）
  elif len(images) >= 8 and 同尺寸率≥80% and 文件名连续编号:
      → A 类（拼合后入库 1 条）

  # 3. 多图独立检查
  elif len(images) >= 3 and (
       文件夹名含"图册/图集/合集/供图/提供" or
       图片尺寸差异大（标准差/均值 > 0.3）or
       文件名无连续编号
  ):
      → C 类（每图入库 1 条，标题用"文件夹名-序号"）

  # 4. 兜底
  else:
      → B 类（选主图入库 1 条）
```

### 5.2 各类处理管线

| 类别 | 入库条数 | 主图来源 | 元数据来源 | AI 调用 | 涉及任务 |
|---|---|---|---|---|---|
| A 切片 | 1 | 拼合图 | Word 优先 / AI | 拼合图调 1 次 | ①③④ |
| B 单图 | 1 | 选主图（TIF 需②转换）| Word 优先 / AI | 主图调 1 次 | ①②④ |
| C 多图独立 | N | 每张原图（TIF 需②）| Word 共享 / AI 分别调 | 每图调 1 次 | ①②④ |
| D 重复 | 0 | - | - | 不调 | ① |

---

## 6. 数据库字段调整

### 6.1 HistoricalMap 新增字段

```python
source_type = models.CharField('来源类型', max_length=20,
    choices=[('single', '单图'), ('tile_stitched', '切片拼合'), ('multi_independent', '多图独立')],
    default='single')
source_tiles_dir = models.CharField('原切片目录', max_length=500, blank=True)
tile_count = models.IntegerField('切片数', null=True, blank=True)
stitch_method = models.CharField('拼合方法', max_length=20, blank=True)
source_image_path = models.CharField('原始图片路径', max_length=500, blank=True)
original_file_hash = models.CharField('原始文件MD5', max_length=32, blank=True, db_index=True)
```

### 6.2 MapScanItem 新增字段

```python
category = models.CharField('分类', max_length=1,
    choices=[('A', '切片'), ('B', '单图'), ('C', '多图独立'), ('D', '重复')], default='B')
stitch_status = models.CharField('拼合状态', max_length=20, blank=True, default='')
stitched_image_path = models.CharField('拼合图路径', max_length=500, blank=True)
duplicate_of = models.ForeignKey('self', null=True, blank=True, on_delete=models.SET_NULL)
```

迁移：`python manage.py makemigrations map_api && python manage.py migrate`

---

## 7. 并行执行编排

### 7.1 时间线（关键路径）

```
T0 ──────────────────────────────────────────────────►
│
│ ①去重审计 (20min)
│   T0────────T1
│                │
│                ├─② TIF→JPG (30min)        T1────T2
│                │   (B/C类, 4 worker并行)
│                │                          │
│                │                          ├─④a AI(B/C) T2────T3
│                │                          │  (~11min)
│                │
│                ├─③ 切片拼合 (3-5h, 长pole) T1─────────T4
│                │   (A类, 逐个, 可中断)
│                │                                     │
│                │                                     ├─④b AI(A拼合图) T4────T5
│                │                                     │  (随拼合完成滚动)
│                │
│                └─人工兜底(③失败) T4────T6
│
│  关键路径: T0→T1→T4→T5  (约 4-6 小时)
│  ②④a 在 ③ 期间并行完成，不延长关键路径
```

### 7.2 命令清单

```bash
cd /mnt/part2/map-V2/backend
source venv_dev/bin/activate

# ── T0: 任务① 去重审计（只读，约 20 分钟）────────────
python manage.py scan_dup_audit '/mnt/part2/map-V2/武汉历史地图集2024.10.18'
# 产出: logs/dup_audit/{canonical,duplicates,tile_folders}.csv + summary.json

# ── T1: 模型迁移 ────────────────────────────────────
python manage.py makemigrations map_api && python manage.py migrate

# ── T1 并行启动 ② 和 ③ ─────────────────────────────
# 终端 A: 任务② TIF→JPG（B/C 类，快）
python manage.py convert_tif_batch \
    --audit-csv logs/dup_audit/canonical.csv \
    --workers 4

# 终端 B: 任务③ 切片拼合（A 类，慢，长 pole）
python manage.py batch_scan_maps \
    '/mnt/part2/map-V2/武汉历史地图集2024.10.18/01武汉历史地图编年序列2024.7.29' \
    --auto-start --delay 2 --strategy classify-and-stitch

# ── T2/T4: 任务④ AI 识别（滚动启动）─────────────────
# ②完成后立即对 B/C 类跑 AI，不等 ③
python manage.py process_scan_task --category B,C --retry-ai

# ③每完成一个文件夹，自动触发该文件夹的 AI
# （batch_scan_maps 内置，无需单独命令）

# ── T4: 顶层独有文件夹入库 ──────────────────────────
python manage.py batch_scan_maps \
    '/mnt/part2/map-V2/武汉历史地图集2024.10.18' \
    --include "新编武汉历史地图集,胡晋鄂发来图片,田联申提供地图,武漢博物館,武汉城市地图,湖北武汉高清历史地图A,市圖文件170911掃描,工赈汇刊插图,彭偉供圖5张,袁厚翔供圖十二幅,张钰2019年總計36幅,夏口县志（清乡图）,汉阳东成垸说明书及附图" \
    --auto-start --delay 2

# ── T4→T6: 拼合失败人工兜底 ─────────────────────────
python manage.py retry_stitch --all
python manage.py manual_stitch <folder> --rows R --cols C  # 按需

# ── 验收 ────────────────────────────────────────────
python manage.py generate_thumbnails   # 补缺缩略图
python manage.py ingestion_report      # 导出验收报告
```

### 7.3 进度监控

`monitor_ingestion.py` 实时输出：

```
[进度] 总数 330 | 成功 215 | 失败 8 | 拼合中 1 | 重复 12 | 待处理 94
[当前] 1933汉口市全图3 → 拼合中 (策略1 grid, 已处理 87/164)
[失败] 1911武漢戰事現勢详圖2 → stitch_failed (策略2 OpenCV 失败)
```

日志写入 `logs/ingestion_YYYYMMDD.log`。

---

## 8. 失败兜底

| 等级 | 场景 | 处理 |
|---|---|---|
| 可恢复 | AI 超时/限流 | 自动重试 3 次，仍失败标记 `ai_failed` |
| 可恢复 | TIF 转换内存溢出 | 分块 `draft()` 重试，仍失败标记 `convert_failed` |
| 需人工 | 切片拼合失败 | 标记 `stitch_failed`，写入待处理清单 |
| 需人工 | 拼合质量可疑 | 标记 `stitch_suspicious`，入库但需复核 |
| 数据问题 | 文件夹无图片 | 跳过，记录到 `empty_folders.csv` |

---

## 9. 测试方案（每任务必跑）

### 9.1 任务① 去重审计 — 测试

| 测试 | 方法 | 通过标准 |
|---|---|---|
| T1.1 MD5 正确性 | 对 1 个已知文件算 MD5，与 `md5sum` 比对 | 一致 |
| T1.2 已知重复对 | 跑 `1933汉口市全图3` 顶层 + 编年序列两个副本 | `duplicates.csv` 含该对，canonical 路径在编年序列 |
| T1.3 唯一文件夹 | 跑 `胡晋鄂发来图片/`（顶层独有） | 全部进 `canonical.csv`，duplicates 为空 |
| T1.4 大 TIF 不崩 | 跑含 1883.tif(405MB) 的目录 | 无 OOM，MD5 正确，耗时 < 30s/文件 |
| T1.5 切片识别 | 跑 `1933汉口市全图3/` | 进 `tile_folders.csv`，切片数=164 |
| T1.6 全量压力 | 跑全 209GB | 完成无崩，耗时 < 30min，输出 4 份 CSV |
| T1.7 边界 | 空文件夹、权限拒绝、非图片文件 | 跳过且记日志，不崩 |

### 9.2 任务② TIF→JPG — 测试

| 测试 | 方法 | 通过标准 |
|---|---|---|
| T2.1 小 TIF 转换 | 转一张 5MB TIF | 输出 JPG 有效，尺寸合理，quality=95 |
| T2.2 巨幅压测 | 转 1883.tif(405MB) | 无 OOM，输出长边≤8000px，文件<50MB，<60s |
| T2.3 CMYK 色彩 | 找一张 CMYK TIF（用 PIL 检测） | `convert('RGB')` 正确，颜色不失真 |
| T2.4 16-bit TIF | 找一张 16-bit TIF | 降为 8-bit RGB，无异常 |
| T2.5 批量并行 | 转 50 张混合 TIF，`--workers 4` | 全成功，耗时 < 单张×15/4 |
| T2.6 确定性 | 同一张 TIF 转两次 | 输出 JPG 的 MD5 一致 |
| T2.7 损坏兜底 | 喂一张损坏 TIF | 记入 `failed_conversions.csv`，不阻塞批次 |
| T2.8 缩略图 | 转换后生成缩略图 | 300px 宽，JPEG valid |

### 9.3 任务③ 切片拼合 — 测试

| 测试 | 方法 | 通过标准 |
|---|---|---|
| T3.1 网格-合成验证 | 用 1 张图切成 3×3 共 9 块，喂给策略 1 | 拼回的图与原图 PSNR > 30dB |
| T3.2 网格-真实规则分幅 | 跑 `1933汉口市全图3/`(164张) | 策略 1 成功，<5min，面积校验通过 |
| T3.3 网格-大文件夹 | 跑 `1925江汉堤防志.../`(328张) | 成功，<15min，内存<4GB |
| T3.4 OpenCV 兜底 | 故意打乱文件名顺序，让策略1失败 | 策略 2 接管并成功 |
| T3.5 拼合失败降级 | 喂 10 张完全不相关图片 | 策略1+2均失败，标记 `stitch_failed`，不崩 |
| T3.6 质量校验-黑边 | 人为拼合错位 | 标记 `stitch_suspicious` |
| T3.7 质量校验-面积 | 拼合图面积 vs 单图×数量×0.7~0.95 | 落在区间内 |
| T3.8 确定性 | 同文件夹拼两次 | 输出 MD5 一致 |
| T3.9 输出尺寸 | 拼合 164 张 5616×3744 | 长边 ≤ 20000px，文件 < 50MB |
| T3.10 手动兜底 | `manual_stitch --rows 10 --cols 17` | 按指定网格拼合成功 |

### 9.4 任务④ AI 识别 — 测试

| 测试 | 方法 | 通过标准 |
|---|---|---|
| T4.1 Mock 解析 | 喂固定 JSON 响应 | 字段解析正确，置信度计算正确 |
| T4.2 Word 优先 | 文件夹含 .docx | AI **不**被调用取标题（仅分类），title=Word首段 |
| T4.3 纯 AI | 无 .docx 的 B 类 | AI 调用成功，返回 title/year/type |
| T4.4 低置信触发 OCR | AI 返回 confidence=0.5 | 启用二次 OCR 增强 |
| T4.5 文件夹名兜底 | AI 失败 + 无 Word | title 从文件夹名解析（如"1933汉口市全图3"→"汉口市全图"）|
| T4.6 拼合图识别 | 喂 A 类拼合后的 JPG | AI 调用成功，识别整张地图 |
| T4.7 限流重试 | 模拟 API 429 | 自动重试 3 次，仍失败标记 `ai_failed` |
| T4.8 延迟遵守 | `--delay 2` | 相邻调用间隔 ≥ 2s |
| T4.9 成本统计 | 跑 10 张 | API 调用计数 = 预期，无重复调用 |

### 9.5 端到端集成测试

| 测试 | 方法 | 通过标准 |
|---|---|---|
| T5.1 四类各一 | 选 4 个代表文件夹（A/B/C/D 各 1）跑全流程 | A→1条拼合记录, B→1条单图, C→N条, D→0条 |
| T5.2 全库无重复 | 跑完后 SQL 查 MD5 重复 | `HAVING COUNT(*)>1` 结果为空 |
| T5.3 计数对账 | 总入库数 vs `canonical.csv` 行数 | 误差 ≤ 5%（容差为拼合失败） |
| T5.4 缩略图齐全 | 查无缩略图的记录 | 0 条 |
| T5.5 原文件未动 | 抽查 3 个 TIF 路径 | 原文件存在、未修改、未移动 |

---

## 10. 验收清单

入库完成后导出报告，确认：

- [ ] 总入库数 ≈ 330 条（编年序列 277 + 顶层独有约 50）
- [ ] D 类重复数 > 0（验证去重生效）
- [ ] A 类拼合成功率 ≥ 70%
- [ ] 拼合失败的文件夹清单已导出
- [ ] 每条记录有：标题、年代、来源路径、原始 MD5、缩略图
- [ ] TIF 原文件未删除未移动
- [ ] 全库无 MD5 重复的 HistoricalMap 记录

验收 SQL：
```sql
SELECT COUNT(*) FROM map_api_historicalmap;
SELECT source_type, COUNT(*) FROM map_api_historicalmap GROUP BY source_type;
SELECT original_file_hash, COUNT(*) FROM map_api_historicalmap
  WHERE original_file_hash != '' GROUP BY original_file_hash HAVING COUNT(*) > 1;  -- 应为空
```

---

## 11. 实施里程碑（按依赖排序）

| 里程碑 | 内容 | 依赖 | 测试 |
|---|---|---|---|
| **M1** | `scan_dup_audit` 命令 + 跑全量审计 | 无 | T1.1-T1.7 |
| **M2** | 模型字段迁移 + 分类器 | M1 | （单元测试） |
| **M3** | TIF→JPG 硬化（大文件、并行） | M2 | T2.1-T2.8 |
| **M4** | `tile_stitcher.py` 三级策略 | M2 | T3.1-T3.10 |
| **M5** | `batch_scan_maps` 集成分类分流 + AI | M3, M4 | T4.1-T4.9 |
| **M6** | 端到端 4 类代表样本验证 | M5 | T5.1-T5.5 |
| **M7** | 编年序列全量入库 | M6 | （生产运行） |
| **M8** | 顶层独有文件夹入库 | M7 | （生产运行） |
| **M9** | 拼合失败人工兜底 + 验收报告 | M8 | 验收清单 |

**关键路径**：M1 → M2 → M4 → M5 → M6 → M7（拼合器是长 pole，M3 与 M4 可并行开发）。

**建议起点**：M1 审计脚本。跑完拿到四份 CSV 后，切片清单和重复关系就确定了，后续拼合器和分类器才有准确输入。
