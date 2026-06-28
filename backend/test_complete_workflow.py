"""
完整的地图扫描和AI识别工作流程测试
基于TDD原则验证各个环节
"""
import os
import sys
import django
import time
import requests

# 设置Django环境
sys.path.insert(0, 'E:/map-V2/backend')
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'historical_map.settings')
django.setup()

from map_api.models_scan import MapScanTask, MapScanItem
from map_api.models import HistoricalMap
from map_api.services.scanner import MapDirectoryScanner
from map_api.services.ai_analyzer import MapAIAnalyzer

API_BASE = "http://localhost:8000/api"

def print_step(step_num, description):
    """打印测试步骤"""
    print(f"\n{'='*60}")
    print(f"步骤 {step_num}: {description}")
    print('='*60)

def print_result(passed, message):
    """打印测试结果"""
    status = "✅ PASS" if passed else "❌ FAIL"
    print(f"{status}: {message}")
    return passed

def test_01_database_initial_state():
    """测试1: 验证数据库初始状态"""
    print_step(1, "验证数据库初始状态")

    # 清理之前的测试数据
    MapScanTask.objects.filter(task_id__startswith='TEST-').delete()

    initial_count = MapScanTask.objects.count()
    print(f"当前任务数: {initial_count}")

    return print_result(True, f"数据库就绪，当前有 {initial_count} 个任务")

def test_02_create_scan_task():
    """测试2: 创建扫描任务"""
    print_step(2, "通过API创建扫描任务")

    test_dir = "E:/map-V2/1—78胡存璐/14.1613汉阳府图"

    response = requests.post(
        f"{API_BASE}/scan/tasks/",
        json={
            "source_directory": test_dir,
            "skip_existing": False
        }
    )

    if response.status_code == 201:
        data = response.json()
        task_id = data['task_id']
        print(f"任务创建成功: {task_id}")
        print(f"状态: {data['status']}")
        print(f"源目录: {data['source_directory']}")

        # 保存task_id供后续测试使用
        import tempfile
        with open(os.path.join(tempfile.gettempdir(), 'test_task_id.txt'), 'w') as f:
            f.write(task_id)

        return print_result(True, f"任务创建成功: {task_id}"), task_id
    else:
        return print_result(False, f"创建失败: {response.text}"), None

def test_03_start_scan(task_id):
    """测试3: 启动扫描"""
    print_step(3, "启动目录扫描")

    response = requests.post(f"{API_BASE}/scan/tasks/{task_id}/start_scan/")

    if response.status_code == 200:
        data = response.json()
        print(f"扫描成功: 发现 {data['folders_found']} 个文件夹")
        print(f"创建扫描项: {data['items_created']} 个")
        print(f"错误数: {len(data['errors'])}")

        # 验证数据库中的扫描项
        task = MapScanTask.objects.get(task_id=task_id)
        items_count = task.items.count()
        print(f"数据库中扫描项数量: {items_count}")

        success = (
            data['folders_found'] >= 1 and
            data['items_created'] >= 1 and
            items_count == data['items_created']
        )

        return print_result(success, f"扫描完成，创建了 {items_count} 个扫描项")
    else:
        return print_result(False, f"扫描失败: {response.text}")

def test_04_verify_item_status(task_id):
    """测试4: 验证扫描项状态"""
    print_step(4, "验证扫描项初始状态")

    task = MapScanTask.objects.get(task_id=task_id)
    items = task.items.all()

    for item in items:
        print(f"扫描项: {item.folder_name}")
        print(f"  状态: {item.status}")
        print(f"  图片: {item.image_file}")
        print(f"  路径: {item.image_path}")

    pending_count = task.items.filter(status='pending').count()
    success = pending_count == items.count()

    return print_result(success, f"所有 {items.count()} 个扫描项状态正确为 'pending'")

def test_05_process_first_item(task_id):
    """测试5: 处理第一个扫描项"""
    print_step(5, "AI处理第一个扫描项")

    start_time = time.time()
    response = requests.post(f"{API_BASE}/scan/tasks/{task_id}/process_next/")
    elapsed = time.time() - start_time

    if response.status_code == 200:
        data = response.json()
        print(f"AI处理耗时: {elapsed:.2f} 秒")

        if 'item' in data:
            item = data['item']
            print(f"扫描项状态: {item['status_display']}")
            print(f"AI置信度: {item.get('ai_confidence', 'N/A')}")

        if 'task' in data:
            task_data = data['task']
            print(f"任务状态: {task_data['status']}")
            print(f"任务进度: {task_data['progress_percentage']}%")
            print(f"已处理: {task_data['processed_count']}/{task_data['total_folders']}")

        success = (
            data.get('success') and
            data.get('item', {}).get('status') == 'completed'
        )

        return print_result(success, "AI识别成功完成")
    else:
        return print_result(False, f"处理失败: {response.text}")

