"""
内容匹配拼图算法

基于 SIFT 特征匹配判断图片邻接关系，自动检测一个文件夹里有几张图，
并分别拼合成完整图片。

算法流程：
1. 加载所有切片，计算 SIFT 描述（小尺寸加速）
2. 两两匹配，用单应性矩阵判断方向（左/右/上/下）+ 偏移
3. 连通分量分组 → 每组 = 一张独立地图
4. 每组内 BFS 重建 2D 位置
5. 按位置放置切片，重叠区域 feather blending
6. 输出 N 张拼合图（N = 检测到的地图数）

适用于：一个文件夹混入多张图的切片、照片编号不按行优先、
       需要按内容而非文件名判断邻接的场景。
"""
import math
import os
import re
from collections import defaultdict, deque
from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np
from PIL import Image

Image.MAX_IMAGE_PIXELS = None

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


class ContentStitcher:
    """基于内容的图片拼接器"""

    # 处理尺寸（SIFT 匹配用小图加速）
    MATCH_EDGE = 600
    # SIFT 好匹配最少点数
    MIN_MATCHES = 8
    # 单应性矩阵内点最少点数
    MIN_INLIERS = 6
    # 方向判定阈值（偏移需超过切片尺寸的此比例）
    DIRECTION_THRESHOLD = 0.3
    # 输出长边上限
    DEFAULT_MAX_LONG_EDGE = 12000

    def __init__(self):
        self.sift = cv2.SIFT_create()
        self.matcher = cv2.BFMatcher(cv2.NORM_L2)

    # ============================================================
    # 1. 特征提取
    # ============================================================
    def _load_small(self, path: str) -> Optional[np.ndarray]:
        try:
            img = cv2.imread(path)
            if img is None:
                return None
            h, w = img.shape[:2]
            if max(h, w) > self.MATCH_EDGE:
                r = self.MATCH_EDGE / max(h, w)
                img = cv2.resize(img, (int(w * r), int(h * r)), interpolation=cv2.INTER_AREA)
            return img
        except Exception:
            return None

    def _describe(self, img: np.ndarray):
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        kp, des = self.sift.detectAndCompute(gray, None)
        return kp, des

    def _match_pair(self, des_a, des_b) -> List:
        if des_a is None or des_b is None or len(des_a) < 2 or len(des_b) < 2:
            return []
        try:
            matches = self.matcher.knnMatch(des_a, des_b, k=2)
        except cv2.error:
            return []
        good = []
        for pair in matches:
            if len(pair) < 2:
                continue
            m, n = pair
            if m.distance < 0.8 * n.distance:
                good.append(m)
        return good

    # ============================================================
    # 2. 邻接关系 + 方向判断
    # ============================================================
    def _compute_adjacency(self, image_paths: List[str]) -> List[Dict]:
        """计算所有图片两两邻接关系。

        对每对 (i, j)，用 SIFT 匹配 + 单应性矩阵判断 j 在 i 的哪个方向。
        返回 [{right: j, left: k, down: l, up: m, ...}, ...]

        复杂度 O(n²)，但用小图加速，n<200 可接受。
        """
        n = len(image_paths)
        # 预计算所有图的描述
        small_imgs = []
        descs = []
        kps = []
        for p in image_paths:
            img = self._load_small(p)
            if img is None:
                small_imgs.append(None)
                descs.append(None)
                kps.append(None)
                continue
            small_imgs.append(img)
            kp, des = self._describe(img)
            kps.append(kp)
            descs.append(des)

        adjacency = [{} for _ in range(n)]
        # 用连续 (dx, dy) 偏移，不量化为 4 方向（支持螺旋/蛇形拍摄）
        # 每个邻居记录 (j, dx, dy, inliers)
        for i in range(n):
            if descs[i] is None:
                continue
            for j in range(n):
                if i == j or descs[j] is None:
                    continue
                good = self._match_pair(descs[i], descs[j])
                if len(good) < self.MIN_MATCHES:
                    continue
                direction, offset, inliers = self._estimate_direction(
                    kps[i], kps[j], good, small_imgs[i].shape, small_imgs[j].shape
                )
                # 接受任何有足够内点的匹配（不强求 4 方向）
                if inliers >= self.MIN_INLIERS and offset != (0, 0):
                    # offset 是 j 相对 i 的平移（在缩小图坐标系）
                    adjacency[i].setdefault('_neighbors', []).append(
                        (j, offset[0], offset[1], inliers)
                    )
        # 每个节点按内点数降序保留 top-5 邻居
        for i in range(n):
            if '_neighbors' in adjacency[i]:
                adjacency[i]['_neighbors'].sort(key=lambda x: -x[3])
                adjacency[i]['_neighbors'] = adjacency[i]['_neighbors'][:5]
        return adjacency

    def _estimate_direction(
        self, kp_a, kp_b, matches, shape_a, shape_b
    ) -> Tuple[Optional[str], Tuple[float, float], int]:
        """用单应性矩阵估计 b 相对 a 的方向。

        Returns:
            (direction, (dx, dy), inlier_count)
            direction: 'right'/'left'/'down'/'up' 或 None
        """
        if len(matches) < 4:
            return None, (0, 0), 0
        pts_a = np.float32([kp_a[m.queryIdx].pt for m in matches]).reshape(-1, 1, 2)
        pts_b = np.float32([kp_b[m.trainIdx].pt for m in matches]).reshape(-1, 1, 2)
        # 估计刚体变换（平移+旋转），地图切片近似平面
        H, mask = cv2.estimateAffinePartial2D(pts_b, pts_a, method=cv2.RANSAC, maxIters=2000)
        if H is None or mask is None:
            return None, (0, 0), 0
        inliers = int(mask.sum())
        if inliers < self.MIN_INLIERS:
            return None, (0, 0), inliers
        # 平移量（b 原点映射到 a 坐标系的位置）
        dx = H[0, 2]
        dy = H[1, 2]
        h_a, w_a = shape_a[:2]
        # 判断方向：dx 表示 b 相对 a 的 x 偏移
        # dx > 0: b 在 a 右侧；dx < 0: b 在 a 左侧
        # dy > 0: b 在 a 下方；dy < 0: b 在 a 上方
        abs_dx = abs(dx)
        abs_dy = abs(dy)
        # 主方向判定
        if abs_dx > w_a * self.DIRECTION_THRESHOLD and abs_dy < h_a * self.DIRECTION_THRESHOLD:
            direction = 'right' if dx > 0 else 'left'
        elif abs_dy > h_a * self.DIRECTION_THRESHOLD and abs_dx < w_a * self.DIRECTION_THRESHOLD:
            direction = 'down' if dy > 0 else 'up'
        else:
            return None, (0, 0), inliers
        return direction, (dx, dy), inliers

    # ============================================================
    # 3. 连通分量分组
    # ============================================================
    def _find_connected_components(self, image_paths: List[str]) -> List[List[Tuple]]:
        """找出连通分量，每个分量是一张独立地图的切片集合。"""
        n = len(image_paths)
        if n == 0:
            return []
        adjacency = self._compute_adjacency(image_paths)
        # 构建无向图
        undirected = defaultdict(set)
        for i in range(n):
            for nb in adjacency[i].get('_neighbors', []):
                j = nb[0]
                undirected[i].add(j)
                undirected[j].add(i)
        # BFS 找连通分量
        visited = set()
        components = []
        for start in range(n):
            if start in visited:
                continue
            comp = []
            queue = deque([start])
            visited.add(start)
            while queue:
                node = queue.popleft()
                comp.append((image_paths[node], node))
                for nb in undirected[node]:
                    if nb not in visited:
                        visited.add(nb)
                        queue.append(nb)
            components.append(comp)
        components.sort(key=lambda c: -len(c))
        return components

    # ============================================================
    # 4. 2D 布局重建（连续偏移定位）
    # ============================================================
    def _reconstruct_layout(self, component: List[Tuple]) -> List[Tuple]:
        """用连续 (dx, dy) 偏移重建 2D 位置。

        支持螺旋、蛇形、任意拍摄模式。
        BFS 传播平移量，最后量化到网格。

        Returns:
            [(path, grid_x, grid_y), ...]
        """
        if not component:
            return []
        paths = [c[0] for c in component]
        adjacency = self._compute_adjacency(paths)
        # 双向化邻居
        bidir_neighbors = [list(adj.get('_neighbors', [])) for adj in adjacency]
        for i, nbrs in enumerate(adjacency):
            for nb in nbrs.get('_neighbors', []):
                j, dx, dy, inl = nb
                if j < len(bidir_neighbors):
                    # 反向：i 相对 j 的偏移 = -(dx, dy)
                    bidir_neighbors[j].append((i, -dx, -dy, inl))
        # BFS 用连续偏移定位
        positions = {}  # local_idx -> (x, y) 连续坐标
        positions[0] = (0.0, 0.0)
        queue = deque([0])
        while queue:
            cur = queue.popleft()
            cx, cy = positions[cur]
            for nb in bidir_neighbors[cur]:
                j, dx, dy, inl = nb
                if j in positions:
                    continue
                positions[j] = (cx + dx, cy + dy)
                queue.append(j)
        # 贪心补位：未定位的与已定位的匹配
        if len(positions) < len(paths):
            placed_descs = {}
            for pi in positions:
                img = self._load_small(paths[pi])
                if img is not None:
                    _, des = self._describe(img)
                    placed_descs[pi] = des
            for _ in range(len(paths) * 2):
                unplaced = [i for i in range(len(paths)) if i not in positions]
                if not unplaced:
                    break
                progress = False
                for i in unplaced:
                    img_i = self._load_small(paths[i])
                    if img_i is None:
                        continue
                    _, des_i = self._describe(img_i)
                    if des_i is None:
                        continue
                    best = None
                    for pi, des_p in placed_descs.items():
                        if des_p is None:
                            continue
                        good = self._match_pair(des_i, des_p)
                        if len(good) < self.MIN_MATCHES:
                            continue
                        kp_i, _ = self._describe(img_i)
                        img_p = self._load_small(paths[pi])
                        kp_p, _ = self._describe(img_p)
                        _, offset, inliers = self._estimate_direction(
                            kp_i, kp_p, good, img_i.shape, img_p.shape
                        )
                        if inliers >= self.MIN_INLIERS and offset != (0, 0):
                            if best is None or inliers > best[1]:
                                best = (pi, inliers, offset)
                    if best:
                        pi, _, offset = best
                        px, py = positions[pi]
                        # offset 是 pi 相对 i；i 相对 pi = -offset
                        positions[i] = (px - offset[0], py - offset[1])
                        img_i = self._load_small(paths[i])
                        _, des_i = self._describe(img_i)
                        placed_descs[i] = des_i
                        progress = True
                if not progress:
                    break
        # 量化到网格：用第一张切片尺寸作网格单元
        if not positions:
            return [(paths[i], 0, 0) for i in range(len(paths))]
        # 估计网格单元大小（用最常见的偏移量）
        unit_w, unit_h = self._estimate_grid_unit(adjacency)
        min_x = min(p[0] for p in positions.values())
        min_y = min(p[1] for p in positions.values())
        result = []
        for local_idx, path in enumerate(paths):
            if local_idx in positions:
                x, y = positions[local_idx]
                gx = int(round((x - min_x) / unit_w)) if unit_w > 0 else 0
                gy = int(round((y - min_y) / unit_h)) if unit_h > 0 else 0
                result.append((path, gx, gy))
            else:
                result.append((path, -1, -1))
        return result

    def _estimate_grid_unit(self, adjacency: List[Dict]) -> Tuple[float, float]:
        """从邻接偏移量估计网格单元尺寸（众数）。"""
        ws, hs = [], []
        for adj in adjacency:
            for nb in adj.get('_neighbors', []):
                dx, dy = nb[1], nb[2]
                if abs(dx) > abs(dy):
                    ws.append(abs(dx))
                else:
                    hs.append(abs(dy))
        if not ws and not hs:
            return 1.0, 1.0
        unit_w = max(set(ws), key=ws.count) if ws else 1.0
        unit_h = max(set(hs), key=hs.count) if hs else 1.0
        return unit_w, unit_h

    # ============================================================
    # 5. 拼合输出
    # ============================================================
    def _stitch_component(
        self, component: List[Tuple], output_path: str, max_long_edge: int
    ) -> Dict:
        """拼合单个连通分量为一张图。"""
        positions = self._reconstruct_layout(component)
        # 过滤未定位的切片
        placed = [(p, x, y) for p, x, y in positions if x >= 0 and y >= 0]
        if not placed:
            return {'success': False, 'error': '无法定位任何切片'}
        # 加载切片（限制尺寸）
        tiles = {}
        max_w = max_h = 0
        for p, x, y in placed:
            img = self._load_tile_full(p)
            if img is None:
                continue
            tiles[(x, y)] = img
            max_w = max(max_w, img.shape[1])
            max_h = max(max_h, img.shape[0])
        if not tiles:
            return {'success': False, 'error': '无法加载切片'}
        # 统一尺寸（取众数）
        sizes = [(t.shape[1], t.shape[0]) for t in tiles.values()]
        ref_w, ref_h = max(set(sizes), key=sizes.count)
        for k in list(tiles.keys()):
            if tiles[k].shape[:2] != (ref_h, ref_w):
                tiles[k] = cv2.resize(tiles[k], (ref_w, ref_h), interpolation=cv2.INTER_AREA)
        # 网格范围
        max_x = max(x for x, y in tiles.keys())
        max_y = max(y for x, y in tiles.keys())
        # 拼合（非重叠网格拼接：直接 vconcat/hconcat）
        rows = []
        for y in range(max_y + 1):
            row_tiles = []
            for x in range(max_x + 1):
                if (x, y) in tiles:
                    row_tiles.append(tiles[(x, y)])
                else:
                    row_tiles.append(np.zeros((ref_h, ref_w, 3), dtype=np.uint8))
            rows.append(np.hstack(row_tiles))
        pano = np.vstack(rows)
        # 尺寸限制
        h, w = pano.shape[:2]
        if max(w, h) > max_long_edge:
            r = max_long_edge / max(w, h)
            pano = cv2.resize(pano, (int(w * r), int(h * r)), interpolation=cv2.INTER_AREA)
        os.makedirs(os.path.dirname(output_path) or '.', exist_ok=True)
        cv2.imwrite(output_path, pano, [cv2.IMWRITE_JPEG_QUALITY, 85])
        return {
            'success': True,
            'output_path': output_path,
            'output_size': (pano.shape[1], pano.shape[0]),
            'tile_count': len(tiles),
        }

    def _load_tile_full(self, path: str, max_edge: int = 2000) -> Optional[np.ndarray]:
        try:
            img = cv2.imread(path)
            if img is None:
                return None
            h, w = img.shape[:2]
            if max(h, w) > max_edge:
                r = max_edge / max(h, w)
                img = cv2.resize(img, (int(w * r), int(h * r)), interpolation=cv2.INTER_AREA)
            return img
        except Exception:
            return None

    # ============================================================
    # 总入口
    # ============================================================
    def stitch(
        self, folder_path: str, output_dir: str, max_long_edge: int = None
    ) -> List[Dict]:
        """拼合文件夹内的切片，自动检测多张图，分别输出。

        Args:
            folder_path: 切片文件夹
            output_dir: 输出目录（多张图时输出多个文件）
            max_long_edge: 输出长边上限

        Returns:
            [{success, output_path, tile_count, map_index, ...}, ...]
            每个元素对应检测到的一张地图
        """
        if max_long_edge is None:
            max_long_edge = self.DEFAULT_MAX_LONG_EDGE
        image_paths = _list_images(folder_path)
        if len(image_paths) < 2:
            return [{'success': False, 'error': f'切片数不足: {len(image_paths)}', 'tile_count': len(image_paths)}]

        components = self._find_connected_components(image_paths)
        os.makedirs(output_dir, exist_ok=True)
        results = []
        for i, comp in enumerate(components):
            if len(comp) < 2:
                # 单张孤立切片，跳过或单独输出
                results.append({
                    'success': False, 'tile_count': len(comp),
                    'error': '孤立切片，无邻接关系', 'map_index': i,
                })
                continue
            base = os.path.basename(folder_path) or 'map'
            out = os.path.join(output_dir, f"{base}_map{i+1}.jpg")
            r = self._stitch_component(comp, out, max_long_edge)
            r['map_index'] = i
            r['total_maps_detected'] = len(components)
            results.append(r)
        return results
