# 在venv环境中启动Django开发服务器

## 快速启动

```bash
cd /mnt/part2/map-V2/backend
bash 在venv中启动.sh
```

## 手动启动步骤

### 1. 激活虚拟环境

```bash
cd /mnt/part2/map-V2/backend
source venv/bin/activate
```

### 2. 安装依赖（如果还没安装）

```bash
# 首先确保pip可用
python3 -m ensurepip --upgrade

# 安装依赖
pip install -r requirements.txt
```

如果pip不可用，需要先安装：
```bash
sudo apt install python3-pip
```

### 3. 运行数据库迁移（如果需要）

```bash
python3 manage.py migrate
```

### 4. 启动开发服务器

```bash
python3 manage.py runserver 0.0.0.0:8000
```

## 访问地址

- **后端API**: http://localhost:8000/api/
- **管理后台**: http://localhost:8000/admin/
- **媒体文件**: http://localhost:8000/media/thumbnails/4_thumb.jpg
- **API文档**: http://localhost:8000/api/

## 测试缩略图

### 1. 直接访问缩略图URL
```
http://localhost:8000/media/thumbnails/4_thumb.jpg
http://localhost:8000/media/thumbnails/5_thumb.jpg
http://localhost:8000/media/thumbnails/175_thumb.jpg
```

### 2. 测试API
```bash
curl http://localhost:8000/api/maps/?page=1&page_size=3 | python3 -m json.tool
```

### 3. 检查缩略图字段
```bash
python3 manage.py shell -c "
from map_api.models import HistoricalMap
maps = HistoricalMap.objects.filter(thumbnail__isnull=False).exclude(thumbnail='')
print(f'有缩略图的地图数量: {maps.count()}')
for m in maps[:5]:
    print(f'ID={m.id}, Title={m.title[:30]}, Thumbnail={m.thumbnail.name if m.thumbnail else None}')
"
```

## 注意事项

1. **端口占用**：确保8000端口没有被占用
2. **数据库**：确保 `db.sqlite3` 文件存在且可写
3. **媒体文件**：确保 `media/thumbnails/` 目录存在且有读取权限
4. **CORS设置**：开发模式下，CORS已设置为允许所有源

## 故障排查

### 问题1：ImportError: No module named 'django'

**解决**：安装依赖
```bash
source venv/bin/activate
pip install -r requirements.txt
```

### 问题2：端口已被占用

**解决**：使用其他端口
```bash
python3 manage.py runserver 0.0.0.0:8001
```

### 问题3：数据库锁定

**解决**：检查是否有其他进程在使用数据库
```bash
lsof db.sqlite3
```

### 问题4：缩略图404

**解决**：检查文件路径和权限
```bash
ls -la media/thumbnails/4_thumb.jpg
chmod 644 media/thumbnails/*.jpg
```

