"""
地图扫描服务测试
按照TDD标准进行测试
"""
import os
import tempfile
import shutil
from django.test import TestCase, TransactionTestCase
from django.contrib.auth.models import User
from map_api.models_scan import MapScanTask, MapScanItem
from map_api.services.scanner import MapDirectoryScanner
from map_api.services.ai_analyzer import MapAIAnalyzer


class MapDirectoryScannerTest(TestCase):
    """目录扫描器测试"""

    def setUp(self):
        """创建测试目录结构"""
        self.test_dir = tempfile.mkdtemp()
        self.create_test_folders()

    def tearDown(self):
        """清理测试目录"""
        if os.path.exists(self.test_dir):
            shutil.rmtree(self.test_dir)

    def create_test_folders(self):
        """创建测试文件夹结构"""
        # 有效地图文件夹
        map1_dir = os.path.join(self.test_dir, '磨山图')
        os.makedirs(map1_dir)
        with open(os.path.join(map1_dir, 'map.jpg'), 'wb') as f:
            f.write(b'fake image data')

        # 另一个地图文件夹
        map2_dir = os.path.join(self.test_dir, '葛店图')
        os.makedirs(map2_dir)
        with open(os.path.join(map2_dir, 'scan.jpg'), 'wb') as f:
            f.write(b'fake image data 2')

        # 空文件夹（应该被跳过）
        empty_dir = os.path.join(self.test_dir, '空文件夹')
        os.makedirs(empty_dir)

    def test_validate_directory_valid(self):
        """测试验证有效目录"""
        is_valid, error = MapDirectoryScanner.validate_directory(self.test_dir)
        self.assertTrue(is_valid)
        self.assertEqual(error, "")

    def test_validate_directory_not_exists(self):
        """测试验证不存在的目录"""
        is_valid, error = MapDirectoryScanner.validate_directory('/nonexistent/path')
        self.assertFalse(is_valid)
        self.assertIn('不存在', error)

    def test_scan_directory(self):
        """测试扫描目录"""
        task = MapScanTask.objects.create(
            source_directory=self.test_dir,
            skip_existing=False
        )

        scanner = MapDirectoryScanner(task)
        folder_count, folders = scanner.scan()

        # 应该找到2个有效地图文件夹
        self.assertEqual(folder_count, 2)
        self.assertEqual(len(folders), 2)

        # 验证文件夹名称
        folder_names = [f['folder_name'] for f in folders]
        self.assertIn('磨山图', folder_names)
        self.assertIn('葛店图', folder_names)

    def test_create_scan_items(self):
        """测试创建扫描项"""
        task = MapScanTask.objects.create(
            source_directory=self.test_dir,
            skip_existing=False
        )

        scanner = MapDirectoryScanner(task)
        scanner.scan()
        items_created = scanner.create_scan_items()

        self.assertEqual(items_created, 2)
        self.assertEqual(task.items.count(), 2)

        # 验证扫描项状态
        for item in task.items.all():
            self.assertEqual(item.status, 'pending')


class MapAIAnalyzerTest(TestCase):
    """AI分析器测试"""

    def setUp(self):
        """初始化测试"""
        self.analyzer = MapAIAnalyzer()

    def test_api_configured(self):
        """测试API是否配置"""
        self.assertTrue(self.analyzer.is_configured())

    def test_encode_image(self):
        """测试图片编码"""
        with tempfile.NamedTemporaryFile(suffix='.jpg', delete=False) as f:
            f.write(b'test image data')
            temp_path = f.name

        try:
            base64_data = self.analyzer._encode_image(temp_path)
            self.assertIsInstance(base64_data, str)
            self.assertGreater(len(base64_data), 0)
        finally:
            os.unlink(temp_path)

    def test_estimate_confidence(self):
        """测试置信度估算"""
        # 完整数据
        full_data = {
            'title': '测试地图',
            'historical_period': '民国',
            'geographic_regions': ['武汉'],
            'map_type': '地形图',
            'description': '这是一张详细的武汉地区地形图，包含了山脉、河流、道路等地理信息。',
            'keywords': '武汉,地形图,民国'
        }
        confidence = self.analyzer._estimate_confidence(full_data)
        self.assertGreater(confidence, 0.7)

        # 不完整数据
        partial_data = {
            'title': '测试',
            'historical_period': '',
            'geographic_regions': [],
            'map_type': 'unknown',
            'description': '简短',
            'keywords': ''
        }
        confidence = self.analyzer._estimate_confidence(partial_data)
        self.assertLess(confidence, 0.5)


class MapScanTaskIntegrationTest(TransactionTestCase):
    """扫描任务集成测试"""

    def setUp(self):
        """创建测试用户和目录"""
        self.user = User.objects.create_user(
            username='testuser',
            password='testpass123'
        )
        self.test_dir = tempfile.mkdtemp()

        # 创建测试地图
        map_dir = os.path.join(self.test_dir, '测试地图')
        os.makedirs(map_dir)

        # 创建测试图片
        from PIL import Image
        img = Image.new('RGB', (100, 100), color='red')
        img.save(os.path.join(map_dir, 'map.jpg'))

    def tearDown(self):
        """清理测试数据"""
        if os.path.exists(self.test_dir):
            shutil.rmtree(self.test_dir)
        self.user.delete()

    def test_full_scan_workflow(self):
        """测试完整扫描工作流"""
        # 1. 创建扫描任务
        task = MapScanTask.objects.create(
            source_directory=self.test_dir,
            skip_existing=False,
            created_by=self.user
        )

        # 2. 执行扫描
        scanner = MapDirectoryScanner(task)
        folder_count, folders = scanner.scan()
        self.assertEqual(folder_count, 1)

        # 3. 创建扫描项
        items_created = scanner.create_scan_items()
        self.assertEqual(items_created, 1)

        # 4. 验证扫描项
        item = task.items.first()
        self.assertIsNotNone(item)
        self.assertEqual(item.folder_name, '测试地图')
        self.assertEqual(item.status, 'pending')
        self.assertTrue(os.path.exists(item.image_path))

    def test_skip_existing_maps(self):
        """测试跳过已存在的地图"""
        from map_api.models import HistoricalMap

        # 创建已存在的地图
        HistoricalMap.objects.create(title='测试地图')

        # 创建扫描任务（跳过已存在）
        task = MapScanTask.objects.create(
            source_directory=self.test_dir,
            skip_existing=True
        )

        scanner = MapDirectoryScanner(task)
        scanner.scan()
        items_created = scanner.create_scan_items()

        # 应该跳过已存在的地图
        self.assertEqual(items_created, 0)
        self.assertEqual(task.items.count(), 1)

        item = task.items.first()
        self.assertEqual(item.status, 'skipped')
