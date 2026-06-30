"""
地图切片分类 + 拼接服务

思路（用户指导）：
  第一步：分类 —— 用 SIFT 特征匹配建图，连通分量 = 一张地图的切片组
  第二步：拼接 —— 每组用 cv2.Stitcher 完整管线拼合（含 bundle adjustment、
          色彩补偿、接缝优化、多频段融合），重构地图原本样子

关键：先用 cv2.detail.BestOf2NearestMatcher 做全对匹配，用置信度建图，
      找 ALL 连通分量（不只最大），每个分量独立拼合。
"""
import os
import re
from collections import defaultdict, deque
from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np


IMAGE_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.tif', '.tiff', '.bmp'}


def _list_images(folder: str) -> List[str]:
    files = []
    for f in os.listdir(folder):
        if f.startswith('.') or f.startswith('._') or f.startswith('~$'):
            continue
        if os.path.splitext(f)[1].lower() in IMAGE_EXTENSIONS:
            files.append(f)
    def _key(n):
        parts = re.split(r'(\d+)', n)
        return [int(p) if p.isdigit() else p for p in parts]
    files.sort(key=_key)
    return [os.path.join(folder, f) for f in files]


class MapStitcher:
    """地图切片分类器 + 拼接器

    第一步 classify：SIFT 匹配 → 连通分量分组
    第二步 stitch_each：每组用 cv2.Stitcher 完整管线拼合
    """

    # 分类用的工作分辨率（小图加速匹配）
    CLASSIFY_EDGE = 800
    # 匹配置信度阈值（>此值视为同张地图）
    CONF_THRESHOLD = 1.0
    # 拼接时每片的工作分辨率
    STITCH_EDGE = 2000
    # 输出长边上限
    OUTPUT_MAX_EDGE = 12000

    def __init__(self):
        self.sift = cv2.SIFT_create()
        self.bf = cv2.BFMatcher(cv2.NORM_L2)

    # ============================================================
    # 第一步：分类（SIFT + BFMatcher，避免 cv2.detail.apply2 API 问题）
    # ============================================================
    def classify(self, image_paths: List[str]) -> List[List[str]]:
        """把切片按所属地图分组。

        用 SIFT + BFMatcher 做全对匹配，好匹配数 ≥ 阈值的对建边，
        找 ALL 连通分量。每组 = 一张地图。

        Args:
            image_paths: 切片路径列表

        Returns:
            [[path, ...], ...] 每组是一张地图的切片集合，按组大小降序
        """
        n = len(image_paths)
        if n <= 1:
            return [list(image_paths)]

        # 1. 加载小图 + SIFT 描述
        descs = []
        for p in image_paths:
            img = self._load(p, self.CLASSIFY_EDGE)
            if img is None:
                descs.append(None)
                continue
            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
            _, des = self.sift.detectAndCompute(gray, None)
            descs.append(des)

        # 2. 全对匹配，建图
        graph = defaultdict(set)
        for i in range(n):
            if descs[i] is None:
                continue
            for j in range(i + 1, n):
                if descs[j] is None:
                    continue
                good = self._match(descs[i], descs[j])
                if good >= self.CONF_THRESHOLD:
                    graph[i].add(j)
                    graph[j].add(i)

        # 3. 找 ALL 连通分量
        visited = set()
        groups = []
        for start in range(n):
            if start in visited:
                continue
            comp = []
            queue = deque([start])
            visited.add(start)
            while queue:
                node = queue.popleft()
                comp.append(image_paths[node])
                for nb in graph[node]:
                    if nb not in visited:
                        visited.add(nb)
                        queue.append(nb)
            groups.append(comp)

        groups.sort(key=lambda g: -len(g))
        return groups

    def _match(self, des_a, des_b) -> int:
        """SIFT 好匹配数（Lowe ratio test）"""
        if des_a is None or des_b is None or len(des_a) < 2 or len(des_b) < 2:
            return 0
        try:
            matches = self.bf.knnMatch(des_a, des_b, k=2)
        except cv2.error:
            return 0
        good = 0
        for pair in matches:
            if len(pair) < 2:
                continue
            m, nn = pair
            if m.distance < 0.8 * nn.distance:
                good += 1
        return good

    # ============================================================
    # 第二步：拼接每组
    # ============================================================
    def stitch_group(self, image_paths: List[str], output_path: str,
                     max_edge: int = None) -> Dict:
        """用 cv2.Stitcher 完整管线拼合一组切片。

        内含：bundle adjustment（全局位置优化）、exposure compensation
        （色彩补偿）、seam finding（接缝优化）、multi-band blending（多频段融合）。
        重叠区域被利用来做无缝融合，重构地图原本样子。

        Args:
            image_paths: 同一地图的切片路径
            output_path: 输出 JPG
            max_edge: 输出长边上限

        Returns:
            {success, output_path, tile_count, output_size, error?}
        """
        if max_edge is None:
            max_edge = self.OUTPUT_MAX_EDGE
        if len(image_paths) < 2:
            return {'success': False, 'error': '切片不足', 'tile_count': len(image_paths)}

        # 加载并限制每片尺寸
        imgs = []
        for p in image_paths:
            img = self._load(p, self.STITCH_EDGE)
            if img is not None:
                imgs.append(img)
        if len(imgs) < 2:
            return {'success': False, 'error': '有效切片不足', 'tile_count': len(imgs)}

        # cv2.Stitcher SCANS 模式（适合平面扫描件，仿射变换）
        stitcher = cv2.Stitcher.create(cv2.Stitcher_SCANS)
        # 关键：降低置信度阈值到 0.3（默认 1.0 太高，地图扫描件常被丢切片）
        stitcher.setPanoConfidenceThresh(0.3)
        status, pano = stitcher.stitch(imgs)

        if status != cv2.Stitcher_OK:
            return {'success': False, 'error': f'Stitcher 失败 status={status}',
                    'tile_count': len(imgs)}

        # 输出尺寸限制
        h, w = pano.shape[:2]
        if max(w, h) > max_edge:
            r = max_edge / max(w, h)
            pano = cv2.resize(pano, (int(w * r), int(h * r)),
                              interpolation=cv2.INTER_AREA)

        os.makedirs(os.path.dirname(output_path) or '.', exist_ok=True)
        cv2.imwrite(output_path, pano, [cv2.IMWRITE_JPEG_QUALITY, 90])

        return {
            'success': True,
            'output_path': output_path,
            'tile_count': len(imgs),
            'output_size': (pano.shape[1], pano.shape[0]),
        }

    # ============================================================
    # 总入口：分类 + 拼接
    # ============================================================
    def stitch_folder(self, folder_path: str, output_dir: str,
                      max_edge: int = None) -> List[Dict]:
        """分类 + 拼接文件夹内所有切片。

        第一步 classify 分组，第二步每组 stitch_group 拼合。
        输出多个文件（每张地图一个）。

        Returns:
            [{success, output_path, tile_count, map_index, group_size, ...}, ...]
        """
        if max_edge is None:
            max_edge = self.OUTPUT_MAX_EDGE
        image_paths = _list_images(folder_path)
        if not image_paths:
            return [{'success': False, 'error': '无切片', 'tile_count': 0}]

        # 第一步：分类
        groups = self.classify(image_paths)

        # 第二步：每组拼合
        os.makedirs(output_dir, exist_ok=True)
        base = os.path.basename(folder_path) or 'map'
        results = []
        for i, group in enumerate(groups):
            if len(group) < 2:
                results.append({
                    'success': False, 'tile_count': len(group),
                    'error': '孤立切片，无匹配', 'map_index': i,
                    'group_size': len(group),
                })
                continue
            out = os.path.join(output_dir, f"{base}_map{i+1}.jpg")
            r = self.stitch_group(group, out, max_edge)
            r['map_index'] = i
            r['group_size'] = len(group)
            results.append(r)
        return results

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
