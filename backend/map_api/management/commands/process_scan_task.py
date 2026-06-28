"""
Django管理命令：处理扫描任务的AI识别
使用方法：
python manage.py process_scan_task <task_id>
python manage.py process_scan_task --all
python manage.py process_scan_task --task=SCAN-xxx --daemon
"""
import time
import signal
import sys
from django.core.management.base import BaseCommand
from django.utils import timezone
from map_api.models_scan import MapScanTask, MapScanItem
from map_api.services.ai_analyzer import MapAIAnalyzer


class Command(BaseCommand):
    help = '处理扫描任务的AI识别'

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._running = True
        signal.signal(signal.SIGINT, self._signal_handler)
        signal.signal(signal.SIGTERM, self._signal_handler)

    def _signal_handler(self, signum, frame):
        """处理中断信号"""
        self.stdout.write(self.style.WARNING('\n收到中断信号，正在安全退出...'))
        self._running = False

    def add_arguments(self, parser):
        parser.add_argument(
            'task_id',
            type=str,
            nargs='?',
            help='扫描任务ID'
        )
        parser.add_argument(
            '--all',
            action='store_true',
            help='处理所有待处理的任务'
        )
        parser.add_argument(
            '--daemon',
            action='store_true',
            help='守护进程模式，持续处理任务'
        )
        parser.add_argument(
            '--interval',
            type=int,
            default=5,
            help='守护进程模式下的检查间隔（秒）'
        )

    def handle(self, *args, **options):
        task_id = options.get('task_id')
        process_all = options.get('all')
        daemon_mode = options.get('daemon')
        interval = options.get('interval', 5)

        if daemon_mode:
            self._run_daemon(interval)
        elif process_all:
            self._process_all_pending()
        elif task_id:
            self._process_single_task(task_id)
        else:
            self.stdout.write(self.style.ERROR('请提供 task_id 或使用 --all/--daemon 参数'))

    def _process_single_task(self, task_id):
        """处理单个任务"""
        try:
            task = MapScanTask.objects.get(task_id=task_id)
        except MapScanTask.DoesNotExist:
            self.stdout.write(self.style.ERROR(f'任务不存在: {task_id}'))
            return

        self.stdout.write(f'开始处理任务: {task_id}')
        self.stdout.write(f'源目录: {task.source_directory}')
        self.stdout.write(f'待处理项: {task.items.filter(status="pending").count()}')

        analyzer = MapAIAnalyzer()
        if not analyzer.is_configured():
            self.stdout.write(self.style.ERROR('API密钥未配置，请设置ANTHROPIC_AUTH_TOKEN环境变量'))
            return

        processed = 0
        failed = 0

        while self._running:
            # 获取下一个待处理项
            item = task.items.filter(status='pending').first()

            if not item:
                # 检查是否有正在处理的项
                processing = task.items.filter(status='processing').count()
                if processing == 0:
                    # 所有任务完成
                    break
                else:
                    self.stdout.write(f'等待 {processing} 个处理中的任务完成...')
                    time.sleep(2)
                    continue

            # 处理扫描项
            self.stdout.write(f'处理: {item.folder_name}...', ending='\r')
            success, error = analyzer.process_scan_item(item)

            if success:
                processed += 1
                self.stdout.write(f'✓ {item.folder_name} - 置信度: {item.ai_confidence:.2f}')
            else:
                failed += 1
                self.stdout.write(self.style.ERROR(f'✗ {item.folder_name} - {error}'))

            # 检查任务状态
            task.refresh_from_db()
            if task.status == 'paused':
                self.stdout.write(self.style.WARNING('任务已暂停'))
                break

        # 更新任务状态
        task.refresh_from_db()
        pending = task.items.filter(status='pending').count()
        processing = task.items.filter(status='processing').count()

        if pending == 0 and processing == 0:
            task.status = 'completed'
            task.completed_at = timezone.now()
            task.save()
            self.stdout.write(self.style.SUCCESS(f'\n任务完成! 成功: {processed}, 失败: {failed}'))
        else:
            self.stdout.write(f'\n任务暂停: 待处理 {pending}, 处理中 {processing}')

    def _process_all_pending(self):
        """处理所有待处理的任务"""
        tasks = MapScanTask.objects.filter(status='processing')

        if not tasks:
            self.stdout.write('没有待处理的任务')
            return

        self.stdout.write(f'找到 {tasks.count()} 个待处理的任务')

        for task in tasks:
            if not self._running:
                break
            self._process_single_task(task.task_id)

    def _run_daemon(self, interval):
        """守护进程模式"""
        self.stdout.write(self.style.SUCCESS(f'启动守护进程，检查间隔: {interval}秒'))
        self.stdout.write('按 Ctrl+C 停止')

        while self._running:
            try:
                # 查找待处理的任务
                tasks = MapScanTask.objects.filter(status='processing')

                if tasks.exists():
                    self.stdout.write(f'\n发现 {tasks.count()} 个待处理任务')

                    for task in tasks:
                        if not self._running:
                            break
                        self._process_single_task(task.task_id)
                else:
                    self.stdout.write(f'[{timezone.now().strftime("%H:%M:%S")}] 无待处理任务，等待...', end='\r')

                time.sleep(interval)

            except Exception as e:
                self.stdout.write(self.style.ERROR(f'处理出错: {str(e)}'))
                time.sleep(interval)

        self.stdout.write('\n守护进程已停止')
