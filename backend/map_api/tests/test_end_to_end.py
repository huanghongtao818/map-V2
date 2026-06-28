"""
M6: 端到端集成测试

用一个临时目录构造 A/B/C/D 四类代表文件夹，跑 IngestionPipeline 全流程，
验证：
  T5.1 四类各一 → A 1条/B 1条/C N条/D 0条
  T5.2 全库无 MD5 重复
  T5.4 缩略图字段（source_type 正确即视为可生成缩略图）
  T5.5 原文件未动（路径仍存在）
"""
import hashlib
import os
import shutil
import tempfile
from unittest.mock import patch
from django.test import TestCase


class EndToEndFourClassesTest(TestCase):
    """T5.1: 四类代表文件夹跑全流程"""

    def setUp(self):
        self.tmpdir = tempfile.mkdtemp(prefix="e2e_")
        from PIL import Image as PILImage
        self.PILImage = PILImage
        self._build_dataset()

    def tearDown(self):
        from map_api.models import HistoricalMap
        HistoricalMap.objects.all().delete()
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def _make_image(self, path, size=(800, 600), color='red', idx=0):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        img = self.PILImage.new('RGB', size, color=color)
        img.putpixel((10, 10), (idx % 256, (idx * 2) % 256, (idx * 3) % 256))
        img.save(path, 'JPEG')

    def _build_dataset(self):
        """构造 A/B/C/D 四类文件夹"""
        # A 类：10 张 IMG_xxxx 切片
        a_folder = os.path.join(self.tmpdir, "1933汉口市全图3")
        for i in range(10):
            self._make_image(os.path.join(a_folder, f"IMG_{i:04d}.JPG"), idx=i)
        self.a_folder = a_folder

        # B 类：1 张单图
        b_folder = os.path.join(self.tmpdir, "1883湖北省城")
        self._make_image(os.path.join(b_folder, "1883.jpg"), idx=100)
        self.b_folder = b_folder

        # C 类：5 张不同尺寸多图
        c_folder = os.path.join(self.tmpdir, "田联申提供地图")
        for i in range(5):
            self._make_image(
                os.path.join(c_folder, f"map_{i}.jpg"),
                size=(800 + i * 100, 600 + i * 50), idx=200 + i
            )
        self.c_folder = c_folder

        # D 类：与 B 类同内容（重复）
        d_folder = os.path.join(self.tmpdir, "dup_of_b")
        os.makedirs(d_folder, exist_ok=True)
        shutil.copy(
            os.path.join(b_folder, "1883.jpg"),
            os.path.join(d_folder, "1883.jpg"),
        )
        self.d_folder = d_folder

        # 预计算 B 类图片 MD5（用于 D 类判定）
        with open(os.path.join(b_folder, "1883.jpg"), 'rb') as f:
            self.b_md5 = hashlib.md5(f.read()).hexdigest()

    def test_four_classes_end_to_end(self):
        """T5.1: A→1, B→1, C→5, D→0"""
        from map_api.services.ingestion_pipeline import IngestionPipeline
        from map_api.models import HistoricalMap

        pipeline = IngestionPipeline()
        # mock 拼合器（避免真实 SIFT）和元数据
        with patch.object(pipeline, 'stitcher') as stitcher_mock, \
             patch.object(pipeline, 'metadata_resolver') as meta_mock:
            stitcher_mock.stitch.return_value = {
                'success': True, 'method': 'grid',
                'tile_count': 10, 'output_path': '/tmp/e2e_stitched.jpg',
                'output_size': (2000, 1500),
            }
            meta_mock.resolve_metadata.return_value = {
                'title': '测试地图', 'description': '', 'year': 1933,
                'source': 'folder_name',
            }

            r_a = pipeline.process_folder(self.a_folder)
            r_b = pipeline.process_folder(self.b_folder)
            r_c = pipeline.process_folder(self.c_folder)
            # D 类：传入已存在的 MD5 集合（含 b 的 md5）
            r_d = pipeline.process_folder(self.d_folder, existing_md5_set={self.b_md5})

        self.assertEqual(r_a['category'], 'A')
        self.assertEqual(r_a['records_created'], 1)
        self.assertEqual(r_b['category'], 'B')
        self.assertEqual(r_b['records_created'], 1)
        self.assertEqual(r_c['category'], 'C')
        self.assertEqual(r_c['records_created'], 5)
        self.assertEqual(r_d['category'], 'D')
        self.assertEqual(r_d['records_created'], 0)
        self.assertTrue(r_d['skipped_as_duplicate'])

        # 总记录数 = 1 + 1 + 5 = 7
        self.assertEqual(HistoricalMap.objects.count(), 7)

    def test_no_md5_duplicate_in_db(self):
        """T5.2: 全库无 original_file_hash 重复"""
        from map_api.services.ingestion_pipeline import IngestionPipeline
        from map_api.models import HistoricalMap
        from django.db.models import Count

        pipeline = IngestionPipeline()
        with patch.object(pipeline, 'stitcher') as stitcher_mock, \
             patch.object(pipeline, 'metadata_resolver') as meta_mock:
            stitcher_mock.stitch.return_value = {
                'success': True, 'method': 'grid', 'tile_count': 10,
                'output_path': '/tmp/e2e.jpg', 'output_size': (2000, 1500),
            }
            meta_mock.resolve_metadata.return_value = {
                'title': 't', 'source': 'folder_name',
            }
            pipeline.process_folder(self.a_folder)
            pipeline.process_folder(self.b_folder)
            pipeline.process_folder(self.c_folder)
            pipeline.process_folder(self.d_folder, existing_md5_set={self.b_md5})

        # 查询重复的 original_file_hash
        dups = (
            HistoricalMap.objects
            .exclude(original_file_hash='')
            .values('original_file_hash')
            .annotate(cnt=Count('id'))
            .filter(cnt__gt=1)
        )
        self.assertEqual(dups.count(), 0, f"发现重复 MD5: {list(dups)}")

    def test_source_type_distribution(self):
        """T5.4扩展: source_type 分布正确"""
        from map_api.services.ingestion_pipeline import IngestionPipeline
        from map_api.models import HistoricalMap
        from django.db.models import Count

        pipeline = IngestionPipeline()
        with patch.object(pipeline, 'stitcher') as stitcher_mock, \
             patch.object(pipeline, 'metadata_resolver') as meta_mock:
            stitcher_mock.stitch.return_value = {
                'success': True, 'method': 'grid', 'tile_count': 10,
                'output_path': '/tmp/e2e.jpg', 'output_size': (2000, 1500),
            }
            meta_mock.resolve_metadata.return_value = {
                'title': 't', 'source': 'folder_name',
            }
            pipeline.process_folder(self.a_folder)
            pipeline.process_folder(self.b_folder)
            pipeline.process_folder(self.c_folder)

        # A 类 1 条 tile_stitched, B 类 1 条 single, C 类 5 条 multi_independent
        self.assertEqual(
            HistoricalMap.objects.filter(source_type='tile_stitched').count(), 1
        )
        self.assertEqual(
            HistoricalMap.objects.filter(source_type='single').count(), 1
        )
        self.assertEqual(
            HistoricalMap.objects.filter(source_type='multi_independent').count(), 5
        )

    def test_original_files_untouched(self):
        """T5.5: 入库后原文件未删除未移动"""
        from map_api.services.ingestion_pipeline import IngestionPipeline

        b_image = os.path.join(self.b_folder, "1883.jpg")
        self.assertTrue(os.path.exists(b_image))
        size_before = os.path.getsize(b_image)

        pipeline = IngestionPipeline()
        with patch.object(pipeline, 'metadata_resolver') as meta_mock:
            meta_mock.resolve_metadata.return_value = {
                'title': 't', 'source': 'folder_name',
            }
            pipeline.process_folder(self.b_folder)

        self.assertTrue(os.path.exists(b_image))
        self.assertEqual(os.path.getsize(b_image), size_before)
