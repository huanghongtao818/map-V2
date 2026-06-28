# 使用支持 Python 3.10 的基础镜像
FROM python:3.10-slim

# 设置工作目录
WORKDIR /app

# 安装系统依赖
RUN apt-get update && apt-get install -y \
    python3-dev \
    build-essential \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

# 升级 pip 和 setuptools
RUN pip install --upgrade pip setuptools

# 复制依赖文件并安装 Python 依赖
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 复制项目文件
COPY . .

# 创建必要的目录
RUN mkdir -p /app/media/maps /app/media/thumbnails /app/db

# 设置权限
RUN chmod -R 755 /app/media /app/db

# 设置环境变量
ENV PYTHONUNBUFFERED=1
ENV DJANGO_SETTINGS_MODULE=historical_map.settings

# 设置默认环境变量（如需生产环境配置其他主机，可以覆盖此变量）
ENV DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1

# 创建启动脚本
RUN echo '#!/bin/sh\n\
if [ "$DJANGO_ENV" = "development" ]; then\n\
    python manage.py migrate\n\
    python manage.py runserver 0.0.0.0:8000\n\
else\n\
    python manage.py collectstatic --noinput\n\
    python manage.py migrate\n\
    gunicorn historical_map.wsgi:application --bind 0.0.0.0:8000 --workers 3\n\
fi' > /app/start.sh

# 确保启动脚本可执行
RUN chmod +x /app/start.sh

# 暴露端口
EXPOSE 8000

# 设置容器启动命令
CMD ["/app/start.sh"]
