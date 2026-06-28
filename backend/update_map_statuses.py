#!/usr/bin/env python3
"""
更新数据库中现有地图记录的状态
确保所有记录都有正确的状态字段值
"""

import os
import sys
import django

# 设置Django环境
sys.path.append('/mnt/part2/map-V2/backend')
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'historical_map.settings')
django.setup()

from map_api.models import HistoricalMap
import os.path

def update_map_statuses():
    """更新所有地图记录的状态"""
    print("🔍 检查并更新地图记录状态...")
    
    # 统计各状态的地图数量
    status_counts = {}
    updated_count = 0
    
    for status in ['PENDING', 'PROCESSING', 'COMPLETED', 'FAILED']:
        count = HistoricalMap.objects.filter(status=status).count()
        status_counts[status] = count
        print(f"  {status}: {count}")
    
    print(f"\n📋 总计: {sum(status_counts.values())} 个地图")
    
    # 处理状态为空的记录
    empty_status_maps = HistoricalMap.objects.filter(status__in=['', None])
    if empty_status_maps.exists():
        print(f"\n🔧 发现 {empty_status_maps.count()} 个状态为空的记录，正在更新...")
        
        for hmap in empty_status_maps:
            if hmap.map_file and hmap.preview_path:
                # 有文件和预览图，设置为已完成
                hmap.status = 'COMPLETED'
            elif hmap.map_file:
                # 有文件但没有预览图，根据文件格式判断
                if hmap.file_format in ['TIFF', 'JPEG2000']:
                    hmap.status = 'PENDING'  # 需要处理
                elif hmap.file_format in ['JPEG', 'PNG', 'BMP', 'GIF', 'WEBP']:
                    hmap.status = 'COMPLETED'  # Web格式直接完成
                else:
                    hmap.status = 'FAILED'  # 其他格式标记为失败
            else:
                # 没有文件，标记为失败
                hmap.status = 'FAILED'
                hmap.error_message = '缺少地图文件'
            
            hmap.save()
            updated_count += 1
    
    # 处理没有缩略图但状态为COMPLETED的记录
    completed_maps = HistoricalMap.objects.filter(status='COMPLETED')
    print(f"\n🔍 检查已完成地图的缩略图...")
    
    for hmap in completed_maps:
        # 检查生成的缩略图是否存在
        if hmap.preview_path:
            thumb_path = hmap.preview_path.replace('large_previews', 'thumbnails')
            thumb_path = thumb_path.replace('_preview.png', '_thumb.jpg')
            full_thumb_path = os.path.join('/mnt/part2/map-V2/backend/media', thumb_path)
            
            if not os.path.exists(full_thumb_path):
                # 如果预览图存在但缩略图不存在，可以生成缩略图
                preview_path = os.path.join('/mnt/part2/map-V2/backend/media', hmap.preview_path)
                if os.path.exists(preview_path):
                    print(f"  📸 为 {hmap.title} 生成缩略图...")
                    try:
                        import subprocess
                        cmd = ['convert', preview_path, '-resize', '300x300>', '-quality', '85', full_thumb_path]
                        subprocess.run(cmd, capture_output=True, timeout=30)
                        print(f"    ✅ 缩略图生成成功")
                    except Exception as e:
                        print(f"    ❌ 缩略图生成失败: {e}")
    
    print(f"\n📊 更新完成:")
    print(f"  ✅ 更新了 {updated_count} 个记录")
    print(f"  📈 最新状态统计:")
    
    # 重新统计
    for status in ['PENDING', 'PROCESSING', 'COMPLETED', 'FAILED']:
        count = HistoricalMap.objects.filter(status=status).count()
        print(f"    {status}: {count}")

if __name__ == '__main__':
    update_map_statuses()
    print("\n🎉 状态更新完成")