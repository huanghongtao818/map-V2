#!/bin/bash
# 湖北历史地图资源库 - 开发环境一键启动脚本
# 使用方式: bash scripts/dev-start.sh
# 无需 sudo，直接启动前后端开发服务器

set -e

PROJECT_DIR="/mnt/part2/map-V2"
BACKEND_DIR="$PROJECT_DIR/backend"
FRONTEND_DIR="$PROJECT_DIR/frontend"
LOG_DIR="$PROJECT_DIR/logs"

# 颜色定义
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

mkdir -p "$LOG_DIR"

echo -e "${BLUE}════════════════════════════════════════════════════════════${NC}"
echo -e "${GREEN}  湖北历史地图资源库 - 开发环境启动${NC}"
echo -e "${BLUE}════════════════════════════════════════════════════════════${NC}"

# =====================
# 1. 检查并启动后端
# =====================
echo -e "\n${YELLOW}[1/2] 检查后端环境...${NC}"

# 查找可用的 Python 版本
PYTHON_CMD=""
for cmd in python3.12 python3.11 python3.10 python3; do
    if $cmd --version > /dev/null 2>&1; then
        PYTHON_CMD=$cmd
        break
    fi
done

if [ -z "$PYTHON_CMD" ]; then
    echo -e "${RED}✗ 未找到 Python 3.10+，请先安装 Python${NC}"
    exit 1
fi

PYTHON_VER=$($PYTHON_CMD --version 2>&1)
echo -e "  使用 Python: ${GREEN}$PYTHON_VER${NC}"

cd "$BACKEND_DIR"

# 使用 venv_dev 目录（避免权限问题）
VENV_DIR="venv_dev"

# 创建/更新虚拟环境
if [ ! -d "$VENV_DIR" ]; then
    echo -e "  创建虚拟环境 ($VENV_DIR)..."
    $PYTHON_CMD -m venv "$VENV_DIR"
fi

# 激活虚拟环境并安装依赖
source "$VENV_DIR/bin/activate"
echo -e "  检查依赖..."
pip install -q --upgrade pip
pip install -q -r requirements.txt

# 运行数据库迁移
echo -e "  运行数据库迁移..."
python manage.py migrate --noinput > /dev/null 2>&1

# 停止旧的后端进程（只杀当前用户的）
pkill -u $USER -f "runserver.*8001" 2>/dev/null || true
sleep 1

# 启动后端开发服务器（使用 8001 端口，避免与 root 的 gunicorn 冲突）
echo -e "  启动后端服务 (端口 8001)..."

# 设置开发环境变量
export DJANGO_ENV=development
export DEBUG=1

# AI图像识别服务配置（MiniMax-M3，独立于 Claude Code 使用的 ANTHROPIC_* 配置）
export AI_RECOGNITION_API_KEY="${AI_RECOGNITION_API_KEY:-sk-cp-2Ib_j83iMl8UeiDtI59mw_hxvIUUXJIuB8qjfOpPTotKS7JkLdrNJ4Jvt3eJ-m_wIVy9uNerMyQc6P626-piQcPGdTc4ZJfgfxQtEcruIgeT3klPJGGm6jc}"

# 后台启动 Django 开发服务器
nohup "$VENV_DIR/bin/python" manage.py runserver 0.0.0.0:8001 > "$LOG_DIR/backend.log" 2>&1 &
BACKEND_PID=$!
echo $BACKEND_PID > "$LOG_DIR/backend.pid"

sleep 2

# 验证后端启动
if curl -s -o /dev/null -w "%{http_code}" http://127.0.0.1:8001/api/maps/ 2>/dev/null | grep -q "200"; then
    echo -e "${GREEN}✓ 后端服务启动成功 (PID: $BACKEND_PID)${NC}"
else
    echo -e "${YELLOW}⚠ 后端启动中，请稍后检查...${NC}"
fi

# =====================
# 2. 检查并启动前端
# =====================
echo -e "\n${YELLOW}[2/2] 检查前端环境...${NC}"

cd "$FRONTEND_DIR"

# 检查 Node.js
if ! command -v node &> /dev/null; then
    echo -e "${RED}✗ 未找到 Node.js，请先安装 Node.js 18+${NC}"
    exit 1
fi

NODE_VER=$(node --version)
echo -e "  使用 Node.js: ${GREEN}$NODE_VER${NC}"

# 检查 npm
if ! command -v npm &> /dev/null; then
    echo -e "${RED}✗ 未找到 npm${NC}"
    exit 1
fi

# 安装依赖（如果需要）
if [ ! -d "node_modules" ]; then
    echo -e "  安装前端依赖..."
    npm install --legacy-peer-deps
fi

# 停止旧的前端进程（只杀当前用户的）
pkill -u $USER -f "vite" 2>/dev/null || true
sleep 1

# 启动前端开发服务器
echo -e "  启动前端服务..."

nohup npm run dev > "$LOG_DIR/frontend.log" 2>&1 &
FRONTEND_PID=$!
echo $FRONTEND_PID > "$LOG_DIR/frontend.pid"

sleep 3

# 从日志中读取实际端口（vite strictPort=false 可能自动换端口）
FRONTEND_PORT=$(grep -oP 'localhost:\K\d+' "$LOG_DIR/frontend.log" | head -1)
: "${FRONTEND_PORT:=38341}"

# =====================
# 3. 显示状态
# =====================
echo -e "\n${BLUE}════════════════════════════════════════════════════════════${NC}"
echo -e "${GREEN}  ✓ 开发环境启动完成${NC}"
echo -e "${BLUE}════════════════════════════════════════════════════════════${NC}"
echo ""
echo -e "  ${YELLOW}前端地址:${NC}  http://localhost:${FRONTEND_PORT}"
echo -e "  ${YELLOW}IP 访问:${NC}    http://192.168.202.8:${FRONTEND_PORT}"
echo -e "  ${YELLOW}后端API:${NC}   http://localhost:8001/api/"
echo -e "  ${YELLOW}管理后台:${NC}   http://localhost:8001/admin/"
echo ""
echo -e "  ${BLUE}日志目录:${NC}    $LOG_DIR"
echo -e "    - backend.log   后端日志"
echo -e "    - frontend.log  前端日志"
echo ""
echo -e "${BLUE}════════════════════════════════════════════════════════════${NC}"
echo -e "  ${GREEN}停止服务:${NC}    bash scripts/dev-stop.sh"
echo -e "  ${GREEN}查看后端日志:${NC} tail -f $LOG_DIR/backend.log"
echo -e "  ${GREEN}查看前端日志:${NC} tail -f $LOG_DIR/frontend.log"
echo -e "${BLUE}════════════════════════════════════════════════════════════${NC}"
