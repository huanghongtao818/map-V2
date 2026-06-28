# 历史地图资源库系统

一个用于存储、管理和展示历史地图资源的 Web 应用系统。

## 项目简介

历史地图资源库系统（武汉舆图资源库）旨在为研究人员、学生和历史爱好者提供一个便捷的平台，用于浏览、对比和研究不同历史时期的地图资源。

### 主要功能

- 🗺️ **地图浏览** - 网格视图和列表视图展示地图资源
- 🔍 **搜索筛选** - 关键词搜索、类型筛选、历史时期筛选
- 📋 **详情查看** - 完整的地图信息展示和预览
- ⚖️ **地图对比** - 并排、叠加、滑动三种对比模式
- ⭐ **收藏评论** - 用户收藏和评论功能
- 📥 **批量导入** - JSON 批量导入、Word 解析、表单录入、AI 智能识别四种方式
- 👤 **用户中心** - 收藏管理、浏览历史、账号设置

## 技术栈

### 前端
- **Vue 3** + **TypeScript** - 现代化前端框架
- **Vite** - 快速构建工具
- **Element Plus** - UI 组件库
- **Leaflet** - 交互式地图渲染
- **Pinia** - 状态管理
- **Axios** - HTTP 客户端

### 后端
- **Django 5.1.3** - Web 框架
- **Django REST Framework** - RESTful API
- **SQLite** - 数据库
- **Pillow** - 图像处理

### 运行环境
- **Vite Dev Server** - 前端开发服务器
- **Django runserver** - 后端开发服务器

## 项目结构

```
map-V2/
├── frontend/                # Vue 前端应用
│   ├── src/
│   │   ├── components/     # Vue 组件
│   │   ├── views/         # 页面视图
│   │   ├── stores/        # Pinia 状态管理
│   │   ├── router/        # 路由配置
│   │   ├── api/           # API 接口
│   │   └── types/         # TypeScript 类型
│   └── package.json
├── backend/                # Django 后端应用
│   ├── historical_map/    # Django 项目配置
│   ├── map_api/           # 地图 API 应用
│   ├── media/             # 媒体文件
│   └── requirements.txt
├── scripts/                 # 启动/停止脚本
│   ├── dev-start.sh        # 一键启动
│   ├── dev-stop.sh         # 停止服务
│   └── dev-status.sh       # 查看状态
├── logs/                    # 运行日志
└── 用户使用说明书.md        # 详细使用说明
```

## 快速开始

### 环境要求

- Node.js >= 18
- Python >= 3.10

### 一键启动（推荐）

```bash
bash scripts/dev-start.sh   # 启动前后端
bash scripts/dev-status.sh  # 查看状态
bash scripts/dev-stop.sh    # 停止服务
```

启动完成后：
- **前端地址**: http://localhost:38341（端口可能自动递增，以脚本输出为准）
- **后端 API**: http://localhost:8001/api/
- **管理后台**: http://localhost:8001/admin/
- **日志目录**: `logs/backend.log`、`logs/frontend.log`

### 手动启动

如需分别启动前后端，可按以下步骤操作：

#### 前端

```bash
cd frontend
npm install
npm run dev
# 访问 http://localhost:38341（端口可能自动递增）
```

#### 后端

```bash
cd backend
python -m venv venv_dev
source venv_dev/bin/activate  # Linux/Mac
pip install -r requirements.txt
python manage.py migrate
python manage.py runserver 0.0.0.0:8001
# 访问 http://localhost:8001
```

## 主要端口

| 服务 | 端口 | 说明 |
|------|------|------|
| Vite Dev Server | 38341 | 前端开发服务器（自动递增） |
| Django | 8001 | 后端 API 服务器 |

## 文档

- [用户使用说明书](用户使用说明书.md) - 完整的功能使用指南
- [地图批量导入流程](Progress.md) - AI识别批量导入地图的完整指南
- [前端服务管理](README_FRONTEND.md) - 前端服务启动说明
- [路径规范](PATH_STANDARD.md) - 项目路径规范

## 开发说明

### 前端开发

```bash
# 类型检查
npm run type-check

# 代码检查
npm run lint

# 代码格式化
npm run format

# 构建生产版本
npm run build
```

### 后端开发

```bash
# 创建迁移
python manage.py makemigrations

# 执行迁移
python manage.py migrate

# 创建管理员
python manage.py createsuperuser

# 收集静态文件
python manage.py collectstatic
```

### 地图导入

系统提供 4 种导入方式，按使用场景分类：

#### 方式一：单图上传（含地图文件）

通过首页上传对话框，上传图片文件并填写元数据，**适合少量逐张添加**。

```
首页 → 点击"上传地图"按钮 → 选择图片文件 → 填写表单 → 提交
```

