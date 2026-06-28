# Docker构建优化说明

## 优化内容

### 问题
media目录有210G大小，每次Docker构建都会复制这些文件到构建上下文，导致：
- 构建时间很长
- 构建上下文很大
- 镜像体积过大

### 解决方案

1. **创建 `.dockerignore` 文件**
   - 排除 `media/` 目录
   - 排除数据库文件（`db.sqlite3`）
   - 排除其他不必要的文件（venv、缓存、日志等）

2. **使用 Volume 挂载**
   - docker-compose.yml 中已配置：`./backend/media:/app/media:rw`
   - media目录通过bind mount直接挂载，无需打包到镜像

## 构建效果

### 优化前
```bash
# 构建上下文包含所有文件（包括210G的media）
docker-compose build
# 构建时间：很长（需要复制210G文件）
# 镜像大小：很大（包含media文件）
```

### 优化后
```bash
# 构建上下文排除media目录
docker-compose build
# 构建时间：大幅缩短（不复制media文件）
# 镜像大小：只包含代码和依赖
# media文件通过volume挂载访问
```

## 验证

### 检查构建上下文大小
```bash
cd /mnt/part2/map-V2/backend
du -sh .  # 查看总大小（不包括.dockerignore排除的内容）
du -sh media/  # 查看media大小（应该在构建时被排除）
```

### 测试构建
```bash
# 构建时应该很快，不会复制media文件
docker-compose build --no-cache backend

# 启动后验证media目录是否可访问
docker-compose up -d
docker-compose exec backend ls -lh /app/media/thumbnails/ | head -5
```

## 注意事项

1. **确保volume挂载正确**
   - docker-compose.yml中已配置：`./backend/media:/app/media:rw`
   - 容器启动后，宿主机media目录会自动挂载到容器

2. **目录结构**
   - Dockerfile中仍会创建空的media目录结构
   - 实际文件通过volume挂载提供

3. **数据库文件**
   - db.sqlite3也被排除，通过volume挂载
   - 配置：`sqlite_data:/app/db:rw`

4. **开发环境**
   - 开发时可以直接在宿主机修改media文件
   - 容器内立即生效，无需重建镜像

## .dockerignore 排除的内容

- `media/` - 媒体文件（210G）
- `db.sqlite3` - 数据库文件
- `venv/` - 虚拟环境
- `__pycache__/` - Python缓存
- `*.log` - 日志文件
- `*.md` - 文档文件
- 其他临时和缓存文件

## 构建命令

```bash
cd /mnt/part2/map-V2

# 构建（排除media，速度很快）
docker-compose build --no-cache backend

# 启动（media通过volume挂载）
docker-compose up -d

# 验证media文件可访问
docker-compose exec backend ls -lh /app/media/thumbnails/ | head -10
```

