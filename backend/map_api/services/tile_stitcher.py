"""
切片拼合服务

三级降级策略：
  策略 1 stitch_grid:    有序网格拼合（SIFT 推断列数，sqrt 兜底）
  策略 2 stitch_opencv:  OpenCV Stitcher_SCANS 自动拼接（M4-b 实现）
  策略 3 failed:         标记失败，人工兜底

输入：切片文件夹（多为 IMG_xxxx.JPG / CM1Uxxxx.JPG）
输出：单张拼合 JPG
"""
import math
import os
import re
from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np
from PIL import Image

Image.MAX_IMAGE_PIXELS = None

IMAGE_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.tif', '.tiff', '.bmp'}


def _list_images(folder: str) -> List[str]:
    """列出文件夹内图片，按文件名自然排序"""
    files = []
    for f in os.listdir(folder):
        if f.startswith('.') or f.startswith('._'):
            continue
        if os.path.splitext(f)[1].lower() in IMAGE_EXTENSIONS:
            files.append(f)
    # 自然排序（IMG_0002 < IMG_0010 < IMG_8181）
    def _natural_key(name):
        parts = re.split(r'(\d+)', name)
        return [int(p) if p.isdigit() else p for p in parts]
    files.sort(key=_natural_key)
    return [os.path.join(folder, f) for f in files]


def _natural_sort_key(name: str):
    parts = re.split(r'(\d+)', name)
    return [int(p) if p.isdigit() else p for p in parts]


def _extract_trailing_number(path: str) -> Optional[int]:
    """从文件名提取末尾数字（用于排序校验）"""
    base = os.path.splitext(os.path.basename(path))[0]
    m = re.search(r'(\d+)$', base)
    return int(m.group(1)) if m else None