- 上传实际图片文件，自动生成缩略图
- API：`POST /api/maps/`（FormData）

#### 方式二：批量元数据录入（前端页面，需登录）

通过导航栏 **"批量录入"** 页面，支持 3 种子方式，**适合批量添加地图元数据**。

| 子方式 | 操作 | 说明 |
|--------|------|------|
| JSON 导入 | 上传 JSON 文件 | 下载模板 → 填写 → 上传导入 |
| Word 解析 | 粘贴 Word 文本 | 自动识别标题、年代、制图者等信息 |
| 表单录入 | 手动填写表单 | 支持添加多个表单同时提交 |

> **注意**：批量录入只写入元数据（标题、年代、分类等），**不上传地图图片文件**。导入后图片文件显示为"待上传"，需后续补充。

**JSON 模板格式**：

```json
[
  {
    "title": "地图标题（必填）",
    "description": "地图描述",
    "historical_period": "清代",
    "geographic_regions": ["北京", "全国"],
    "map_type": "行政区划图",
    "cartographer": "制图者",
    "language": "中文",
    "scale": "1:50000",
    "keywords": "关键词1，关键词2"
  }
]
```

**Word 文本格式**（用空行分隔不同地图）：

```
大清万年一统地理全图
清代康熙年间绘制的全国地图
年代：1708年
制图者：黄宗羲
类型：行政区划图
区域：全国、京城、各省
比例尺：1:3000000

北京城图
明清北京城市布局图
年代：1630年
制图者：徐霞客
类型：城市图
区域：北京、京城
比例尺：1:50000
```

#### 方式三：AI 识别中心（前端页面，需登录）

通过导航栏 **"AI识别中心"** 页面，扫描服务器端的地图目录，**自动识别图片内容并创建完整记录**。

```
AI识别中心 → 输入服务器目录路径 → 验证 → 创建扫描任务
  → 自动扫描目录 → AI逐个识别 → 自动创建地图记录（含图片文件）
```

- 自动发现目录下的图片文件
- AI 自动识别标题、年代、分类等元数据
- 自动生成缩略图
- 防重复检测（MD5 哈希）
- 支持暂停/继续/重试

#### 方式四：后端命令行

适合服务器端批量操作，无需浏览器。

```bash
cd backend
source venv_dev/bin/activate

# AI 扫描识别（推荐，扫描目录 + AI 自动识别 + 入库）
python manage.py batch_scan_maps '/path/to/map/folder' --auto-start

# 扫描父级目录可批量处理所有子文件夹
python manage.py batch_scan_maps '/path/to/collection' --auto-start --delay 2

# JSON 文件导入（仅元数据，不含图片文件）
python manage.py import_maps --json_file data.json

# Word 内容导入（仅元数据，不含图片文件）
python manage.py import_maps --word_content "粘贴的Word内容"

# 后台持续处理扫描任务
python manage.py process_scan_task --all

# 批量上传图片（元数据导入后补充图片）
python manage.py batch_upload_images --image_dir /path/to/images

# 批量生成缩略图
python manage.py generate_thumbnails
```

**命令行 AI 扫描说明**：

- `batch_scan_maps` 会递归扫描目录，自动发现图片文件和 Word 文档（.docx）
- **Word 文档优先**：如果文件夹中有 `.docx` 文件，以文档的标题和描述为准，AI 只做分类（类型、时期、区域）
- **AI 自动识别**：没有 Word 文档时，AI 识别提取标题、年代、分类、地理区域等元数据
- **就地更新**：已有记录（基于 MD5 哈希匹配）会被更新覆盖，不会跳过也不会删除，保留 ID 和关联数据
- 自动保存图片文件和生成缩略图
- `--delay` 控制每次 AI 请求间隔（默认 3 秒），避免触发 API 频率限制
- `--auto-start` 创建任务后自动开始识别，无需手动触发

#### 四种方式对比

| 维度 | 单图上传 | 批量录入 | AI识别中心 | 命令行 |
|------|:---:|:---:|:---:|:---:|
| 上传地图文件 | ✅ | ❌ | ✅ | ✅ |
| 自动生成缩略图 | ✅ | ❌ | ✅ | ✅ |
| AI 自动识别 | ❌ | ❌ | ✅ | ✅ |
| 防重复检测 | ❌ | ❌ | ✅ | ✅ |
| 适合批量 | ❌ | ✅ | ✅ | ✅ |
| 需要登录 | ✅ | ✅ | ✅ | ❌ |
| 典型场景 | 添加单张地图 | 批量补充元数据 | 批量扫描图片目录 | 服务器端运维 |

**详细文档**：参见 [地图批量导入流程](Progress.md)

## License

MIT
