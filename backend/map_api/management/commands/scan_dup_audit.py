"""
去重审计管理命令

用法:
    python manage.py scan_dup_audit '/path/to/地图根目录'
    python manage.py scan_dup_audit '/path/to/地图根目录' --output logs/dup_audit
"""
import os

from django.core.management.base import BaseCommand

from map_api.services.dup_auditor import DupAuditor


class Command(BaseCommand):
    help = '审计地图目录去重：MD5 去重 + 切片文件夹识别，输出 CSV 报告（只读不写库）'

    def add_arguments(self, parser):
        parser.add_argument(
            'directory',
            type=str,
            help='地图文件夹根目录（服务器路径）',
        )
        parser.add_argument(
            '--output',
            type=str,
            default='logs/dup_audit',
            help='CSV 输出目录，默认 logs/dup_audit',
        )

    def handle(self, *args, **options):
        directory = options['directory']
        output_dir = options['output']

        self.stdout.write('=' * 60)
        self.stdout.write(self.style.SUCCESS('地图目录去重审计'))
        self.stdout.write('=' * 60)
        self.stdout.write(f'扫描目录: {directory}')
        self.stdout.write(f'输出目录: {output_dir}')
        self.stdout.write('=' * 60)

        if not os.path.exists(directory):
            self.stdout.write(self.style.ERROR(f'目录不存在: {directory}'))
            return

        auditor = DupAuditor()
        result = auditor.audit(directory)

        csv_paths = auditor.write_csv_reports(result, output_dir)

        summary = result['summary']
        self.stdout.write('')
        self.stdout.write('=' * 60)
        self.stdout.write(self.style.SUCCESS('审计完成！'))
        self.stdout.write('=' * 60)
        self.stdout.write(f'总文件数: {summary["total_files"]}')
        self.stdout.write(f'  唯一文件: {summary["canonical_count"]}')
        self.stdout.write(f'  重复文件: {summary["duplicate_count"]}')
        self.stdout.write(f'  切片文件夹: {summary["tile_folder_count"]}')
        self.stdout.write(f'总大小: {summary["total_size_mb"]} MB')
        self.stdout.write('')
        self.stdout.write('输出文件:')
        for name, path in csv_paths.items():
            self.stdout.write(f'  {name}: {path}')
        self.stdout.write('=' * 60)
