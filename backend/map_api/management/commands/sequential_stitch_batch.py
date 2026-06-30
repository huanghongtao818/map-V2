"""
顺序放置法批量拼合大文件夹

对 >30 张切片的地图文件夹，用顺序 SIFT 偏移 + 羽化混合：
  - 按文件名顺序逐对算 SIFT 偏移
  - 偏移超 1 个切片尺寸视为误匹配跳过
  - 全部切片放置后羽化混合
  - 成功 → 删除逐张记录，插入 1 条拼合
  - 失败 → 保留逐张记录

用法:
    python manage.py sequential_stitch_batch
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
    help = '顺序放置法批量拼合大图文件夹（>30张）'

    def add_arguments(self, parser):
        parser.add_argument('--edge', type=int, default=800,
                            help='每片工作分辨率（默认800）')

    def handle(self, *args, **options):
        edge = options['edge']

        with open('logs/folder_type_classification.json', encoding='utf-8') as f:
            cls = json.load(f)
        targets = [r for r in cls['map'] if int(r['tiles']) > 30]

        self.stdout.write('=' * 60)
        self.stdout.write(self.style.SUCCESS(
            f'顺序放置批量拼合 {len(targets)} 个文件夹 ({edge}px/片)'))
        self.stdout.write('=' * 60)

        from map_api.models import HistoricalMap

        success = 0; fail = 0; total_deleted = 0

        for i, fi in enumerate(targets):
            folder_path = fi['path']
            folder_name = fi['folder']
            tc = int(fi['tiles'])

            self.stdout.write(f'\n[{i+1}/{len(targets)}] {folder_name} ({tc}张)')

            if not os.path.exists(folder_path):
                self.stdout.write(self.style.ERROR('  路径不存在'))
                fail += 1; continue

            result = self._sequential_stitch(folder_path, edge)
            if not result['success']:
                self.stdout.write(self.style.WARNING(
                    f'  ✗ {result.get("error","")[:80]}'))
                fail += 1; continue

            # 删除逐张记录
            old = HistoricalMap.objects.filter(source_folder=folder_name,
                                                source_type='single')
            deleted = old.count()
            old.delete()
            total_deleted += deleted

            year, title = self._parse_name(folder_name)
            safe = "".join(c for c in folder_name if c.isalnum() or c in '-_')[:50]
            output = os.path.join('media', 'maps', f'{safe}_seq.jpg')
            cv2.imwrite(output, result['pano'], [cv2.IMWRITE_JPEG_QUALITY, 90])

            record = HistoricalMap.objects.create(
                title=title,
                description=f'{folder_name}，{tc}张切片顺序放置+羽化混合',
                keywords=folder_name,
                source_type='tile_stitched',
                tile_count=tc,
                stitch_method='sequential_sift+feather',
                source_path=folder_path,
                source_folder=folder_name,
                map_file=f'maps/{safe}_seq.jpg',
                file_hash=f'seq_{safe}',
                publication_date=__import__('datetime').date(year, 1, 1) if year else None,
            )
            success += 1
            self.stdout.write(self.style.SUCCESS(
                f'  ✓ {result["pano"].shape[1]}x{result["pano"].shape[0]} '
                f'空白={result["black"]:.0f}% (ID:{record.id}, 删{deleted}条)'))

        self.stdout.write('\n' + '=' * 60)
        self.stdout.write(self.style.SUCCESS('完成！'))
        self.stdout.write(f'  成功: {success}')
        self.stdout.write(f'  失败: {fail}')
        self.stdout.write(f'  删除逐张: {total_deleted}')
        self.stdout.write('=' * 60)

    def _sequential_stitch(self, folder_path, edge):
        files = self._list_images(folder_path)
        n = len(files)
        if n < 2:
            return {'success': False, 'error': '切片不足'}

        imgs = []
        for f in files:
            img = cv2.imread(os.path.join(folder_path, f))
            if img is None:
                continue
            r = edge / max(img.shape[:2])
            if r < 1:
                img = cv2.resize(img, None, fx=r, fy=r)
            imgs.append(img)
        if len(imgs) < 2:
            return {'success': False, 'error': '有效切片不足'}

        sift = cv2.SIFT_create()
        bf = cv2.BFMatcher(cv2.NORM_L2)
        h, w = imgs[0].shape[:2]
        MAX_OFF = max(w, h)

        positions = [(0, 0)]
        for i in range(len(imgs) - 1):
            kp1, d1 = sift.detectAndCompute(cv2.cvtColor(imgs[i], cv2.COLOR_BGR2GRAY), None)
            kp2, d2 = sift.detectAndCompute(cv2.cvtColor(imgs[i+1], cv2.COLOR_BGR2GRAY), None)
            if d1 is None or d2 is None or len(d1) < 2 or len(d2) < 2:
                positions.append(positions[-1]); continue
            m = bf.knnMatch(d1, d2, k=2)
            good = [x[0] for x in m if len(x) >= 2 and x[0].distance < 0.8 * x[1].distance]
            if len(good) < 10:
                positions.append(positions[-1]); continue
            pts1 = np.float32([kp1[g.queryIdx].pt for g in good]).reshape(-1, 1, 2)
            pts2 = np.float32([kp2[g.trainIdx].pt for g in good]).reshape(-1, 1, 2)
            H, mask = cv2.estimateAffinePartial2D(pts2, pts1, method=cv2.RANSAC)
            if H is None:
                positions.append(positions[-1]); continue
            dx, dy = H[0, 2], H[1, 2]
            if abs(dx) > MAX_OFF or abs(dy) > MAX_OFF:
                positions.append(positions[-1]); continue
            positions.append((int(round(positions[-1][0] + dx)),
                              int(round(positions[-1][1] + dy))))

        min_x = min(p[0] for p in positions)
        min_y = min(p[1] for p in positions)
        positions = [(p[0] - min_x, p[1] - min_y) for p in positions]
        cw = max(p[0] + w for p in positions)
        ch = max(p[1] + h for p in positions)

        # 画布太大则缩放
        scale = 1.0
        if max(cw, ch) > 20000:
            scale = 20000 / max(cw, ch)
            cw, ch = int(cw * scale), int(ch * scale)

        canvas = np.zeros((ch, cw, 3), dtype=np.float32)
        weight = np.zeros((ch, cw), dtype=np.float32)
        for img, (x, y) in zip(imgs, positions):
            if scale < 1.0:
                img = cv2.resize(img, None, fx=scale, fy=scale)
                x, y = int(x * scale), int(y * scale)
            ih, iw = img.shape[:2]
            if y + ih > ch or x + iw > cw:
                ih = min(ih, ch - y); iw = min(iw, cw - x)
                if ih <= 0 or iw <= 0:
                    continue
                img = img[:ih, :iw]
            wx = np.minimum(np.linspace(0.3, 1.0, iw), np.linspace(1.0, 0.3, iw))
            wy = np.minimum(np.linspace(0.3, 1.0, ih), np.linspace(1.0, 0.3, ih))
            w2d = np.outer(wy, wx).astype(np.float32)
            canvas[y:y+ih, x:x+iw] += img.astype(np.float32) * w2d[:, :, None]
            weight[y:y+ih, x:x+iw] += w2d

        result = (canvas / np.maximum(weight[:, :, None], 1e-6)).clip(0, 255).astype(np.uint8)
        small = cv2.resize(result, (300, 300))
        black = (small.sum(axis=2) < 30).sum() / (300 * 300) * 100

        if max(result.shape[:2]) > 12000:
            r = 12000 / max(result.shape[:2])
            result = cv2.resize(result, None, fx=r, fy=r, interpolation=cv2.INTER_AREA)

        return {'success': True, 'pano': result, 'black': black}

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
