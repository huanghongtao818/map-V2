"""
M2: 四类分类器测试
TDD Red 阶段：定义 classify_folder 接口。
"""
import os
import shutil
import tempfile
from django.test import TestCase


class FolderClassifierTest(TestCase):
    """测试 A/B/C/D 四类分流决策树"""

    def setUp(self):
        self.tmpdir = tempfile.mkdtemp(prefix="classifier_")
        from PIL import Image as PILImage
        self.PILImage = PILImage

    def tearDown(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def _make_image(self, path, size=(800, 600), color='red', idx=0):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        img = self.PILImage.new('RGB', size, color=color)
        img.putpixel((10, 10), (idx % 256, (idx * 2) % 256, (idx * 3) % 256))
        img.save(path, 'JPEG')

    def test_classify_a_tile_folder(self):
        """A 类：164 张 IMG_xxxx 同尺寸 + 连续编号"""
        from map_api.services.folder_classifier import classify_folder
        folder = os.path.join(self.tmpdir, "1933汉口市全图3")
        for i in range(164):
            self._make_image(
                os.path.join(folder, f"IMG_{8181 + i}.JPG"),
                idx=i
            )
        category, info = classify_folder(folder)
        self.assertEqual(category, 'A')
        self.assertEqual(info['image_count'], 164)
        self.assertTrue(info['is_tile'])

    def test_classify_b_single_image(self):
        """B 类：1-2 张图片"""
        from map_api.services.folder_classifier import classify_folder
        folder = os.path.join(self.tmpdir, "1883湖北省城")
        self._make_image(os.path.join(folder, "1883.tif"))
        category, info = classify_folder(folder)
        self.assertEqual(category, 'B')
        self.assertEqual(info['image_count'], 1)

    def test_classify_c_multi_independent(self):
        """C 类：多张不同尺寸图片，无连续编号"""
        from map_api.services.folder_classifier import classify_folder
        folder = os.path.join(self.tmpdir, "田联申提供地图")
        # 5 张不同尺寸、不同文件名
        for i, (w, h) in enumerate([(800, 600), (1200, 900), (600, 400), (1000, 800), (900, 700)]):
            self._make_image(
                os.path.join(folder, f"map_{i}.jpg"),
                size=(w, h), idx=i
            )
        category, info = classify_folder(folder)
        self.assertEqual(category, 'C')
        self.assertEqual(info['image_count'], 5)

    def test_classify_d_duplicate(self):
        """D 类：所有图片 MD5 都已在 existing_md5_set 中"""
        import hashlib
        from map_api.services.folder_classifier import classify_folder
        folder = os.path.join(self.tmpdir, "dup_folder")
        self._make_image(os.path.join(folder, "img.jpg"))
        # 计算该文件 MD5 放入 existing 集合
        with open(os.path.join(folder, "img.jpg"), 'rb') as f:
            md5 = hashlib.md5(f.read()).hexdigest()
        category, info = classify_folder(folder, existing_md5_set={md5})
        self.assertEqual(category, 'D')

    def test_classify_a_with_docx(self):
        """A 类文件夹含 docx：仍为 A 类，但 info 记录 docx_path"""
        from map_api.services.folder_classifier import classify_folder
        folder = os.path.join(self.tmpdir, "1933汉口市全图3")
        for i in range(10):
            self._make_image(os.path.join(folder, f"IMG_{i}.JPG"), idx=i)
        # 加 docx
        with open(os.path.join(folder, "meta.docx"), "wb") as f:
            f.write(b"fake docx")
        category, info = classify_folder(folder)
        self.assertEqual(category, 'A')
        self.assertTrue(info['has_docx'])
        self.assertTrue(info['docx_path'].endswith('meta.docx'))

    def test_classify_b_with_two_images_no_pattern(self):
        """B 类：2 张图片、无连续编号模式"""
        from map_api.services.folder_classifier import classify_folder
        folder = os.path.join(self.tmpdir, "single_map_two_files")
        self._make_image(os.path.join(folder, "main.jpg"), idx=0)
        self._make_image(os.path.join(folder, "reference.jpg"), idx=1, color='blue')
        category, info = classify_folder(folder)
        self.assertEqual(category, 'B')

    def test_classify_excludes_docx_from_image_count(self):
        """docx 文件不计入图片数量"""
        from map_api.services.folder_classifier import classify_folder
        folder = os.path.join(self.tmpdir, "with_docx")
        self._make_image(os.path.join(folder, "only_map.jpg"))
        with open(os.path.join(folder, "desc.docx"), "wb") as f:
            f.write(b"docx content")
        category, info = classify_folder(folder)
        self.assertEqual(category, 'B')
        self.assertEqual(info['image_count'], 1)
        self.assertTrue(info['has_docx'])


class ModelFieldsMigrationTest(TestCase):
    """测试新增模型字段"""

    def test_historical_map_has_tile_fields(self):
        """HistoricalMap 有 source_type, tile_count, stitch_method 字段"""
        from map_api.models import HistoricalMap
        field_names = {f.name for f in HistoricalMap._meta.get_fields()}
        self.assertIn('source_type', field_names)
        self.assertIn('tile_count', field_names)
        self.assertIn('stitch_method', field_names)
        self.assertIn('source_tiles_dir', field_names)

    def test_scan_item_has_category_fields(self):
        """MapScanItem 有 category, stitch_status, stitched_image_path, duplicate_of"""
        from map_api.models_scan import MapScanItem
        field_names = {f.name for f in MapScanItem._meta.get_fields()}
        self.assertIn('category', field_names)
        self.assertIn('stitch_status', field_names)
        self.assertIn('stitched_image_path', field_names)
        self.assertIn('duplicate_of', field_names)

    def test_create_historical_map_with_tile_fields(self):
        """能创建带 source_type='tile_stitched' 的记录"""
        from map_api.models import HistoricalMap
        m = HistoricalMap.objects.create(
            title="测试切片地图",
            description="test",
            keywords="test",
            source_type='tile_stitched',
            tile_count=164,
            stitch_method='grid',
            source_tiles_dir='/tmp/test_tiles',
        )
        self.assertEqual(m.source_type, 'tile_stitched')
        self.assertEqual(m.tile_count, 164)
        self.assertEqual(m.stitch_method, 'grid')
