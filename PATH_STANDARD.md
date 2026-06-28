# 历史地图项目 - 路径规范文档

## 1. 总则

本项目采用统一的路径规范，确保从文件系统、数据库存储、API返回、前端访问的完整链路一致。

## 2. 文件系统存储规范

### 2.1 目录结构

```
backend/media/
├── maps/              # 地图原图文件目录
│   └── [年份或分类]/  # 按年份或分类组织的子目录
│       └── [文件名].jpg/tif/png
├── thumbnails/        # 缩略图文件目录
│   └── [ID]_thumb.jpg
└── [其他媒体文件]/
```

### 2.2 存储路径规则

- **地图原图**：`backend/media/maps/[子目录层级]/[文件名]`
  - 文件系统实际路径：`backend/media/maps/01武汉历史地图编年序列2024.7.29/1136(宋阜昌七年）華夷圖 禹跡圖4/1933拓版禹迹图.jpg`
  - 说明：`maps/` 是固定的一级目录，后面可以有多层子目录用于组织文件
  - 示例：
    - `backend/media/maps/01武汉历史地图编年序列2024.7.29/1935湖口宜昌间兵要地志34/1935-1936蒲圻县分区图.jpg`
    - `backend/media/maps/01武汉历史地图编年序列2024.7.29/1136(宋阜昌七年）華夷圖 禹跡圖4/1933拓版禹迹图.jpg`
  
- **缩略图**：`backend/media/thumbnails/[ID]_thumb.jpg`
  - 文件系统实际路径：`backend/media/thumbnails/187_thumb.jpg`
  - 说明：缩略图直接在`thumbnails/`目录下，使用`[ID]_thumb.jpg`命名格式
  - 示例：`backend/media/thumbnails/187_thumb.jpg`

## 3. 数据库存储规范

### 3.1 Django FileField存储格式

Django的`FileField`字段在数据库中存储的是**相对于MEDIA_ROOT的路径**，不包含`/media/`前缀。

#### 正确格式：
- `maps/[子目录路径]/[文件名]` - 地图文件（必须包含`maps/`前缀）
  - 示例1：`maps/01武汉历史地图编年序列2024.7.29/1935湖口宜昌间兵要地志34/1935-1936蒲圻县分区图.jpg`
  - 示例2：`maps/01武汉历史地图编年序列2024.7.29/1136(宋阜昌七年）華夷圖 禹跡圖4/1933拓版禹迹图.jpg`
- `thumbnails/[ID]_thumb.jpg` - 缩略图（必须包含`thumbnails/`前缀）
  - 示例：`thumbnails/187_thumb.jpg`

#### 错误格式（需修复）：
- `01武汉历史地图编年序列2024.7.29/...` （缺少`maps/`前缀）
- `/media/maps/...` （不应包含`/media/`前缀）
- `media/maps/...` （不应包含`media/`前缀）

### 3.2 Model定义

```python
# backend/map_api/models.py

def map_file_path(instance, filename):
    """生成地图文件的存储路径（相对于MEDIA_ROOT）"""
    # 如果传入的是完整路径，提取文件名部分
    if '/' in filename:
        filename = filename.split('/')[-1]
    
    # 返回相对于MEDIA_ROOT的路径，格式：maps/...
    # 注意：这里只处理新上传的文件，已有文件路径直接使用
    return os.path.join('maps', filename)

def thumbnail_path(instance, filename):
    """生成缩略图的存储路径（相对于MEDIA_ROOT）"""
    if '/' in filename:
        filename = filename.split('/')[-1]
    return os.path.join('thumbnails', filename)
```

**重要说明：**
- `upload_to`函数只在**新文件上传**时使用
- 如果数据库中已存储完整路径，应保持原样
- Django FileField会自动处理路径拼接

## 4. URL访问规范

### 4.1 Django MEDIA_URL配置

```python
# backend/historical_map/settings.py
MEDIA_URL = '/media/'
MEDIA_ROOT = os.path.join(BASE_DIR, 'media')
```

### 4.2 URL格式规则