class TileStitcher:
    """切片拼合器"""

    # 单张切片读入时的最大长边（控制内存，拼合用）
    TILE_MAX_EDGE = 2000
    # SIFT 推断列数时用的更小尺寸（速度优先）
    SIFT_EDGE = 600
    # SIFT 匹配最小点数（判断相邻）
    SIFT_MIN_MATCHES = 5
    # SIFT 推断时最多测试的候选 cols 数量（围绕 sqrt）
    SIFT_MAX_CANDIDATES = 5
    # 每个候选 cols 抽样检查的行数（控制耗时）
    SIFT_SAMPLE_ROWS = 3
    # 输出默认长边上限
    DEFAULT_MAX_LONG_EDGE = 20000
    # 长宽比超过此值视为可疑（如 2:82 实图照片序列）
    SUSPICIOUS_ASPECT = 5.0
    # 黑边比例阈值
    BLACK_EDGE_THRESHOLD = 0.3
    # 超过此切片数直接跳过 opencv（太慢），转人工兜底
    OPENCV_MAX_TILES = 80

    def __init__(self):
        self.sift = cv2.SIFT_create()
        self.matcher = cv2.BFMatcher(cv2.NORM_L2)
        self.np = np

    def _list_images_sorted(self, folder: str) -> List[str]:
        """列出文件夹内图片，按自然排序"""
        return _list_images(folder)

    def _group_by_adjacency(self, image_paths: List[str], max_group_size: int = 30) -> List[List[str]]:
        """按 SIFT 相邻关系把图片分组成小批，降低 opencv Stitcher 压力。

        策略：
          1. 用小尺寸图算 SIFT 描述
          2. 计算相邻文件名图片的匹配数
          3. 贪心分组：从第一张开始，加入相邻匹配高的图，直到 max_group_size
          4. 匹配关系弱的边界处断开新组

        Args:
            image_paths: 图片路径列表（已排序）
            max_group_size: 每组最大图片数

        Returns:
            分组列表 [[path1, path2, ...], [path3, ...]]
        """
        n = len(image_paths)
        if n <= max_group_size:
            return [list(image_paths)]

        # 计算相邻图匹配数（只算相邻，O(n)）
        descs = []
        for p in image_paths:
            t = self._load_tile(p, max_edge=self.SIFT_EDGE)
            if t is None:
                descs.append(None)
                continue
            _, des = self._sift_describe(t)
            descs.append(des)

        # 贪心分组：相邻匹配 < 阈值则断开
        groups = []
        current = [image_paths[0]]
        for i in range(1, n):
            matches = self._count_matches(descs[i-1], descs[i]) if descs[i-1] is not None and descs[i] is not None else 0
            # 匹配弱 或 当前组已满 → 断开
            if matches < self.SIFT_MIN_MATCHES or len(current) >= max_group_size:
                groups.append(current)
                current = [image_paths[i]]
            else:
                current.append(image_paths[i])
        if current:
            groups.append(current)
        return groups

    def _load_tile(self, path: str, max_edge: int = None) -> Optional[np.ndarray]:
        """读入单张切片，限制尺寸"""
        if max_edge is None:
            max_edge = self.TILE_MAX_EDGE
        try:
            img = cv2.imread(path)
            if img is None:
                return None
            h, w = img.shape[:2]
            long_edge = max(h, w)
            if long_edge > max_edge:
                ratio = max_edge / long_edge
                img = cv2.resize(img, (int(w * ratio), int(h * ratio)),
                                 interpolation=cv2.INTER_AREA)
            return img
        except Exception:
            return None

    def _sift_describe(self, img: np.ndarray):
        """提取 SIFT 特征"""
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        kp, des = self.sift.detectAndCompute(gray, None)
        return kp, des

    def _count_matches(self, des_a, des_b) -> int:
        """计算两图 SIFT 好匹配数（Lowe ratio test）"""
        if des_a is None or des_b is None:
            return 0
        if len(des_a) < 2 or len(des_b) < 2:
            return 0
        try:
            matches = self.matcher.knnMatch(des_a, des_b, k=2)
        except cv2.error:
            return 0
        good = 0
        for pair in matches:
            if len(pair) < 2:
                continue
            m, n = pair
            if m.distance < 0.8 * n.distance:
                good += 1
        return good

    def _candidate_columns(self, n: int) -> List[int]:
        """生成候选列数：围绕 sqrt(n) 的几个值，优先 n 的因子。

        控制候选数量以保证 SIFT 推断耗时可控。
        """
        sqrt_n = math.sqrt(n)
        candidates = set()
        # 因子（最接近 sqrt 的几个）
        divisors = [d for d in range(2, min(21, n + 1)) if n % d == 0]
        divisors.sort(key=lambda d: abs(d - sqrt_n))
        for d in divisors[:3]:
            candidates.add(d)
        # sqrt 附近的整数
        base = max(2, int(round(sqrt_n)))
        for offset in range(-2, 3):
            c = base + offset
            if 2 <= c <= min(20, n // 2):
                candidates.add(c)
        return sorted(candidates)[:self.SIFT_MAX_CANDIDATES]

    def _infer_columns(self, tiles: List[np.ndarray], n: int, image_paths: List[str] = None) -> int:
        """推断网格列数。

        策略：
        1. 用小尺寸图（SIFT_EDGE）计算 SIFT 描述
        2. 对围绕 sqrt(n) 的几个候选 cols，抽样检查水平相邻图匹配
        3. 取最高分；若所有分为 0（无重叠），用 sqrt 兜底
        """
        candidates = self._candidate_columns(n)
        if not candidates:
            return self._fallback_columns(n)

        # 用小尺寸图算 SIFT（速度优先）
        small_tiles = []
        for p in (image_paths or []):
            t = self._load_tile(p, max_edge=self.SIFT_EDGE)
            if t is not None:
                small_tiles.append(t)
        if len(small_tiles) < len(tiles):
            # fallback：用传入的 tiles 缩小
            for t in tiles:
                h, w = t.shape[:2]
                if max(h, w) > self.SIFT_EDGE:
                    ratio = self.SIFT_EDGE / max(h, w)
                    small_tiles.append(cv2.resize(t, (int(w * ratio), int(h * ratio)),
                                                  interpolation=cv2.INTER_AREA))
                else:
                    small_tiles.append(t)

        descs = []
        for t in small_tiles:
            _, des = self._sift_describe(t)
            descs.append(des)

        best_cols = None
        best_score = -1.0
        for cols in candidates:
            rows = math.ceil(n / cols)
            score = 0
            pairs = 0
            # 抽样前 SIFT_SAMPLE_ROWS 行
            for r in range(min(rows, self.SIFT_SAMPLE_ROWS)):
                for c in range(cols - 1):
                    idx_a = r * cols + c
                    idx_b = r * cols + c + 1
                    if idx_a >= n or idx_b >= n:
                        continue
                    score += self._count_matches(descs[idx_a], descs[idx_b])
                    pairs += 1
            norm_score = score / max(pairs, 1)
            # 偏好接近正方形（tie-break）
            squareness_penalty = abs(cols - rows) * 0.3
            adjusted = norm_score - squareness_penalty
            if adjusted > best_score:
                best_score = adjusted
                best_cols = cols

        # 若 SIFT 完全无匹配（非重叠切图），用 sqrt 兜底
        if best_score <= 0:
            return self._fallback_columns(n)

        return best_cols or self._fallback_columns(n)

    @staticmethod
    def _fallback_columns(n: int) -> int:
        """无 SIFT 匹配时的兜底列数推断。

        优先选 n 的因子中最接近 sqrt(n) 的；若无因子，用 round(sqrt(n))。
        tie 选较大的（倾向横向网格）。
        """
        sqrt_n = math.sqrt(n)
        divisors = [d for d in range(2, n + 1) if n % d == 0 and d <= 20]
        if divisors:
            # 最接近 sqrt，tie 选大
            return min(divisors, key=lambda d: (abs(d - sqrt_n), -d))
        return max(2, round(sqrt_n))

    def stitch_grid(
        self,
        folder_path: str,
        output_path: str,
        max_long_edge: int = None,
        force_cols: int = None,
    ) -> Dict:
        """策略 1：有序网格拼合。

        Args:
            folder_path: 切片文件夹
            output_path: 输出 JPG 路径
            max_long_edge: 输出长边上限
            force_cols: 强制指定列数（manual 模式，跳过推断）

        Returns:
            {success, method, tile_count, inferred_cols, output_path, error?}
        """
        if max_long_edge is None:
            max_long_edge = self.DEFAULT_MAX_LONG_EDGE

        image_paths = _list_images(folder_path)
        if len(image_paths) < 2:
            return {'success': False, 'method': 'grid', 'tile_count': len(image_paths),
                    'error': f'切片数不足: {len(image_paths)}'}

        # 读入所有切片
        tiles = []
        for p in image_paths:
            t = self._load_tile(p)
            if t is None:
                return {'success': False, 'method': 'grid', 'tile_count': len(image_paths),
                        'error': f'读取切片失败: {os.path.basename(p)}'}
            tiles.append(t)

        # 统一尺寸到第一张（网格要求一致）
        ref_h, ref_w = tiles[0].shape[:2]
        uniform_tiles = []
        for t in tiles:
            if t.shape[:2] != (ref_h, ref_w):
                t = cv2.resize(t, (ref_w, ref_h), interpolation=cv2.INTER_AREA)
            uniform_tiles.append(t)

        n = len(uniform_tiles)
        if force_cols:
            cols = force_cols
            method_tag = 'manual'
        else:
            cols = self._infer_columns(uniform_tiles, n, image_paths=image_paths)
            method_tag = 'grid'
        rows = math.ceil(n / cols)

        # 组装网格：每行 hconcat，再 vconcat；缺位用黑图填充
        black = np.zeros_like(uniform_tiles[0])
        rows_imgs = []
        for r in range(rows):
            row_tiles = []
            for c in range(cols):
                idx = r * cols + c
                row_tiles.append(uniform_tiles[idx] if idx < n else black)
            rows_imgs.append(np.hstack(row_tiles))
        pano = np.vstack(rows_imgs)

        # 输出尺寸限制
        h, w = pano.shape[:2]
        if max(w, h) > max_long_edge:
            ratio = max_long_edge / max(w, h)
            pano = cv2.resize(pano, (int(w * ratio), int(h * ratio)),
                              interpolation=cv2.INTER_AREA)

        # 保存
        os.makedirs(os.path.dirname(output_path) or '.', exist_ok=True)
        cv2.imwrite(output_path, pano, [cv2.IMWRITE_JPEG_QUALITY, 85])

        return {
            'success': True,
            'method': method_tag,
            'tile_count': n,
            'inferred_cols': cols,
            'inferred_rows': rows,
            'output_path': output_path,
            'output_size': (pano.shape[1], pano.shape[0]),
        }

    def stitch_opencv(
        self,
        folder_path: str,
        output_path: str,
        max_long_edge: int = None,
        batch_size: int = 30,
    ) -> Dict:
        """策略 2：OpenCV Stitcher_SCANS 自动拼接。

        适用于无序或重叠的切片。分批拼合再二次拼接以控制内存。

        Args:
            folder_path: 切片文件夹
            output_path: 输出 JPG 路径
            max_long_edge: 输出长边上限
            batch_size: 每批喂给 Stitcher 的图片数

        Returns:
            {success, method, tile_count, output_path, error?}
        """
        if max_long_edge is None:
            max_long_edge = self.DEFAULT_MAX_LONG_EDGE

        image_paths = _list_images(folder_path)
        if len(image_paths) < 2:
            return {'success': False, 'method': 'opencv', 'tile_count': len(image_paths),
                    'error': f'切片数不足: {len(image_paths)}'}

        # 读入并限制尺寸
        tiles = []
        for p in image_paths:
            t = self._load_tile(p, max_edge=1500)
            if t is None:
                continue
            tiles.append(t)

        if len(tiles) < 2:
            return {'success': False, 'method': 'opencv', 'tile_count': len(image_paths),
                    'error': '有效切片不足'}

        # 分批拼合
        try:
            stitcher = cv2.Stitcher_create(cv2.Stitcher_SCANS)
        except AttributeError:
            stitcher = cv2.Stitcher.create(cv2.Stitcher_SCANS)

        # 若数量超过 batch_size，按 SIFT 邻接分组（优于固定切分）
        if len(tiles) <= batch_size:
            status, pano = stitcher.stitch(tiles)
            if status != cv2.Stitcher_OK:
                return {'success': False, 'method': 'opencv',
                        'tile_count': len(tiles),
                        'error': f'Stitcher 失败 status={status}'}
        else:
            # 按 SIFT 邻接分组（每组内图片有重叠关系，更易拼合）
            groups = self._group_by_adjacency(image_paths, max_group_size=batch_size)
            batches = []
            for group in groups:
                batch_tiles = []
                for p in group:
                    t = self._load_tile(p, max_edge=1500)
                    if t is not None:
                        batch_tiles.append(t)
                if batch_tiles:
                    batches.append(batch_tiles)
            partial_panos = []
            for batch in batches:
                if len(batch) < 2:
                    partial_panos.append(batch[0])
                    continue
                status, pano = stitcher.stitch(batch)
                if status == cv2.Stitcher_OK:
                    partial_panos.append(pano)
                else:
                    # 该批失败，取第一张作为代表
                    partial_panos.append(batch[0])
            # 二次拼合
            if len(partial_panos) >= 2:
                status, pano = stitcher.stitch(partial_panos)
                if status != cv2.Stitcher_OK:
                    # 二次失败，横向拼接 partial（先对齐高度）
                    max_h = max(p.shape[0] for p in partial_panos)
                    padded = []
                    for p in partial_panos:
                        if p.shape[0] < max_h:
                            pad = np.zeros(
                                (max_h - p.shape[0], p.shape[1], p.shape[2]),
                                dtype=p.dtype
                            )
                            p = np.vstack([p, pad])
                        padded.append(p)
                    pano = np.hstack(padded)
            else:
                pano = partial_panos[0]

        # 输出尺寸限制
        h, w = pano.shape[:2]
        if max(w, h) > max_long_edge:
            ratio = max_long_edge / max(w, h)
            pano = cv2.resize(pano, (int(w * ratio), int(h * ratio)),
                              interpolation=cv2.INTER_AREA)

        os.makedirs(os.path.dirname(output_path) or '.', exist_ok=True)
        cv2.imwrite(output_path, pano, [cv2.IMWRITE_JPEG_QUALITY, 85])

        return {
            'success': True,
            'method': 'opencv',
            'tile_count': len(tiles),
            'output_path': output_path,
            'output_size': (pano.shape[1], pano.shape[0]),
        }

    def stitch(
        self,
        folder_path: str,
        output_path: str,
        max_long_edge: int = None,
        fail_log_path: str = None,
    ) -> Dict:
        """总入口：三级降级调度。

        策略 1 grid → 策略 2 opencv → 策略 3 failed（人工兜底）

        Args:
            folder_path: 切片文件夹
            output_path: 输出 JPG 路径
            max_long_edge: 输出长边上限
            fail_log_path: 失败时写入此日志文件供人工兜底

        Returns:
            {success, method, tile_count, output_path, error?}
        """
        # 策略 1：网格
        r1 = self.stitch_grid(folder_path, output_path, max_long_edge)
        if r1['success']:
            # 质量校验：若 grid 结果可疑（极端长宽比），降级到 opencv
            if self._is_grid_suspicious(r1, folder_path):
                # 超大切片集 opencv 太慢，直接 fast-fail 转人工
                tile_count = r1.get('tile_count', 0)
                if tile_count > self.OPENCV_MAX_TILES:
                    error_msg = f'grid 可疑(cols={r1.get("inferred_cols")}) 且切片数 {tile_count} > {self.OPENCV_MAX_TILES}，跳过 opencv 转人工'
                    if fail_log_path:
                        try:
                            with open(fail_log_path, 'a', encoding='utf-8') as f:
                                import datetime
                                f.write(f"[{datetime.datetime.now().isoformat()}] {folder_path}\n")
                                f.write(f"  原因: {error_msg}\n")
                                f.write(f"  切片数: {tile_count}\n")
                                f.write(f"  建议: 用 manual_stitch --rows R --cols C 指定网格\n\n")
                        except Exception:
                            pass
                    return {
                        'success': False, 'method': 'failed',
                        'tile_count': tile_count, 'output_path': '',
                        'error': error_msg, 'needs_manual': True,
                    }
                r2 = self.stitch_opencv(folder_path, output_path, max_long_edge)
                if r2['success']:
                    r2['grid_was_suspicious'] = True
                    return r2
                # opencv 也失败，保留 grid 结果但标记可疑
                r1['suspicious'] = True
            return r1

        # 策略 2：OpenCV（仅当切片数在阈值内）
        image_count = len([f for f in os.listdir(folder_path)
                          if os.path.splitext(f)[1].lower() in IMAGE_EXTENSIONS
                          and not f.startswith('.')])
        if image_count > self.OPENCV_MAX_TILES:
            error_msg = f'grid 失败 且切片数 {image_count} > {self.OPENCV_MAX_TILES}，跳过 opencv 转人工'
            if fail_log_path:
                try:
                    with open(fail_log_path, 'a', encoding='utf-8') as f:
                        import datetime
                        f.write(f"[{datetime.datetime.now().isoformat()}] {folder_path}\n")
                        f.write(f"  原因: {error_msg}\n")
                        f.write(f"  建议: 用 manual_stitch --rows R --cols C\n\n")
                except Exception:
                    pass
            return {
                'success': False, 'method': 'failed',
                'tile_count': image_count, 'output_path': '',
                'error': error_msg, 'needs_manual': True,
            }

        r2 = self.stitch_opencv(folder_path, output_path, max_long_edge)
        if r2['success']:
            return r2

        # 策略 3：失败
        error_msg = f'grid 失败: {r1.get("error")}; opencv 失败: {r2.get("error")}'
        # 写入失败日志供人工兜底
        if fail_log_path:
            try:
                with open(fail_log_path, 'a', encoding='utf-8') as f:
                    import datetime
                    f.write(f"[{datetime.datetime.now().isoformat()}] {folder_path}\n")
                    f.write(f"  原因: {error_msg}\n")
                    f.write(f"  切片数: {r1.get('tile_count', 0)}\n\n")
            except Exception:
                pass
        return {
            'success': False,
            'method': 'failed',
            'tile_count': r1.get('tile_count', 0),
            'output_path': '',
            'error': error_msg,
        }

    # ============================================================
    # M4-c 质量校验
    # ============================================================

    def _is_aspect_suspicious(self, output_size: Tuple[int, int]) -> bool:
        """长宽比超过 SUSPICIOUS_ASPECT 视为可疑。

        真实地图拼合应是接近正方形或适度横向的长方形，
        极端长条（如 2:82）说明 grid 推断列数错误。
        """
        w, h = output_size
        if w == 0 or h == 0:
            return True
        ratio = max(w, h) / min(w, h)
        return ratio > self.SUSPICIOUS_ASPECT

    def _check_area_reasonable(
        self,
        output_size: Tuple[int, int],
        tile_size: Tuple[int, int],
        tile_count: int,
    ) -> Dict:
        """拼合面积合理性校验。

        无重叠时拼合面积 = 单图面积 × 数量（比例 1.0）；
        有重叠时比例 < 1.0。合理区间 0.5~1.05。
        比例过低说明拼合丢失了切片。
        """
        out_area = output_size[0] * output_size[1]
        tile_area = tile_size[0] * tile_size[1]
        expected = tile_area * tile_count
        if expected == 0:
            return {'reasonable': False, 'ratio': 0.0}
        ratio = out_area / expected
        reasonable = 0.5 <= ratio <= 1.05
        return {'reasonable': reasonable, 'ratio': round(ratio, 3)}

    def _black_edge_ratio(self, image_path: str) -> float:
        """检测图片黑边比例（边缘黑像素占比）。

        拼合错乱时常出现大块黑边。
        """
        try:
            img = cv2.imread(image_path, cv2.IMREAD_GRAYSCALE)
            if img is None:
                return 0.0
            h, w = img.shape
            # 取边缘 5% 区域
            margin_w = max(1, w // 20)
            margin_h = max(1, h // 20)
            edges = self.np.concatenate([
                img[:margin_h, :].ravel(),    # 上边
                img[-margin_h:, :].ravel(),   # 下边
                img[:, :margin_w].ravel(),    # 左边
                img[:, -margin_w:].ravel(),   # 右边
            ])
            black = self.np.sum(edges < 30)  # 阈值 30 视为黑
            return float(black) / len(edges)
        except Exception:
            return 0.0

    def _is_grid_suspicious(self, grid_result: Dict, folder_path: str) -> bool:
        """综合判断 grid 结果是否可疑，需降级到 opencv。

        判定：
        1. 输出长宽比极端（> 5:1）
        2. 或推断列数为 2 且行数 > 20（典型错配）
        """
        output_size = grid_result.get('output_size')
        if output_size and self._is_aspect_suspicious(output_size):
            return True
        cols = grid_result.get('inferred_cols', 0)
        rows = grid_result.get('inferred_rows', 0)
        if cols <= 2 and rows > 20:
            return True
        return False
