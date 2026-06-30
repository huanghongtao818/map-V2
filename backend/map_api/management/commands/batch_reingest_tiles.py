"""
批量重新入库切图文件夹

策略：
  📖 书页型 / ❓ 不确定 → 每张切片独立入库（不拼合）
  🗺️ 大图型 → 尝试 cv2.Stitcher 拼合，成功则 1 条记录，失败则逐张入库
  重复处理：同 source_folder 的旧记录删除，以新版为准

用法:
    python manage.py batch_reingest_tiles
    python manage.py batch_reingest_tiles --max-folders 5  # 先跑5个测试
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
    help = '批量重新入库切图文件夹：书页型逐张入库，大图型拼合入库，重复以新版为准'

    def add_arguments(self, parser):
        parser.add_argument('--max-folders', type=int, default=0,
                            help='最多处理文件夹数（0=全部）')
        parser.add_argument('--skip-stitch', action='store_true',
                            help='跳过拼合，全部逐张入库（快速模式）')

    def handle(self, *args, **options):
        max_folders = options['max_folders']
        skip_stitch = options['skip_stitch']

        # 加载分类
        cls_path = 'logs/folder_type_classification.json'
        if not os.path.exists(cls_path):
            self.stdout.write(self.style.ERROR(f'分类文件不存在: {cls_path}'))
            return
        with open(cls_path, encoding='utf-8') as f:
            cls = json.load(f)

        # 合并所有文件夹（标注类型）
        all_folders = []
        for r in cls['map']:
            all_folders.append({**r, 'type': 'map'})
        for r in cls['book']:
            all_folders.append({**r, 'type': 'book'})
        for r in cls['uncertain']:
            all_folders.append({**r, 'type': 'uncertain'})

        if max_folders > 0:
            all_folders = all_folders[:max_folders]

        self.stdout.write('=' * 60)
        self.stdout.write(self.style.SUCCESS(f'批量重新入库 ({len(all_folders)} 个文件夹)'))
        self.stdout.write(f'  书页型(逐张): {len([f for f in all_folders if f["type"]=="book"])}')
        self.stdout.write(f'  大图型(拼合): {len([f for f in all_folders if f["type"]=="map"])}')
        self.stdout.write(f'  不确定(逐张): {len([f for f in all_folders if f["type"]=="uncertain"])}')
        self.stdout.write('=' * 60)

        from map_api.models import HistoricalMap
        import hashlib

        total_records = 0
        total_deleted = 0
        total_stitched = 0
        total_errors = 0

        for i, folder_info in enumerate(all_folders):
            folder_path = folder_info['path']
            folder_name = folder_info['folder']
            ftype = folder_info['type']
            tile_count = int(folder_info['tiles'])

            self.stdout.write(f'\n[{i+1}/{len(all_folders)}] {folder_name} ({ftype}, {tile_count}张)')

            if not os.path.exists(folder_path):
                self.stdout.write(self.style.ERROR(f'  路径不存在，跳过'))
                total_errors += 1
                continue

            # 1. 删除旧记录（同 source_folder）
            old_records = HistoricalMap.objects.filter(source_folder=folder_name)
            old_count = old_records.count()
            if old_count > 0:
                old_records.delete()
                total_deleted += old_count
                self.stdout.write(f'  删除旧记录: {old_count} 条')

            # 2. 收集图片
            image_files = self._list_images(folder_path)
            if not image_files:
                self.stdout.write(self.style.WARNING(f'  无图片，跳过'))
                continue

            # 3. 按类型处理
            if ftype == 'map' and not skip_stitch:
                # 大图型：尝试拼合
                result = self._try_stitch(folder_path, folder_name)
                if result['success']:
                    # 拼合成功，1 条记录
                    record = self._create_stitched_record(folder_name, folder_path,
                                                          result['output_path'],
                                                          result['tile_count'])
                    total_records += 1
                    total_stitched += 1
                    self.stdout.write(self.style.SUCCESS(
                        f'  ✓ 拼合成功: {record.title} (ID:{record.id})'))
                    continue
                else:
                    self.stdout.write(self.style.WARNING(
                        f'  拼合失败({result.get("error","")}), 改为逐张入库'))

            # 书页型/不确定/拼合失败 → 逐张入库
            for img_file in image_files:
                img_path = os.path.join(folder_path, img_file)
                record = self._create_single_record(folder_name, folder_path,
                                                    img_path, img_file)
                if record:
                    total_records += 1
            self.stdout.write(f'  逐张入库: {len(image_files)} 条')

        # 汇总
        self.stdout.write('\n' + '=' * 60)
        self.stdout.write(self.style.SUCCESS('批量入库完成！'))
        self.stdout.write('=' * 60)
        self.stdout.write(f'总入库: {total_records} 条')
        self.stdout.write(f'  其中拼合: {total_stitched} 条')
        self.stdout.write(f'  逐张: {total_records - total_stitched} 条')
        self.stdout.write(f'删除旧记录: {total_deleted} 条')
        self.stdout.write(f'错误: {total_errors} 个')
        self.stdout.write('=' * 60)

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

    def _try_stitch(self, folder_path, folder_name, max_tiles=30):
        """尝试 cv2.Stitcher 拼合。超过 max_tiles 张或拼合异常则返回失败。"""
        image_files = self._list_images(folder_path)
        if len(image_files) < 2:
            return {'success': False, 'error': '切片不足'}
        if len(image_files) > max_tiles:
            return {'success': False, 'error': f'切片{len(image_files)}>{max_tiles}，跳过拼合'}

        EDGE = 1000  # 小图拼合，避免超 SHRT_MAX
        imgs = []
        for f in image_files:
            img = cv2.imread(os.path.join(folder_path, f))
            if img is None:
                continue
            r = EDGE / max(img.shape[:2])
            if r < 1:
                img = cv2.resize(img, None, fx=r, fy=r)
            imgs.append(img)

        if len(imgs) < 2:
            return {'success': False, 'error': '有效切片不足'}

        try:
            stitcher = cv2.Stitcher.create(cv2.Stitcher_SCANS)
            stitcher.setPanoConfidenceThresh(0.3)
            status, pano = stitcher.stitch(imgs)
        except cv2.error as e:
            return {'success': False, 'error': f'cv2异常: {str(e)[:100]}'}
        except Exception as e:
            return {'success': False, 'error': f'异常: {str(e)[:100]}'}

        if status != cv2.Stitcher_OK:
            return {'success': False, 'error': f'Stitcher status={status}'}

        # 空白率检查：>70% 空白视为失败
        small = cv2.resize(pano, (300, 300))
        black = (small.sum(axis=2) < 30).sum() / (300 * 300)
        if black > 0.70:
            return {'success': False, 'error': f'空白率{black*100:.0f}%过高'}

        # 限制输出尺寸
        if max(pano.shape[:2]) > 12000:
            r = 12000 / max(pano.shape[:2])
            pano = cv2.resize(pano, None, fx=r, fy=r, interpolation=cv2.INTER_AREA)

        # 保存
        safe = "".join(c for c in folder_name if c.isalnum() or c in '-_')[:50]
        output = os.path.join('media', 'maps', f'{safe}_stitched.jpg')
        os.makedirs(os.path.dirname(output), exist_ok=True)
        cv2.imwrite(output, pano, [cv2.IMWRITE_JPEG_QUALITY, 90])

        return {'success': True, 'output_path': output, 'tile_count': len(imgs)}

    def _create_stitched_record(self, folder_name, folder_path, image_path, tile_count):
        from map_api.models import HistoricalMap
        import datetime
        # 从文件夹名解析年份和标题
        year, title = self._parse_folder_name(folder_name)
        return HistoricalMap.objects.create(
            title=title,
            description=f'{folder_name}，{tile_count}张切片拼合',
            keywords=folder_name,
            source_type='tile_stitched',
            source_tiles_dir=folder_path,
            tile_count=tile_count,
            stitch_method='stitcher_scans',
            source_path=folder_path,
            source_folder=folder_name,
            map_file=image_path.replace('media/', ''),
            file_hash=f'stitch_{folder_name}',
            publication_date=datetime.date(year, 1, 1) if year else None,
        )

    def _create_single_record(self, folder_name, folder_path, img_path, img_file):
        from map_api.models import HistoricalMap
        import hashlib, datetime
        # 计算 MD5
        try:
            with open(img_path, 'rb') as f:
                md5 = hashlib.md5(f.read()).hexdigest()
        except Exception:
            return None

        # 如果同 MD5 已存在，跳过（去重）
        if HistoricalMap.objects.filter(file_hash=md5).exists():
            return None

        year, title = self._parse_folder_name(folder_name)
        base = os.path.splitext(img_file)[0]
        record_title = f'{title}-{base}' if title else f'{folder_name}-{base}'

        return HistoricalMap.objects.create(
            title=record_title,
            description=f'{folder_name} 第{base}页',
            keywords=folder_name,
            source_type='single',
            source_path=img_path,
            source_folder=folder_name,
            file_hash=md5,
            original_file_hash=md5,
            publication_date=datetime.date(year, 1, 1) if year else None,
        )

    def _parse_folder_name(self, name):
        """从文件夹名解析年份和标题"""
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
