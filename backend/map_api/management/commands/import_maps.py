"""
Django管理命令：批量导入地图数据
使用方法：
python manage.py import_maps --json_file sample_maps.json
python manage.py import_maps --word_content "复制粘贴的Word内容"
"""

import json
import os
from django.core.management.base import BaseCommand
from map_api.map_importer import MapDataImporter


class Command(BaseCommand):
    help = '批量导入地图数据到数据库'

    def add_arguments(self, parser):
        parser.add_argument(
            '--json_file',
            type=str,
            help='JSON文件路径',
            default=None
        )
        parser.add_argument(
            '--word_content',
            type=str,
            help='Word文档内容（直接粘贴文本）',
            default=None
        )
        parser.add_argument(
            '--create_sample',
            action='store_true',
            help='创建示例JSON数据文件'
        )

    def handle(self, *args, **options):
        importer = MapDataImporter()

        if options['create_sample']:
            self.stdout.write(self.style.SUCCESS('创建示例JSON数据文件...'))
            importer.create_sample_json()
            return

        # 处理JSON文件导入
        if options['json_file']:
            json_file = options['json_file']
            if not os.path.exists(json_file):
                self.stdout.write(self.style.ERROR(f'文件不存在: {json_file}'))
                return

            self.stdout.write(f'正在读取JSON文件: {json_file}')
            with open(json_file, 'r', encoding='utf-8') as f:
                maps_data = json.load(f)

            self.stdout.write(f'找到 {len(maps_data)} 个地图数据，开始导入...')

        # 处理Word内容导入
        elif options['word_content']:
            word_content = options['word_content']
            self.stdout.write('正在解析Word文档内容...')
            maps_data = importer.parse_word_content(word_content)
            self.stdout.write(f'解析出 {len(maps_data)} 个地图数据，开始导入...')

        else:
            self.stdout.write(self.style.ERROR('请提供 --json_file 或 --word_content 参数'))
            self.stdout.write('使用示例:')
            self.stdout.write('python manage.py import_maps --json_file sample_maps.json')
            self.stdout.write('python manage.py import_maps --word_content "地图标题\\n年代: 1708年\\n制图者: XXX"')
            return

        # 执行导入
        try:
            created_ids = importer.json_to_database(maps_data)
            self.stdout.write(
                self.style.SUCCESS(
                    f'✅ 导入完成！成功创建 {len(created_ids)} 个地图记录'
                )
            )
            if created_ids:
                self.stdout.write(f'创建的地图ID: {created_ids}')
        except Exception as e:
            self.stdout.write(self.style.ERROR(f'❌ 导入失败: {str(e)}'))
            raise