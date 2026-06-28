#!/bin/bash
# 启动Django开发服务器（使用系统Python或已激活的venv）

cd /mnt/part2/map-V2/backend

echo "=========================================="
echo "启动Django开发服务器"
echo "=========================================="
echo ""

# 检查是否在venv中
if [ -n "$VIRTUAL_ENV" ]; then
    echo "✓ 已激活虚拟环境: $VIRTUAL_ENV"
else
    echo "尝试激活虚拟环境..."
    if [ -f "venv/bin/activate" ]; then
        source venv/bin/activate
        echo "✓ 虚拟环境已激活"
    else
        echo "⚠ 虚拟环境不存在，使用系统Python"
    fi
fi

echo "Python版本: $(python3 --version)"
echo "Python路径: $(which python3)"
echo ""

# 检查Django
if ! python3 -c "import django" > /dev/null 2>&1; then
    echo "错误：Django未安装"
    echo "请先安装依赖："
    echo "  sudo apt install python3-pip"
    echo "  pip3 install -r requirements.txt"
    exit 1
fi

echo "✓ Django已安装"
echo ""

# 检查数据库
if [ ! -f "db.sqlite3" ]; then
    echo "初始化数据库..."
    python3 manage.py migrate
fi

# 启动服务器
echo "=========================================="
echo "启动开发服务器..."
echo "=========================================="
echo ""
echo "服务器地址："
echo "  - 后端API: http://localhost:8000/api/"
echo "  - 管理后台: http://localhost:8000/admin/"
echo "  - 媒体文件: http://localhost:8000/media/thumbnails/4_thumb.jpg"
echo ""
echo "按 Ctrl+C 停止服务器"
echo ""

python3 manage.py runserver 0.0.0.0:8000

