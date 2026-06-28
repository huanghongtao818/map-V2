#!/bin/bash
# 在venv环境中启动Django开发服务器

cd /mnt/part2/map-V2/backend

echo "=========================================="
echo "在venv环境中启动Django开发服务器"
echo "=========================================="
echo ""

# 检查虚拟环境
if [ ! -f "venv/bin/activate" ]; then
    echo "创建虚拟环境..."
    python3 -m venv --system-site-packages --without-pip venv
fi

# 激活虚拟环境
echo "激活虚拟环境..."
source venv/bin/activate

# 检查Python
echo "Python版本: $(python3 --version)"
echo ""

# 尝试安装pip（如果需要）
if ! python3 -m pip --version > /dev/null 2>&1; then
    echo "尝试安装pip..."
    python3 -m ensurepip --upgrade 2>&1 || echo "pip安装失败，请手动安装python3-pip"
fi

# 检查依赖
echo "检查依赖..."
if ! python3 -c "import django" > /dev/null 2>&1; then
    echo "安装Django依赖..."
    if python3 -m pip --version > /dev/null 2>&1; then
        python3 -m pip install -r requirements.txt
    else
        echo "错误：无法安装依赖，pip不可用"
        echo "请先安装：sudo apt install python3-pip"
        exit 1
    fi
else
    echo "✓ Django已安装"
fi

# 检查Pillow
if ! python3 -c "from PIL import Image" > /dev/null 2>&1; then
    echo "安装Pillow..."
    if python3 -m pip --version > /dev/null 2>&1; then
        python3 -m pip install Pillow
    else
        echo "警告：Pillow未安装，缩略图功能可能不可用"
    fi
else
    echo "✓ Pillow已安装"
fi

echo ""
echo "=========================================="
echo "启动Django开发服务器"
echo "=========================================="
echo ""
echo "服务器地址："
echo "  - 后端API: http://localhost:8000"
echo "  - 管理后台: http://localhost:8000/admin/"
echo "  - 媒体文件: http://localhost:8000/media/"
echo ""
echo "按 Ctrl+C 停止服务器"
echo ""

# 运行Django开发服务器
python3 manage.py runserver 0.0.0.0:8000

