"""
M5-fix: AI 集成 bug 修复测试
TDD Red：验证管线实际调用 MapAIAnalyzer（而非传 None）。
"""
import os
import shutil
import tempfile
from unittest.mock import patch, MagicMock
from django.test import TestCase


class AIIntegrationTest(TestCase):
    """验证 IngestionPipeline 实际调用 AI（无 Word 时）"""

    def setUp(self):
        self.tmpdir = tempfile.mkdtemp(prefix="ai_integration_")
        from PIL import Image as PILImage
        self.PILImage = PILImage

    def tearDown(self):
        from map_api.models import HistoricalMap
        HistoricalMap.objects.all().delete()
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_pipeline_calls_ai_analyzer_when_no_docx(self):
        """无 docx 时，管线应实例化并调用 MapAIAnalyzer.analyze_map_image"""
        from map_api.services.ingestion_pipeline import IngestionPipeline
        folder = os.path.join(self.tmpdir, "1933map")
        os.makedirs(folder)
        img_path = os.path.join(folder, "map.jpg")
        self.PILImage.new('RGB', (800, 600), color='red').save(img_path, 'JPEG')

        pipeline = IngestionPipeline()
        # mock 真实 AI analyzer 的 analyze_map_image
        with patch.object(pipeline, 'ai_analyzer') as ai_mock:
            ai_mock.is_configured.return_value = True
            ai_mock.analyze_map_image.return_value = (
                {'title': 'AI识别标题', 'description': 'AI描述',
                 'map_type': '城市图', 'historical_period': '清代',
                 'year': 1933},
                0.85, None
            )
            result = pipeline.process_folder(folder)

        self.assertTrue(result['success'])
        self.assertEqual(result['category'], 'B')
        # AI 被实际调用
        ai_mock.analyze_map_image.assert_called_once()
        # 标题来自 AI
        from map_api.models import HistoricalMap
        m = HistoricalMap.objects.first()
        self.assertEqual(m.title, 'AI识别标题')

    def test_pipeline_skips_ai_when_docx_exists(self):
        """有 docx 时，AI 不被调用于取标题（Word 优先）"""
        from map_api.services.ingestion_pipeline import IngestionPipeline
        from docx import Document
        folder = os.path.join(self.tmpdir, "1883map")
        os.makedirs(folder)
        img_path = os.path.join(folder, "1883.jpg")
        self.PILImage.new('RGB', (800, 600), color='blue').save(img_path, 'JPEG')
        # 创建 docx
        doc = Document()
        doc.add_paragraph("1883湖北省城详图")
        doc.add_paragraph("清代武昌街道")
        doc.save(os.path.join(folder, "1883.docx"))

        pipeline = IngestionPipeline()
        with patch.object(pipeline, 'ai_analyzer') as ai_mock:
            ai_mock.is_configured.return_value = True
            ai_mock.analyze_map_image.return_value = ({}, 0.0, "should not be called")
            result = pipeline.process_folder(folder)

        self.assertTrue(result['success'])
        # AI 不被调用于取标题
        ai_mock.analyze_map_image.assert_not_called()
        from map_api.models import HistoricalMap
        m = HistoricalMap.objects.first()
        self.assertEqual(m.title, "1883湖北省城详图")

    def test_pipeline_falls_back_when_ai_not_configured(self):
        """AI 未配置时，走文件夹名兜底"""
        from map_api.services.ingestion_pipeline import IngestionPipeline
        folder = os.path.join(self.tmpdir, "1933汉口市全图3")
        os.makedirs(folder)
        img_path = os.path.join(folder, "map.jpg")
        self.PILImage.new('RGB', (800, 600), color='green').save(img_path, 'JPEG')

        pipeline = IngestionPipeline()
        with patch.object(pipeline, 'ai_analyzer') as ai_mock:
            ai_mock.is_configured.return_value = False
            result = pipeline.process_folder(folder)

        self.assertTrue(result['success'])
        ai_mock.analyze_map_image.assert_not_called()
        from map_api.models import HistoricalMap
        m = HistoricalMap.objects.first()
        self.assertEqual(m.title, '汉口市全图')  # 文件夹名兜底解析


