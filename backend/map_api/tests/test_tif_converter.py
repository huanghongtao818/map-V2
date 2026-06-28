"""
M3: TIF→JPG 转换硬化测试
TDD Red 阶段：定义 convert_to_hd_jpg_safe 接口。
"""
import hashlib
import os
import shutil
import tempfile
from django.test import TestCase


class TifConversionHardeningTest(TestCase):
    """TIF→JPG 转换硬化测试"""

    def setUp(self):
        self.tmpdir = tempfile.mkdtemp(prefix="tif_convert_")
        from PIL import Image as PILImage
        self.PILImage = PILImage

    def tearDown(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_small_tif_conversion(self):
        """T2.1: 小 TIF 转换成功，输出有效 JPG"""
        from map_api.services.map_image_processor import MapImageProcessor
        tif_path = os.path.join(self.tmpdir, "small.tif")
        img = self.PILImage.new('RGB', (1000, 800), color='green')
        img.save(tif_path, 'TIFF')

        result = MapImageProcessor.convert_to_hd_jpg_safe(tif_path)
        self.assertTrue(result['success'])
        self.assertTrue(os.path.exists(result['output_path']))
        self.assertTrue(result['output_path'].endswith('.jpg'))
        # 输出是有效 JPG
        with self.PILImage.open(result['output_path']) as out:
            self.assertEqual(out.format, 'JPEG')
            self.assertEqual(out.size, (1000, 800))

    def test_large_tif_no_oom(self):
        """T2.2: 巨幅 TIF（模拟宽高极大）不 OOM，输出尺寸受限"""
        from map_api.services.map_image_processor import MapImageProcessor
        # 生成一张 8000x8000 的 TIF（64MP，模拟巨幅）
        tif_path = os.path.join(self.tmpdir, "huge.tif")
        img = self.PILImage.new('RGB', (8000, 8000), color='brown')
        img.save(tif_path, 'TIFF')

        result = MapImageProcessor.convert_to_hd_jpg_safe(
            tif_path, max_long_edge=4000
        )
        self.assertTrue(result['success'])
        with self.PILImage.open(result['output_path']) as out:
            w, h = out.size
            self.assertLessEqual(max(w, h), 4000)
        # 文件 < 50MB
        self.assertLess(os.path.getsize(result['output_path']), 50 * 1024 * 1024)

    def test_cmyk_tif_conversion(self):
        """T2.3: CMYK 色彩空间 TIF 正确转 RGB"""
        from map_api.services.map_image_processor import MapImageProcessor
        tif_path = os.path.join(self.tmpdir, "cmyk.tif")
        img = self.PILImage.new('CMYK', (500, 400), color=(100, 50, 30, 10))
        img.save(tif_path, 'TIFF')

        result = MapImageProcessor.convert_to_hd_jpg_safe(tif_path)
        self.assertTrue(result['success'])
        with self.PILImage.open(result['output_path']) as out:
            self.assertEqual(out.mode, 'RGB')

    def test_16bit_tif_conversion(self):
        """T2.4: 16-bit TIF 降为 8-bit RGB"""
        from map_api.services.map_image_processor import MapImageProcessor
        tif_path = os.path.join(self.tmpdir, "16bit.tif")
        img = self.PILImage.new('I;16', (500, 400), color=30000)
        img.save(tif_path, 'TIFF')

        result = MapImageProcessor.convert_to_hd_jpg_safe(tif_path)
        self.assertTrue(result['success'])
        with self.PILImage.open(result['output_path']) as out:
            self.assertEqual(out.mode, 'RGB')

    def test_deterministic_conversion(self):
        """T2.6: 同一 TIF 转两次，输出 MD5 一致"""
        from map_api.services.map_image_processor import MapImageProcessor
        tif_path = os.path.join(self.tmpdir, "det.tif")
        img = self.PILImage.new('RGB', (800, 600), color='red')
        img.save(tif_path, 'TIFF')

        r1 = MapImageProcessor.convert_to_hd_jpg_safe(tif_path)
        r2 = MapImageProcessor.convert_to_hd_jpg_safe(tif_path)
        self.assertTrue(r1['success'] and r2['success'])

        with open(r1['output_path'], 'rb') as f:
            md5_1 = hashlib.md5(f.read()).hexdigest()
        with open(r2['output_path'], 'rb') as f:
            md5_2 = hashlib.md5(f.read()).hexdigest()
        self.assertEqual(md5_1, md5_2)

    def test_corrupt_tif_fallback(self):
        """T2.7: 损坏 TIF 不崩，返回 success=False"""
        from map_api.services.map_image_processor import MapImageProcessor
        tif_path = os.path.join(self.tmpdir, "corrupt.tif")
        with open(tif_path, 'wb') as f:
            f.write(b"not a real tiff content")

        result = MapImageProcessor.convert_to_hd_jpg_safe(tif_path)
        self.assertFalse(result['success'])
        self.assertIn('error', result)

    def test_jpg_passthrough(self):
        """JPG 输入也能正常处理（不需要转换但应成功）"""
        from map_api.services.map_image_processor import MapImageProcessor
        jpg_path = os.path.join(self.tmpdir, "input.jpg")
        img = self.PILImage.new('RGB', (800, 600), color='blue')
        img.save(jpg_path, 'JPEG')

        result = MapImageProcessor.convert_to_hd_jpg_safe(jpg_path)
        self.assertTrue(result['success'])
        self.assertTrue(result.get('was_converted', True) is False)


class BatchConversionTest(TestCase):
    """批量并行转换测试"""

    def setUp(self):
        self.tmpdir = tempfile.mkdtemp(prefix="batch_convert_")
        self.outdir = tempfile.mkdtemp(prefix="batch_out_")
        from PIL import Image as PILImage
        self.PILImage = PILImage

    def tearDown(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)
        shutil.rmtree(self.outdir, ignore_errors=True)

    def test_batch_conversion_parallel(self):
        """T2.5: 5 张 TIF 并行转换全部成功"""
        from map_api.services.map_image_processor import MapImageProcessor
        tif_paths = []
        for i in range(5):
            p = os.path.join(self.tmpdir, f"map_{i}.tif")
            img = self.PILImage.new('RGB', (800, 600), color=(i * 50, 100, 100))
            img.save(p, 'TIFF')
            tif_paths.append(p)

        results = MapImageProcessor.convert_batch(tif_paths, self.outdir, workers=2)
        self.assertEqual(len(results), 5)
        self.assertTrue(all(r['success'] for r in results))
        for r in results:
            self.assertTrue(os.path.exists(r['output_path']))

    def test_batch_partial_failure(self):
        """批量中部分损坏不阻塞其他文件"""
        from map_api.services.map_image_processor import MapImageProcessor
        # 3 张有效 + 1 张损坏
        paths = []
        for i in range(3):
            p = os.path.join(self.tmpdir, f"ok_{i}.tif")
            self.PILImage.new('RGB', (400, 300), color='red').save(p, 'TIFF')
            paths.append(p)
        bad = os.path.join(self.tmpdir, "bad.tif")
        with open(bad, 'wb') as f:
            f.write(b"corrupt")
        paths.append(bad)

        results = MapImageProcessor.convert_batch(paths, self.outdir, workers=2)
        self.assertEqual(len(results), 4)
        success_count = sum(1 for r in results if r['success'])
        self.assertEqual(success_count, 3)
        # 损坏的记录了错误
        failed = [r for r in results if not r['success']]
        self.assertEqual(len(failed), 1)


class StorageClarityTest(TestCase):
    """TIF-fix: 存储清晰度提升测试"""

    def setUp(self):
        self.tmpdir = tempfile.mkdtemp(prefix="clarity_")
        from PIL import Image as PILImage, ImageDraw
        self.PILImage = PILImage
        self.ImageDraw = ImageDraw

    def tearDown(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def _make_tif_with_text(self, path, size=(10000, 8000)):
        """生成带小字（12px 高）的 TIF，用于清晰度验证"""
        from PIL import ImageDraw
        img = self.PILImage.new('RGB', size, color='white')
        draw = ImageDraw.Draw(img)
        # 顶部大标题
        draw.text((100, 50), "1933 HANKOU MAP", fill='black')
        # 角落小字标注（12px 高，模拟角落类型标注）
        draw.text((50, size[1] - 100), "城池图", fill='black')
        draw.text((size[0] - 200, size[1] - 100), "比例尺 1:5000", fill='black')
        img.save(path, 'TIFF')

    def test_storage_default_max_edge_12000(self):
        """TIF-fix: 存储默认 max_long_edge 提升到 12000（地图小字多）"""
        from map_api.services.map_image_processor import MapImageProcessor
        self.assertEqual(MapImageProcessor.STORAGE_MAX_LONG_EDGE, 12000)

    def test_tif_storage_preserves_text_legibility(self):
        """转换后 12px 文字仍可识别（用 OCR 或像素对比验证）"""
        from map_api.services.map_image_processor import MapImageProcessor
        tif_path = os.path.join(self.tmpdir, "text_map.tif")
        self._make_tif_with_text(tif_path, (10000, 8000))

        result = MapImageProcessor.convert_to_hd_jpg_safe(
            tif_path, max_long_edge=MapImageProcessor.STORAGE_MAX_LONG_EDGE
        )
        self.assertTrue(result['success'])

        # 验证：转换后图片长边 ≤ 12000，且文字区域像素非空白
        with self.PILImage.open(result['output_path']) as out:
            w, h = out.size
            self.assertLessEqual(max(w, h), 12000)
            # 检查角落小字区域有黑色像素（文字存在）
            import numpy as np
            arr = np.asarray(out)
            # 右下角 200x100 区域应含黑色文字像素
            corner = arr[h-150:h-50, w-300:w-50]
            dark_pixels = (corner.sum(axis=2) < 200).sum()
            self.assertGreater(dark_pixels, 5, "角落小字区域无文字像素")

    def test_tif_quality_95_near_lossless(self):
        """quality=95 近无损，文件大小合理"""
        from map_api.services.map_image_processor import MapImageProcessor
        self.assertGreaterEqual(MapImageProcessor.HD_JPG_QUALITY, 90)

    def test_tif_storage_not_over_shrunk(self):
        """10000px TIF 不应被缩到 8000px（旧默认），应保留到 12000px 上限"""
        from map_api.services.map_image_processor import MapImageProcessor
        tif_path = os.path.join(self.tmpdir, "10k.tif")
        self.PILImage.new('RGB', (10000, 8000), color='green').save(tif_path, 'TIFF')
        result = MapImageProcessor.convert_to_hd_jpg_safe(tif_path)
        self.assertTrue(result['success'])
        with self.PILImage.open(result['output_path']) as out:
            # 10000 < 12000，不应被缩放
            self.assertEqual(out.size, (10000, 8000))