def test_06_verify_task_progress(task_id):
    """测试6: 验证任务进度更新"""
    print_step(6, "验证任务进度统计是否正确更新")

    task = MapScanTask.objects.get(task_id=task_id)

    print(f"total_folders: {task.total_folders}")
    print(f"processed_count: {task.processed_count}")
    print(f"success_count: {task.success_count}")
    print(f"failed_count: {task.failed_count}")
    print(f"progress_percentage: {task.progress_percentage}%")
    print(f"progress_info: {task.progress_info}")

    success = (
        task.processed_count == task.success_count and
        task.processed_count > 0 and
        task.progress_percentage == 100
    )

    return print_result(success, "任务进度统计正确")

def test_07_verify_map_created(task_id):
    """测试7: 验证地图记录创建"""
    print_step(7, "验证地图记录是否正确创建")

    task = MapScanTask.objects.get(task_id=task_id)
    completed_items = task.items.filter(status='completed')

    for item in completed_items:
        if item.map_record:
            map_record = item.map_record
            print(f"地图ID: {map_record.id}")
            print(f"标题: {map_record.title}")
            print(f"时期: {map_record.historical_period.name if map_record.historical_period else 'N/A'}")
            print(f"类型: {map_record.map_type.name if map_record.map_type else 'N/A'}")
            print(f"制图者: {map_record.cartographer.name if map_record.cartographer else 'N/A'}")

            success = (
                map_record.title and
                map_record.historical_period is not None and
                map_record.map_type is not None
            )

            return print_result(success, f"地图记录创建成功 (ID: {map_record.id})")

    return print_result(False, "没有找到关联的地图记录")

def test_08_verify_task_status(task_id):
    """测试8: 验证任务最终状态"""
    print_step(8, "验证任务是否标记为已完成")

    task = MapScanTask.objects.get(task_id=task_id)

    print(f"任务状态: {task.status}")
    print(f"完成时间: {task.completed_at}")

    pending_count = task.items.filter(status__in=['pending', 'processing']).count()

    success = (
        task.status == 'completed' and
        task.completed_at is not None and
        pending_count == 0
    )

    return print_result(success, "任务正确标记为已完成")

def test_09_cleanup():
    """测试9: 清理测试数据"""
    print_step(9, "清理测试数据")

    # 清理测试任务
    deleted_count = MapScanTask.objects.filter(task_id__startswith='TEST-').delete()[0]

    return print_result(True, f"清理了 {deleted_count} 个测试任务")

def run_all_tests():
    """运行所有测试"""
    print("\n" + "="*60)
    print("🧪 地图扫描和AI识别完整流程测试")
    print("="*60)

    results = []

    # 测试1: 初始状态
    passed = test_01_database_initial_state()
    results.append(passed)

    if not passed:
        print("\n❌ 测试失败: 数据库初始状态检查失败")
        return False

    # 测试2: 创建任务
    result = test_02_create_scan_task()
    if isinstance(result, tuple):
        passed, task_id = result
    else:
        passed = result
        task_id = None
    results.append(passed)

    if not passed or not task_id:
        print("\n❌ 测试失败: 无法创建扫描任务")
        return False

    # 测试3: 启动扫描
    passed = test_03_start_scan(task_id)
    results.append(passed)

    if not passed:
        print("\n❌ 测试失败: 扫描启动失败")
        return False

    # 测试4: 验证扫描项状态
    passed = test_04_verify_item_status(task_id)
    results.append(passed)

    # 测试5: AI处理
    passed = test_05_process_first_item(task_id)
    results.append(passed)

    if not passed:
        print("\n❌ 测试失败: AI处理失败")
        return False

    # 测试6: 验证进度更新
    passed = test_06_verify_task_progress(task_id)
    results.append(passed)

    # 测试7: 验证地图创建
    passed = test_07_verify_map_created(task_id)
    results.append(passed)

    # 测试8: 验证任务状态
    passed = test_08_verify_task_status(task_id)
    results.append(passed)

    # 测试9: 清理
    passed = test_09_cleanup()
    results.append(passed)

    # 汇总结果
    print("\n" + "="*60)
    print("📊 测试结果汇总")
    print("="*60)

    total = len(results)
    passed_count = sum(results)

    print(f"总计: {total} 个测试")
    print(f"通过: {passed_count} 个 ✅")
    print(f"失败: {total - passed_count} 个 ❌")
    print(f"通过率: {(passed_count/total)*100:.1f}%")

    if passed_count == total:
        print("\n🎉 所有测试通过！")
    else:
        print("\n⚠️ 部分测试失败，需要修复")

    return passed_count == total

if __name__ == '__main__':
    try:
        success = run_all_tests()
        sys.exit(0 if success else 1)
    except Exception as e:
        print(f"\n❌ 测试运行出错: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
