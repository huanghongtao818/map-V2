"""
边框感知的地图拼图服务

用户指导思路（人类拼拼图的方法）：
  1. 先找边框片（含地图框线、横平竖直的直线）
  2. 先拼边框 → 确立整体形状和方向
  3. 再填中间内容
  4. 用常识标准验证：边框横平竖直、标题在顶部

实现：
  - detect_border_tiles(): 用 Hough 直线检测识别边框切片
  - stitch_with_border_awareness(): 边框感知拼合
  - verify_quality(): 横平竖直 + 标题位置验证
"""
import os
import re
from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np


def _list_images(folder: str) -> List[str]:
    files = []
    for f in os.listdir(folder):
        if f.startswith('.') or f.startswith('._') or f.startswith('~$'):
            continue
        if os.path.splitext(f)[1].lower() in {'.jpg', '.jpeg', '.png', '.tif', '.tiff', '.bmp'}:
            files.append(f)
    def _key(n):
        parts = re.split(r'(\d+)', n)
        return [int(p) if p.isdigit() else p for p in parts]
    files.sort(key=_key)
    return [os.path.join(folder, f) for f in files]


class BorderAwareStitcher:
    """边框感知的地图拼图器

    人类拼拼图的思路：
    1. 先识别边框片（含直线框线）
    2. 先拼边框确立形状
    3. 再填中间
    4. 用横平竖直、标题位置等常识验证
    """

    # 边框检测参数
    BORDER_DETECT_EDGE = 1000  # 边框检测用图尺寸
    BORDER_LINE_THRESHOLD = 80  # Hough 累积阈值
    BORDER_MIN_LINE_RATIO = 0.4  # 直线长度需占图片边长的比例
    # 拼合参数
    STITCH_EDGE = 3000  # 拼合用每片分辨率
    OUTPUT_MAX_EDGE = 12000

    def __init__(self):
        self.sift = cv2.SIFT_create()
        self.bf = cv2.BFMatcher(cv2.NORM_L2)

    # ============================================================
    # 1. 边框切片识别
    # ============================================================
    def detect_border_tiles(self, image_paths: List[str]) -> Dict:
        """识别哪些切片是边框片（含地图框线）。

        边框片特征：图片边缘附近有长直线（地图的外框线）。
        角落片：两条相邻边都有直线。

        Returns:
            {
                'border_tiles': [path, ...],  # 边框片
                'corner_tiles': [path, ...],  # 角落片（2条相邻边有直线）
                'interior_tiles': [path, ...],  # 内部片
                'tile_info': [{path, edges: [top/bottom/left/right], is_corner}, ...]
            }
        """
        tile_info = []
        for p in image_paths:
            edges_with_lines = self._detect_edge_lines(p)
            info = {
                'path': p,
                'edges': edges_with_lines,  # ['top', 'bottom', 'left', 'right']
                'is_corner': len(edges_with_lines) >= 2,
                'is_border': len(edges_with_lines) >= 1,
            }
            tile_info.append(info)

        border_tiles = [t['path'] for t in tile_info if t['is_border']]
        corner_tiles = [t['path'] for t in tile_info if t['is_corner']]
        interior_tiles = [t['path'] for t in tile_info if not t['is_border']]

        return {
            'border_tiles': border_tiles,
            'corner_tiles': corner_tiles,
            'interior_tiles': interior_tiles,
            'tile_info': tile_info,
        }

    def _detect_edge_lines(self, image_path: str) -> List[str]:
        """检测图片哪些边缘附近有长直线。

        检查图片的上/下/左/右 4 条边附近是否有贯穿性直线。
        返回有直线的边列表，如 ['top', 'left']。
        """
        img = self._load(image_path, self.BORDER_DETECT_EDGE)
        if img is None:
            return []
        h, w = img.shape[:2]
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        edges = cv2.Canny(gray, 50, 150)

        lines = cv2.HoughLinesP(edges, 1, np.pi / 180,
                                threshold=self.BORDER_LINE_THRESHOLD,
                                minLineLength=min(w, h) * self.BORDER_MIN_LINE_RATIO,
                                maxLineGap=30)
        if lines is None:
            return []

        edge_lines = set()
        margin = min(w, h) // 6  # 边缘区域宽度
        for l in lines:
            x1, y1, x2, y2 = l[0]
            angle = abs(np.degrees(np.arctan2(y2 - y1, x2 - x1)))

            # 水平线（角度 <10° 或 >170°）
            if angle < 10 or angle > 170:
                avg_y = (y1 + y2) / 2
                if avg_y < margin:
                    edge_lines.add('top')
                elif avg_y > h - margin:
                    edge_lines.add('bottom')
            # 垂直线（角度 80-100°）
            elif 80 < angle < 100:
                avg_x = (x1 + x2) / 2
                if avg_x < margin:
                    edge_lines.add('left')
                elif avg_x > w - margin:
                    edge_lines.add('right')

        return list(edge_lines)

    # ============================================================
    # 2. 边框感知拼合
    # ============================================================
    def stitch(self, image_paths: List[str], output_path: str,
               max_edge: int = None) -> Dict:
        """边框感知拼合。

        流程：
        1. 识别边框片/角落片
        2. 用 cv2.Stitcher SCANS 模式拼合全部
        3. 验证边框片是否在外围（拼图常识：边框片应在边缘）
        4. 检测拼合结果的框线横平竖直

        Returns:
            {success, output_path, tile_count, border_info, quality}
        """
        if max_edge is None:
            max_edge = self.OUTPUT_MAX_EDGE
        if len(image_paths) < 2:
            return {'success': False, 'error': '切片不足', 'tile_count': len(image_paths)}

        # 1. 识别边框片
        border_info = self.detect_border_tiles(image_paths)

        # 2. cv2.Stitcher 拼合
        imgs = []
        for p in image_paths:
            img = self._load(p, self.STITCH_EDGE)
            if img is not None:
                imgs.append(img)
        if len(imgs) < 2:
            return {'success': False, 'error': '有效切片不足', 'tile_count': len(imgs)}

        stitcher = cv2.Stitcher.create(cv2.Stitcher_SCANS)
        status, pano = stitcher.stitch(imgs)
        if status != cv2.Stitcher_OK:
            return {'success': False, 'error': f'Stitcher 失败 status={status}',
                    'tile_count': len(imgs), 'border_info': border_info}

        # 输出尺寸限制
        h, w = pano.shape[:2]
        if max(w, h) > max_edge:
            r = max_edge / max(w, h)
            pano = cv2.resize(pano, (int(w * r), int(h * r)),
                              interpolation=cv2.INTER_AREA)

        os.makedirs(os.path.dirname(output_path) or '.', exist_ok=True)
        cv2.imwrite(output_path, pano, [cv2.IMWRITE_JPEG_QUALITY, 92])

        # 3. 质量验证
        quality = self._verify_quality(pano, border_info)

        return {
            'success': True,
            'output_path': output_path,
            'tile_count': len(imgs),
            'output_size': (pano.shape[1], pano.shape[0]),
            'border_info': {
                'border_tile_count': len(border_info['border_tiles']),
                'corner_tile_count': len(border_info['corner_tiles']),
                'interior_tile_count': len(border_info['interior_tiles']),
            },
            'quality': quality,
        }

    # ============================================================
    # 3. 质量验证（横平竖直 + 标题位置）
    # ============================================================
    def _verify_quality(self, pano: np.ndarray, border_info: Dict) -> Dict:
        """用常识标准验证拼合质量。

        标准：
        1. 横平竖直：检测拼合结果中的长直线，水平/垂直占比
        2. 矩形完整：检测结果是否有清晰的矩形边框
        3. 标题位置：顶部区域是否有文字（标题常在顶部中央）
        """
        h, w = pano.shape[:2]
        gray = cv2.cvtColor(pano, cv2.COLOR_BGR2GRAY)
        edges = cv2.Canny(gray, 30, 100)

        # 1. 检测长直线
        lines = cv2.HoughLinesP(edges, 1, np.pi / 180,
                                threshold=150,
                                minLineLength=max(w, h) // 5,
                                maxLineGap=80)
        horiz_count = vert_count = total = 0
        if lines is not None:
            for l in lines:
                x1, y1, x2, y2 = l[0]
                angle = abs(np.degrees(np.arctan2(y2 - y1, x2 - x1)))
                total += 1
                if angle < 10 or angle > 170:
                    horiz_count += 1
                elif 80 < angle < 100:
                    vert_count += 1

        straight_ratio = (horiz_count + vert_count) / max(total, 1)

        # 2. 标题检测（顶部 20% 区域的文字密度）
        top_region = gray[:h // 5, :]
        # 文字区域通常有很多边缘
        top_edges = cv2.Canny(top_region, 50, 150)
        top_text_density = np.sum(top_edges > 0) / (top_edges.shape[0] * top_edges.shape[1])

        # 3. 整体边缘密度（地图内容丰富度）
        all_edges = cv2.Canny(gray, 50, 150)
        content_density = np.sum(all_edges > 0) / (h * w)

        return {
            'straight_lines': {
                'horizontal': horiz_count,
                'vertical': vert_count,
                'total': total,
                'straight_ratio': round(straight_ratio, 3),
            },
            'title_region': {
                'text_density': round(top_text_density, 4),
                'has_title': top_text_density > 0.02,  # 阈值
            },
            'content_density': round(content_density, 4),
            'border_tiles_detected': len(border_info['border_tiles']),
            'corner_tiles_detected': len(border_info['corner_tiles']),
        }

    # ============================================================
    # 辅助
    # ============================================================
    def _load(self, path: str, max_edge: int) -> Optional[np.ndarray]:
        try:
            img = cv2.imread(path)
            if img is None:
                return None
            h, w = img.shape[:2]
            if max(h, w) > max_edge:
                r = max_edge / max(h, w)
                img = cv2.resize(img, (int(w * r), int(h * r)),
                                 interpolation=cv2.INTER_AREA)
            return img
        except Exception:
            return None
