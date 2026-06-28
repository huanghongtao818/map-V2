#!/usr/bin/env python3
"""
直接生成缩略图的脚本（不依赖Django）
使用SQLite直接操作数据库，使用PIL生成缩略图
"""
import os
import sqlite3
import sys
from pathlib import Path
from PIL import Image
from io import BytesIO

# 配置
DB_PATH = '/mnt/part2/map-V2/backend/db.sqlite3'
MEDIA_ROOT = '/mnt/part2/map-V2/backend/media'
THUMB_WIDTH = 300
THUMB_QUALITY = 85

def get_map_file_path(map_file_str):
    """获取地图文件的完整路径"""
    if not map_file_str:
        return None
    
    # 处理可能的路径格式
    if map_file_str.startswith('maps/'):
        full_path = os.path.join(MEDIA_ROOT, map_file_str)
    else:
        path_with_maps = os.path.join('maps', map_file_str)
        full_path = os.path.join(MEDIA_ROOT, path_with_maps)
        
        if not os.path.exists(full_path):
            full_path = os.path.join(MEDIA_ROOT, map_file_str)
    
    return full_path if os.path.exists(full_path) else None

def is_image_file(file_path):
    """检查文件是否是图片"""
    ext = os.path.splitext(file_path)[1].lower()
    image_extensions = ['.jpg', '.jpeg', '.png', '.gif', '.bmp', '.tiff', '.tif', '.webp']
    return ext in image_extensions

def generate_thumbnail(source_path, map_id, width=THUMB_WIDTH, quality=THUMB_QUALITY):
    """生成缩略图"""
    try:
        # 打开原始图片
        with Image.open(source_path) as img:
            # 转换为RGB模式
            if img.mode in ('RGBA', 'LA', 'P'):
                background = Image.new('RGB', img.size, (255, 255, 255))
                if img.mode == 'P':
                    img = img.convert('RGBA')
                background.paste(img, mask=img.split()[-1] if img.mode == 'RGBA' else None)
                img = background
            elif img.mode != 'RGB':
                img = img.convert('RGB')
            
            # 计算缩略图尺寸
            ratio = width / float(img.size[0])
            height = int(float(img.size[1]) * ratio)
            
            # 生成缩略图
            img.thumbnail((width, height), Image.Resampling.LANCZOS)
            
            # 保存到临时内存
            thumb_io = BytesIO()
            img.save(thumb_io, format='JPEG', quality=quality, optimize=True)
            thumb_io.seek(0)
            
            # 保存到文件
            thumb_dir = os.path.join(MEDIA_ROOT, 'thumbnails')
            os.makedirs(thumb_dir, exist_ok=True)
            
            thumb_filename = f"{map_id}_thumb.jpg"
            thumb_path = os.path.join(thumb_dir, thumb_filename)
            
            with open(thumb_path, 'wb') as f:
                f.write(thumb_io.getvalue())
            
            return thumb_path
            
    except Exception as e:
        print(f'    生成缩略图时出错: {str(e)}')
        import traceback
        traceback.print_exc()
        return None

def update_thumbnail_in_db(conn, map_id, thumbnail_path):
    """更新数据库中的thumbnail字段"""
    try:
        # 计算相对路径
        rel_path = os.path.relpath(thumbnail_path, MEDIA_ROOT)
        rel_path = rel_path.replace('\\', '/')  # Windows路径转Unix格式
        
        cursor = conn.cursor()
        cursor.execute(
            "UPDATE map_api_historicalmap SET thumbnail = ? WHERE id = ?",
            (rel_path, map_id)
        )
        conn.commit()
        return True
    except Exception as e:
        print(f'    更新数据库时出错: {str(e)}')
        return False

def main():
    import argparse
    
    parser = argparse.ArgumentParser(description='批量生成地图缩略图')
    parser.add_argument('--dry-run', action='store_true', help='预览模式，不实际生成')
    parser.add_argument('--map-id', type=int, help='只处理指定ID的地图')
    parser.add_argument('--force', action='store_true', help='强制重新生成已存在的缩略图')
    
    args = parser.parse_args()
    
    print('=' * 60)
    print('开始生成缩略图...')
    print('=' * 60)
    
    # 连接数据库
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    # 查询需要生成缩略图的地图
    query = """
        SELECT id, title, map_file, thumbnail
        FROM map_api_historicalmap
        WHERE map_file IS NOT NULL AND map_file != ''
    """
    
    params = []
    if args.map_id:
        query += " AND id = ?"
        params.append(args.map_id)
    
    if not args.force:
        query += " AND (thumbnail IS NULL OR thumbnail = '')"
    
    cursor.execute(query, params)
    records = cursor.fetchall()
    
    total = len(records)
    print(f'\n找到 {total} 条需要生成缩略图的记录')
    
    if total == 0:
        print('没有需要处理的记录')
        conn.close()
        return
    
    if args.dry_run:
        print('预览模式：不会实际生成文件\n')
    
    success_count = 0
    error_count = 0
    skipped_count = 0
    
    for idx, (map_id, title, map_file, thumbnail) in enumerate(records, 1):
        print(f'\n[{idx}/{total}] 处理 ID={map_id}: {title}')
        
        try:
            # 检查缩略图是否已存在
            if not args.force and thumbnail:
                thumb_path = os.path.join(MEDIA_ROOT, thumbnail)
                if os.path.exists(thumb_path):
                    print(f'  ⚠ 缩略图已存在，跳过')
                    skipped_count += 1
                    continue
            
            # 获取原始文件路径
            map_file_path = get_map_file_path(map_file)
            
            if not map_file_path or not os.path.exists(map_file_path):
                print(f'  ✗ 文件不存在: {map_file}')
                error_count += 1
                continue
            
            # 检查文件是否是图片
            if not is_image_file(map_file_path):
                print(f'  ⚠ 跳过非图片文件: {map_file}')
                skipped_count += 1
                continue
            
            if args.dry_run:
                print(f'  ✓ 预览：将生成缩略图 {map_id}_thumb.jpg')
                success_count += 1
                continue
            
            # 生成缩略图
            thumbnail_path = generate_thumbnail(map_file_path, map_id)
            
            if thumbnail_path:
                # 更新数据库
                if update_thumbnail_in_db(conn, map_id, thumbnail_path):
                    print(f'  ✓ 成功生成缩略图并更新数据库')
                    success_count += 1
                else:
                    print(f'  ⚠ 缩略图已生成，但数据库更新失败')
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
    
    conn.close()

if __name__ == '__main__':
    main()

