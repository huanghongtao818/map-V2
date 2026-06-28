#!/bin/bash
# 历史地图资源库系统 - 查看开发环境状态
# 使用方式: bash scripts/dev-status.sh
set -e

PROJECT_DIR="/mnt/part2/map-V2"
LOG_DIR="$PROJECT_DIR/logs"

# 颜色定义
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

echo -e "${BLUE}════════════════════════════════════════════════════════════${NC}"
echo -e "  开发环境状态"
echo -e "${BLUE}════════════════════════════════════════════════════════════${NC}"

# 检查后端 (通过 HTTP 测试端口 8001)
echo -e "\n${YELLOW}后端服务 (端口 8001):${NC}"
BACKEND_CODE=$(curl -s -o /dev/null -w "%{http_code}" --connect-timeout 5 http://127.0.0.1:8001/api/maps/ 2>/dev/null || echo "000")
if [ "$BACKEND_CODE" = "200" ]; then
    echo -e "  状态: ${GREEN}运行中${NC}"
    echo -e "  API:   ${GREEN}正常${NC} (HTTP $BACKEND_CODE)"
else
    echo -e "  状态: ${RED}未运行或异常${NC} (HTTP $BACKEND_CODE)"
fi

# 检查前端 (从日志读取实际端口，默认 38341)
FRONTEND_PORT=$(grep -oP 'localhost:\K\d+' "$LOG_DIR/frontend.log" 2>/dev/null | head -1)
: "${FRONTEND_PORT:=38341}"

echo -e "\n${YELLOW}前端服务 (端口 ${FRONTEND_PORT}):${NC}"
FRONTEND_CODE=$(curl -s -o /dev/null -w "%{http_code}" --connect-timeout 5 "http://127.0.0.1:${FRONTEND_PORT}/" 2>/dev/null || echo "000")
if [ "$FRONTEND_CODE" = "200" ]; then
    echo -e "  状态: ${GREEN}运行中${NC}"
    echo -e "  页面:  ${GREEN}正常${NC} (HTTP $FRONTEND_CODE)"
else
    echo -e "  状态: ${RED}未运行${NC} (HTTP $FRONTEND_CODE)"
fi
# 显示访问地址
echo -e "\n${BLUE}════════════════════════════════════════════════════════════${NC}"
echo -e "  ${GREEN}前端地址:${NC}  http://localhost:${FRONTEND_PORT}"
echo -e "  ${GREEN}IP 访问:${NC}    http://192.168.202.8:${FRONTEND_PORT}"
echo -e "  ${GREEN}后端API:${NC}   http://localhost:8001/api/"
echo -e "  ${GREEN}管理后台:${NC}   http://localhost:8001/admin/"
echo -e "${BLUE}════════════════════════════════════════════════════════════${NC}"
