"""
将 additional_images 中的多图路径迁移到 MapImage 表

用法:
  # 预览（不执行）
  python manage.py migrate_additional_images --dry-run --all

  # 迁移指定地图
  python manage.py migrate_additional_images --map-id 8336

  # 迁移所有
  python manage.py migrate_additional_images --all
"""
import os
import time

from django.core.management.base import BaseCommand
from django.core.files.base import ContentFile

from map_api.models import HistoricalMap, MapImage
from map_api.services.map_image_processor import MapImageProcessor


class Command(BaseCommand):
    help = '将 additional_images 字段中的多图路径迁移为 MapImage 记录'

    def add_arguments(self, parser):
        parser.add_argument(
            '--map-id', type=int,
            help='只处理指定ID的地图'
        )
        parser.add_argument(
            '--all', action='store_true',
            help='处理所有含 additional_images 的记录'
        )
        parser.add_argument(
            '--dry-run', action='store_true',
            help='只统计不执行'
        )
        parser.add_argument(
            '--skip-existing', action='store_true', default=True,
            help='跳过已有 MapImage 记录的地图（默认开启）'
        )
        parser.add_argument(
            '--no-skip-existing', action='store_false', dest='skip_existing',
            help='不跳过已有 MapImage 记录的地图'
        )
        parser.add_argument(
            '--delay', type=float, default=0.3,
            help='每张图片处理后的延迟秒数（默认0.3）'
        )

    def handle(self, *args, **options):
        if not options['map_id'] and not options['all']:
            self.stdout.write(self.style.ERROR(
                '请指定 --map-id <ID> 或 --all'
            ))
            return

        # 构建查询
        qs = HistoricalMap.objects.exclude(additional_images='')
        qs = qs.exclude(additional_images__isnull=True)

        if options['map_id']:
            qs = qs.filter(id=options['map_id'])

        if options['skip_existing']:
            qs = qs.filter(images__isnull=True).distinct()

        total = qs.count()
        self.stdout.write(f'找到 {total} 条需要迁移的地图记录')

        if total == 0:
            self.stdout.write(self.style.WARNING('没有需要迁移的记录'))
            return

        success = 0
        failed = 0

        for i, hmap in enumerate(qs.iterator(), 1):
            paths = [p.strip() for p in hmap.additional_images.split(';') if p.strip()]
            if not paths:
                continue

            self.stdout.write(
                f'[{i}/{total}] 地图 {hmap.id}: {hmap.title} '
                f'({len(paths)} 张图片)'
            )

            if options['dry_run']:
                for p in paths:
                    exists = os.path.exists(p)
                    self.stdout.write(f'  {"✓" if exists else "✗"} {p}')
                continue

            images_created = 0
            existing_pages = set(
                hmap.images.values_list('page_number', flat=True)
            )
            for page_num, src_path in enumerate(paths, 1):
                # 跳过已有记录
                if page_num in existing_pages:
                    continue
                try:
                    result = self._process_one_image(
                        hmap, src_path, page_num, options['delay']
                    )
                    if result:
                        images_created += 1
                except Exception as e:
                    self.stdout.write(self.style.ERROR(
                        f'  第{page_num}页 错误: {e}'
                    ))

            # 更新 source_type
            if images_created > 1 and hmap.source_type != 'multi_independent':
                hmap.source_type = 'multi_independent'
                hmap.save(update_fields=['source_type'])

            self.stdout.write(self.style.SUCCESS(
                f'  完成: {images_created}/{len(paths)} 张图片已迁移'
            ))
            success += 1

        self.stdout.write(f'\n迁移完成: {success} 成功, {failed} 失败')

    def _process_one_image(self, hmap, src_path, page_num, delay):
        """处理单张图片: 转换 + 缩略图 + 创建 MapImage 记录"""
        if not os.path.exists(src_path):
            self.stdout.write(self.style.WARNING(
                f'  第{page_num}页: 文件不存在 {src_path}'
            ))
            return False

        # 转换为 JPG
        result = MapImageProcessor.convert_to_hd_jpg_safe(src_path)
        if not result['success']:
            self.stdout.write(self.style.ERROR(
                f'  第{page_num}页: 转换失败 - {result.get("error", "未知错误")}'
            ))
            return False

        jpg_path = result['output_path']

        try:
            # 生成缩略图
            thumb_io = MapImageProcessor.generate_thumbnail(jpg_path)

            # 计算文件哈希
            file_hash = MapImageProcessor._calculate_file_hash(jpg_path)

            # 获取尺寸和文件大小
            from PIL import Image as PILImage
            with PILImage.open(jpg_path) as img:
                w, h = img.size

            size_bytes = os.path.getsize(jpg_path)
            if size_bytes < 1024 * 1024:
                file_size_str = f'{size_bytes / 1024:.1f}KB'
            else:
                file_size_str = f'{size_bytes / (1024 * 1024):.1f}MB'

            # 创建 MapImage 记录
            map_image = MapImage(
                map=hmap,
                page_number=page_num,
                original_path=src_path,
                file_hash=file_hash,
                image_width=w,
                image_height=h,
                file_size=file_size_str,
            )

            # 保存图片文件
            with open(jpg_path, 'rb') as f:
                map_image.image.save(
                    f'page_{page_num}.jpg',
                    ContentFile(f.read()),
                    save=False
                )

            # 保存缩略图
            map_image.thumbnail.save(
                f'page_{page_num}_thumb.jpg',
                ContentFile(thumb_io.read()),
                save=False
            )

            map_image.save()

            self.stdout.write(self.style.SUCCESS(
                f'  第{page_num}页: {w}x{h} {file_size_str} ✓'
            ))

            return True

        finally:
            # 清理临时文件
            try:
                os.unlink(jpg_path)
            except OSError:
                pass

            time.sleep(delay)
