"""
S1: 扫描切图文件夹 + 建待处理清单

轻量扫描：只用文件名模式 + 尺寸抽样检测 A 类切片文件夹，
跳过 MD5 计算（S1 不需要去重）。

用法:
    python manage.py find_split_tile_folders
"""
import csv
import os
import re

from django.core.management.base import BaseCommand
from django.db.models import Count

from map_api.services.folder_classifier import _is_image, _looks_like_tile_sequence


ROOTS = [
    '/mnt/part2/map-V2/武汉历史地图集2024.10.18',
    '/mnt/part2/map-V2/武汉古旧舆图（整理版）',
]

# 用于尺寸抽样的 PIL
from PIL import Image
Image.MAX_IMAGE_PIXELS = None


def _quick_is_tile_folder(folder_path, imgs, min_images=8):
    """轻量 A 类判定：只看文件名模式 + 尺寸抽样，不算 MD5。"""
    if len(imgs) < min_images:
        return False, len(imgs)
    if not _looks_like_tile_sequence(imgs):
        return False, len(imgs)
    # 抽样前 5 张 + 最后 1 张尺寸
    sample = imgs[:5] + [imgs[-1]] if len(imgs) > 5 else imgs
    dims = []
    for f in sample:
        try:
            with Image.open(os.path.join(folder_path, f)) as im:
                dims.append(im.size)
        except Exception:
            continue
    if len(dims) < 2:
        return False, len(imgs)
    first = dims[0]
    same = sum(1 for d in dims if d == first)
    return same / len(dims) >= 0.8, len(imgs)


def _find_leaf_image_folders(root):
    """递归找出所有含图片的叶子文件夹"""
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if not d.startswith('.') and d != '__pycache__']
        imgs = [f for f in filenames
                if _is_image(f) and not f.startswith('.') and not f.startswith('._')]
        if imgs:
            yield dirpath, imgs


class Command(BaseCommand):
    help = '扫描切图文件夹，与库里交叉比对，输出待处理清单 CSV'

    def add_arguments(self, parser):
        parser.add_argument('--output', default='logs/split_tile_todo.csv',
                            help='输出 CSV 路径')
        parser.add_argument('--min-images', type=int, default=8,
                            help='最少图片数阈值（A 类判定）')

    def handle(self, *args, **options):
        output_path = options['output']
        min_images = options['min_images']

        # 1. 从库里统计每个 source_folder 的记录数
        from map_api.models import HistoricalMap
        db_counts = {}  # source_folder -> count
        db_ids = {}     # source_folder -> [ids]
        for row in (HistoricalMap.objects
                    .values('source_folder')
                    .annotate(cnt=Count('id'), )):
            sf = row['source_folder']
            if sf:
                db_counts[sf] = row['cnt']
        for sf in db_counts:
            ids = list(HistoricalMap.objects.filter(source_folder=sf)
                       .values_list('id', flat=True))
            db_ids[sf] = ids

        # 2. 扫描两个根目录，找 A 类切片文件夹（轻量，跳过 MD5）
        self.stdout.write(f'扫描 {len(ROOTS)} 个根目录...')
        tile_folders = []
        for root in ROOTS:
            if not os.path.exists(root):
                self.stdout.write(self.style.WARNING(f'目录不存在: {root}'))
                continue
            for folder_path, imgs in _find_leaf_image_folders(root):
                is_tile, n = _quick_is_tile_folder(folder_path, imgs, min_images)
                if is_tile:
                    tile_folders.append({
                        'folder_path': folder_path,
                        'folder_name': os.path.basename(folder_path),
                        'tile_count': n,
                        'source_root': root,
                    })

        self.stdout.write(f'找到 {len(tile_folders)} 个 A 类切片文件夹')

        # 3. 交叉比对：哪些文件夹在库里有拆分记录
        # source_folder 字段存的是文件夹名（不是全路径），用 folder_name 匹配
        rows = []
        for tf in tile_folders:
            fname = tf['folder_name']
            db_cnt = db_counts.get(fname, 0)
            db_id_list = db_ids.get(fname, [])
            # 也尝试路径末尾段匹配（有些 source_folder 含父级）
            if db_cnt == 0:
                # 尝试用路径最后两段匹配
                parent = os.path.basename(os.path.dirname(tf['folder_path']))
                alt_key = f"{parent}/{fname}"
                db_cnt = db_counts.get(alt_key, 0)
                db_id_list = db_ids.get(alt_key, [])
            rows.append({
                'folder_path': tf['folder_path'],
                'folder_name': fname,
                'tile_count': tf['tile_count'],
                'db_record_count': db_cnt,
                'db_record_ids': ';'.join(str(i) for i in db_id_list[:20]) + ('...' if len(db_id_list) > 20 else ''),
                'db_record_id_count': len(db_id_list),
                'source_root': tf['source_root'],
                'needs_split_fix': db_cnt > 1,  # 库里 >1 条说明被拆分录入
            })

        # 按需处理排序：先有拆分记录的、切片数少的（易成功）排前
        rows.sort(key=lambda r: (not r['needs_split_fix'], r['tile_count']))

        # 4. 输出 CSV
        os.makedirs(os.path.dirname(output_path) or '.', exist_ok=True)
        with open(output_path, 'w', encoding='utf-8', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=[
                'folder_path', 'folder_name', 'tile_count',
                'db_record_count', 'db_record_id_count', 'db_record_ids',
                'source_root', 'needs_split_fix',
            ])
            writer.writeheader()
            for r in rows:
                writer.writerow(r)

        # 5. 汇总
        needs_fix = [r for r in rows if r['needs_split_fix']]
        total_old_records = sum(r['db_record_count'] for r in needs_fix)
        self.stdout.write('')
        self.stdout.write('=' * 60)
        self.stdout.write(self.style.SUCCESS('扫描完成'))
        self.stdout.write('=' * 60)
        self.stdout.write(f'A 类切片文件夹总数: {len(rows)}')
        self.stdout.write(f'  其中有拆分记录需修复: {len(needs_fix)}')
        self.stdout.write(f'  待删除旧记录总数: {total_old_records}')
        self.stdout.write(f'  无拆分记录（仅待入库）: {len(rows) - len(needs_fix)}')
        self.stdout.write(f'输出: {output_path}')
        self.stdout.write('')
        self.stdout.write('前 10 个待修复文件夹:')
        for r in needs_fix[:10]:
            self.stdout.write(f'  {r["db_record_count"]:4d} 条旧记录 / {r["tile_count"]:3d} 张切片  {r["folder_name"]}')
        self.stdout.write('=' * 60)
