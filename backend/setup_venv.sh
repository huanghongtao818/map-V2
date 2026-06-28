#!/bin/bash
# 设置虚拟环境和依赖的脚本

set -e

echo "=========================================="
echo "设置Python虚拟环境"
echo "=========================================="

# 检查是否已安装python3-venv
if ! python3 -m venv --help > /dev/null 2>&1; then
    echo "需要安装python3-venv..."
    echo "请运行: sudo apt install python3.8-venv"
    echo "或者: sudo apt install python3-venv"
    exit 1
fi

# 创建虚拟环境
echo "创建虚拟环境..."
python3 -m venv venv

# 激活虚拟环境并升级pip
echo "激活虚拟环境并升级pip..."
source venv/bin/activate
pip install --upgrade pip

# 安装依赖
echo "安装依赖（Django, Pillow等）..."
pip install -r requirements.txt

echo ""
echo "=========================================="
echo "虚拟环境设置完成！"
echo "=========================================="
echo ""
echo "使用方法："
echo "  source venv/bin/activate"
echo "  python manage.py generate_thumbnails --dry-run"
echo "  python manage.py generate_thumbnails"

