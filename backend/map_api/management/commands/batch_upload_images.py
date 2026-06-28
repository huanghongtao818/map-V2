"""
Django管理命令：批量上传地图图片
用于在导入地图数据后，批量上传对应的图片文件
使用方法：
python manage.py batch_upload_images --image_dir "../images" --start_id 9
"""
import os
from django.core.management.base import BaseCommand
from django.core.files import File
from map_api.models import HistoricalMap


class Command(BaseCommand):
    help = '批量上传地图图片文件'

    def add_arguments(self, parser):
        parser.add_argument(
            '--image_dir',
            type=str,
            help='图片文件所在目录',
            required=True
        )
        parser.add_argument(
            '--start_id',
            type=int,
            help='起始地图ID（从哪个ID开始匹配）',
            default=None
        )
        parser.add_argument(
            '--pattern',
            type=str,
            help='文件名匹配模式（如：map{:03d}.jpg），默认：map{:03d}.jpg',
            default='map{:03d}.jpg'
        )
        parser.add_argument(
            '--dry_run',
            action='store_true',
            help='预览模式，不实际上传'
        )

    def handle(self, *args, **options):
        image_dir = options['image_dir']
        start_id = options['start_id']
        pattern = options['pattern']
        dry_run = options['dry_run']

        if not os.path.exists(image_dir):
            self.stdout.write(self.style.ERROR(f'目录不存在: {image_dir}'))
            return

        if not os.path.isdir(image_dir):
            self.stdout.write(self.style.ERROR(f'不是有效目录: {image_dir}'))
            return

        # 获取需要上传的地图
        if start_id:
            maps = HistoricalMap.objects.filter(id__gte=start_id).order_by('id')
        else:
            maps = HistoricalMap.objects.filter(
                map_file__isnull=True
            ).order_by('id')

        if not maps.exists():
            self.stdout.write(self.style.WARNING('没有找到需要上传图片的地图'))
            return

        self.stdout.write(f'找到 {maps.count()} 个需要上传图片的地图')

        if dry_run:
            self.stdout.write(self.style.WARNING('\n=== 预览模式（不会实际上传）==='))

        uploaded_count = 0
        skipped_count = 0

        for idx, map_obj in enumerate(maps, start=1):
            # 生成文件名
            if '{:03d}' in pattern:
                filename = pattern.format(idx)
            else:
                filename = pattern.format(map_number=idx, map_id=map_obj.id)
            
            image_path = os.path.join(image_dir, filename)

            if not os.path.exists(image_path):
                self.stdout.write(
                    self.style.WARNING(f'跳过 {map_obj.title} (ID: {map_obj.id}) - 文件不存在: {filename}')
                )
                skipped_count += 1
                continue

            if dry_run:
                self.stdout.write(
                    f'[预览] {map_obj.title} (ID: {map_obj.id}) -> {filename}'
                )
                uploaded_count += 1
                continue

            # 实际上传
            try:
                with open(image_path, 'rb') as f:
                    map_obj.map_file.save(filename, File(f), save=True)
                
                self.stdout.write(
                    self.style.SUCCESS(
                        f'✅ 已上传: {map_obj.title} (ID: {map_obj.id}) -> {filename}'
                    )
                )
                uploaded_count += 1

            except Exception as e:
                self.stdout.write(
                    self.style.ERROR(
                        f'❌ 上传失败: {map_obj.title} (ID: {map_obj.id}) - {str(e)}'
                    )
                )
                skipped_count += 1

        # 总结
        self.stdout.write('\n' + '='*50)
        if dry_run:
            self.stdout.write(f'预览完成：{uploaded_count} 个文件待上传，{skipped_count} 个文件缺失')
        else:
            self.stdout.write(
                self.style.SUCCESS(
                    f'上传完成：成功上传 {uploaded_count} 个文件，跳过 {skipped_count} 个文件'
                )
            )

