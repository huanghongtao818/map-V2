"""
M5-b: batch_scan_maps 四类分流管线集成测试
TDD Red 阶段。

用 mock 验证 A/B/C/D 四类文件夹走不同管线：
  A → 拼合后入库 1 条
  B → 选主图入库 1 条
  C → 逐图入库 N 条
  D → 跳过，不入库
"""
import os
import shutil
import tempfile
from unittest.mock import patch, MagicMock
from django.test import TestCase


class IngestionPipelineClassifierDispatchTest(TestCase):
    """测试 IngestionPipeline 对四类文件夹的分发"""

    def setUp(self):
        self.tmpdir = tempfile.mkdtemp(prefix="pipeline_")
        from PIL import Image as PILImage
        import numpy as np
        self.PILImage = PILImage
        self.np = np

    def tearDown(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def _make_image(self, path, size=(800, 600), color='red', idx=0):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        img = self.PILImage.new('RGB', size, color=color)
        img.putpixel((10, 10), (idx % 256, (idx * 2) % 256, (idx * 3) % 256))
        img.save(path, 'JPEG')

    def test_classify_a_dispatches_to_stitcher(self):
        """A 类文件夹 → 调用 TileStitcher，入库 1 条"""
        from map_api.services.ingestion_pipeline import IngestionPipeline
        folder = os.path.join(self.tmpdir, "1933汉口市全图3")
        for i in range(10):
            self._make_image(os.path.join(folder, f"IMG_{i}.JPG"), idx=i)

        pipeline = IngestionPipeline()
        # mock 拼合器，避免真实 SIFT 开销
        with patch.object(pipeline, 'stitcher') as stitcher_mock, \
             patch.object(pipeline, 'metadata_resolver') as meta_mock:
            stitcher_mock.stitch.return_value = {
                'success': True, 'method': 'grid',
                'tile_count': 10, 'output_path': '/tmp/fake_stitched.jpg',
                'output_size': (2000, 1500),
            }
            meta_mock.resolve_metadata.return_value = {
                'title': '汉口市全图', 'description': '', 'year': 1933,
                'source': 'folder_name',
            }
            result = pipeline.process_folder(folder)

        self.assertEqual(result['category'], 'A')
        self.assertTrue(result['success'])
        self.assertEqual(result['records_created'], 1)
        stitcher_mock.stitch.assert_called_once()

    def test_classify_b_dispatches_to_single_image(self):
        """B 类文件夹 → 选主图，入库 1 条，不调拼合器"""
        from map_api.services.ingestion_pipeline import IngestionPipeline
        folder = os.path.join(self.tmpdir, "1883湖北省城")
        self._make_image(os.path.join(folder, "1883.tif"))

        pipeline = IngestionPipeline()
        with patch.object(pipeline, 'stitcher') as stitcher_mock, \
             patch.object(pipeline, 'metadata_resolver') as meta_mock, \
             patch.object(pipeline, 'image_processor') as img_mock:
            img_mock.convert_to_hd_jpg_safe.return_value = {
                'success': True, 'output_path': '/tmp/fake.jpg',
                'was_converted': True,
            }
            meta_mock.resolve_metadata.return_value = {
                'title': '湖北省城', 'description': '', 'year': 1883,
                'source': 'folder_name',
            }
            result = pipeline.process_folder(folder)

        self.assertEqual(result['category'], 'B')
        self.assertTrue(result['success'])
        self.assertEqual(result['records_created'], 1)
        stitcher_mock.stitch.assert_not_called()

    def test_classify_c_dispatches_to_multi_image(self):
        """C 类文件夹 → 逐图入库 N 条"""
        from map_api.services.ingestion_pipeline import IngestionPipeline
        folder = os.path.join(self.tmpdir, "田联申提供地图")
        for i in range(5):
            self._make_image(
                os.path.join(folder, f"map_{i}.jpg"),
                size=(800 + i * 100, 600 + i * 50), idx=i
            )

        pipeline = IngestionPipeline()
        with patch.object(pipeline, 'stitcher') as stitcher_mock, \
             patch.object(pipeline, 'metadata_resolver') as meta_mock, \
             patch.object(pipeline, 'image_processor') as img_mock:
            img_mock.convert_to_hd_jpg_safe.return_value = {
                'success': True, 'output_path': '/tmp/fake.jpg',
                'was_converted': False,
            }
            meta_mock.resolve_metadata.return_value = {
                'title': '田联申提供地图', 'source': 'folder_name',
            }
            result = pipeline.process_folder(folder)

        self.assertEqual(result['category'], 'C')
        self.assertTrue(result['success'])
        self.assertEqual(result['records_created'], 5)
        stitcher_mock.stitch.assert_not_called()

    def test_classify_d_skipped(self):
        """D 类重复文件夹 → 跳过，不入库"""
        import hashlib
        from map_api.services.ingestion_pipeline import IngestionPipeline
        folder = os.path.join(self.tmpdir, "dup_folder")
        self._make_image(os.path.join(folder, "img.jpg"))
        with open(os.path.join(folder, "img.jpg"), 'rb') as f:
            md5 = hashlib.md5(f.read()).hexdigest()

        pipeline = IngestionPipeline()
        # 注入已存在的 MD5 集合
        result = pipeline.process_folder(folder, existing_md5_set={md5})

        self.assertEqual(result['category'], 'D')
        self.assertTrue(result['success'])
        self.assertEqual(result['records_created'], 0)
        self.assertTrue(result['skipped_as_duplicate'])


class IngestionPipelineRecordCreationTest(TestCase):
    """测试入库记录实际写入数据库"""

    def setUp(self):
        self.tmpdir = tempfile.mkdtemp(prefix="pipeline_db_")
        from PIL import Image as PILImage
        self.PILImage = PILImage

    def tearDown(self):
        from map_api.models import HistoricalMap
        HistoricalMap.objects.all().delete()
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_b_class_creates_historicalmap_record(self):
        """B 类实际写入 HistoricalMap，含 source_type/original_file_hash"""
        from map_api.services.ingestion_pipeline import IngestionPipeline
        from map_api.models import HistoricalMap
        folder = os.path.join(self.tmpdir, "1933map")
        img_path = os.path.join(folder, "map.jpg")
        os.makedirs(folder, exist_ok=True)
        img = self.PILImage.new('RGB', (800, 600), color='red')
        img.save(img_path, 'JPEG')

        pipeline = IngestionPipeline()
        with patch.object(pipeline, 'metadata_resolver') as meta_mock:
            meta_mock.resolve_metadata.return_value = {
                'title': '汉口市全图', 'description': '测试', 'year': 1933,
                'source': 'folder_name',
            }
            result = pipeline.process_folder(folder)

        self.assertTrue(result['success'])
        self.assertEqual(result['records_created'], 1)
        m = HistoricalMap.objects.get(title='汉口市全图')
        self.assertEqual(m.source_type, 'single')
        self.assertTrue(m.original_file_hash)  # MD5 已写入
        self.assertEqual(m.source_folder, '1933map')
        self.assertTrue(m.source_path)  # 原图路径已记录

    def test_a_class_creates_tile_stitched_record(self):
        """A 类写入 source_type='tile_stitched' + tile_count"""
        from map_api.services.ingestion_pipeline import IngestionPipeline
        from map_api.models import HistoricalMap
        folder = os.path.join(self.tmpdir, "1933tiles")
        os.makedirs(folder, exist_ok=True)
        for i in range(10):
            img = self.PILImage.new('RGB', (800, 600), color='red')
            img.putpixel((10, 10), (i, i, i))
            img.save(os.path.join(folder, f"IMG_{i}.JPG"), 'JPEG')

        pipeline = IngestionPipeline()
        with patch.object(pipeline, 'stitcher') as stitcher_mock, \
             patch.object(pipeline, 'metadata_resolver') as meta_mock:
            stitcher_mock.stitch.return_value = {
                'success': True, 'method': 'grid',
                'tile_count': 10, 'output_path': '/tmp/fake.jpg',
                'output_size': (2000, 1500),
            }
            meta_mock.resolve_metadata.return_value = {
                'title': '汉口市全图', 'description': '', 'year': 1933,
                'source': 'folder_name',
            }
            result = pipeline.process_folder(folder)

        self.assertTrue(result['success'])
        m = HistoricalMap.objects.get(title='汉口市全图')
        self.assertEqual(m.source_type, 'tile_stitched')
        self.assertEqual(m.tile_count, 10)
        self.assertEqual(m.stitch_method, 'grid')

    def test_d_class_does_not_create_record(self):
        """D 类不创建任何 HistoricalMap"""
        import hashlib
        from map_api.services.ingestion_pipeline import IngestionPipeline
        from map_api.models import HistoricalMap
        folder = os.path.join(self.tmpdir, "dup")
        img_path = os.path.join(folder, "img.jpg")
        os.makedirs(os.path.dirname(img_path), exist_ok=True)
        self.PILImage.new('RGB', (400, 300), color='blue').save(img_path, 'JPEG')
        with open(img_path, 'rb') as f:
            md5 = hashlib.md5(f.read()).hexdigest()

        before = HistoricalMap.objects.count()
        pipeline = IngestionPipeline()
        result = pipeline.process_folder(folder, existing_md5_set={md5})
        after = HistoricalMap.objects.count()

        self.assertEqual(result['category'], 'D')
        self.assertEqual(after, before)  # 无新记录
