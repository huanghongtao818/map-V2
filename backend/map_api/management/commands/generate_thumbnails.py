"""
Django管理命令：批量生成地图缩略图
用于为已有地图文件生成缩略图
使用方法：
python manage.py generate_thumbnails [--dry-run] [--map-id ID] [--force]
"""
import os
from django.core.management.base import BaseCommand
from django.core.files import File
from django.conf import settings
from PIL import Image
from io import BytesIO
from map_api.models import HistoricalMap


class Command(BaseCommand):
    help = '批量生成地图缩略图'

    def add_arguments(self, parser):
        parser.add_argument(
            '--dry-run',
            action='store_true',
            help='预览模式，不实际生成和保存缩略图'
        )
        parser.add_argument(
            '--map-id',
            type=int,
            help='只处理指定ID的地图（用于测试）',
            default=None
        )
        parser.add_argument(
            '--force',
            action='store_true',
            help='强制重新生成已存在的缩略图'
        )
        parser.add_argument(
            '--width',
            type=int,
            default=300,
            help='缩略图宽度（像素），默认300'
        )
        parser.add_argument(
            '--quality',
            type=int,
            default=85,
            help='JPEG质量（1-100），默认85'
        )

    def handle(self, *args, **options):
        dry_run = options['dry_run']
        map_id = options['map_id']
        force = options['force']
        thumb_width = options['width']
        quality = options['quality']

        self.stdout.write(self.style.SUCCESS('开始生成缩略图...'))
        
        # 查询需要生成缩略图的地图
        queryset = HistoricalMap.objects.filter(
            map_file__isnull=False
        ).exclude(map_file='')
        
        if map_id:
            queryset = queryset.filter(id=map_id)
        
        if not force:
            # 只处理没有缩略图的记录
            from django.db.models import Q
            queryset = queryset.filter(Q(thumbnail__isnull=True) | Q(thumbnail=''))
        
        total = queryset.count()
        self.stdout.write(f'找到 {total} 条需要生成缩略图的记录')
        
        if total == 0:
            self.stdout.write(self.style.WARNING('没有需要处理的记录'))
            return
        
        if dry_run:
            self.stdout.write(self.style.WARNING('预览模式：不会实际生成文件'))
        
        success_count = 0
        error_count = 0
        skipped_count = 0
        
        for idx, map_obj in enumerate(queryset, 1):
            self.stdout.write(f'\n[{idx}/{total}] 处理 ID={map_obj.id}: {map_obj.title}')
            
            try:
                # 获取原始文件路径
                map_file_path = self._get_map_file_path(map_obj)
                
                if not map_file_path or not os.path.exists(map_file_path):
                    self.stdout.write(self.style.ERROR(f'  ✗ 文件不存在: {map_obj.map_file}'))
                    error_count += 1
                    continue
                
                # 检查文件是否是图片
                if not self._is_image_file(map_file_path):
                    self.stdout.write(self.style.WARNING(f'  ⚠ 跳过非图片文件: {map_obj.map_file}'))
                    skipped_count += 1
                    continue
                
                # 检查缩略图是否已存在
                if not force and map_obj.thumbnail:
                    thumb_path = map_obj.thumbnail.path if hasattr(map_obj.thumbnail, 'path') else None
                    if thumb_path and os.path.exists(thumb_path):
                        self.stdout.write(self.style.WARNING(f'  ⚠ 缩略图已存在，跳过'))
                        skipped_count += 1
                        continue
                
                if dry_run:
                    self.stdout.write(f'  ✓ 预览：将生成缩略图 {map_obj.id}_thumb.jpg')
                    success_count += 1
                    continue
                
                # 生成缩略图
                thumbnail_path = self._generate_thumbnail(
                    map_file_path, 
                    map_obj.id, 
                    thumb_width, 
                    quality
                )
                
                if thumbnail_path:
                    # 更新数据库
                    with open(thumbnail_path, 'rb') as f:
                        thumb_filename = f"{map_obj.id}_thumb.jpg"
                        map_obj.thumbnail.save(thumb_filename, File(f), save=False)
                        map_obj.save()
                    
                    self.stdout.write(self.style.SUCCESS(f'  ✓ 成功生成缩略图'))
                    success_count += 1
                else:
                    self.stdout.write(self.style.ERROR(f'  ✗ 生成缩略图失败'))
                    error_count += 1
                    
            except Exception as e:
                self.stdout.write(self.style.ERROR(f'  ✗ 处理失败: {str(e)}'))
                error_count += 1
        
        # 输出统计
        self.stdout.write('\n' + '=' * 60)
        self.stdout.write(self.style.SUCCESS(f'处理完成！'))
        self.stdout.write(f'  成功: {success_count} 条')
        self.stdout.write(f'  失败: {error_count} 条')
        self.stdout.write(f'  跳过: {skipped_count} 条')
        self.stdout.write(f'  总计: {total} 条')
        self.stdout.write('=' * 60)

    def _get_map_file_path(self, map_obj):
        """获取地图文件的完整路径"""
        map_file = map_obj.map_file
        
        if not map_file:
            return None
        
        # 如果是字符串路径（相对路径）
        if isinstance(map_file, str):
            # 处理可能的路径格式
            if map_file.startswith('maps/'):
                # 已有maps/前缀
                full_path = os.path.join(settings.MEDIA_ROOT, map_file)
            else:
                # 没有maps/前缀，尝试添加
                path_with_maps = os.path.join('maps', map_file)
                full_path = os.path.join(settings.MEDIA_ROOT, path_with_maps)
                
                # 如果带maps/前缀的路径不存在，尝试直接使用原路径
                if not os.path.exists(full_path):
                    full_path = os.path.join(settings.MEDIA_ROOT, map_file)
            
            return full_path if os.path.exists(full_path) else None
        
        # 如果是FileField对象
        if hasattr(map_file, 'path'):
            return map_file.path
        
        return None

    def _is_image_file(self, file_path):
        """检查文件是否是图片"""
        ext = os.path.splitext(file_path)[1].lower()
        image_extensions = ['.jpg', '.jpeg', '.png', '.gif', '.bmp', '.tiff', '.tif', '.webp']
        return ext in image_extensions

    def _generate_thumbnail(self, source_path, map_id, width, quality):
        """生成缩略图"""
        try:
            # 打开原始图片
            with Image.open(source_path) as img:
                # 转换为RGB模式（处理RGBA等）
                if img.mode in ('RGBA', 'LA', 'P'):
                    # 创建白色背景
                    background = Image.new('RGB', img.size, (255, 255, 255))
                    if img.mode == 'P':
                        img = img.convert('RGBA')
                    background.paste(img, mask=img.split()[-1] if img.mode == 'RGBA' else None)
                    img = background
                elif img.mode != 'RGB':
                    img = img.convert('RGB')
                
                # 计算缩略图尺寸，保持宽高比
                ratio = width / float(img.size[0])
                height = int(float(img.size[1]) * ratio)
                
                # 生成缩略图
                img.thumbnail((width, height), Image.Resampling.LANCZOS)
                
                # 保存到临时内存
                thumb_io = BytesIO()
                img.save(thumb_io, format='JPEG', quality=quality, optimize=True)
                thumb_io.seek(0)
                
                # 保存到文件
                thumb_dir = os.path.join(settings.MEDIA_ROOT, 'thumbnails')
                os.makedirs(thumb_dir, exist_ok=True)
                
                thumb_filename = f"{map_id}_thumb.jpg"
                thumb_path = os.path.join(thumb_dir, thumb_filename)
                
                with open(thumb_path, 'wb') as f:
                    f.write(thumb_io.getvalue())
                
                return thumb_path
                
        except Exception as e:
            self.stdout.write(self.style.ERROR(f'    生成缩略图时出错: {str(e)}'))
            return None