#### Django FileField.url属性返回：
- 格式：`/media/[数据库中存储的路径]`
- 示例：
  - 数据库存储：`maps/01武汉历史地图编年序列2024.7.29/1935湖口宜昌间兵要地志34/1935-1936蒲圻县分区图.jpg`
    → URL：`/media/maps/01武汉历史地图编年序列2024.7.29/1935湖口宜昌间兵要地志34/1935-1936蒲圻县分区图.jpg`
  - 数据库存储：`maps/01武汉历史地图编年序列2024.7.29/1136(宋阜昌七年）華夷圖 禹跡圖4/1933拓版禹迹图.jpg`
    → URL：`/media/maps/01武汉历史地图编年序列2024.7.29/1136(宋阜昌七年）華夷圖 禹跡圖4/1933拓版禹迹图.jpg`
  - 数据库存储：`thumbnails/187_thumb.jpg` → URL：`/media/thumbnails/187_thumb.jpg`

#### API返回的完整URL格式：
- 格式：`http://[host]:[port]/media/[路径]`
- 示例：`http://192.168.202.8:8077/media/maps/01武汉历史地图编年序列2024.7.29/.../xxx.jpg`

### 4.3 Nginx配置

```nginx
location /media/ {
    alias /usr/share/nginx/media/;  # 对应宿主机 ./backend/media/
    # ... 其他配置
}
```

**路径映射：**
- 请求：`/media/maps/xxx.jpg`
- Nginx查找：`/usr/share/nginx/media/maps/xxx.jpg`
- 实际文件：`./backend/media/maps/xxx.jpg`（通过volume挂载）

## 5. API返回规范

### 5.1 Serializer中的URL构建

```python
# backend/map_api/serializers.py

def get_map_file_url(self, obj):
    """
    获取地图文件的完整URL
    规则：
    1. 优先使用Django FileField的.url属性（推荐）
    2. 如果是字符串，确保格式正确后构建URL
    """
    if not obj.map_file:
        return None
    
    request = self.context.get('request')
    
    try:
        # 情况1：Django FileField对象（推荐方式）
        if hasattr(obj.map_file, 'url'):
            # Django会自动返回：/media/maps/xxx 或 /media/thumbnails/xxx
            file_url = obj.map_file.url
        # 情况2：字符串路径（兼容旧数据）
        elif isinstance(obj.map_file, str):
            path = obj.map_file
            
            # 移除可能的/media/前缀
            if path.startswith('/media/'):
                path = path[7:]
            elif path.startswith('media/'):
                path = path[6:]
            
            # 确保路径以maps/或thumbnails/开头
            if not path.startswith('maps/') and not path.startswith('thumbnails/'):
                # 根据文件类型判断
                if '_thumb' in path or path.endswith('_thumb.jpg'):
                    path = 'thumbnails/' + path if not path.startswith('thumbnails/') else path
                else:
                    path = 'maps/' + path
            
            # 构建完整URL
            file_url = '/media/' + path
        else:
            return None
    except (AttributeError, ValueError) as e:
        # 记录错误但不抛出，返回None
        return None
    
    # 构建绝对URL
    if request:
        return self._build_absolute_url(request, file_url)
    return file_url
```

## 6. Docker挂载规范

### 6.1 docker-compose.yml配置

```yaml
services:
  backend:
    volumes:
      - ./backend/media:/app/media:rw  # Django MEDIA_ROOT
  
  nginx:
    volumes:
      - ./backend/media:/usr/share/nginx/media:ro  # Nginx媒体文件目录
```

### 6.2 路径映射关系

| 环境 | 路径 | 说明 |
|------|------|------|
| 宿主机 | `./backend/media/` | 实际文件存储位置 |
| Backend容器 | `/app/media/` | Django MEDIA_ROOT |
| Nginx容器 | `/usr/share/nginx/media/` | Nginx服务目录 |
| URL访问 | `/media/` | 公共访问路径 |

## 7. 数据迁移规范

### 7.1 修复现有数据

对于数据库中已存储的不规范路径，需要编写数据迁移脚本统一修复：

