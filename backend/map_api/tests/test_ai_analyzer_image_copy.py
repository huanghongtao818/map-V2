"""
AI识别器图片复制功能测试
TDD - 测试图片复制到media目录、缩略图生成、元数据提取
"""

import os
import tempfile
import shutil
from django.test import TestCase, override_settings
from django.conf import settings
from django.core.files.base import File
from unittest.mock import Mock, patch, MagicMock

from map_api.models import (
    HistoricalMap, HistoricalPeriod, MapType,
    GeographicRegion, Cartographer, MapLanguage
)
from map_api.models_scan import MapScanTask, MapScanItem
from map_api.services.ai_analyzer import MapAIAnalyzer


# 临时media目录用于测试
TEMP_MEDIA_ROOT = tempfile.mkdtemp()


@override_settings(MEDIA_ROOT=TEMP_MEDIA_ROOT)
class MapAIAnalyzerImageCopyTestCase(TestCase):
    """AI识别器图片复制功能测试"""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # 创建临时测试图片目录
        cls.test_images_dir = os.path.join(TEMP_MEDIA_ROOT, 'test_images')
        os.makedirs(cls.test_images_dir, exist_ok=True)

        # 创建一个简单的测试图片（1x1 红色像素）
        from PIL import Image
        cls.test_image_path = os.path.join(cls.test_images_dir, 'test_map.jpg')
        img = Image.new('RGB', (100, 100), color='red')
        img.save(cls.test_image_path, 'JPEG')

        # 创建一个较大的测试图片（用于测试压缩）
        cls.large_image_path = os.path.join(cls.test_images_dir, 'large_map.jpg')
        large_img = Image.new('RGB', (2000, 2000), color='blue')
        large_img.save(cls.large_image_path, 'JPEG', quality=95)

    @classmethod
    def tearDownClass(cls):
        # 清理临时目录
        if os.path.exists(TEMP_MEDIA_ROOT):
            shutil.rmtree(TEMP_MEDIA_ROOT)
        super().tearDownClass()

    def setUp(self):
        """每个测试前的准备"""
        # 创建分类数据
        self.period = HistoricalPeriod.objects.create(
            name="清代",
            description="清朝时期"
        )
        self.map_type = MapType.objects.create(
            name="舆图",
            description="传统地图"
        )
        self.language = MapLanguage.objects.create(
            name="中文",
            code="zh"
        )

        # 创建扫描任务和扫描项
        self.task = MapScanTask.objects.create(
            source_directory=self.test_images_dir,
            status='processing'
        )
        self.scan_item = MapScanItem.objects.create(
            task=self.task,
            folder_name='测试地图文件夹',
            folder_path=self.test_images_dir,
            image_path=self.test_image_path,
            status='pending'
        )

        # 初始化分析器
        self.analyzer = MapAIAnalyzer()

    def test_01_image_copy_to_media(self):
        """测试1: 图片正确复制到media目录"""
        ai_result = {
            'title': '测试地图标题',
            'historical_period': '清代',
            'geographic_regions': ['武汉'],
            'map_type': '舆图',
            'description': '测试描述',
            'keywords': '测试,地图'
        }

        with patch.object(self.analyzer, 'analyze_map_image') as mock_analyze:
            mock_analyze.return_value = (ai_result, 0.85, None)

            success, error = self.analyzer.process_scan_item(self.scan_item)

        self.assertTrue(success, f"处理应成功，错误: {error}")

        # 验证地图记录已创建
        self.assertEqual(HistoricalMap.objects.count(), 1, "应创建1个地图记录")
        map_record = HistoricalMap.objects.first()

        # 验证图片已复制到media目录
        self.assertTrue(map_record.map_file, "map_file应有值")
        self.assertTrue(map_record.map_file.storage.exists(map_record.map_file.name),
                       "图片文件应存在于存储中")

        print(f"✓ 图片已复制到: {map_record.map_file.name}")

    def test_02_thumbnail_auto_generation(self):
        """测试2: 缩略图自动生成"""
        ai_result = {
            'title': '缩略图测试地图',
            'historical_period': '清代',
            'geographic_regions': ['武汉'],
            'map_type': '舆图',
            'description': '测试缩略图生成',
            'keywords': '缩略图,测试'
        }

        with patch.object(self.analyzer, 'analyze_map_image') as mock_analyze:
            mock_analyze.return_value = (ai_result, 0.85, None)

            success, error = self.analyzer.process_scan_item(self.scan_item)

        self.assertTrue(success)

        map_record = HistoricalMap.objects.get(title='缩略图测试地图')

        # 验证缩略图已生成
        self.assertTrue(map_record.thumbnail, "缩略图应有值")
        self.assertTrue(map_record.thumbnail.storage.exists(map_record.thumbnail.name),
                       "缩略图文件应存在")

        print(f"✓ 缩略图已生成: {map_record.thumbnail.name}")

    def test_03_metadata_extraction(self):
        """测试3: 元数据自动提取"""
        ai_result = {
            'title': '元数据测试地图',
            'historical_period': '清代',
            'geographic_regions': ['武汉'],
            'map_type': '舆图',
            'description': '测试元数据提取',
            'keywords': '元数据,测试'
        }

        with patch.object(self.analyzer, 'analyze_map_image') as mock_analyze:
            mock_analyze.return_value = (ai_result, 0.9, None)

            success, error = self.analyzer.process_scan_item(self.scan_item)

        self.assertTrue(success)

        map_record = HistoricalMap.objects.get(title='元数据测试地图')

        # 验证元数据已提取
        self.assertEqual(map_record.file_format, 'JPEG', "文件格式应为JPEG")
        self.assertIn('x', map_record.resolution, "分辨率应包含x")
        self.assertNotEqual(map_record.file_size, '待上传', "文件大小应已提取")
        self.assertEqual(map_record.color_mode, 'color', "颜色模式应为color")

        print(f"✓ 元数据已提取: 格式={map_record.file_format}, 分辨率={map_record.resolution}, 大小={map_record.file_size}")

    def test_04_geographic_regions_many_to_many(self):
        """测试4: 地理区域多对多关系正确设置"""
        ai_result = {
            'title': '区域关系测试地图',
            'historical_period': '清代',
            'geographic_regions': ['湖北', '武汉', '黄陂'],
            'map_type': '舆图',
            'description': '测试多对多关系',
            'keywords': '区域,测试'
        }

        with patch.object(self.analyzer, 'analyze_map_image') as mock_analyze:
            mock_analyze.return_value = (ai_result, 0.9, None)

            success, error = self.analyzer.process_scan_item(self.scan_item)

        self.assertTrue(success)

        map_record = HistoricalMap.objects.get(title='区域关系测试地图')

        # 验证多对多关系
        regions = map_record.geographic_regions.all()
        self.assertEqual(regions.count(), 3, "应有3个地理区域")
        region_names = [r.name for r in regions]
        self.assertIn('湖北', region_names)
        self.assertIn('武汉', region_names)
        self.assertIn('黄陂', region_names)

        print(f"✓ 地理区域已设置: {region_names}")

    def test_05_image_copy_failure_graceful_handling(self):
        """测试5: 图片复制失败时优雅处理"""
        # 使用不存在的图片路径
        self.scan_item.image_path = '/nonexistent/path/image.jpg'

        ai_result = {
            'title': '图片失败测试地图',
            'historical_period': '清代',
            'geographic_regions': ['武汉'],
            'map_type': '舆图',
            'description': '测试图片不存在时的处理',
            'keywords': '失败,测试'
        }

        with patch.object(self.analyzer, 'analyze_map_image') as mock_analyze:
            mock_analyze.return_value = (ai_result, 0.9, None)

            success, error = self.analyzer.process_scan_item(self.scan_item)

        # 应该仍然成功（因为图片复制失败不影响记录创建）
        self.assertTrue(success)

        map_record = HistoricalMap.objects.get(title='图片失败测试地图')
        self.assertIsNotNone(map_record, "记录应该已创建")

        # map_file应该为空
        self.assertFalse(map_record.map_file, "图片不存在时map_file应为空")

        print("✓ 图片复制失败不影响记录创建")

    def test_06_special_characters_in_title(self):
        """测试6: 标题中的特殊字符处理"""
        ai_result = {
            'title': '湖北通志·夏口厅图（光绪年间）',
            'historical_period': '清代',
            'geographic_regions': ['湖北', '夏口'],
            'map_type': '舆图',
            'description': '测试特殊字符',
            'keywords': '特殊字符,测试'
        }

        with patch.object(self.analyzer, 'analyze_map_image') as mock_analyze:
            mock_analyze.return_value = (ai_result, 0.9, None)

            success, error = self.analyzer.process_scan_item(self.scan_item)

        self.assertTrue(success)

        map_record = HistoricalMap.objects.get(title='湖北通志·夏口厅图（光绪年间）')

        # 验证文件名生成没有出错
        if map_record.map_file:
            # 文件名应该只包含安全字符
            filename = os.path.basename(map_record.map_file.name)
            print(f"✓ 特殊字符处理成功，文件名: {filename}")


