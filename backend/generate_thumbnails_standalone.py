#!/usr/bin/env python3
"""
独立的缩略图生成脚本
可以直接运行，不依赖Django管理命令系统
"""
import os
import sys
from pathlib import Path

# 添加项目路径
BASE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE_DIR))

# 设置Django环境
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'historical_map.settings')

import django
django.setup()

from django.conf import settings
from django.core.files import File
from django.db.models import Q
from PIL import Image
from io import BytesIO
from map_api.models import HistoricalMap

def get_map_file_path(map_obj):
    """获取地图文件的完整路径"""
    map_file = map_obj.map_file
    
    if not map_file:
        return None
    
    # 如果是字符串路径（相对路径）
    if isinstance(map_file, str):
        # 处理可能的路径格式
        if map_file.startswith('maps/'):
            full_path = os.path.join(settings.MEDIA_ROOT, map_file)
        else:
            path_with_maps = os.path.join('maps', map_file)
            full_path = os.path.join(settings.MEDIA_ROOT, path_with_maps)
            
            if not os.path.exists(full_path):
                full_path = os.path.join(settings.MEDIA_ROOT, map_file)
        
        return full_path if os.path.exists(full_path) else None
    
    # 如果是FileField对象
    if hasattr(map_file, 'path'):
        return map_file.path
    
    return None

def is_image_file(file_path):
    """检查文件是否是图片"""
    ext = os.path.splitext(file_path)[1].lower()
    image_extensions = ['.jpg', '.jpeg', '.png', '.gif', '.bmp', '.tiff', '.tif', '.webp']
    return ext in image_extensions

def generate_thumbnail(source_path, map_id, width=300, quality=85):
    """生成缩略图"""
    try:
        # 打开原始图片
        with Image.open(source_path) as img:
            # 转换为RGB模式（处理RGBA等）
            if img.mode in ('RGBA', 'LA', 'P'):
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
        print(f'    生成缩略图时出错: {str(e)}')
        return None

def main():
    import argparse
    
    parser = argparse.ArgumentParser(description='批量生成地图缩略图')
    parser.add_argument('--dry-run', action='store_true', help='预览模式，不实际生成')
    parser.add_argument('--map-id', type=int, help='只处理指定ID的地图')
    parser.add_argument('--force', action='store_true', help='强制重新生成已存在的缩略图')
    parser.add_argument('--width', type=int, default=300, help='缩略图宽度（默认300）')
    parser.add_argument('--quality', type=int, default=85, help='JPEG质量（默认85）')
    
    args = parser.parse_args()
    
    print('=' * 60)
    print('开始生成缩略图...')
    print('=' * 60)
    
    # 查询需要生成缩略图的地图
    queryset = HistoricalMap.objects.filter(
        map_file__isnull=False
    ).exclude(map_file='')
    
    if args.map_id:
        queryset = queryset.filter(id=args.map_id)
    
    if not args.force:
        queryset = queryset.filter(Q(thumbnail__isnull=True) | Q(thumbnail=''))
    
    total = queryset.count()
    print(f'\n找到 {total} 条需要生成缩略图的记录')
    
    if total == 0:
        print('没有需要处理的记录')
        return
    
    if args.dry_run:
        print('预览模式：不会实际生成文件\n')
    
    success_count = 0
    error_count = 0
    skipped_count = 0
    
    for idx, map_obj in enumerate(queryset, 1):
        print(f'\n[{idx}/{total}] 处理 ID={map_obj.id}: {map_obj.title}')
        
        try:
            # 获取原始文件路径
            map_file_path = get_map_file_path(map_obj)
            
            if not map_file_path or not os.path.exists(map_file_path):
                print(f'  ✗ 文件不存在: {map_obj.map_file}')
                error_count += 1
                continue
            
            # 检查文件是否是图片
            if not is_image_file(map_file_path):
                print(f'  ⚠ 跳过非图片文件: {map_obj.map_file}')
                skipped_count += 1
                continue
            
            # 检查缩略图是否已存在
            if not args.force and map_obj.thumbnail:
                thumb_path = map_obj.thumbnail.path if hasattr(map_obj.thumbnail, 'path') else None
                if thumb_path and os.path.exists(thumb_path):
                    print(f'  ⚠ 缩略图已存在，跳过')
                    skipped_count += 1
                    continue
            
            if args.dry_run:
                print(f'  ✓ 预览：将生成缩略图 {map_obj.id}_thumb.jpg')
                success_count += 1
                continue
            
            # 生成缩略图
            thumbnail_path = generate_thumbnail(
                map_file_path, 
                map_obj.id, 
                args.width, 
                args.quality
            )
            
            if thumbnail_path:
                # 更新数据库
                with open(thumbnail_path, 'rb') as f:
                    thumb_filename = f"{map_obj.id}_thumb.jpg"
                    map_obj.thumbnail.save(thumb_filename, File(f), save=False)
                    map_obj.save()
                
                print(f'  ✓ 成功生成缩略图')
                success_count += 1
            else:
                print(f'  ✗ 生成缩略图失败')
                error_count += 1
                
        except Exception as e:
            print(f'  ✗ 处理失败: {str(e)}')
            import traceback
            traceback.print_exc()
            error_count += 1
    
    # 输出统计
    print('\n' + '=' * 60)
    print('处理完成！')
    print(f'  成功: {success_count} 条')
    print(f'  失败: {error_count} 条')
    print(f'  跳过: {skipped_count} 条')
    print(f'  总计: {total} 条')
    print('=' * 60)

if __name__ == '__main__':
    main()