```python
# 示例：修复缺少maps/前缀的路径
from map_api.models import HistoricalMap

def fix_map_file_paths():
    """修复数据库中map_file路径格式"""
    maps = HistoricalMap.objects.exclude(map_file='')
    
    for map_obj in maps:
        if isinstance(map_obj.map_file, str):
            path = map_obj.map_file
            
            # 移除/media/前缀
            if path.startswith('/media/'):
                path = path[7:]
            elif path.startswith('media/'):
                path = path[6:]
            
            # 确保有maps/前缀（如果不是thumbnails）
            if not path.startswith('maps/') and not path.startswith('thumbnails/'):
                path = 'maps/' + path
            
            # 更新数据库
            map_obj.map_file = path
            map_obj.save(update_fields=['map_file'])
```

### 7.2 新数据导入规范

1. **从文件系统导入**：
   - 完整路径：`backend/media/maps/xxx.jpg`
   - 数据库存储：`maps/xxx.jpg`（去掉`backend/media/`前缀）

2. **从URL导入**：
   - URL：`http://example.com/media/maps/xxx.jpg`
   - 提取路径：`maps/xxx.jpg`
   - 数据库存储：`maps/xxx.jpg`

## 8. 前端使用规范

### 8.1 图片URL使用

```typescript
// frontend/src/components/MapCard.vue

const getMapImageUrl = (m: MapListItem): string => {
  // 后端返回的URL已经是完整URL（包含协议、主机、端口）
  // 直接使用即可
  if (m.thumbnail_url) {
    return encodeURI(m.thumbnail_url)
  }
  
  // 兜底逻辑
  if (m.map_file_url) {
    return encodeURI(m.map_file_url)
  }
  
  // 最后的兜底：使用ID构建缩略图路径
  return `/media/thumbnails/${m.id}_thumb.jpg`
}
```

### 8.2 URL编码

所有包含中文或特殊字符的URL必须进行编码：
```typescript
encodeURI(url)  // 推荐：保留URL结构字符
// 或
encodeURIComponent(url)  // 适用于URL参数
```

## 9. 开发规范检查清单

### 9.1 新功能开发检查

- [ ] 文件上传时使用正确的`upload_to`函数
- [ ] Serializer返回的URL格式正确
- [ ] 前端正确处理URL编码
- [ ] Nginx配置正确映射路径

### 9.2 数据导入检查

- [ ] 数据库存储路径不包含`/media/`前缀
- [ ] 数据库存储路径包含`maps/`或`thumbnails/`前缀
- [ ] 文件系统实际路径与数据库路径一致

### 9.3 部署检查

- [ ] Docker volume挂载正确
- [ ] Nginx配置路径正确
- [ ] 文件权限设置正确（读写权限）

## 10. 常见问题解决

### 10.1 404错误

**问题**：访问`/media/maps/xxx.jpg`返回404

**排查步骤**：
1. 检查文件是否存在：`ls -la backend/media/maps/xxx.jpg`
2. 检查数据库路径：`SELECT map_file FROM map_api_historicalmap WHERE id=xxx`
3. 检查Nginx配置：`cat nginx/nginx.conf | grep -A 5 "location /media/"`
4. 检查Docker挂载：`docker-compose config | grep media`

### 10.2 路径格式错误

**问题**：数据库存储的是`01武汉.../xxx.jpg`（缺少`maps/`）

**解决方案**：
1. 运行数据修复脚本（见7.1节）
2. 或使用Serializer的自动修复逻辑（临时方案）

### 10.3 URL编码问题

**问题**：中文文件名在URL中显示不正确

**解决方案**：
1. 前端使用`encodeURI()`进行编码
2. 后端确保返回的URL已正确编码
3. Nginx配置支持UTF-8编码

## 11. 总结

### 核心原则

1. **数据库存储**：相对于MEDIA_ROOT的路径，格式：`maps/xxx` 或 `thumbnails/xxx`
2. **URL访问**：以`/media/`开头的路径，格式：`/media/maps/xxx`
3. **文件系统**：绝对路径，格式：`backend/media/maps/xxx`
4. **API返回**：完整的绝对URL，格式：`http://host:port/media/maps/xxx`

### 统一标准

- ✅ 所有地图文件存储在`maps/`子目录
- ✅ 所有缩略图存储在`thumbnails/`子目录
- ✅ 数据库路径不包含`/media/`前缀
- ✅ URL路径以`/media/`开头
- ✅ Serializer自动处理路径格式转换

遵循本规范可确保整个系统的路径处理一致性和可维护性。
