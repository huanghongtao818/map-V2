"""
修复数据库中map_file和thumbnail路径格式的命令

用法：
    python manage.py fix_map_paths --dry-run  # 预览修改
    python manage.py fix_map_paths            # 执行修复
"""

from django.core.management.base import BaseCommand
from map_api.models import HistoricalMap
import os


class Command(BaseCommand):
    help = '修复数据库中map_file和thumbnail路径格式，确保符合PATH_STANDARD.md规范'

    def add_arguments(self, parser):
        parser.add_argument(
            '--dry-run',
            action='store_true',
            help='预览修改，不实际更新数据库',
        )
        parser.add_argument(
            '--check-only',
            action='store_true',
            help='只检查不修复，显示统计信息',
        )

    def handle(self, *args, **options):
        dry_run = options['dry_run']
        check_only = options['check_only']
        
        self.stdout.write('=' * 60)
        self.stdout.write('修复地图文件路径格式')
        self.stdout.write('=' * 60)
        self.stdout.write('')
        
        # 获取所有有文件的地图
        maps = HistoricalMap.objects.exclude(map_file='').exclude(map_file__isnull=True)
        total = maps.count()
        
        fixed_map_file = 0
        fixed_thumbnail = 0
        skipped_map_file = 0
        skipped_thumbnail = 0
        errors = []
        
        self.stdout.write(f'共找到 {total} 条记录需要检查')
        self.stdout.write('')
        
        for idx, map_obj in enumerate(maps, 1):
            self.stdout.write(f'[{idx}/{total}] 处理 ID={map_obj.id}: {map_obj.title[:50]}')
            
            # 修复map_file路径
            if map_obj.map_file:
                try:
                    original_path = str(map_obj.map_file)
                    fixed_path = self._fix_path(original_path, is_thumbnail=False)
                    
                    if fixed_path != original_path:
                        if check_only:
                            self.stdout.write(f'  需要修复 map_file: {original_path[:60]}')
                            self.stdout.write(f'              → {fixed_path[:60]}')
                        elif not dry_run:
                            map_obj.map_file = fixed_path
                            map_obj.save(update_fields=['map_file'])
                            self.stdout.write(self.style.SUCCESS(f'  ✓ 修复 map_file'))
                        else:
                            self.stdout.write(f'  [预览] 将修复 map_file: {original_path[:60]} → {fixed_path[:60]}')
                        fixed_map_file += 1
                    else:
                        skipped_map_file += 1
                except Exception as e:
                    errors.append(f"ID={map_obj.id} map_file: {str(e)}")
                    self.stdout.write(self.style.ERROR(f'  ✗ map_file处理失败: {str(e)}'))
            
            # 修复thumbnail路径
            if map_obj.thumbnail:
                try:
                    original_path = str(map_obj.thumbnail)
                    fixed_path = self._fix_path(original_path, is_thumbnail=True)
                    
                    if fixed_path != original_path:
                        if check_only:
                            self.stdout.write(f'  需要修复 thumbnail: {original_path[:60]}')
                            self.stdout.write(f'                → {fixed_path[:60]}')
                        elif not dry_run:
                            map_obj.thumbnail = fixed_path
                            map_obj.save(update_fields=['thumbnail'])
                            self.stdout.write(self.style.SUCCESS(f'  ✓ 修复 thumbnail'))
                        else:
                            self.stdout.write(f'  [预览] 将修复 thumbnail: {original_path[:60]} → {fixed_path[:60]}')
                        fixed_thumbnail += 1
                    else:
                        skipped_thumbnail += 1
                except Exception as e:
                    errors.append(f"ID={map_obj.id} thumbnail: {str(e)}")
                    self.stdout.write(self.style.ERROR(f'  ✗ thumbnail处理失败: {str(e)}'))
        
        # 输出统计信息
        self.stdout.write('')
        self.stdout.write('=' * 60)
        self.stdout.write('修复统计')
        self.stdout.write('=' * 60)
        self.stdout.write(f'总计: {total} 条记录')
        self.stdout.write(f'map_file - 修复: {fixed_map_file}, 跳过: {skipped_map_file}')
        self.stdout.write(f'thumbnail - 修复: {fixed_thumbnail}, 跳过: {skipped_thumbnail}')
        
        if errors:
            self.stdout.write('')
            self.stdout.write(self.style.ERROR(f'错误数: {len(errors)}'))
            for error in errors[:10]:  # 只显示前10个错误
                self.stdout.write(self.style.ERROR(f'  - {error}'))
        
        if check_only:
            self.stdout.write('')
            self.stdout.write(self.style.WARNING('仅检查模式，未修改数据库'))
        elif dry_run:
            self.stdout.write('')
            self.stdout.write(self.style.WARNING('预览模式，未修改数据库'))
            self.stdout.write('使用 --dry-run=false 来执行实际修复')
        else:
            self.stdout.write('')
            self.stdout.write(self.style.SUCCESS('✓ 修复完成'))
    
    def _fix_path(self, path: str, is_thumbnail: bool = False) -> str:
        """
        修复路径格式，确保符合规范：
        - 移除/media/前缀
        - 确保有maps/或thumbnails/前缀
        - 返回相对于MEDIA_ROOT的路径
        """
        if not path:
            return path
        
        # 移除/media/前缀
        if path.startswith('/media/'):
            path = path[7:]
        elif path.startswith('media/'):
            path = path[6:]
        
        # 判断应该是maps还是thumbnails
        if is_thumbnail:
            # 缩略图：确保以thumbnails/开头
            if not path.startswith('thumbnails/'):
                path = 'thumbnails/' + path
        else:
            # 地图文件：确保以maps/开头（如果不是thumbnails）
            if not path.startswith('maps/') and not path.startswith('thumbnails/'):
                path = 'maps/' + path
        
        return path
