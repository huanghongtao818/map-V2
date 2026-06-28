#!/bin/bash
# AI重新识别功能 - 快速测试命令

echo "========================================"
echo "  AI重新识别功能 - 快速测试"
echo "========================================"
echo ""

# 颜色
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
NC='\033[0m'

echo -e "${CYAN}[选项 1]${NC} 运行后端单元测试"
echo -e "  ${GREEN}cd backend && source venv_dev/bin/activate && python manage.py test map_api.tests.test_ai_revalidate${NC}"
echo ""

echo -e "${CYAN}[选项 2]${NC} 检查数据库迁移"
echo -e "  ${GREEN}cd backend && source venv_dev/bin/activate && python manage.py showmigrations map_api${NC}"
echo ""

echo -e "${CYAN}[选项 3]${NC} 验证API端点"
echo -e "  ${GREEN}cd backend && source venv_dev/bin/activate && python manage.py shell << 'PYEOF'"
echo "from map_api import ai_revalidate_views"
echo "print('API函数:', [x for x in dir(ai_revalidate_views) if not x.startswith('_')])"
echo "PYEOF${NC}"
echo ""

echo -e "${CYAN}[选项 4]${NC} 启动开发服务"
echo -e "  ${GREEN}bash scripts/dev-start.sh${NC}"
echo ""

echo -e "${CYAN}[选项 5]${NC} 前端测试"
echo -e "  访问: ${YELLOW}http://localhost:38341/map/{id}/edit${NC}"
echo "  点击: ${YELLOW}'开始AI重新识别'${NC} 按钮"
echo ""

echo -e "${CYAN}[选项 6]${NC} 查看完整测试报告"
echo -e "  ${GREEN}cat test-reports/FINAL_TEST_REPORT.md${NC}"
echo ""

echo -e "${CYAN}[快速执行]${NC}"
echo "  选择要执行的测试 [1-6]: "
read -n 1 choice
echo ""

case $choice in
  1)
    echo -e "${YELLOW}运行单元测试...${NC}"
    cd backend && source venv_dev/bin/activate && python manage.py test map_api.tests.test_ai_revalidate
    ;;
  2)
    echo -e "${YELLOW}检查迁移...${NC}"
    cd backend && source venv_dev/bin/activate && python manage.py showmigrations map_api
    ;;
  3)
    echo -e "${YELLOW}验证API...${NC}"
    cd backend && source venv_dev/bin/activate && python manage.py shell << 'EOF'
from map_api import ai_revalidate_views
funcs = [x for x in dir(ai_revalidate_views) if not x.startswith('_') and x[0].islower()]
print("API函数:")
for f in funcs:
    print(f"  - {f}")
EOF
    ;;
  4)
    echo -e "${YELLOW}启动服务...${NC}"
    bash scripts/dev-start.sh
    ;;
  5)
    echo -e "${YELLOW}前端测试${NC}"
    echo "请确保服务已启动，然后访问前端页面"
    ;;
  6)
    echo -e "${YELLOW}测试报告${NC}"
    cat test-reports/FINAL_TEST_REPORT.md
    ;;
  *)
    echo "无效选择"
    ;;
esac
