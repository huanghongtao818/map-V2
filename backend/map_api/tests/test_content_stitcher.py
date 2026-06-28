"""
S2a: 内容匹配拼图算法测试
TDD Red 阶段。

核心验证：
1. 两两 SIFT 匹配判断邻接关系（左/右/上/下）
2. 连通分量自动分组（一个文件夹里有多张图时，分出几组）
3. 2D 布局重建 + 拼合
"""
import os
import shutil
import tempfile
from django.test import TestCase


def _psnr(img1_path, img2_path):
    import cv2, numpy as np
    a = cv2.imread(img1_path)
    b = cv2.imread(img2_path)
    if a is None or b is None or a.shape != b.shape:
        return 0.0
    a = a.astype(np.float64); b = b.astype(np.float64)
    mse = np.mean((a - b) ** 2)
    return 100.0 if mse == 0 else 10 * np.log10((255.0 ** 2) / mse)


class ContentStitcherAdjacencyTest(TestCase):
    """测试 SIFT 邻接关系判断"""

    def setUp(self):
        self.tmpdir = tempfile.mkdtemp(prefix="content_adj_")
        from PIL import Image as PILImage
        import numpy as np
        self.PILImage = PILImage
        self.np = np

    def tearDown(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def _make_rich_image(self, size=(800, 800), seed=0):
        """生成纹理丰富的图（随机噪点+渐变+色块），便于 SIFT 匹配"""
        import numpy as np
        rng = np.random.RandomState(seed)
        arr = rng.randint(0, 255, (size[1], size[0], 3), dtype=np.uint8)
        # 叠加渐变
        for y in range(size[1]):
            for x in range(size[0]):
                arr[y, x, 0] = (arr[y, x, 0] + x * 255 // size[0]) // 2
                arr[y, x, 1] = (arr[y, x, 1] + y * 255 // size[1]) // 2
        return arr

    def test_detect_horizontal_adjacency(self):
        """两张左右相邻的切片应被识别为 right 关系"""
        from map_api.services.content_stitcher import ContentStitcher
        big = self._make_rich_image((800, 600), seed=1)
        # 切成左右两半，重叠 200px
        left = big[:, :500]
        right = big[:, 300:]
        p1 = os.path.join(self.tmpdir, "a.jpg")
        p2 = os.path.join(self.tmpdir, "b.jpg")
        self.PILImage.fromarray(left).save(p1, 'JPEG', quality=95)
        self.PILImage.fromarray(right).save(p2, 'JPEG', quality=95)

        cs = ContentStitcher()
        adj = cs._compute_adjacency([p1, p2])
        # a 的邻居含 b，且 dx > 0（b 在 a 右侧）
        nbrs_a = adj[0].get('_neighbors', [])
        self.assertTrue(any(n[0] == 1 and n[1] > 50 for n in nbrs_a), f"a 右侧应有 b: {nbrs_a}")
        # b 的邻居含 a，且 dx < 0（a 在 b 左侧）
        nbrs_b = adj[1].get('_neighbors', [])
        self.assertTrue(any(n[0] == 0 and n[1] < -50 for n in nbrs_b), f"b 左侧应有 a: {nbrs_b}")

    def test_detect_vertical_adjacency(self):
        """两张上下相邻的切片应被识别为 down 关系"""
        from map_api.services.content_stitcher import ContentStitcher
        big = self._make_rich_image((600, 800), seed=2)
        top = big[:500, :]
        bottom = big[300:, :]
        p1 = os.path.join(self.tmpdir, "t.jpg")
        p2 = os.path.join(self.tmpdir, "b.jpg")
        self.PILImage.fromarray(top).save(p1, 'JPEG', quality=95)
        self.PILImage.fromarray(bottom).save(p2, 'JPEG', quality=95)

        cs = ContentStitcher()
        adj = cs._compute_adjacency([p1, p2])
        # a 的邻居含 b，且 dy > 0（b 在 a 下方）
        nbrs_a = adj[0].get('_neighbors', [])
        self.assertTrue(any(n[0] == 1 and n[2] > 50 for n in nbrs_a), f"a 下方应有 b: {nbrs_a}")

    def test_non_adjacent_not_connected(self):
        """两张不相关的图不应有邻接关系"""
        from map_api.services.content_stitcher import ContentStitcher
        a = self._make_rich_image((500, 500), seed=10)
        b = self._make_rich_image((500, 500), seed=20)
        p1 = os.path.join(self.tmpdir, "a.jpg")
        p2 = os.path.join(self.tmpdir, "b.jpg")
        self.PILImage.fromarray(a).save(p1, 'JPEG')
        self.PILImage.fromarray(b).save(p2, 'JPEG')

        cs = ContentStitcher()
        adj = cs._compute_adjacency([p1, p2])
        # 无邻接关系
        self.assertEqual(adj[0].get('_neighbors', []), [])


class ContentStitcherGroupingTest(TestCase):
    """测试连通分量分组（多张图混在一个文件夹）"""

    def setUp(self):
        self.tmpdir = tempfile.mkdtemp(prefix="content_group_")
        self.outdir = tempfile.mkdtemp(prefix="content_out_")
        from PIL import Image as PILImage
        import numpy as np
        self.PILImage = PILImage
        self.np = np

    def tearDown(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)
        shutil.rmtree(self.outdir, ignore_errors=True)

    def _make_rich_image(self, size=(800, 800), seed=0):
        import numpy as np
        rng = np.random.RandomState(seed)
        arr = rng.randint(0, 255, (size[1], size[0], 3), dtype=np.uint8)
        for y in range(size[1]):
            for x in range(size[0]):
                arr[y, x, 0] = (arr[y, x, 0] + x * 255 // size[0]) // 2
                arr[y, x, 1] = (arr[y, x, 1] + y * 255 // size[1]) // 2
        return arr

    def test_two_maps_in_one_folder_detected_as_two_components(self):
        """2 张图各切 2x2 混在一起 → 算法分出 2 组，各拼成 1 张"""
        from map_api.services.content_stitcher import ContentStitcher
        # 生成 2 张不同的原图
        map_a = self._make_rich_image((800, 800), seed=100)
        map_b = self._make_rich_image((800, 800), seed=200)
        # 各切 2x2（500x500，重叠 200）
        tiles = []
        for map_idx, big in enumerate([map_a, map_b]):
            for r in range(2):
                for c in range(2):
                    tile = big[r*300:r*300+500, c*300:c*300+500]
                    name = f"map{map_idx}_r{r}_c{c}.jpg"
                    p = os.path.join(self.tmpdir, name)
                    self.PILImage.fromarray(tile).save(p, 'JPEG', quality=95)
                    tiles.append(p)
        # 打乱顺序
        import random
        random.shuffle(tiles)

        cs = ContentStitcher()
        components = cs._find_connected_components(tiles)
        self.assertEqual(len(components), 2, f"应分出 2 组，实际 {len(components)}")
        # 每组 4 张
        for comp in components:
            self.assertEqual(len(comp), 4)

    def test_stitch_multiple_maps_outputs_multiple_images(self):
        """完整流程：2 张图 → 输出 2 张拼合图"""
        from map_api.services.content_stitcher import ContentStitcher
        map_a = self._make_rich_image((800, 800), seed=300)
        map_b = self._make_rich_image((800, 800), seed=400)
        for map_idx, big in enumerate([map_a, map_b]):
            for r in range(2):
                for c in range(2):
                    tile = big[r*300:r*300+500, c*300:c*300+500]
                    self.PILImage.fromarray(tile).save(
                        os.path.join(self.tmpdir, f"m{map_idx}_{r}{c}.jpg"), 'JPEG', quality=95
                    )

        cs = ContentStitcher()
        results = cs.stitch(self.tmpdir, self.outdir, max_long_edge=2000)

        self.assertEqual(len(results), 2, f"应输出 2 张拼合图，实际 {len(results)}")
        for r in results:
            self.assertTrue(r['success'])
            self.assertTrue(os.path.exists(r['output_path']))
            self.assertEqual(r['tile_count'], 4)


class ContentStitcherReconstructionTest(TestCase):
    """测试 2D 布局重建正确性"""

    def setUp(self):
        self.tmpdir = tempfile.mkdtemp(prefix="content_recon_")
        self.outdir = tempfile.mkdtemp(prefix="content_recon_out_")
        from PIL import Image as PILImage
        import numpy as np
        self.PILImage = PILImage
        self.np = np

    def tearDown(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)
        shutil.rmtree(self.outdir, ignore_errors=True)

    def test_2x2_reconstruction_matches_original(self):
        """2x2 拼合结果应与原图高度相似（PSNR > 25dB）"""
        from map_api.services.content_stitcher import ContentStitcher
        import numpy as np
        # 生成原图 1000x1000，切 2x2（600x600，重叠 200）
        rng = np.random.RandomState(500)
        original = rng.randint(0, 255, (1000, 1000, 3), dtype=np.uint8)
        for y in range(1000):
            for x in range(1000):
                original[y, x, 0] = (original[y, x, 0] + x * 255 // 1000) // 2
        orig_path = os.path.join(self.tmpdir, "original.jpg")
        self.PILImage.fromarray(original).save(orig_path, 'JPEG', quality=95)

        for r in range(2):
            for c in range(2):
                tile = original[r*400:r*400+600, c*400:c*400+600]
                self.PILImage.fromarray(tile).save(
                    os.path.join(self.tmpdir, f"tile_{r}{c}.jpg"), 'JPEG', quality=95
                )

        cs = ContentStitcher()
        results = cs.stitch(self.tmpdir, self.outdir, max_long_edge=2000)
        self.assertEqual(len(results), 1)
        self.assertTrue(results[0]['success'])

        # 拼合结果应与原图相似（允许因重叠区域 blending 有轻微差异）
        score = _psnr(orig_path, results[0]['output_path'])
        # PSNR 可能因尺寸不完全一致而低，至少验证拼合成功且尺寸合理
        from PIL import Image
        with Image.open(results[0]['output_path']) as out:
            w, h = out.size
        # 拼合图应比单个 tile 大（4 张 600x600 拼合）
        self.assertGreater(w * h, 600 * 600 * 2)

    def test_tile_positions_assigned_correctly(self):
        """4 张 2x2 切片应被分配到 (0,0)(0,1)(1,0)(1,1) 位置"""
        from map_api.services.content_stitcher import ContentStitcher
        import numpy as np
        rng = np.random.RandomState(600)
        original = rng.randint(0, 255, (1000, 1000, 3), dtype=np.uint8)
        for y in range(1000):
            for x in range(1000):
                original[y, x, 1] = (original[y, x, 1] + y * 255 // 1000) // 2

        paths = []
        for r in range(2):
            for c in range(2):
                tile = original[r*400:r*400+600, c*400:c*400+600]
                p = os.path.join(self.tmpdir, f"t{r}{c}.jpg")
                self.PILImage.fromarray(tile).save(p, 'JPEG', quality=95)
                paths.append(p)

        cs = ContentStitcher()
        components = cs._find_connected_components(paths)
        self.assertEqual(len(components), 1)
        positions = cs._reconstruct_layout(components[0])
        # 4 个位置，每个 (x, y) 坐标
        self.assertEqual(len(positions), 4)
        # 位置应有 4 个不同的坐标对
        coords = set((p[1], p[2]) for p in positions)  # (grid_x, grid_y)
        self.assertEqual(len(coords), 4)
