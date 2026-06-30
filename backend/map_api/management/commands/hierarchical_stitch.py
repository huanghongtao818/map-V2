"""
分层拼合大图型文件夹（>30 张切片）

流程：
  1. 按文件名顺序分组（每组 20 张，重叠 3 张）
  2. 每组用 cv2.Stitcher SCANS 拼合（800px，conf 0.3）
  3. 组间结果再拼合
  4. 成功 → 删除逐张记录，插入 1 条拼合记录
  5. 失败 → 保留逐张记录

用法:
    python manage.py hierarchical_stitch
    python manage.py hierarchical_stitch --max-tiles 60  # 只处理≤60张的
"""
import json
import os
import re
import time

import cv2
import numpy as np
from django.core.management.base import BaseCommand
from PIL import Image

Image.MAX_IMAGE_PIXELS = None


class Command(BaseCommand):
    help = '分层拼合大图型文件夹（>30张切片）'

    def add_arguments(self, parser):
        parser.add_argument('--max-tiles', type=int, default=0,
                            help='只处理≤此张数的文件夹（0=全部）')
        parser.add_argument('--group-size', type=int, default=20,
                            help='每组切片数（默认20）')
        parser.add_argument('--overlap', type=int, default=3,
                            help='组间重叠张数（默认3）')

    def handle(self, *args, **options):
        max_tiles = options['max_tiles']
        group_size = options['group_size']
        overlap = options['overlap']

        with open('logs/folder_type_classification.json', encoding='utf-8') as f:
            cls = json.load(f)

        targets = [r for r in cls['map'] if int(r['tiles']) > 30]
        if max_tiles > 0:
            targets = [r for r in targets if int(r['tiles']) <= max_tiles]

        self.stdout.write('=' * 60)
        self.stdout.write(self.style.SUCCESS(
            f'分层拼合 {len(targets)} 个文件夹 (每组{group_size}张, 重叠{overlap}张)'))
        self.stdout.write('=' * 60)

        from map_api.models import HistoricalMap

        success_count = 0
        fail_count = 0
        total_deleted = 0

        for i, folder_info in enumerate(targets):
            folder_path = folder_info['path']
            folder_name = folder_info['folder']
            tile_count = int(folder_info['tiles'])

            self.stdout.write(f'\n[{i+1}/{len(targets)}] {folder_name} ({tile_count}张)')

            if not os.path.exists(folder_path):
                self.stdout.write(self.style.ERROR('  路径不存在'))
                fail_count += 1
                continue

            result = self._hierarchical_stitch(folder_path, folder_name,
                                                group_size, overlap)
            if result['success']:
                # 删除逐张记录
                old = HistoricalMap.objects.filter(source_folder=folder_name,
                                                    source_type='single')
                deleted = old.count()
                old.delete()
                total_deleted += deleted

                # 插入拼合记录
                year, title = self._parse_name(folder_name)
                record = HistoricalMap.objects.create(
                    title=title,
                    description=f'{folder_name}，{result["tile_count"]}张切片分层拼合',
                    keywords=folder_name,
                    source_type='tile_stitched',
                    source_tiles_dir=folder_path,
                    tile_count=result['tile_count'],
                    stitch_method='hierarchical_stitcher_scans',
                    source_path=folder_path,
                    source_folder=folder_name,
                    map_file=result['output_path'].replace('media/', ''),
                    file_hash=f'hier_stitch_{folder_name}',
                )
                success_count += 1
                self.stdout.write(self.style.SUCCESS(
                    f'  ✓ 拼合成功: {result["output_size"][0]}x{result["output_size"][1]} '
                    f'(ID:{record.id}, 删除{deleted}条逐张记录)'))
            else:
                self.stdout.write(self.style.WARNING(
                    f'  ✗ 失败: {result.get("error", "")[:80]}'))
                fail_count += 1

        self.stdout.write('\n' + '=' * 60)
        self.stdout.write(self.style.SUCCESS('分层拼合完成！'))
        self.stdout.write(f'  成功: {success_count}')
        self.stdout.write(f'  失败: {fail_count} (保留逐张记录)')
        self.stdout.write(f'  删除逐张记录: {total_deleted}')
        self.stdout.write('=' * 60)

    def _hierarchical_stitch(self, folder_path, folder_name,
                              group_size, overlap):
        image_files = self._list_images(folder_path)
        n = len(image_files)
        if n < 2:
            return {'success': False, 'error': '切片不足'}

        # 1. 分组
        groups = []
        i = 0
        while i < n:
            g = image_files[i:min(i + group_size, n)]
            groups.append(g)
            i += group_size - overlap
        self.stdout.write(f'  分 {len(groups)} 组: {[len(g) for g in groups]}')

        # 2. 第一层：每组拼合
        EDGE = 800
        partials = []
        for gi, g in enumerate(groups):
            imgs = []
            for f in g:
                img = cv2.imread(os.path.join(folder_path, f))
                if img is None:
                    continue
                r = EDGE / max(img.shape[:2])
                if r < 1:
                    img = cv2.resize(img, None, fx=r, fy=r)
                imgs.append(img)
            if len(imgs) < 2:
                if imgs:
                    partials.append(imgs[0])
                continue
            try:
                stitcher = cv2.Stitcher.create(cv2.Stitcher_SCANS)
                stitcher.setPanoConfidenceThresh(0.3)
                status, pano = stitcher.stitch(imgs)
                if status == cv2.Stitcher_OK:
                    # 缩小中间结果
                    if max(pano.shape[:2]) > 2000:
                        r2 = 2000 / max(pano.shape[:2])
                        pano = cv2.resize(pano, None, fx=r2, fy=r2)
                    partials.append(pano)
                else:
                    # 该组失败，取第一张
                    partials.append(imgs[0])
            except Exception:
                partials.append(imgs[0])

        self.stdout.write(f'  第一层: {len(partials)}/{len(groups)} 组有结果')

        if len(partials) < 2:
            return {'success': False, 'error': '第一层结果不足'}

        # 3. 第二层：合并（尝试多个置信度）
        final = None
        for merge_conf in [1.0, 0.6, 0.4]:
            try:
                stitcher = cv2.Stitcher.create(cv2.Stitcher_SCANS)
                stitcher.setPanoConfidenceThresh(merge_conf)
                status, candidate = stitcher.stitch([p.copy() for p in partials])
            except Exception:
                continue
            if status == cv2.Stitcher_OK:
                small = cv2.resize(candidate, (300, 300))
                black = (small.sum(axis=2) < 30).sum() / (300 * 300)
                self.stdout.write(f'  合并 conf={merge_conf}: {candidate.shape[1]}x{candidate.shape[0]} 空白={black*100:.0f}%')
                if black < 0.60:
                    final = candidate
                    break
            else:
                self.stdout.write(f'  合并 conf={merge_conf}: status={status}')

        if final is None:
            return {'success': False, 'error': '所有合并置信度都失败或空白率过高'}

        # 空白率检查
        small = cv2.resize(final, (300, 300))
        black = (small.sum(axis=2) < 30).sum() / (300 * 300)
        if black > 0.70:
            return {'success': False, 'error': f'空白率{black*100:.0f}%过高'}

        # 输出
        if max(final.shape[:2]) > 12000:
            r = 12000 / max(final.shape[:2])
            final = cv2.resize(final, None, fx=r, fy=r, interpolation=cv2.INTER_AREA)

        safe = "".join(c for c in folder_name if c.isalnum() or c in '-_')[:50]
        output = os.path.join('media', 'maps', f'{safe}_hier.jpg')
        os.makedirs(os.path.dirname(output), exist_ok=True)
        cv2.imwrite(output, final, [cv2.IMWRITE_JPEG_QUALITY, 90])

        return {
            'success': True,
            'output_path': output,
            'output_size': (final.shape[1], final.shape[0]),
            'tile_count': n,
        }

    def _list_images(self, folder):
        exts = {'.jpg', '.jpeg', '.png', '.tif', '.tiff', '.bmp'}
        files = [f for f in os.listdir(folder)
                 if os.path.splitext(f)[1].lower() in exts
                 and not f.startswith('.') and not f.startswith('._') and not f.startswith('~$')]
        def _key(n):
            parts = re.split(r'(\d+)', n)
            return [int(p) if p.isdigit() else p for p in parts]
        files.sort(key=_key)
        return files

    def _parse_name(self, name):
        m = re.match(r'^(\d{4})\s*(.+?)(\d*)$', name)
        if m:
            year_str, body, _ = m.groups()
            try:
                year = int(year_str)
            except ValueError:
                year = None
            body = re.sub(r'[（(][^)）]*[)）]', '', body).strip()
            return year, body or name
        return None, name
