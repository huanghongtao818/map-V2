"""
AI识别功能的测试用例
使用Django TestCase框架
"""

import os
import json
import base64
from django.test import TestCase, Client
from django.urls import reverse
from django.conf import settings
from unittest.mock import patch, MagicMock

from .models import HistoricalMap, HistoricalPeriod, MapType


class AIRecognitionTestCase(TestCase):
    """AI识别功能测试"""

    def setUp(self):
        """测试前准备"""
        self.client = Client()

        # 创建测试用分类数据
        self.period = HistoricalPeriod.objects.create(
            name="清代",
            description="清朝时期(1644-1912)"
        )
        self.map_type = MapType.objects.create(
            name="行政区划图",
            description="行政区划类地图"
        )

        # 测试图片路径
        self.test_image_path = os.path.join(
            settings.MEDIA_ROOT,
            'maps',
            '黄陂县舆图1',
            '黄陂县舆图南.jpg'
        )

    def test_ai_categories_api(self):
        """测试获取分类数据API"""
        response = self.client.get('/api/ai/categories/')
        self.assertEqual(response.status_code, 200)

        data = response.json()
        self.assertTrue(data.get('success'))
        self.assertIn('data', data)
        self.assertIn('historical_periods', data['data'])
        self.assertIn('map_types', data['data'])

    def test_ai_upload_images_api(self):
        """测试上传图片API"""
        # 检查测试图片是否存在
        if not os.path.exists(self.test_image_path):
            self.skipTest("测试图片不存在")

        with open(self.test_image_path, 'rb') as f:
            response = self.client.post(
                '/api/ai/upload/',
                {'files': f},
                format='multipart'
            )

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data.get('success'))
        self.assertIsNotNone(data.get('task_id'))
        self.assertEqual(data.get('count'), 1)

    def test_ai_upload_invalid_file(self):
        """测试上传非图片文件"""
        # 创建一个假的文本文件
        fake_file = SimpleUploadedFile(
            "test.txt",
            b"not an image",
            content_type="text/plain"
        )

        response = self.client.post(
            '/api/ai/upload/',
            {'files': fake_file},
            format='multipart'
        )

        # 应该返回400错误或空文件列表
        self.assertEqual(response.status_code, 400)

    def test_ai_recognize_without_task_id(self):
        """测试没有task_id的识别请求"""
        response = self.client.post(
            '/api/ai/recognize/',
            {'files': []},
            content_type='application/json'
        )

        self.assertEqual(response.status_code, 400)

    @patch('map_api.ai_views.recognize_map_with_ai')
    def test_ai_recognize_success(self, mock_recognize):
        """测试成功的AI识别"""
        # Mock识别结果
        mock_recognize.return_value = {
            'title': '测试地图',
            'historical_period': '清代',
            'geographic_regions': ['湖北', '武汉'],
            'map_type': '行政区划图',
            'confidence': 0.95,
            'description': '测试描述'
        }

        # 先上传
        if not os.path.exists(self.test_image_path):
            self.skipTest("测试图片不存在")

        with open(self.test_image_path, 'rb') as f:
            upload_response = self.client.post(
                '/api/ai/upload/',
                {'files': f},
                format='multipart'
            )

        task_id = upload_response.json()['task_id']
        files = upload_response.json()['files']

        # 再识别
        response = self.client.post(
            '/api/ai/recognize/',
            {'task_id': task_id, 'files': files},
            content_type='application/json'
        )

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data.get('success'))
        self.assertEqual(len(data.get('results', [])), 1)
        self.assertEqual(data['results'][0]['title'], '测试地图')

    def test_ai_batch_confirm_empty(self):
        """测试空数据的批量确认"""
        response = self.client.post(
            '/api/ai/batch-confirm/',
            {'results': []},
            content_type='application/json'
        )

        self.assertEqual(response.status_code, 400)


class AIMatchingEngineTestCase(TestCase):
    """AI匹配引擎测试"""

    def setUp(self):
        """测试前准备"""
        from .ai_matching import AIMatchingEngine

        # 创建测试分类
        HistoricalPeriod.objects.create(name="明代", description="明朝时期")
        HistoricalPeriod.objects.create(name="清代", description="清朝时期")

        self.engine = AIMatchingEngine()

    def test_match_period_exact(self):
        """测试精确匹配历史时期"""
        result = self.engine.match_period("清代")

        self.assertIsNotNone(result)
        self.assertEqual(result['name'], "清代")
        self.assertEqual(result['match_type'], "exact")
        self.assertEqual(result['confidence'], 1.0)

    def test_match_period_fuzzy(self):
        """测试模糊匹配历史时期"""
        result = self.engine.match_period("清朝")

        self.assertIsNotNone(result)
        # 应该能匹配到清代
        self.assertIn(result['name'], ["清代", "清朝"])

    def test_match_period_new(self):
        """测试创建新历史时期"""
        result = self.engine.match_period("未知时代")

        self.assertIsNotNone(result)
        self.assertEqual(result['match_type'], 'new')

    def test_match_regions(self):
        """测试匹配地理区域"""
        from map_api.ai_matching import AIMatchingEngine
        from map_api.models import GeographicRegion

        GeographicRegion.objects.create(name="湖北省")
        GeographicRegion.objects.create(name="武汉市")

        engine = AIMatchingEngine()
        results = engine.match_regions(["湖北省", "武汉市", "黄陂区"])

        self.assertEqual(len(results), 3)
        # 湖北省应该精确匹配
        self.assertEqual(results[0]['match_type'], 'exact')


class MapDataImportTestCase(TestCase):
    """地图数据导入测试"""

    def test_import_valid_data(self):
        """测试导入有效的地图数据"""
        from .map_importer import MapDataImporter

        importer = MapDataImporter()

        test_data = [{
            "title": "测试地图",
            "historical_period": "清代",
            "geographic_regions": ["湖北"],
            "map_type": "行政区划图"
        }]

        result = importer.json_to_database(test_data)

        self.assertEqual(len(result), 1)
        self.assertTrue(HistoricalMap.objects.filter(title="测试地图").exists())

    def test_import_missing_title(self):
        """测试导入缺少标题的数据"""
        from .map_importer import MapDataImporter

        importer = MapDataImporter()

        test_data = [{
            "historical_period": "清代"
        }]

        # 应该自动生成默认标题
        result = importer.json_to_database(test_data)

        self.assertEqual(len(result), 1)


# 用于测试的工具函数
from django.core.files.uploadedfile import SimpleUploadedFile
