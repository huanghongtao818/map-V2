"""
M4-a: 切片拼合策略 1 — 有序网格 测试
TDD Red 阶段。
"""
import os
import shutil
import tempfile
from django.test import TestCase


def _psnr(img1_path, img2_path):
    """计算两张图的 PSNR（越高越相似，>30dB 视为重建成功）"""
    import cv2
    import numpy as np
    a = cv2.imread(img1_path)
    b = cv2.imread(img2_path)
    if a is None or b is None:
        return 0.0
    if a.shape != b.shape:
        return 0.0
    a = a.astype(np.float64)
    b = b.astype(np.float64)
    mse = np.mean((a - b) ** 2)
    if mse == 0:
        return 100.0
    return 10 * np.log10((255.0 ** 2) / mse)


class GridStitchSyntheticTest(TestCase):
    """T3.1: 合成网格拼合验证 — 用 1 张图切 3×3=9 块，拼回后 PSNR>30dB"""

    def setUp(self):
        self.tmpdir = tempfile.mkdtemp(prefix="grid_stitch_")
        from PIL import Image as PILImage
        import numpy as np
        self.PILImage = PILImage
        self.np = np

    def tearDown(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def _make_distinct_image(self, path, size=(900, 900)):
        """生成一张内容丰富的图（渐变+噪点），便于切块后拼回验证"""
        import numpy as np
        w, h = size
        # 渐变 + 区域差异，确保每块内容不同
        arr = np.zeros((h, w, 3), dtype=np.uint8)
        for y in range(h):
            for x in range(w):
                arr[y, x] = [
                    (x * 255 // w),
                    (y * 255 // h),
                    ((x + y) * 255 // (w + h)),
                ]
        # 加区块标识
        arr[0:300, 0:300] = [255, 0, 0]
        arr[0:300, 600:900] = [0, 255, 0]
        arr[600:900, 0:300] = [0, 0, 255]
        arr[600:900, 600:900] = [255, 255, 0]
        img = self.PILImage.fromarray(arr)
        img.save(path, 'JPEG', quality=95)
        return path

    def test_grid_stitch_3x3_synthetic(self):
        """T3.1: 3×3 切块拼回，PSNR > 30dB"""
        from map_api.services.tile_stitcher import TileStitcher
        # 1. 生成原图 900x900
        original = os.path.join(self.tmpdir, "original.jpg")
        self._make_distinct_image(original, (900, 900))

        # 2. 切成 3×3 = 9 块，每块 300x300，命名 IMG_0001..IMG_0009
        tile_dir = os.path.join(self.tmpdir, "tiles")
        os.makedirs(tile_dir)
        orig_arr = self.np.asarray(self.PILImage.open(original))
        idx = 1
        for r in range(3):
            for c in range(3):
                tile = orig_arr[r*300:(r+1)*300, c*300:(c+1)*300]
                self.PILImage.fromarray(tile).save(
                    os.path.join(tile_dir, f"IMG_{idx:04d}.jpg"), 'JPEG', quality=95
                )
                idx += 1

        # 3. 拼合
        output = os.path.join(self.tmpdir, "stitched.jpg")
        stitcher = TileStitcher()
        result = stitcher.stitch_grid(tile_dir, output)

        self.assertTrue(result['success'], f"拼合失败: {result.get('error')}")
        self.assertTrue(os.path.exists(output))
        self.assertEqual(result.get('method'), 'grid')
        self.assertEqual(result.get('tile_count'), 9)

        # 4. PSNR 验证（拼回应接近原图）
        score = _psnr(original, output)
        self.assertGreater(score, 30.0, f"PSNR={score} 太低，拼合不正确")

    def test_grid_stitch_infers_columns(self):
        """T3.1扩展: 拼合器能推断列数（4x4=16 块，sqrt 兜底应得 4）"""
        from map_api.services.tile_stitcher import TileStitcher
        original = os.path.join(self.tmpdir, "original.jpg")
        self._make_distinct_image(original, (1200, 1200))  # 4行4列
        tile_dir = os.path.join(self.tmpdir, "tiles")
        os.makedirs(tile_dir)
        orig_arr = self.np.asarray(self.PILImage.open(original))
        idx = 1
        for r in range(4):
            for c in range(4):
                tile = orig_arr[r*300:(r+1)*300, c*300:(c+1)*300]
                self.PILImage.fromarray(tile).save(
                    os.path.join(tile_dir, f"IMG_{idx:04d}.jpg"), 'JPEG', quality=95
                )
                idx += 1

        output = os.path.join(self.tmpdir, "stitched.jpg")
        stitcher = TileStitcher()
        result = stitcher.stitch_grid(tile_dir, output)
        self.assertTrue(result['success'])
        # 推断的列数应为 4
        self.assertEqual(result.get('inferred_cols'), 4)

    def test_grid_stitch_deterministic(self):
        """T3.8: 同输入拼两次，输出 MD5 一致"""
        import hashlib
        from map_api.services.tile_stitcher import TileStitcher
        original = os.path.join(self.tmpdir, "original.jpg")
        self._make_distinct_image(original, (900, 900))
        tile_dir = os.path.join(self.tmpdir, "tiles")
        os.makedirs(tile_dir)
        orig_arr = self.np.asarray(self.PILImage.open(original))
        idx = 1
        for r in range(3):
            for c in range(3):
                tile = orig_arr[r*300:(r+1)*300, c*300:(c+1)*300]
                self.PILImage.fromarray(tile).save(
                    os.path.join(tile_dir, f"IMG_{idx:04d}.jpg"), 'JPEG', quality=95
                )
                idx += 1

        out1 = os.path.join(self.tmpdir, "s1.jpg")
        out2 = os.path.join(self.tmpdir, "s2.jpg")
        stitcher = TileStitcher()
        r1 = stitcher.stitch_grid(tile_dir, out1)
        r2 = stitcher.stitch_grid(tile_dir, out2)
        self.assertTrue(r1['success'] and r2['success'])

        with open(out1, 'rb') as f:
            md5_1 = hashlib.md5(f.read()).hexdigest()
        with open(out2, 'rb') as f:
            md5_2 = hashlib.md5(f.read()).hexdigest()
        self.assertEqual(md5_1, md5_2)

    def test_grid_stitch_output_size_limit(self):
        """T3.9: 输出长边受限"""
        from map_api.services.tile_stitcher import TileStitcher
        # 9 块 800x600 → 拼合 2400x1800，限制长边 1000
        tile_dir = os.path.join(self.tmpdir, "tiles")
        os.makedirs(tile_dir)
        for i in range(9):
            arr = self.np.random.randint(0, 255, (600, 800, 3), dtype=self.np.uint8)
            self.PILImage.fromarray(arr).save(
                os.path.join(tile_dir, f"IMG_{i+1:04d}.jpg"), 'JPEG'
            )
        output = os.path.join(self.tmpdir, "stitched.jpg")
        stitcher = TileStitcher()
        result = stitcher.stitch_grid(tile_dir, output, max_long_edge=1000)
        self.assertTrue(result['success'])
        from PIL import Image
        with Image.open(output) as out:
            w, h = out.size
            self.assertLessEqual(max(w, h), 1000)


class StitchFallbackTest(TestCase):
    """M4-b: OpenCV Stitcher 兜底 + 失败降级测试"""

    def setUp(self):
        self.tmpdir = tempfile.mkdtemp(prefix="fallback_")
        from PIL import Image as PILImage
        import numpy as np
        self.PILImage = PILImage
        self.np = np

    def tearDown(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_stitch_opencv_fallback_on_shuffled(self):
        """T3.4: OpenCV Stitcher 能拼合有特征的重叠切片"""
        from map_api.services.tile_stitcher import TileStitcher
        # 生成带丰富纹理的大图（随机噪点 + 渐变），切 2x2 重叠
        big = self.np.random.randint(0, 255, (800, 800, 3), dtype=self.np.uint8)
        # 叠加渐变确保有结构
        for y in range(800):
            for x in range(800):
                big[y, x, 0] = (big[y, x, 0] + (x * 255 // 800)) // 2
        positions = [(0, 0), (0, 300), (300, 0), (300, 300)]  # 500x500 切片，重叠 200
        tile_dir = os.path.join(self.tmpdir, "overlap_tiles")
        os.makedirs(tile_dir)
        for i, (y, x) in enumerate(positions):
            tile = big[y:y + 500, x:x + 500]
            self.PILImage.fromarray(tile).save(
                os.path.join(tile_dir, f"tile_{i}.jpg"), 'JPEG', quality=95
            )
        output = os.path.join(self.tmpdir, "out.jpg")
        stitcher = TileStitcher()
        r_cv = stitcher.stitch_opencv(tile_dir, output)
        self.assertTrue(r_cv['success'], f"OpenCV 兜底失败: {r_cv.get('error')}")

    def test_stitch_failed_graceful_on_corrupt(self):
        """T3.5: 损坏图片文件，两策略均失败，标记 failed 不崩"""
        from map_api.services.tile_stitcher import TileStitcher
        tile_dir = os.path.join(self.tmpdir, "corrupt")
        os.makedirs(tile_dir)
        for i in range(3):
            # 写入无效图片内容
            with open(os.path.join(tile_dir, f"IMG_{i:04d}.jpg"), 'wb') as f:
                f.write(b"not a real image " * 100)
        output = os.path.join(self.tmpdir, "out.jpg")
        stitcher = TileStitcher()
        r = stitcher.stitch(tile_dir, output)
        # 不应抛异常
        self.assertFalse(r['success'])
        self.assertEqual(r.get('method'), 'failed')
        self.assertIn('error', r)

    def test_stitch_dispatch_grid_first(self):
        """总入口 stitch() 先试 grid，成功则不调 opencv"""
        from map_api.services.tile_stitcher import TileStitcher
        # 用合成 3x3 切片（grid 可处理）
        original = os.path.join(self.tmpdir, "orig.jpg")
        arr = self.np.zeros((900, 900, 3), dtype=self.np.uint8)
        for y in range(900):
            for x in range(900):
                arr[y, x] = [(x*255)//900, (y*255)//900, 50]
        self.PILImage.fromarray(arr).save(original, 'JPEG', quality=95)
        tile_dir = os.path.join(self.tmpdir, "tiles")
        os.makedirs(tile_dir)
        idx = 1
        for r in range(3):
            for c in range(3):
                tile = arr[r*300:(r+1)*300, c*300:(c+1)*300]
                self.PILImage.fromarray(tile).save(
                    os.path.join(tile_dir, f"IMG_{idx:04d}.jpg"), 'JPEG', quality=95
                )
                idx += 1
        output = os.path.join(self.tmpdir, "out.jpg")
        stitcher = TileStitcher()
        result = stitcher.stitch(tile_dir, output)
        self.assertTrue(result['success'])
        self.assertEqual(result['method'], 'grid')


class StitchQualityCheckTest(TestCase):
    """M4-c: 拼合质量校验"""

    def setUp(self):
        self.tmpdir = tempfile.mkdtemp(prefix="quality_")
        from PIL import Image as PILImage
        import numpy as np
        self.PILImage = PILImage
        self.np = np

    def tearDown(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_quality_extreme_aspect_is_suspicious(self):
        """T3.6: 极端长宽比（如 2:82）标记 suspicious"""
        from map_api.services.tile_stitcher import TileStitcher
        checker = TileStitcher()
        # 2 列 82 行的输出 → 长宽比 1:41，极端
        self.assertTrue(checker._is_aspect_suspicious((292, 8000)))
        # 正常 12x14 网格输出 → 不可疑
        self.assertFalse(checker._is_aspect_suspicious((6000, 7000)))

    def test_quality_area_check_passes(self):
        """T3.7: 拼合面积在单图×数量×0.7~0.95 区间内"""
        from map_api.services.tile_stitcher import TileStitcher
        checker = TileStitcher()
        # 9 张 300x300 = 810000，拼合 900x900=810000，比例 1.0（无重叠）
        # 区间应为 0.7~1.0（无重叠时=1.0）
        result = checker._check_area_reasonable(
            output_size=(900, 900),
            tile_size=(300, 300),
            tile_count=9,
        )
        self.assertTrue(result['reasonable'])

    def test_quality_area_check_too_small(self):
        """T3.7扩展: 拼合面积过小（< 0.7）标记不合理"""
        from map_api.services.tile_stitcher import TileStitcher
        checker = TileStitcher()
        # 9 张 300x300，但输出只有 300x300（几乎没拼）→ 比例 0.11
        result = checker._check_area_reasonable(
            output_size=(300, 300),
            tile_size=(300, 300),
            tile_count=9,
        )
        self.assertFalse(result['reasonable'])

    def test_quality_black_edge_detection(self):
        """T3.6扩展: 黑边 > 30% 标记 suspicious"""
        from map_api.services.tile_stitcher import TileStitcher
        checker = TileStitcher()
        # 生成一半黑色的图
        arr = self.np.zeros((400, 400, 3), dtype=self.np.uint8)
        arr[:, :200] = 255  # 右半白，左半黑 → 50% 黑
        path = os.path.join(self.tmpdir, "black_half.jpg")
        self.PILImage.fromarray(arr).save(path, 'JPEG')
        black_ratio = checker._black_edge_ratio(path)
        self.assertGreater(black_ratio, 0.3)

    def test_stitch_falls_through_on_suspicious_grid(self):
        """集成: grid 结果可疑时，stitch() 应改用 opencv"""
        from map_api.services.tile_stitcher import TileStitcher
        # 用真实照片风格：4 张有重叠的纹理图，文件名 IMG_0001..0004
        # grid 会拼成 2x2 但可能因 SIFT 推断错而可疑
        big = self.np.random.randint(0, 255, (800, 800, 3), dtype=self.np.uint8)
        tile_dir = os.path.join(self.tmpdir, "tiles")
        os.makedirs(tile_dir)
        positions = [(0, 0), (0, 300), (300, 0), (300, 300)]
        for i, (y, x) in enumerate(positions):
            tile = big[y:y + 500, x:x + 500]
            self.PILImage.fromarray(tile).save(
                os.path.join(tile_dir, f"IMG_{i+1:04d}.jpg"), 'JPEG', quality=95
            )
        output = os.path.join(self.tmpdir, "out.jpg")
        stitcher = TileStitcher()
        # 总入口应能产出成功结果（grid 或 opencv 之一）
        r = stitcher.stitch(tile_dir, output)
        self.assertTrue(r['success'], f"两策略均失败: {r.get('error')}")

    def test_output_file_size_under_limit(self):
        """T3.9: 拼合输出文件 < 50MB"""
        from map_api.services.tile_stitcher import TileStitcher
        # 9 张随机图，限制长边 1000
        tile_dir = os.path.join(self.tmpdir, "tiles")
        os.makedirs(tile_dir)
        for i in range(9):
            arr = self.np.random.randint(0, 255, (400, 400, 3), dtype=self.np.uint8)
            self.PILImage.fromarray(arr).save(
                os.path.join(tile_dir, f"IMG_{i+1:04d}.jpg"), 'JPEG'
            )
        output = os.path.join(self.tmpdir, "out.jpg")
        stitcher = TileStitcher()
        r = stitcher.stitch_grid(tile_dir, output, max_long_edge=1000)
        self.assertTrue(r['success'])
        self.assertLess(os.path.getsize(output), 50 * 1024 * 1024)


class BatchStitchOptimizationTest(TestCase):
    """Stitch-fix: opencv 大批量分组拼合优化测试"""

    def setUp(self):
        self.tmpdir = tempfile.mkdtemp(prefix="batch_opt_")
        from PIL import Image as PILImage
        import numpy as np
        self.PILImage = PILImage
        self.np = np

    def tearDown(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def _make_overlapping_set(self, folder, n=8, tile_size=(400, 400), overlap=100):
        """生成 n 张有重叠的纹理图，按网格排列"""
        big = self.np.random.randint(0, 255, (800, 800, 3), dtype=self.np.uint8)
        os.makedirs(folder, exist_ok=True)
        # 3x3 网格取 8 张，每张 400x400，重叠 100
        positions = [(0,0),(0,200),(0,400),(200,0),(200,200),(200,400),(400,0),(400,200)]
        for i, (y, x) in enumerate(positions[:n]):
            tile = big[y:y+tile_size[1], x:x+tile_size[0]]
            self.PILImage.fromarray(tile).save(
                os.path.join(folder, f"IMG_{i:04d}.jpg"), 'JPEG', quality=95
            )

    def test_group_by_sift_adjacency(self):
        """按 SIFT 相邻关系把 100+ 张图分组成小批"""
        from map_api.services.tile_stitcher import TileStitcher
        tile_dir = os.path.join(self.tmpdir, "tiles")
        self._make_overlapping_set(tile_dir, n=8)
        stitcher = TileStitcher()
        image_paths = stitcher._list_images_sorted(tile_dir)
        groups = stitcher._group_by_adjacency(image_paths, max_group_size=4)
        # 应分成 ≥2 组（8 张按 4 一组）
        self.assertGreaterEqual(len(groups), 2)
        # 总图数守恒
        total = sum(len(g) for g in groups)
        self.assertEqual(total, 8)
        # 每组不超过 max_group_size
        for g in groups:
            self.assertLessEqual(len(g), 4)

    def test_batch_stitch_timeout_protection(self):
        """opencv 大批量拼合有超时保护，不卡死"""
        from map_api.services.tile_stitcher import TileStitcher
        tile_dir = os.path.join(self.tmpdir, "tiles")
        self._make_overlapping_set(tile_dir, n=8)
        output = os.path.join(self.tmpdir, "out.jpg")
        stitcher = TileStitcher()
        # 应快速返回（要么成功要么失败），不卡死
        import time
        t0 = time.time()
        r = stitcher.stitch_opencv(tile_dir, output, batch_size=4)
        elapsed = time.time() - t0
        self.assertLess(elapsed, 120, f"opencv 拼合耗时 {elapsed:.1f}s 过长")
        # 不论成败，不抛异常
        self.assertIn(r['success'], [True, False])

    def test_failed_stitch_writes_to_error_log(self):
        """拼合失败时记录到错误日志供人工兜底"""
        from map_api.services.tile_stitcher import TileStitcher
        tile_dir = os.path.join(self.tmpdir, "corrupt")
        os.makedirs(tile_dir)
        for i in range(3):
            with open(os.path.join(tile_dir, f"IMG_{i:04d}.jpg"), 'wb') as f:
                f.write(b"corrupt data " * 50)
        output = os.path.join(self.tmpdir, "out.jpg")
        log_path = os.path.join(self.tmpdir, "failed.log")
        stitcher = TileStitcher()
        r = stitcher.stitch(tile_dir, output, fail_log_path=log_path)
        self.assertFalse(r['success'])
        # 失败日志已写入
        self.assertTrue(os.path.exists(log_path))
        with open(log_path, encoding='utf-8') as f:
            content = f.read()
        self.assertIn(tile_dir, content)
