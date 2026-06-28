#!/bin/bash
# 历史地图资源库系统 - 停止开发环境
# 使用方式: bash scripts/dev-stop.sh

PROJECT_DIR="/mnt/part2/map-V2"
LOG_DIR="$PROJECT_DIR/logs"

# 颜色定义
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

echo -e "${YELLOW}════════════════════════════════════════════════════════════${NC}"
echo -e "  停止开发环境服务"
echo -e "${YELLOW}════════════════════════════════════════════════════════════${NC}"

# 停止后端 (Django runserver on 8001)
if pgrep -u $USER -f "runserver.*8001" > /dev/null 2>&1; then
    pkill -u $USER -f "runserver.*8001"
    echo -e "${GREEN}✓ 后端服务已停止${NC}"
else
    echo -e "  后端服务未运行"
fi

# 停止前端 (Vite)
if pgrep -u $USER -f "vite" > /dev/null 2>&1; then
    pkill -u $USER -f "vite"
    echo -e "${GREEN}✓ 前端服务已停止${NC}"
else
    echo -e "  前端服务未运行"
fi

# 清理 PID 文件
rm -f "$LOG_DIR/backend.pid" 2>/dev/null
rm -f "$LOG_DIR/frontend.pid" 2>/dev/null

echo ""
echo -e "${GREEN}✓ 所有开发服务已停止${NC}"
