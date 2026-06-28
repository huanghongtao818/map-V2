"""
批量扫描地图目录
支持自定义目录路径，用于服务器端批量处理
优先级：有Word文档时以Word为准，无Word文档时以AI识别为准
已有记录就地更新（不跳过、不删除）
"""
import os
import time
from django.core.management.base import BaseCommand
from django.utils import timezone
from map_api.models_scan import MapScanTask
from map_api.services.scanner import MapDirectoryScanner
from map_api.services.ai_analyzer import MapAIAnalyzer


class Command(BaseCommand):
    help = '批量扫描地图目录并执行AI识别（有Word文档时以Word为准，已有记录就地更新）'

    def add_arguments(self, parser):
        parser.add_argument(
            'directory',
            type=str,
            help='地图文件夹所在的根目录（服务器路径）',
        )
        parser.add_argument(
            '--skip-existing',
            action='store_true',
            help='（已弃用，保留兼容）现在始终就地更新已有记录',
            default=True,
        )
        parser.add_argument(
            '--delay',
            type=float,
            default=3.0,
            help='每次AI识别之间的延迟（秒），默认3秒',
        )
        parser.add_argument(
            '--auto-start',
            action='store_true',
            help='自动开始识别（不等待确认）',
        )

    def handle(self, *args, **options):
        directory = options['directory']
        delay = options['delay']
        auto_start = options.get('auto_start', False)

        self.stdout.write('=' * 60)
        self.stdout.write(self.style.SUCCESS('批量地图扫描工具'))
        self.stdout.write('=' * 60)
        self.stdout.write(f'扫描目录: {directory}')
        self.stdout.write(f'更新策略: Word文档优先 / AI识别覆盖 / 就地更新')
        self.stdout.write(f'识别延迟: {delay}秒')
        self.stdout.write('=' * 60)

        # 验证目录
        if not os.path.exists(directory):
            self.stdout.write(self.style.ERROR(f'目录不存在: {directory}'))
            return

        if not os.path.isdir(directory):
            self.stdout.write(self.style.ERROR(f'路径不是目录: {directory}'))
            return

        # 确认开始
        if not auto_start:
            self.stdout.write(self.style.WARNING('\\n即将开始批量扫描，这将：'))
            self.stdout.write('  1. 扫描目录，检测图片和Word文档(.docx)')
            self.stdout.write('  2. 有Word文档时以Word标题/描述为准，AI只做分类')
            self.stdout.write('  3. 无Word文档时用AI识别结果更新记录')
            self.stdout.write('  4. 已有记录就地更新（不跳过、不删除）')
            confirm = input('\\n是否继续？(yes/no): ')
            if confirm.lower() not in ['yes', 'y']:
                self.stdout.write('操作已取消')
                return

        # 创建扫描任务
        self.stdout.write('\\n步骤 1: 创建扫描任务...')
        task = MapScanTask.objects.create(
            source_directory=directory,
            skip_existing=False,  # 不再跳过
            status='pending'
        )
        self.stdout.write(f'✓ 任务ID: {task.task_id}')

        # 扫描目录
        self.stdout.write('\\n步骤 2: 扫描目录...')
        scanner = MapDirectoryScanner(task)
        try:
            total_folders, found_folders = scanner.scan()
            self.stdout.write(f'✓ 发现 {total_folders} 个地图文件夹')
        except Exception as e:
            self.stdout.write(self.style.ERROR(f'✗ 扫描失败: {e}'))
            task.status = 'failed'
            task.error_log = str(e)
            task.save()
            return

        # 创建扫描项
        self.stdout.write('\\n步骤 3: 创建扫描项...')
        items_created = scanner.create_scan_items()
        self.stdout.write(f'✓ 创建了 {items_created} 个扫描项')

        if items_created == 0:
            self.stdout.write(self.style.WARNING('没有需要处理的地图文件夹'))
            task.status = 'completed'
            task.completed_at = timezone.now()
            task.save()
            return

        # 开始处理（分派Word/AI路径）
        self.stdout.write('\\n步骤 4: 开始处理...')
        self.stdout.write('=' * 60)

        analyzer = MapAIAnalyzer()

        pending_items = task.items.filter(status='pending')
        total_count = pending_items.count()
        processed_count = 0
        success_count = 0
        failed_count = 0
        word_count = 0
        update_count = 0

        self.stdout.write(f'待处理: {total_count} 个地图')
        self.stdout.write('')

        start_time = timezone.now()

        for item in pending_items:
            processed_count += 1
            progress = f'[{processed_count}/{total_count}]'

            try:
                # 判断处理路径：有Word文档走Word优先，否则走AI识别
                if item.docx_path and os.path.exists(item.docx_path):
                    # ===== Word 优先路径 =====
                    self.stdout.write(f'{progress} 处理(Word): {item.folder_name}...')
                    word_count += 1

                    from map_api.services.word_importer import WordMapImporter
                    word_importer = WordMapImporter()

                    folder_info = {
                        'folder_name': item.folder_name,
                        'folder_path': item.folder_path,
                        'docx_path': item.docx_path,
                        'image_files': [item.image_file],
                    }
                    word_result = word_importer.import_folder(folder_info)

                    if word_result.get('success'):
                        success_count += 1
                        # 更新ScanItem状态
                        from map_api.models import HistoricalMap
                        item.status = 'completed'
                        item.ai_confidence = 0.8
                        item.ai_result = word_result.get('ai_result', {})
                        if word_result.get('map_id'):
                            item.map_record = HistoricalMap.objects.get(id=word_result['map_id'])
                        item.save()

                        title = word_result.get('title', item.folder_name)
                        self.stdout.write(f'{progress} ✓(Word) {item.folder_name} → {title}')
                    else:
                        failed_count += 1
                        item.status = 'failed'
                        item.error_message = word_result.get('error', 'Word导入失败')
                        item.save()
                        self.stdout.write(self.style.ERROR(
                            f'{progress} ✗(Word) {item.folder_name} - {word_result.get("error", "")}'
                        ))

                else:
                    # ===== AI 识别路径 =====
                    is_update = bool(item.error_message and '现有记录ID' in item.error_message)
                    tag = '更新' if is_update else 'AI'
                    update_count += is_update
                    self.stdout.write(f'{progress} 处理({tag}): {item.folder_name}...')

                    success, error = analyzer.process_scan_item(item)

                    if success:
                        success_count += 1
                        self.stdout.write(f'{progress} ✓({tag}) {item.folder_name} - 置信度: {item.ai_confidence:.2f}')
                    else:
                        failed_count += 1
                        self.stdout.write(self.style.ERROR(f'{progress} ✗({tag}) {item.folder_name} - {error}'))

                # 延迟避免请求过快
                if processed_count < total_count:
                    time.sleep(delay)

            except Exception as e:
                failed_count += 1
                self.stdout.write(self.style.ERROR(f'{progress} ✗ {item.folder_name} - 异常: {e}'))

        # 更新任务状态
        end_time = timezone.now()
        duration = (end_time - start_time).total_seconds()

        task.status = 'completed'
        task.completed_at = end_time
        task.processed_count = processed_count
        task.success_count = success_count
        task.failed_count = failed_count
        task.save()

        # 显示统计结果
        self.stdout.write('')
        self.stdout.write('=' * 60)
        self.stdout.write(self.style.SUCCESS('批量扫描完成！'))
        self.stdout.write('=' * 60)
        self.stdout.write(f'总处理数: {processed_count}')
        self.stdout.write(f'  Word文档: {word_count}')
        self.stdout.write(f'  AI识别: {processed_count - word_count}')
        self.stdout.write(f'  更新已有: {update_count + word_count}')
        self.stdout.write(f'成功: {success_count}')
        self.stdout.write(f'失败: {failed_count}')
        if processed_count > 0:
            self.stdout.write(f'耗时: {duration:.1f} 秒 ({duration/60:.1f} 分钟)')
            self.stdout.write(f'平均每个: {duration/processed_count:.1f} 秒')
        self.stdout.write('=' * 60)
