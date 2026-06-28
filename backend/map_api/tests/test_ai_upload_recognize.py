"""
上传识别入库 API 测试

测试 POST /api/ai/upload-recognize/ 接口：
- 上传地图图片 → AI 识别 → 直接创建 HistoricalMap 入库
- 支持单文件与批量
- 基于 file_hash 防重
- AllowAny 权限

同时测试 recognize_map_with_ai() 函数已正确委托给 MapAIAnalyzer.analyze_map_image()
"""
import io
import os
import base64
import tempfile
from unittest.mock import patch, MagicMock

from django.test import TestCase
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient
from PIL import Image

from map_api.models import (
    HistoricalMap, HistoricalPeriod, MapType, GeographicRegion,
    Cartographer, MapLanguage,
)


def _make_test_jpeg_bytes(size=(100, 80), color=(120, 60, 40)) -> bytes:
    """生成一张合法的小 JPEG 图片字节，用于上传测试"""
    img = Image.new('RGB', size, color)
    buf = io.BytesIO()
    img.save(buf, format='JPEG', quality=70)
    return buf.getvalue()


class AIUploadRecognizeTestCase(TestCase):
    """上传识别入库接口测试"""

    @classmethod
    def setUpTestData(cls):
        # 预建一条带 file_hash 的地图，用于防重测试
        cls.existing_map = HistoricalMap.objects.create(
            title='已存在地图',
            file_hash='DUPLICATE_HASH_123',
            file_format='JPEG',
            resolution='100x80',
            file_size='1KB',
            color_mode='color',
        )

    def setUp(self):
        self.client = APIClient()
        self.jpeg_bytes = _make_test_jpeg_bytes()

    # ---------- 视图层级测试 ----------

    def test_no_files_returns_400(self):
        """未传 files 字段 → 400"""
        response = self.client.post('/api/ai/upload-recognize/', {})
        self.assertEqual(response.status_code, 400)
        data = response.json()
        self.assertIn('error', data)

    @patch('map_api.services.ai_analyzer.MapAIAnalyzer')
    def test_ai_not_configured_returns_500(self, mock_analyzer_class):
        """AI 服务未配置 → 500"""
        mock_analyzer = MagicMock()
        mock_analyzer.is_configured.return_value = False
        mock_analyzer_class.return_value = mock_analyzer

        response = self.client.post(
            '/api/ai/upload-recognize/',
            {'files': io.BytesIO(self.jpeg_bytes)},
            format='multipart',
        )
        self.assertEqual(response.status_code, 500)
        data = response.json()
        self.assertIn('AI服务未配置', data.get('error', ''))

    @patch('map_api.services.map_image_processor.MapImageProcessor')
    @patch('map_api.services.ai_analyzer.MapAIAnalyzer')
    def test_single_file_success_creates_map(self, mock_analyzer_class, mock_processor_class):
        """单文件成功识别 → 创建 HistoricalMap，字段正确"""
        # 模拟 AI 返回
        mock_analyzer = MagicMock()
        mock_analyzer.is_configured.return_value = True
        mock_analyzer.MODEL_NAME = 'MiniMax-M3'
        mock_analyzer.analyze_map_image.return_value = (
            {
                'title': '武汉三镇图',
                'description': '清代武汉三镇地图，标注长江、汉水',
                'historical_period': '清代',
                'map_type': '政区图',
                'geographic_regions': ['湖北', '武汉'],
                'cartographer': '佚名',
                'scale': '1:50000',
                'keywords': '武汉,长江,清代',
            },
            0.85,
            None,
        )
        mock_analyzer_class.return_value = mock_analyzer

        # 模拟图片处理
        mock_processor_class._calculate_file_hash.return_value = 'NEW_HASH_001'
        processed_path = tempfile.NamedTemporaryFile(suffix='.jpg', delete=False).name
        with open(processed_path, 'wb') as f:
            f.write(self.jpeg_bytes)
        mock_processor_class.process_for_storage.return_value = {
            'success': True,
            'output_path': processed_path,
        }

        initial_count = HistoricalMap.objects.count()
        response = self.client.post(
            '/api/ai/upload-recognize/',
            {'files': io.BytesIO(self.jpeg_bytes)},
            format='multipart',
        )

        try:
            self.assertEqual(response.status_code, 200)
            data = response.json()
            self.assertTrue(data['success'])
            self.assertEqual(data['total'], 1)
            self.assertEqual(data['created'], 1)
            self.assertEqual(data['skipped_duplicates'], 0)
            self.assertEqual(data['failed'], 0)

            self.assertEqual(HistoricalMap.objects.count(), initial_count + 1)

            # 校验新建记录字段
            new_map = HistoricalMap.objects.order_by('-id').first()
            self.assertEqual(new_map.title, '武汉三镇图')
            self.assertEqual(new_map.description, '清代武汉三镇地图，标注长江、汉水')
            self.assertEqual(new_map.scale, '1:50000')
            self.assertEqual(new_map.keywords, '武汉,长江,清代')
            self.assertEqual(new_map.ai_model_version, 'MiniMax-M3')
            self.assertEqual(new_map.file_hash, 'NEW_HASH_001')
            self.assertEqual(new_map.status, 'COMPLETED')
            self.assertIsNotNone(new_map.ai_last_check_at)

            # 校验 results 结构
            self.assertEqual(len(data['results']), 1)
            r = data['results'][0]
            self.assertEqual(r['status'], 'created')
            self.assertEqual(r['map_id'], new_map.id)
            self.assertEqual(r['title'], '武汉三镇图')
            self.assertAlmostEqual(r['confidence'], 0.85)
        finally:
            if os.path.exists(processed_path):
                os.unlink(processed_path)

    @patch('map_api.services.map_image_processor.MapImageProcessor')
    @patch('map_api.services.ai_analyzer.MapAIAnalyzer')
    def test_creates_related_objects_period_type_cartographer(self, mock_analyzer_class, mock_processor_class):
        """识别结果中的分类对象被 get_or_create"""
        mock_analyzer = MagicMock()
        mock_analyzer.is_configured.return_value = True
        mock_analyzer.MODEL_NAME = 'MiniMax-M3'
        mock_analyzer.analyze_map_image.return_value = (
            {
                'title': '测试图',
                'historical_period': '民国',
                'map_type': '地形图',
                'cartographer': '张三',
                'geographic_regions': ['北京'],
            },
            0.7,
            None,
        )
        mock_analyzer_class.return_value = mock_analyzer
        mock_processor_class._calculate_file_hash.return_value = 'HASH_RELATED_001'
        processed_path = tempfile.NamedTemporaryFile(suffix='.jpg', delete=False).name
        with open(processed_path, 'wb') as f:
            f.write(self.jpeg_bytes)
        mock_processor_class.process_for_storage.return_value = {
            'success': True, 'output_path': processed_path,
        }

        try:
            response = self.client.post(
                '/api/ai/upload-recognize/',
                {'files': io.BytesIO(self.jpeg_bytes)},
                format='multipart',
            )
            self.assertEqual(response.status_code, 200)

            # 验证分类对象被创建
            self.assertTrue(HistoricalPeriod.objects.filter(name='民国').exists())
            self.assertTrue(MapType.objects.filter(name='地形图').exists())
            self.assertTrue(Cartographer.objects.filter(name='张三').exists())
            self.assertTrue(GeographicRegion.objects.filter(name='北京').exists())
            self.assertTrue(MapLanguage.objects.filter(name='中文').exists())

            new_map = HistoricalMap.objects.order_by('-id').first()
            self.assertEqual(new_map.historical_period.name, '民国')
            self.assertEqual(new_map.map_type.name, '地形图')
            self.assertEqual(new_map.cartographer.name, '张三')
            self.assertEqual(new_map.language.name, '中文')
        finally:
            if os.path.exists(processed_path):
                os.unlink(processed_path)

    @patch('map_api.services.map_image_processor.MapImageProcessor')
    @patch('map_api.services.ai_analyzer.MapAIAnalyzer')
    def test_geographic_regions_many_to_many_set(self, mock_analyzer_class, mock_processor_class):
        """多对多地理区域关联正确建立"""
        mock_analyzer = MagicMock()
        mock_analyzer.is_configured.return_value = True
        mock_analyzer.MODEL_NAME = 'MiniMax-M3'
        mock_analyzer.analyze_map_image.return_value = (
            {
                'title': '多区域图',
                'geographic_regions': ['湖北', '武汉', '长江流域'],
            },
            0.6,
            None,
        )
        mock_analyzer_class.return_value = mock_analyzer
        mock_processor_class._calculate_file_hash.return_value = 'HASH_M2M_001'
        processed_path = tempfile.NamedTemporaryFile(suffix='.jpg', delete=False).name
        with open(processed_path, 'wb') as f:
            f.write(self.jpeg_bytes)
        mock_processor_class.process_for_storage.return_value = {
            'success': True, 'output_path': processed_path,
        }

        try:
            response = self.client.post(
                '/api/ai/upload-recognize/',
                {'files': io.BytesIO(self.jpeg_bytes)},
                format='multipart',
            )
            self.assertEqual(response.status_code, 200)

            new_map = HistoricalMap.objects.order_by('-id').first()
            regions = set(new_map.geographic_regions.values_list('name', flat=True))
            self.assertEqual(regions, {'湖北', '武汉', '长江流域'})
        finally:
            if os.path.exists(processed_path):
                os.unlink(processed_path)

    @patch('map_api.services.map_image_processor.MapImageProcessor')
    @patch('map_api.services.ai_analyzer.MapAIAnalyzer')
    def test_duplicate_file_hash_skipped(self, mock_analyzer_class, mock_processor_class):
        """已存在相同 file_hash → skipped_duplicate，不创建新记录"""
        mock_analyzer = MagicMock()
        mock_analyzer.is_configured.return_value = True
        mock_analyzer.MODEL_NAME = 'MiniMax-M3'
        mock_analyzer.analyze_map_image.return_value = (
            {'title': '重复图', 'historical_period': '清代'},
            0.9,
            None,
        )
        mock_analyzer_class.return_value = mock_analyzer
        # 返回已存在的 hash
        mock_processor_class._calculate_file_hash.return_value = 'DUPLICATE_HASH_123'

        initial_count = HistoricalMap.objects.count()
        response = self.client.post(
            '/api/ai/upload-recognize/',
            {'files': io.BytesIO(self.jpeg_bytes)},
            format='multipart',
        )

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data['created'], 0)
        self.assertEqual(data['skipped_duplicates'], 1)
        self.assertEqual(data['failed'], 0)
        self.assertEqual(HistoricalMap.objects.count(), initial_count)
        self.assertEqual(data['results'][0]['status'], 'skipped_duplicate')

    @patch('map_api.services.map_image_processor.MapImageProcessor')
    @patch('map_api.services.ai_analyzer.MapAIAnalyzer')
    def test_ai_returns_error_marks_failed(self, mock_analyzer_class, mock_processor_class):
        """AI 识别返回 error → status=failed，无新记录"""
        mock_analyzer = MagicMock()
        mock_analyzer.is_configured.return_value = True
        mock_analyzer.MODEL_NAME = 'MiniMax-M3'
        mock_analyzer.analyze_map_image.return_value = (None, None, 'API超时')
        mock_analyzer_class.return_value = mock_analyzer

        initial_count = HistoricalMap.objects.count()
        response = self.client.post(
            '/api/ai/upload-recognize/',
            {'files': io.BytesIO(self.jpeg_bytes)},
            format='multipart',
        )

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data['created'], 0)
        self.assertEqual(data['failed'], 1)
        self.assertEqual(HistoricalMap.objects.count(), initial_count)
        r = data['results'][0]
        self.assertEqual(r['status'], 'failed')
        self.assertIn('API超时', r['error'])

    @patch('map_api.services.map_image_processor.MapImageProcessor')
    @patch('map_api.services.ai_analyzer.MapAIAnalyzer')
    def test_batch_upload_mixed_results(self, mock_analyzer_class, mock_processor_class):
        """批量上传：1 成功 + 1 重复 + 1 AI 失败"""
        mock_analyzer = MagicMock()
        mock_analyzer.is_configured.return_value = True
        mock_analyzer.MODEL_NAME = 'MiniMax-M3'
        # 三次调用返回不同结果
        mock_analyzer.analyze_map_image.side_effect = [
            ({'title': '成功图', 'historical_period': '清代'}, 0.85, None),
            ({'title': '重复图'}, 0.7, None),
            (None, None, 'AI失败'),
        ]
        mock_analyzer_class.return_value = mock_analyzer

        # 三次哈希：新、重复、不会到这步
        mock_processor_class._calculate_file_hash.side_effect = [
            'BATCH_NEW_001',
            'DUPLICATE_HASH_123',  # 与 setUpTestData 中 existing_map 相同
        ]
        processed_path = tempfile.NamedTemporaryFile(suffix='.jpg', delete=False).name
        with open(processed_path, 'wb') as f:
            f.write(self.jpeg_bytes)
        mock_processor_class.process_for_storage.return_value = {
            'success': True, 'output_path': processed_path,
        }

        initial_count = HistoricalMap.objects.count()
        try:
            # 多文件同字段名：用 SimpleUploadedFile 列表
            files = [
                SimpleUploadedFile('f1.jpg', self.jpeg_bytes, content_type='image/jpeg'),
                SimpleUploadedFile('f2.jpg', self.jpeg_bytes, content_type='image/jpeg'),
                SimpleUploadedFile('f3.jpg', self.jpeg_bytes, content_type='image/jpeg'),
            ]
            response = self.client.post(
                '/api/ai/upload-recognize/',
                {'files': files},
                format='multipart',
            )
            self.assertEqual(response.status_code, 200)
            data = response.json()
            self.assertEqual(data['total'], 3)
            self.assertEqual(data['created'], 1)
            self.assertEqual(data['skipped_duplicates'], 1)
            self.assertEqual(data['failed'], 1)
            self.assertEqual(HistoricalMap.objects.count(), initial_count + 1)

            statuses = [r['status'] for r in data['results']]
            self.assertIn('created', statuses)
            self.assertIn('skipped_duplicate', statuses)
            self.assertIn('failed', statuses)
        finally:
            if os.path.exists(processed_path):
                os.unlink(processed_path)

    def test_endpoint_allowany_no_auth_required(self):
        """未登录可访问（不会因为权限返回 401/403）"""
        # 不传 files → 400（说明权限通过了，到达了视图逻辑）
        response = self.client.post('/api/ai/upload-recognize/', {})
        self.assertNotIn(response.status_code, [401, 403])
        self.assertEqual(response.status_code, 400)

    @patch('map_api.services.map_image_processor.MapImageProcessor')
    @patch('map_api.services.ai_analyzer.MapAIAnalyzer')
    def test_response_structure(self, mock_analyzer_class, mock_processor_class):
        """响应结构包含必需字段"""
        mock_analyzer = MagicMock()
        mock_analyzer.is_configured.return_value = True
        mock_analyzer.MODEL_NAME = 'MiniMax-M3'
        mock_analyzer.analyze_map_image.return_value = (
            {'title': '结构测试'}, 0.5, None,
        )
        mock_analyzer_class.return_value = mock_analyzer
        mock_processor_class._calculate_file_hash.return_value = 'STRUCT_HASH_001'
        processed_path = tempfile.NamedTemporaryFile(suffix='.jpg', delete=False).name
        with open(processed_path, 'wb') as f:
            f.write(self.jpeg_bytes)
        mock_processor_class.process_for_storage.return_value = {
            'success': True, 'output_path': processed_path,
        }

        try:
            response = self.client.post(
                '/api/ai/upload-recognize/',
                {'files': io.BytesIO(self.jpeg_bytes)},
                format='multipart',
            )
            data = response.json()
            for key in ['success', 'total', 'created', 'skipped_duplicates', 'failed', 'results']:
                self.assertIn(key, data, f'响应缺少字段: {key}')
            self.assertIsInstance(data['results'], list)
            if data['results']:
                r = data['results'][0]
                for key in ['filename', 'status', 'confidence']:
                    self.assertIn(key, r)
        finally:
            if os.path.exists(processed_path):
                os.unlink(processed_path)

    @patch('map_api.services.map_image_processor.MapImageProcessor')
    @patch('map_api.services.ai_analyzer.MapAIAnalyzer')
    def test_ai_model_version_set_to_minimax_m3(self, mock_analyzer_class, mock_processor_class):
        """新建记录的 ai_model_version 必须是 MiniMax-M3（回归测试）"""
        mock_analyzer = MagicMock()
        mock_analyzer.is_configured.return_value = True
        mock_analyzer.MODEL_NAME = 'MiniMax-M3'
        mock_analyzer.analyze_map_image.return_value = (
            {'title': '模型版本测试'}, 0.5, None,
        )
        mock_analyzer_class.return_value = mock_analyzer
        mock_processor_class._calculate_file_hash.return_value = 'MV_HASH_001'
        processed_path = tempfile.NamedTemporaryFile(suffix='.jpg', delete=False).name
        with open(processed_path, 'wb') as f:
            f.write(self.jpeg_bytes)
        mock_processor_class.process_for_storage.return_value = {
            'success': True, 'output_path': processed_path,
        }

        try:
            response = self.client.post(
                '/api/ai/upload-recognize/',
                {'files': io.BytesIO(self.jpeg_bytes)},
                format='multipart',
            )
            self.assertEqual(response.status_code, 200)
            new_map = HistoricalMap.objects.order_by('-id').first()
            self.assertEqual(new_map.ai_model_version, 'MiniMax-M3')
        finally:
            if os.path.exists(processed_path):
                os.unlink(processed_path)

    # ---------- recognize_map_with_ai 委托测试 ----------

    @patch('map_api.services.ai_analyzer.MapAIAnalyzer')
    def test_recognize_map_with_ai_delegates_to_analyzer(self, mock_analyzer_class):
        """recognize_map_with_ai 必须委托给 MapAIAnalyzer.analyze_map_image"""
        from map_api.ai_views import recognize_map_with_ai

        mock_analyzer = MagicMock()
        mock_analyzer.is_configured.return_value = True
        mock_analyzer.MODEL_NAME = 'MiniMax-M3'
        mock_analyzer.analyze_map_image.return_value = (
            {'title': '委托测试', 'historical_period': '清代'},
            0.9,
            None,
        )
        mock_analyzer_class.return_value = mock_analyzer

        image_b64 = base64.b64encode(self.jpeg_bytes).decode('utf-8')
        result = recognize_map_with_ai(image_b64, 'test.jpg')

        # 验证委托发生
        self.assertTrue(mock_analyzer.analyze_map_image.called)
        # 验证返回结构
        self.assertEqual(result['title'], '委托测试')
        self.assertEqual(result['filename'], 'test.jpg')
        self.assertEqual(result['confidence'], 0.9)
        self.assertIn('recognized_at', result)

    @patch('map_api.services.ai_analyzer.MapAIAnalyzer')
    def test_recognize_map_with_ai_returns_error_when_not_configured(self, mock_analyzer_class):
        """AI 未配置时 recognize_map_with_ai 返回错误结构"""
        from map_api.ai_views import recognize_map_with_ai

        mock_analyzer = MagicMock()
        mock_analyzer.is_configured.return_value = False
        mock_analyzer_class.return_value = mock_analyzer

        image_b64 = base64.b64encode(self.jpeg_bytes).decode('utf-8')
        result = recognize_map_with_ai(image_b64, 'test.jpg')

        self.assertEqual(result['confidence'], 0)
        self.assertIn('error', result)
        self.assertFalse(mock_analyzer.analyze_map_with_ai.called if hasattr(mock_analyzer, 'analyze_map_with_ai') else True)
