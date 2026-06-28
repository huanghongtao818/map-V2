"""
持久化任务队列管理器
解决开发时频繁重启导致任务丢失的问题
"""
import json
import os
from datetime import datetime, timedelta
from threading import Lock, Thread
import time
from typing import Optional, Callable, Any
from django.conf import settings
from django.core.cache import cache


class TaskQueue:
    """持久化任务队列"""

    def __init__(self, queue_name: str, max_size: int = 1000):
        self.queue_name = queue_name
        self.max_size = max_size
        self.lock = Lock()
        self.storage_path = self._get_storage_path()
        self._ensure_storage_exists()

    def _get_storage_path(self) -> str:
        """获取存储路径"""
        # 使用项目目录下的 queue 文件夹
        base_dir = getattr(settings, 'BASE_DIR', os.path.dirname(__file__))
        queue_dir = os.path.join(base_dir, '..', '..', 'queue_data')
        return os.path.join(queue_dir, f'{self.queue_name}.json')

    def _ensure_storage_exists(self):
        """确保存储目录存在"""
        directory = os.path.dirname(self.storage_path)
        os.makedirs(directory, exist_ok=True)

    def enqueue(self, task_data: dict) -> bool:
        """入队"""
        with self.lock:
            queue = self._load_queue()

            if len(queue) >= self.max_size:
                return False

            task = {
                'id': self._generate_id(),
                'data': task_data,
                'status': 'pending',
                'created_at': datetime.now().isoformat(),
                'attempts': 0,
                'last_attempt': None,
                'error': None
            }

            queue.append(task)
            self._save_queue(queue)
            return True

    def dequeue(self) -> Optional[dict]:
        """出队（获取下一个待处理任务）"""
        with self.lock:
            queue = self._load_queue()

            for i, task in enumerate(queue):
                if task['status'] == 'pending':
                    task['status'] = 'processing'
                    task['last_attempt'] = datetime.now().isoformat()
                    task['attempts'] += 1
                    self._save_queue(queue)
                    return task

            return None

    def complete(self, task_id: str, result: dict = None):
        """标记任务完成"""
        with self.lock:
            queue = self._load_queue()
            for task in queue:
                if task['id'] == task_id:
                    task['status'] = 'completed'
                    task['completed_at'] = datetime.now().isoformat()
                    task['result'] = result
                    self._save_queue(queue)
                    break

    def fail(self, task_id: str, error: str, retry: bool = True):
        """标记任务失败"""
        with self.lock:
            queue = self._load_queue()
            for task in queue:
                if task['id'] == task_id:
                    if retry and task['attempts'] < 3:
                        task['status'] = 'pending'  # 重试
                    else:
                        task['status'] = 'failed'
                    task['error'] = error
                    task['last_error_at'] = datetime.now().isoformat()
                    self._save_queue(queue)
                    break

    def get_status(self) -> dict:
        """获取队列状态"""
        queue = self._load_queue()
        pending = sum(1 for t in queue if t['status'] == 'pending')
        processing = sum(1 for t in queue if t['status'] == 'processing')
        completed = sum(1 for t in queue if t['status'] == 'completed')
        failed = sum(1 for t in queue if t['status'] == 'failed')

        return {
            'total': len(queue),
            'pending': pending,
            'processing': processing,
            'completed': completed,
            'failed': failed
        }

    def clear_completed(self, older_than_hours: int = 24):
        """清理已完成的旧任务"""
        with self.lock:
            queue = self._load_queue()
            cutoff = datetime.now() - timedelta(hours=older_than_hours)

            new_queue = []
            for task in queue:
                if task['status'] == 'completed':
                    completed_at = datetime.fromisoformat(task.get('completed_at', ''))
                    if completed_at > cutoff:
                        new_queue.append(task)
                else:
                    new_queue.append(task)

            self._save_queue(new_queue)

    def reset_stuck_tasks(self, timeout_minutes: int = 30):
        """重置卡住的任务（处理中但超时的任务）"""
        with self.lock:
            queue = self._load_queue()
            cutoff = datetime.now() - timedelta(minutes=timeout_minutes)
            modified = False

            for task in queue:
                if task['status'] == 'processing':
                    last_attempt = datetime.fromisoformat(task.get('last_attempt', ''))
                    if last_attempt < cutoff:
                        task['status'] = 'pending'
                        modified = True

            if modified:
                self._save_queue(queue)

    def _load_queue(self) -> list:
        """从文件加载队列"""
        try:
            if os.path.exists(self.storage_path):
                with open(self.storage_path, 'r', encoding='utf-8') as f:
                    return json.load(f)
        except Exception as e:
            print(f"加载队列失败: {e}")
        return []

    def _save_queue(self, queue: list):
        """保存队列到文件"""
        try:
            with open(self.storage_path, 'w', encoding='utf-8') as f:
                json.dump(queue, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"保存队列失败: {e}")

    def _generate_id(self) -> str:
        """生成任务ID"""
        import uuid
        return str(uuid.uuid4())