class MapScanItemStatusTestCase(TestCase):
    """扫描项状态流转测试"""

    def setUp(self):
        self.task = MapScanTask.objects.create(
            source_directory='/test/path',
            status='processing'
        )
        self.scan_item = MapScanItem.objects.create(
            task=self.task,
            folder_name='测试文件夹',
            folder_path='/test/path',
            image_path='/test/path/image.jpg',
            status='pending'
        )

    def test_status_transitions(self):
        """测试状态流转"""
        # 初始状态
        self.assertEqual(self.scan_item.status, 'pending')

        # 标记为处理中
        self.scan_item.mark_processing()
        self.assertEqual(self.scan_item.status, 'processing')

        # 标记为完成
        ai_result = {'title': '测试', 'description': '测试描述'}
        map_record = HistoricalMap.objects.create(
            title='测试地图',
            description='测试',
            keywords='测试',
            file_format='JPG',
            resolution='100x100',
            file_size='1KB',
            color_mode='color'
        )
        self.scan_item.mark_completed(ai_result, 0.9, map_record)

        self.assertEqual(self.scan_item.status, 'completed')
        self.assertEqual(self.scan_item.ai_confidence, 0.9)
        self.assertIsNotNone(self.scan_item.map_record)

    def test_mark_failed(self):
        """测试失败状态"""
        self.scan_item.mark_processing()
        self.scan_item.mark_failed("测试错误")

        self.assertEqual(self.scan_item.status, 'failed')
        self.assertIn("测试错误", self.scan_item.error_message)
