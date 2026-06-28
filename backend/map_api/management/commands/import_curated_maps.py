"""
Django管理命令：Word+AI批量导入已整理地图
从每个文件夹的Word文档提取人工确认信息，结合AI图片分析分类

使用方法:
python manage.py import_curated_maps '/path/to/武汉古旧舆图（整理版）' --auto-start
python manage.py import_curated_maps '/path/to/1—78胡存璐' --auto-start
"""
import os
import time
from django.core.management.base import BaseCommand
from map_api.services.word_importer import WordMapImporter


class Command(BaseCommand):
    help = 'Word+AI批量导入已整理地图（Word文档+图片文件夹）'

    def add_arguments(self, parser):
        parser.add_argument(
            'directory',
            type=str,
            help='地图文件夹根目录（如 武汉古旧舆图（整理版） 或其子目录）'
        )
        parser.add_argument(
            '--auto-start',
            action='store_true',
            help='自动开始，不等待确认'
        )
        parser.add_argument(
            '--delay',
            type=float,
            default=3.0,
            help='AI调用间隔秒数（默认3秒）'
        )
        parser.add_argument(
            '--include-no-image',
            action='store_true',
            default=False,
            help='包含没有图片的文件夹（默认跳过）'
        )
        parser.add_argument(
            '--log-dir',
            type=str,
            default='',
            help='日志输出目录（默认在数据目录下创建import_logs）'
        )

    def handle(self, *args, **options):
        directory = options['directory']
        auto_start = options['auto_start']
        delay = options['delay']
        include_no_image = options['include_no_image']
        log_dir = options['log_dir']

        self.stdout.write('=' * 50)
        self.stdout.write(self.style.SUCCESS('Word+AI 已整理地图批量导入'))
        self.stdout.write('=' * 50)
        self.stdout.write(f'目录: {directory}')
        self.stdout.write(f'包含无图: {include_no_image}')
        self.stdout.write(f'AI间隔: {delay}秒')

        if not os.path.exists(directory):
            self.stdout.write(self.style.ERROR(f'目录不存在: {directory}'))
            return

        importer = WordMapImporter()

        if not importer.is_configured():
            self.stdout.write(self.style.ERROR(
                'API密钥未配置，请设置 ANTHROPIC_AUTH_TOKEN 环境变量'
            ))
            return

        # 扫描
        self.stdout.write('\n步骤 1: 扫描目录...')
        folders = importer.scan_folders(directory, skip_no_image=not include_no_image)

        if not folders:
            self.stdout.write(self.style.WARNING('未发现含Word文档的文件夹'))
            return

        self.stdout.write(f'发现 {len(folders)} 个文件夹待处理')

        # 确认
        if not auto_start:
            self.stdout.write(self.style.WARNING(f'\n即将处理 {len(folders)} 个文件夹'))
            confirm = input('是否继续？(yes/no): ')
            if confirm.lower() not in ['yes', 'y']:
                self.stdout.write('已取消')
                return

        # 日志
        if not log_dir:
            log_dir = os.path.join(directory, 'import_logs')
        importer.setup_logging(log_dir)

        # 导入
        self.stdout.write(f'\n步骤 2: 开始导入...\n')

        success_count = 0
        skip_count = 0
        fail_count = 0

        for i, folder_info in enumerate(folders, 1):
            prefix = f'[{i}/{len(folders)}]'
            self.stdout.write(f'{prefix} {folder_info["folder_name"]}')

            result = importer.import_folder(folder_info)

            if result.get('success'):
                if result.get('skipped'):
                    skip_count += 1
                    self.stdout.write(f'  → 跳过: {result.get("error", "")}')
                else:
                    success_count += 1
                    self.stdout.write(self.style.SUCCESS(
                        f'  → OK ID:{result.get("map_id")} '
                        f'{result.get("map_type", "")} '
                        f'({result.get("duration", 0):.1f}s)'
                    ))
            else:
                fail_count += 1
                self.stdout.write(self.style.ERROR(
                    f'  → 失败: {result.get("error", "")}'
                ))

            importer.log_result(folder_info['folder_name'], result)

            if i < len(folders) and delay > 0:
                time.sleep(delay)

        # 汇总
        importer.write_summary()
        self.stdout.write(f'\n完成: 成功={success_count} 跳过={skip_count} 失败={fail_count}')