class ScanTaskQueue:
    """扫描任务专用队列"""

    def __init__(self):
        self.scan_queue = TaskQueue('scan_tasks')
        self.ai_queue = TaskQueue('ai_tasks')
        self.worker_thread = None
        self.running = False

    def start_worker(self):
        """启动工作线程"""
        if self.running:
            return

        self.running = True
        self.worker_thread = Thread(target=self._worker_loop, daemon=True)
        self.worker_thread.start()

    def stop_worker(self):
        """停止工作线程"""
        self.running = False
        if self.worker_thread:
            self.worker_thread.join(timeout=5)

    def _worker_loop(self):
        """工作线程主循环"""
        while self.running:
            # 重置卡住的任务
            self.scan_queue.reset_stuck_tasks()
            self.ai_queue.reset_stuck_tasks()

            # 处理扫描任务
            task = self.scan_queue.dequeue()
            if task:
                self._process_scan_task(task)
            else:
                # 处理AI任务
                ai_task = self.ai_queue.dequeue()
                if ai_task:
                    self._process_ai_task(ai_task)

            time.sleep(1)

    def _process_scan_task(self, task: dict):
        """处理扫描任务"""
        try:
            # 这里调用实际的扫描逻辑
            from map_api.services.scanner import MapDirectoryScanner
            from map_api.models_scan import MapScanTask

            task_data = task['data']
            scan_task = MapScanTask.objects.get(task_id=task_data['task_id'])

            scanner = MapDirectoryScanner(scan_task)
            folder_count, folders = scanner.scan()
            items_created = scanner.create_scan_items()

            self.scan_queue.complete(task['id'], {
                'folders_found': folder_count,
                'items_created': items_created
            })
        except Exception as e:
            self.scan_queue.fail(task['id'], str(e))

    def _process_ai_task(self, task: dict):
        """处理AI识别任务"""
        try:
            from map_api.services.ai_analyzer import MapAIAnalyzer
            from map_api.models_scan import MapScanItem

            task_data = task['data']
            item = MapScanItem.objects.get(id=task_data['item_id'])

            analyzer = MapAIAnalyzer()
            success, error = analyzer.process_scan_item(item)

            if success:
                self.ai_queue.complete(task['id'])
            else:
                self.ai_queue.fail(task['id'], error)
        except Exception as e:
            self.ai_queue.fail(task['id'], str(e))

    def add_scan_task(self, task_id: str, directory: str) -> bool:
        """添加扫描任务"""
        return self.scan_queue.enqueue({
            'task_id': task_id,
            'directory': directory,
            'type': 'scan'
        })

    def add_ai_task(self, item_id: int) -> bool:
        """添加AI识别任务"""
        return self.ai_queue.enqueue({
            'item_id': item_id,
            'type': 'ai_recognize'
        })


# 全局队列实例
scan_queue = ScanTaskQueue()


def auto_start_queue():
    """自动启动队列处理（在应用启动时调用）"""
    # 检查是否有未完成的任务
    status = scan_queue.scan_queue.get_status()
    ai_status = scan_queue.ai_queue.get_status()

    print(f"队列状态 - 扫描: {status}, AI: {ai_status}")

    # 如果有待处理任务，自动启动
    if status['pending'] > 0 or status['processing'] > 0 or \
       ai_status['pending'] > 0 or ai_status['processing'] > 0:
        print("发现未完成任务，自动启动队列处理...")
        scan_queue.start_worker()

    return scan_queue
