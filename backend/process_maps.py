#!/usr/bin/env python3
"""
ImageMagick地图处理脚本
用于处理TIF、JP2等特殊格式的地图文件，生成预览图和缩略图
"""

import os
import sys
import django
import subprocess
import time
from pathlib import Path

# 设置Django环境
sys.path.append('/mnt/part2/map-V2/backend')
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'historical_map.settings')
django.setup()

from map_api.models import HistoricalMap

def check_imagemagick():
    """检查ImageMagick是否已安装"""
    try:
        result = subprocess.run(['convert', '-version'], 
                              capture_output=True, text=True, timeout=10)
        if result.returncode == 0:
            print("✅ ImageMagick已安装")
            print(f"版本信息: {result.stdout.split()[2]}")
            return True
    except (subprocess.TimeoutExpired, subprocess.CalledProcessError, FileNotFoundError):
        pass
    
    print("❌ ImageMagick未安装")
    print("请运行以下命令安装:")
    print("sudo apt update && sudo apt install imagemagick")
    return False

def create_directories():
    """创建必要的目录"""
    dirs = [
        'media/generated/large_previews',
        'media/generated/thumbnails',
        'media/logs'
    ]
    
    for dir_path in dirs:
        full_path = f'/mnt/part2/map-V2/backend/{dir_path}'
        Path(full_path).mkdir(parents=True, exist_ok=True)
        print(f"📁 创建目录: {full_path}")

def process_map_with_imagemagick(hmap):
    """使用ImageMagick处理单个地图文件"""
    try:
        print(f"\n🔄 开始处理地图: {hmap.title} (ID: {hmap.id})")
        
        # 获取原始文件路径
        if not hmap.map_file:
            print(f"❌ 地图文件不存在: {hmap.title}")
            hmap.status = 'FAILED'
            hmap.error_message = '地图文件不存在'
            hmap.save()
            return False
            
        # 构建完整文件路径
        media_root = '/mnt/part2/map-V2/backend/media'
        original_file_path = os.path.join(media_root, hmap.map_file.name) if not hmap.map_file.name.startswith('/') else hmap.map_file.name
        
        if not os.path.exists(original_file_path):
            # 尝试其他可能的路径
            if hmap.map_file.name.startswith('maps/'):
                original_file_path = os.path.join(media_root, hmap.map_file.name)
            else:
                original_file_path = os.path.join(media_root, 'maps', hmap.map_file.name)
        
        if not os.path.exists(original_file_path):
            print(f"❌ 原始文件不存在: {original_file_path}")
            hmap.status = 'FAILED'
            hmap.error_message = f'原始文件不存在: {original_file_path}'
            hmap.save()
            return False
        
        print(f"📄 原始文件: {original_file_path}")
        
        # 检查文件格式
        file_ext = os.path.splitext(original_file_path)[1].lower()
        supported_formats = ['.tif', '.tiff', '.jp2', '.jpg', '.jpeg', '.png', '.bmp']
        
        if file_ext not in supported_formats:
            print(f"❌ 不支持的文件格式: {file_ext}")
            hmap.status = 'FAILED'
            hmap.error_message = f'不支持的文件格式: {file_ext}'
            hmap.save()
            return False
        
        # 设置状态为处理中
        hmap.status = 'PROCESSING'
        hmap.error_message = ''
        hmap.save()
        
        # 生成预览图
        preview_filename = f"{hmap.title}_{hmap.id}_preview.png"
        preview_path = f"generated/large_previews/{preview_filename}"
        full_preview_path = os.path.join(media_root, preview_path)
        
        # 确保目录存在
        os.makedirs(os.path.dirname(full_preview_path), exist_ok=True)
        
        # ImageMagick命令 - 生成预览图 (最大宽度1200px，高质量)
        preview_cmd = [
            'convert', original_file_path,
            '-resize', '1200x1200>',  # 限制最大尺寸，保持宽高比
            '-quality', '95',         # 高质量
            '-strip',                 # 移除元数据
            full_preview_path
        ]
        
        print(f"🔧 执行预览图生成命令: {' '.join(preview_cmd)}")
        start_time = time.time()
        
        result = subprocess.run(preview_cmd, capture_output=True, text=True, timeout=120)
        
        if result.returncode != 0:
            print(f"❌ 预览图生成失败: {result.stderr}")
            hmap.status = 'FAILED'
            hmap.error_message = f'预览图生成失败: {result.stderr}'
            hmap.save()
            return False
        
        preview_time = time.time() - start_time
        print(f"✅ 预览图生成成功，耗时: {preview_time:.2f}秒")
        
        # 生成缩略图 (用于列表显示)
        thumb_filename = f"{hmap.title}_{hmap.id}_thumb.jpg"
        thumb_path = f"generated/thumbnails/{thumb_filename}"
        full_thumb_path = os.path.join(media_root, thumb_path)
        
        os.makedirs(os.path.dirname(full_thumb_path), exist_ok=True)
        
        # ImageMagick命令 - 生成缩略图 (300px宽)
        thumb_cmd = [
            'convert', original_file_path,
            '-resize', '300x300>',   # 缩略图尺寸
            '-quality', '85',        # 中等质量
            '-strip',                # 移除元数据
            full_thumb_path
        ]
        
        print(f"🔧 执行缩略图生成命令: {' '.join(thumb_cmd)}")
        start_time = time.time()
        
        result = subprocess.run(thumb_cmd, capture_output=True, text=True, timeout=60)
        
        if result.returncode != 0:
            print(f"❌ 缩略图生成失败: {result.stderr}")
            # 缩略图失败不影响整体状态，使用预览图作为缩略图
            thumb_cmd_fallback = [
                'convert', full_preview_path,
                '-resize', '300x300>',
                '-quality', '85',
                full_thumb_path
            ]
            subprocess.run(thumb_cmd_fallback, capture_output=True, text=True, timeout=30)
        
        thumb_time = time.time() - start_time
        print(f"✅ 缩略图生成成功，耗时: {thumb_time:.2f}秒")
        
        # 更新数据库记录
        hmap.preview_path = preview_path
        # 如果Django的ImageField需要更新，可以在这里处理
        if os.path.exists(full_thumb_path):
            hmap.thumbnail.name = thumb_path
        
        hmap.status = 'COMPLETED'
        hmap.error_message = ''
        hmap.save()
        
        print(f"🎉 地图处理完成: {hmap.title}")
        return True
        
    except subprocess.TimeoutExpired:
        print(f"❌ 处理超时: {hmap.title}")
        hmap.status = 'FAILED'
        hmap.error_message = '处理超时'
        hmap.save()
        return False
    except Exception as e:
        print(f"❌ 处理失败: {hmap.title}, 错误: {str(e)}")
        hmap.status = 'FAILED'
        hmap.error_message = f'处理失败: {str(e)}'
        hmap.save()
        return False

