# AI重新识别功能 - 测试文档

## 测试概述

本文档描述AI重新识别功能的完整测试方案，包括单元测试、集成测试和手动测试。

## 测试文件结构

```
map-V2/
├── backend/
│   └── map_api/
│       └── tests/
│           └── test_ai_revalidate.py       # 后端单元测试
├── frontend/
│   └── src/
│       └── tests/
│           └── unit/
│               └── aiRevalidate.spec.ts    # 前端单元测试
├── scripts/
│   ├── test-ai-revalidate.sh              # 集成测试脚本
│   └── test-all.sh                        # 完整测试套件
└── test-reports/                          # 测试报告目录
    ├── integration_test_report.md
    └── test_summary.txt
```

## 快速开始

### 1. 启动开发环境

```bash
bash scripts/dev-start.sh
```

### 2. 运行完整测试套件

```bash
bash scripts/test-all.sh
```

### 3. 运行单独测试

#### 后端单元测试

```bash
cd backend
source venv_dev/bin/activate
python manage.py test map_api.tests.test_ai_revalidate
```

#### 前端单元测试

```bash
cd frontend
npm run test -- src/tests/unit/aiRevalidate.spec.ts
```

#### 集成测试

```bash
bash scripts/test-ai-revalidate.sh
```

## 测试覆盖范围

### Phase 1: 核心功能 ✅

| 功能 | 测试类型 | 状态 |
|------|---------|------|
| 数据库模型 | 单元测试 | ✅ |
| AI重新识别API | 单元测试 | ✅ |
| 应用AI结果API | 单元测试 | ✅ |
| AI历史查询API | 单元测试 | ✅ |
| 静默校验API | 单元测试 | ✅ |
| 编辑页面UI | 手动测试 | 📋 |
| AI结果对比 | 手动测试 | 📋 |

### Phase 2: 自动校验 ✅

| 功能 | 测试类型 | 状态 |
|------|---------|------|
| AI讲解员自动触发 | 单元测试 | ✅ |
| 高置信度自动应用 | 单元测试 | ✅ |
| 低置信度通知 | 单元测试 | ✅ |
| 前端通知显示 | 手动测试 | 📋 |

### Phase 3: 批量处理 ⏳

| 功能 | 测试类型 | 状态 |
|------|---------|------|
| 批量管理界面 | 待开发 | ⏳ |
| 任务队列系统 | 待开发 | ⏳ |

## 手动测试清单

### 编辑页面 - AI识别功能

- [ ] 打开地图编辑页面 (`/map/{id}/edit`)
- [ ] 验证AI识别卡片显示
- [ ] 检查上次校验时间显示
- [ ] 点击"开始AI重新识别"按钮
- [ ] 验证加载状态显示
- [ ] 检查识别结果显示
- [ ] 验证置信度显示（颜色）
- [ ] 检查差异对比表格
- [ ] 测试"全部接受"按钮
- [ ] 测试"全部保留"按钮
- [ ] 测试"应用更改"按钮
- [ ] 测试"取消"按钮
- [ ] 验证地图数据已更新

### AI讲解员 - 自动校验

- [ ] 打开地图详情页
- [ ] 首次点击AI讲解员按钮
- [ ] 验证后台静默校验触发
- [ ] 检查高置信度自动更新通知
- [ ] 检查低置信度审核通知
- [ ] 点击通知跳转到编辑页面
- [ ] 验证AI建议显示

## API测试

### 使用curl测试

```bash
# 设置变量
MAP_ID=1
API_URL="http://127.0.0.1:8001"

# 1. 获取AI历史
curl -X GET "$API_URL/api/maps/$MAP_ID/ai-history/"

# 2. AI重新识别 (需要认证)
curl -X POST "$API_URL/api/maps/$MAP_ID/ai-revalidate/" \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer YOUR_TOKEN"

# 3. 应用AI结果
curl -X POST "$API_URL/api/maps/$MAP_ID/ai-apply/" \
  -H "Content-Type: application/json" \
  -d '{
    "history_id": 123,
    "accepted_fields": ["title", "description"]
  }'

# 4. 静默校验
curl -X POST "$API_URL/api/maps/$MAP_ID/ai-silent-check/"
```

### 使用Python测试

```python
import requests

BASE_URL = "http://127.0.0.1:8001"
MAP_ID = 1

# 获取AI历史
response = requests.get(f"{BASE_URL}/api/maps/{MAP_ID}/ai-history/")
print(response.json())
```

## 数据库验证

### 检查模型字段

```bash
cd backend
python manage.py shell
```

```python
from map_api.models import HistoricalMap, AIRecognitionHistory

# 检查HistoricalMap字段
map_obj = HistoricalMap.objects.first()
print(f"AI模型版本: {map_obj.ai_model_version}")
print(f"上次校验: {map_obj.ai_last_check_at}")

# 检查AI历史记录
history = AIRecognitionHistory.objects.filter(map_record=map_obj).first()
if history:
    print(f"识别时间: {history.recognized_at}")
    print(f"置信度: {history.confidence}")
    print(f"状态: {history.status}")
```

## 常见问题

### Q: 后端测试失败，提示AI服务未配置

A: 这是正常的，单元测试使用mock模拟AI服务。如果测试仍然失败，检查：

1. 数据库迁移是否完成
2. 测试环境是否正确
3. 依赖包是否安装完整

### Q: 前端测试无法运行

A: 前端测试需要vitest，安装步骤：

```bash
cd frontend
npm install -D vitest @vue/test-utils @vitest/ui
```

然后在 `vite.config.ts` 中添加测试配置。

### Q: 集成测试提示服务未运行

A: 先启动开发服务：

```bash
bash scripts/dev-start.sh
```

## 测试报告

测试完成后，查看报告：

```bash
# 查看集成测试报告
cat test-reports/integration_test_report.md

# 查看测试总结
cat test-reports/test_summary.txt

# 查看详细日志
tail -f logs/test_backend_ai.log
```

## 持续集成

可以将这些测试集成到CI/CD流程中：

```yaml
# .github/workflows/test.yml
name: AI功能测试
on: [push, pull_request]
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v2
      - name: 运行测试
        run: bash scripts/test-all.sh
```

## 测试数据

测试使用的地图数据：

- 标题: AI测试地图 / AI集成测试地图
- 时期: AI测试时期
- 类型: AI测试类型
- 区域: AI测试区域

这些数据在测试运行时自动创建，可以安全删除。