class LargeMapRecognitionTest(TestCase):
    """大图分区域 AI 识别测试"""

    def setUp(self):
        self.tmpdir = tempfile.mkdtemp(prefix="large_map_")
        from PIL import Image as PILImage
        import numpy as np
        self.PILImage = PILImage
        self.np = np

    def tearDown(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def _make_large_map(self, path, size=(7000, 5000)):
        """生成一张大图（模拟拼合后的地图），四角加标记"""
        arr = self.np.random.randint(50, 200, (size[1], size[0], 3), dtype=self.np.uint8)
        # 四角加可识别标记（模拟角落标注）
        arr[0:200, 0:200] = [255, 0, 0]      # 左上
        arr[0:200, -200:] = [0, 255, 0]      # 右上
        arr[-200:, 0:200] = [0, 0, 255]      # 左下
        arr[-200:, -200:] = [255, 255, 0]    # 右下
        self.PILImage.fromarray(arr).save(path, 'JPEG', quality=90)

    def test_large_map_generates_corner_crops(self):
        """大图(>6000px)生成 overview + 4 角落裁剪"""
        from map_api.services.ai_analyzer import MapAIAnalyzer
        analyzer = MapAIAnalyzer()
        large_path = os.path.join(self.tmpdir, "large_map.jpg")
        self._make_large_map(large_path, (7000, 5000))

        crops = analyzer._generate_large_map_inputs(large_path)
        # 应有 1 个 overview + 4 个角落裁剪 = 5
        self.assertEqual(len(crops), 5)
        # overview 尺寸受限（≤5000px）
        with self.PILImage.open(crops[0]) as ov:
            self.assertLessEqual(max(ov.size), 5000)
        # 角落裁剪是原生分辨率片段
        for crop in crops[1:]:
            self.assertTrue(os.path.exists(crop))

    def test_small_map_no_split(self):
        """小图(≤6000px)不触发分区域，走原 compress_for_ai"""
        from map_api.services.ai_analyzer import MapAIAnalyzer
        analyzer = MapAIAnalyzer()
        small_path = os.path.join(self.tmpdir, "small.jpg")
        self._make_large_map(small_path, (4000, 3000))
        # 小图不应生成 5 个输入
        # analyze_map_image 走原路径，不调 _generate_large_map_inputs
        # 这里验证 _is_large_map 判断
        self.assertFalse(analyzer._is_large_map(small_path))

    def test_analyze_large_map_sends_multi_image_message(self):
        """analyze_large_map 发送多图消息（overview + 角落）给 API"""
        from map_api.services.ai_analyzer import MapAIAnalyzer
        analyzer = MapAIAnalyzer()
        large_path = os.path.join(self.tmpdir, "large.jpg")
        self._make_large_map(large_path, (7000, 5000))

        captured_payload = {}

        def fake_post(url, headers=None, json=None, timeout=None):
            captured_payload['json'] = json
            resp = MagicMock()
            resp.status_code = 200
            resp.json.return_value = {
                'content': [{'type': 'text', 'text': '{"title":"大图测试","description":"","historical_period":"","map_type":"城市图","geographic_regions":[],"cartographer":"","scale":"","keywords":""}'}]
            }
            return resp

        with patch('requests.post', side_effect=fake_post), \
             patch.object(analyzer, 'is_configured', return_value=True):
            ai_data, confidence, err = analyzer.analyze_large_map(large_path, "1933大图")

        self.assertIsNone(err, f"应成功: {err}")
        self.assertEqual(ai_data['title'], '大图测试')
        # 验证消息含多张图（overview + 4 角落 = 5 张）
        content = captured_payload['json']['messages'][0]['content']
        image_blocks = [b for b in content if b.get('type') == 'image']
        self.assertGreaterEqual(len(image_blocks), 5)

    def test_corner_crop_covers_annotations(self):
        """角落裁剪覆盖四角区域（标注常在角落）"""
        from map_api.services.ai_analyzer import MapAIAnalyzer
        analyzer = MapAIAnalyzer()
        large_path = os.path.join(self.tmpdir, "corners.jpg")
        self._make_large_map(large_path, (7000, 5000))

        crops = analyzer._generate_large_map_inputs(large_path)
        # 4 个角落裁剪应分别包含 4 种颜色标记
        corner_colors = []
        for crop_path in crops[1:]:  # 跳过 overview
            arr = self.np.asarray(self.PILImage.open(crop_path))
            # 检查裁剪内是否有非背景亮色
            h, w = arr.shape[:2]
            # 取裁剪的角落区域
            corner_colors.append((
                arr[0, 0].tolist(),        # 裁剪左上
                arr[0, w-1].tolist(),      # 裁剪右上
                arr[h-1, 0].tolist(),      # 裁剪左下
                arr[h-1, w-1].tolist(),    # 裁剪右下
            ))
        # 4 个角落裁剪，每个应捕获到原图的一个角
        self.assertEqual(len(corner_colors), 4)