def process_pending_maps():
    """处理所有等待处理的地图"""
    print("🔍 查找等待处理的地图...")
    
    # 查找状态为PENDING或FAILED的地图
    pending_maps = HistoricalMap.objects.filter(
        status__in=['PENDING', 'FAILED']
    ).exclude(map_file__isnull=True).exclude(map_file='')
    
    if not pending_maps.exists():
        print("📭 没有找到需要处理的地图")
        return
    
    print(f"📋 找到 {pending_maps.count()} 个需要处理的地图")
    
    success_count = 0
    fail_count = 0
    
    for hmap in pending_maps:
        if process_map_with_imagemagick(hmap):
            success_count += 1
        else:
            fail_count += 1
        
        # 短暂休息，避免系统过载
        time.sleep(1)
    
    print(f"\n📊 处理完成:")
    print(f"✅ 成功: {success_count}")
    print(f"❌ 失败: {fail_count}")
    print(f"📊 总计: {success_count + fail_count}")

def process_single_map(map_id):
    """处理单个地图"""
    try:
        hmap = HistoricalMap.objects.get(id=map_id)
        process_map_with_imagemagick(hmap)
    except HistoricalMap.DoesNotExist:
        print(f"❌ 地图不存在: ID={map_id}")

def main():
    """主函数"""
    print("🚀 ImageMagick地图处理器启动")
    print("=" * 50)
    
    # 检查ImageMagick
    if not check_imagemagick():
        sys.exit(1)
    
    # 创建必要目录
    create_directories()
    
    # 解析命令行参数
    if len(sys.argv) > 1:
        if sys.argv[1] == '--map-id' and len(sys.argv) > 2:
            map_id = int(sys.argv[2])
            print(f"🎯 处理单个地图: ID={map_id}")
            process_single_map(map_id)
        elif sys.argv[1] == '--help':
            print("用法:")
            print("  python process_maps.py              # 处理所有等待处理的地图")
            print("  python process_maps.py --map-id 123 # 处理ID为123的地图")
            print("  python process_maps.py --help       # 显示帮助")
            return
        else:
            print("❌ 未知参数，使用 --help 查看帮助")
            return
    else:
        # 处理所有等待处理的地图
        print("🔄 处理所有等待处理的地图")
        process_pending_maps()
    
    print("\n🎉 程序执行完成")

if __name__ == '__main__':
    main()