"""
TileAssembler 切割地图检测与拼装 TDD 测试
"""
import os
import io
import tempfile
import shutil
from unittest.mock import patch, MagicMock
from django.test import TestCase
from PIL import Image

from map_api.services.image_processor import TileAssembler


def _make_img(path, width=500, height=500, color='RGB', fill=(200, 100, 50)):
    """创建测试图片文件"""
    img = Image.new(color, (width, height), fill)
    img.save(path)


class TestScanImages(TestCase):
    """_scan_images: 扫描目录中所有图片"""

    def setUp(self):
        self.test_dir = tempfile.mkdtemp()
        self.assembler = TileAssembler()

    def tearDown(self):
        shutil.rmtree(self.test_dir)

    def test_finds_all_image_formats(self):
        """应识别所有支持的图片格式"""
        for name in ['a.jpg', 'b.png', 'c.tif', 'd.bmp', 'e.webp']:
            _make_img(os.path.join(self.test_dir, name))
        result = self.assembler._scan_images(self.test_dir)
        self.assertEqual(len(result), 5)

    def test_ignores_hidden_and_mac_metadata(self):
        """应忽略隐藏文件和 macOS 元数据"""
        _make_img(os.path.join(self.test_dir, '.hidden.jpg'))
        _make_img(os.path.join(self.test_dir, '._metadata.jpg'))
        _make_img(os.path.join(self.test_dir, 'real.jpg'))
        result = self.assembler._scan_images(self.test_dir)
        self.assertEqual(len(result), 1)
        self.assertTrue(result[0].endswith('real.jpg'))

    def test_returns_sorted_list(self):
        """应按文件名排序"""
        for name in ['c.jpg', 'a.jpg', 'b.jpg']:
            _make_img(os.path.join(self.test_dir, name))
        result = self.assembler._scan_images(self.test_dir)
        names = [os.path.basename(p) for p in result]
        self.assertEqual(names, ['a.jpg', 'b.jpg', 'c.jpg'])

    def test_empty_directory(self):
        """空目录返回空列表"""
        result = self.assembler._scan_images(self.test_dir)
        self.assertEqual(result, [])

    def test_nonexistent_directory(self):
        """不存在的目录返回空列表"""
        result = self.assembler._scan_images('/nonexistent/path')
        self.assertEqual(result, [])

    def test_ignores_non_image_files(self):
        """应忽略非图片文件"""
        _make_img(os.path.join(self.test_dir, 'map.jpg'))
        with open(os.path.join(self.test_dir, 'readme.txt'), 'w') as f:
            f.write('not an image')
        result = self.assembler._scan_images(self.test_dir)
        self.assertEqual(len(result), 1)


class TestPreFilterTiles(TestCase):
    """_pre_filter_tiles: 尺寸一致性预筛"""

    def setUp(self):
        self.test_dir = tempfile.mkdtemp()
        self.assembler = TileAssembler()

    def tearDown(self):
        shutil.rmtree(self.test_dir)

    def test_uniform_size_passes(self):
        """尺寸一致的图片应通过"""
        paths = []
        for i in range(5):
            p = os.path.join(self.test_dir, f'tile_{i}.jpg')
            _make_img(p, 500, 500)
            paths.append(p)
        self.assertTrue(self.assembler._pre_filter_tiles(paths))

    def test_huge_variance_fails(self):
        """尺寸差异极大应不通过"""
        paths = []
        for w, h in [(100, 100), (5000, 5000)]:
            p = os.path.join(self.test_dir, f'{w}x{h}.jpg')
            _make_img(p, w, h)
            paths.append(p)
        self.assertFalse(self.assembler._pre_filter_tiles(paths))

    def test_mixed_60_percent_threshold(self):
        """60%以上尺寸接近应通过"""
        paths = []
        # 3 张一致 (500x500)
        for i in range(3):
            p = os.path.join(self.test_dir, f'same_{i}.jpg')
            _make_img(p, 500, 500)
            paths.append(p)
        # 2 张接近 (550x550, 在500±30%内)
        for i in range(2):
            p = os.path.join(self.test_dir, f'near_{i}.jpg')
            _make_img(p, 550, 550)
            paths.append(p)
        # 5/5 = 100% 都在平均值附近
        self.assertTrue(self.assembler._pre_filter_tiles(paths))

    def test_single_image(self):
        """单张图片返回 True（无对比必要）"""
        p = os.path.join(self.test_dir, 'single.jpg')
        _make_img(p)
        self.assertTrue(self.assembler._pre_filter_tiles([p]))

    def test_empty_list(self):
        """空列表返回 False"""
        self.assertFalse(self.assembler._pre_filter_tiles([]))


class TestHeuristicCheck(TestCase):
    """_heuristic_check: 无 AI 时的启发式判断"""

    def setUp(self):
        self.test_dir = tempfile.mkdtemp()
        self.assembler = TileAssembler()

    def tearDown(self):
        shutil.rmtree(self.test_dir)

    def test_identical_size_is_tiled(self):
        """尺寸完全一致的多图应判定为切割"""
        paths = []
        for i in range(7):
            p = os.path.join(self.test_dir, f'tile_{i}.jpg')
            _make_img(p, 500, 500)
            paths.append(p)
        is_tiled, arrangement, _ = self.assembler._heuristic_check(paths)
        self.assertTrue(is_tiled)
        self.assertEqual(arrangement, 'horizontal')

    def test_different_size_not_tiled(self):
        """尺寸不一致应判定为非切割"""
        paths = []
        for i, (w, h) in enumerate([(500, 500), (800, 600), (300, 200)]):
            p = os.path.join(self.test_dir, f'{i}.jpg')
            _make_img(p, w, h)
            paths.append(p)
        is_tiled, _, _ = self.assembler._heuristic_check(paths)
        self.assertFalse(is_tiled)

    def test_single_image_not_tiled(self):
        """单张图不应判定为切割"""
        p = os.path.join(self.test_dir, 'one.jpg')
        _make_img(p)
        is_tiled, _, _ = self.assembler._heuristic_check([p])
        self.assertFalse(is_tiled)


class TestAssembleHorizontal(TestCase):
    """_assemble_horizontal: 横向拼接"""

    def setUp(self):
        self.test_dir = tempfile.mkdtemp()
        self.assembler = TileAssembler()

    def tearDown(self):
        shutil.rmtree(self.test_dir)

    def test_equal_height_tiles(self):
        """等高图片直接拼接"""
        tiles = []
        for i in range(3):
            img = Image.new('RGB', (200, 100), (i * 50, 0, 0))
            tiles.append(img)
        result = self.assembler._assemble_horizontal(tiles)
        self.assertEqual(result.size, (600, 100))

    def test_unequal_height_resizes(self):
        """不等高图片自动缩放到统一高度"""
        tiles = [
            Image.new('RGB', (200, 100)),
            Image.new('RGB', (300, 200)),
        ]
        result = self.assembler._assemble_horizontal(tiles)
        self.assertEqual(result.height, 100)  # 以第一张为基准
        # 第二张缩放: 300*(100/200)=150
        self.assertEqual(result.width, 200 + 150)

    def test_single_tile(self):
        """单张图也能拼（就是自己）"""
        tiles = [Image.new('RGB', (200, 100))]
        result = self.assembler._assemble_horizontal(tiles)
        self.assertEqual(result.size, (200, 100))


class TestAssembleGrid(TestCase):
    """_assemble_grid: 网格拼接"""

    def setUp(self):
        self.assembler = TileAssembler()

    def test_4_tiles_2x2(self):
        """4张图拼成 2x2"""
        tiles = [Image.new('RGB', (100, 100), (i, 0, 0)) for i in range(4)]
        result = self.assembler._assemble_grid(tiles)
        self.assertEqual(result.size, (200, 200))

    def test_6_tiles_3x2(self):
        """6张图拼成 3x2（cols=ceil(sqrt(6))=3, rows=2）"""
        tiles = [Image.new('RGB', (100, 100)) for _ in range(6)]
        result = self.assembler._assemble_grid(tiles)
        self.assertEqual(result.size, (300, 200))

    def test_unequal_sizes_resize_to_first(self):
        """不等尺寸自动缩放到第一张的尺寸"""
        tiles = [
            Image.new('RGB', (100, 100)),
            Image.new('RGB', (200, 200)),
        ]
        result = self.assembler._assemble_grid(tiles)
        # cols=2, rows=1, tw=100, th=100
        self.assertEqual(result.size, (200, 100))


class TestAiCheckTiles(TestCase):
    """_ai_check_tiles: AI 判断（mock API）"""

    def setUp(self):
        self.test_dir = tempfile.mkdtemp()
        self.assembler = TileAssembler(ai_api_key='test-key',
                                       ai_base_url='https://fake-api.test')

    def tearDown(self):
        shutil.rmtree(self.test_dir)

    def _make_tiles(self, count=3, width=500, height=500):
        paths = []
        for i in range(count):
            p = os.path.join(self.test_dir, f'tile_{i}.jpg')
            _make_img(p, width, height)
            paths.append(p)
        return paths

    @patch('requests.post')
    def test_ai_says_tiled(self, mock_post):
        """AI 返回 is_tiled=true 应判定为切割"""
        mock_resp = MagicMock()
        mock_resp.json.return_value = {
            "content": [{"text": '{"is_tiled": true, "arrangement": "horizontal", "confidence": 0.9, "reason": "test"}'}]
        }
        mock_resp.raise_for_status.return_value = None
        mock_post.return_value = mock_resp

        paths = self._make_tiles()
        is_tiled, arrangement, _ = self.assembler._ai_check_tiles(paths, '测试地图')
        self.assertTrue(is_tiled)
        self.assertEqual(arrangement, 'horizontal')

    @patch('requests.post')
    def test_ai_says_not_tiled(self, mock_post):
        """AI 返回 is_tiled=false 应判定为非切割"""
        mock_resp = MagicMock()
        mock_resp.json.return_value = {
            "content": [{"text": '{"is_tiled": false, "arrangement": "", "confidence": 0.8, "reason": "独立图片"}'}]
        }
        mock_resp.raise_for_status.return_value = None
        mock_post.return_value = mock_resp

        paths = self._make_tiles()
        is_tiled, _, _ = self.assembler._ai_check_tiles(paths, '测试地图')
        self.assertFalse(is_tiled)

    @patch('requests.post')
    def test_ai_low_confidence_treated_as_not_tiled(self, mock_post):
        """AI 返回 confidence < 0.5 应判定为非切割"""
        mock_resp = MagicMock()
        mock_resp.json.return_value = {
            "content": [{"text": '{"is_tiled": true, "arrangement": "horizontal", "confidence": 0.3, "reason": "不确定"}'}]
        }
        mock_resp.raise_for_status.return_value = None
        mock_post.return_value = mock_resp

        paths = self._make_tiles()
        is_tiled, _, _ = self.assembler._ai_check_tiles(paths, '测试地图')
        self.assertFalse(is_tiled)

    @patch('requests.post')
    def test_ai_timeout_falls_back_to_heuristic(self, mock_post):
        """AI 超时应回退到启发式"""
        import requests
        mock_post.side_effect = requests.exceptions.Timeout('timeout')

        paths = self._make_tiles()
        is_tiled, _, _ = self.assembler._ai_check_tiles(paths, '测试地图')
        # 尺寸完全一致，启发式判定为切割
        self.assertTrue(is_tiled)

    @patch('requests.post')
    def test_ai_malformed_json_falls_back(self, mock_post):
        """AI 返回非法 JSON 应回退到启发式"""
        mock_resp = MagicMock()
        mock_resp.json.return_value = {
            "content": [{"text": '这不是JSON，是纯文本回复'}]
        }
        mock_resp.raise_for_status.return_value = None
        mock_post.return_value = mock_resp

        paths = self._make_tiles()
        is_tiled, _, _ = self.assembler._ai_check_tiles(paths, '测试地图')
        # 回退到启发式，尺寸一致 → 切割
        self.assertTrue(is_tiled)


class TestCheckAndAssemble(TestCase):
    """check_and_assemble: 完整集成流程"""

    def setUp(self):
        self.test_dir = tempfile.mkdtemp()
        self.assembler = TileAssembler()  # 无 AI key

    def tearDown(self):
        shutil.rmtree(self.test_dir)

    def test_single_image_folder(self):
        """单图文件夹直接返回"""
        _make_img(os.path.join(self.test_dir, 'map.jpg'))
        result = self.assembler.check_and_assemble(self.test_dir, '单图测试')
        self.assertFalse(result['is_tiled'])
        self.assertEqual(result['tile_count'], 1)
        self.assertIsNotNone(result['image_path'])

    def test_multi_image_size_variance_selects_main(self):
        """多图但尺寸差异大 → 选主图"""
        _make_img(os.path.join(self.test_dir, 'small.jpg'), 200, 200)
        _make_img(os.path.join(self.test_dir, 'huge.jpg'), 5000, 5000)
        result = self.assembler.check_and_assemble(self.test_dir, '差异大')
        self.assertFalse(result['is_tiled'])
        self.assertEqual(result['tile_count'], 2)

    def test_uniform_tiles_assembled(self):
        """尺寸一致的多图（无AI）→ 启发式判定为切割 → 拼装"""
        for i in range(4):
            _make_img(os.path.join(self.test_dir, f'tile_{i}.jpg'), 200, 100)
        result = self.assembler.check_and_assemble(self.test_dir, '切割地图')
        self.assertTrue(result['is_tiled'])
        self.assertEqual(result['tile_count'], 4)
        self.assertIsNotNone(result['assembled_path'])
        # 验证拼装后的图片
        with Image.open(result['assembled_path']) as img:
            self.assertEqual(img.size, (800, 100))  # 4x200 宽

    def test_empty_folder(self):
        """空文件夹 image_path 为 None"""
        result = self.assembler.check_and_assemble(self.test_dir, '空文件夹')
        self.assertFalse(result['is_tiled'])
        self.assertEqual(result['tile_count'], 0)
        self.assertIsNone(result['image_path'])

    def test_main_image_selection_priority(self):
        """选主图时应优先匹配 map/地图 等关键词"""
        _make_img(os.path.join(self.test_dir, 'a.jpg'), 200, 200)
        _make_img(os.path.join(self.test_dir, 'map.jpg'), 200, 200)
        _make_img(os.path.join(self.test_dir, 'z.jpg'), 5000, 5000)  # 制造尺寸差异
        result = self.assembler.check_and_assemble(self.test_dir, '测试')
        self.assertFalse(result['is_tiled'])
        self.assertTrue(result['image_path'].endswith('map.jpg'))


class TestSelectMainImage(TestCase):
    """_select_main_image: 主图选择"""

    def setUp(self):
        self.assembler = TileAssembler()

    def test_prefers_map_keyword(self):
        """优先选包含 map 关键词的图"""
        images = ['/tmp/a.jpg', '/tmp/map.jpg', '/tmp/z.jpg']
        result = self.assembler._select_main_image(images, 'test')
        self.assertEqual(result, '/tmp/map.jpg')

    def test_matches_folder_name(self):
        """其次选文件名匹配文件夹名的图"""
        images = ['/tmp/汉口.jpg', '/tmp/other.jpg']
        result = self.assembler._select_main_image(images, '汉口地图')
        self.assertEqual(result, '/tmp/汉口.jpg')

    def test_falls_to_first(self):
        """都不匹配时返回第一张"""
        images = ['/tmp/aaa.jpg', '/tmp/bbb.jpg']
        result = self.assembler._select_main_image(images, '无关名称')
        self.assertEqual(result, '/tmp/aaa.jpg')


class TestDetectFilenamePattern(TestCase):
    """_detect_filename_pattern: 文件名模式检测"""

    def setUp(self):
        self.test_dir = tempfile.mkdtemp()
        self.assembler = TileAssembler()

    def tearDown(self):
        shutil.rmtree(self.test_dir)

    def test_sequential_number_pattern(self):
        """识别纯序号格式 (001, 002)"""
        for i in range(3):
            _make_img(os.path.join(self.test_dir, f'{i:03d}.jpg'))
        images = self.assembler._scan_images(self.test_dir)
        result = self.assembler._detect_filename_pattern(images)
        self.assertEqual(result['pattern'], 'sequential_number')
        self.assertEqual(result['confidence'], 0.8)
        self.assertIn('图册', result['hint'])

    def test_page_number_pattern(self):
        """识别页码关键词 (page, 页)"""
        for i in range(3):
            _make_img(os.path.join(self.test_dir, f'page{i+1}.jpg'))
        images = self.assembler._scan_images(self.test_dir)
        result = self.assembler._detect_filename_pattern(images)
        self.assertEqual(result['pattern'], 'page_number')
        self.assertEqual(result['confidence'], 0.8)
        self.assertIn('页码', result['hint'])

    def test_tile_coordinate_pattern(self):
        """识别坐标格式 (0_0, 0_1)"""
        for row in range(2):
            for col in range(2):
                _make_img(os.path.join(self.test_dir, f'map_{row}_{col}.jpg'))
        images = self.assembler._scan_images(self.test_dir)
        result = self.assembler._detect_filename_pattern(images)
        self.assertEqual(result['pattern'], 'tile_coordinate')
        self.assertEqual(result['confidence'], 0.9)
        self.assertIn('切割', result['hint'])

    def test_tile_prefix_pattern(self):
        """识别 tile 前缀"""
        for i in range(3):
            _make_img(os.path.join(self.test_dir, f'tile_{i}.jpg'))
        images = self.assembler._scan_images(self.test_dir)
        result = self.assembler._detect_filename_pattern(images)
        self.assertEqual(result['pattern'], 'tile_prefix')
        self.assertEqual(result['confidence'], 0.8)

    def test_unknown_pattern(self):
        """无法识别的格式"""
        _make_img(os.path.join(self.test_dir, 'map_of_china.jpg'))
        _make_img(os.path.join(self.test_dir, 'world_map.jpg'))
        images = self.assembler._scan_images(self.test_dir)
        result = self.assembler._detect_filename_pattern(images)
        self.assertEqual(result['pattern'], 'unknown')
        self.assertEqual(result['confidence'], 0.5)


class TestCheckFolderNameHint(TestCase):
    """_check_folder_name_hint: 文件夹名关键词检测"""

    def setUp(self):
        self.assembler = TileAssembler()

    def test_album_keywords(self):
        """识别图册关键词"""
        keywords = ['历史地图图册', '中国古地图集', '世界地图集', 'Map Collection']
        for name in keywords:
            result = self.assembler._check_folder_name_hint(name)
            self.assertTrue(result['is_album_hint'])
            self.assertGreaterEqual(result['confidence'], 0.7)
            self.assertIn('图册', result['reason'])

    def test_book_keywords(self):
        """识别书名关键词"""
        result = self.assembler._check_folder_name_hint('古地图志')
        self.assertTrue(result['is_album_hint'])

    def test_detail_keywords(self):
        """识别局部/详情关键词（较低置信度）"""
        keywords = ['局部放大图', '地图详情', 'detail view']
        for name in keywords:
            result = self.assembler._check_folder_name_hint(name)
            self.assertTrue(result['is_album_hint'])
            self.assertEqual(result['confidence'], 0.6)

    def test_normal_map_name(self):
        """普通地图名称不触发图册提示"""
        result = self.assembler._check_folder_name_hint('武汉三镇图')
        self.assertFalse(result['is_album_hint'])
        self.assertEqual(result['confidence'], 0)

    def test_empty_folder_name(self):
        """空文件夹名"""
        result = self.assembler._check_folder_name_hint('')
        self.assertFalse(result['is_album_hint'])


class TestPreFilterWithPatternDetection(TestCase):
    """_pre_filter_tiles: 结合文件名/文件夹名检测的预筛"""

    def setUp(self):
        self.test_dir = tempfile.mkdtemp()
        self.assembler = TileAssembler()

    def tearDown(self):
        shutil.rmtree(self.test_dir)

    def test_sequential_number_rejected(self):
        """纯序号文件名应被拒绝（图册判定）"""
        for i in range(5):
            _make_img(os.path.join(self.test_dir, f'{i:03d}.jpg'), 500, 500)
        images = self.assembler._scan_images(self.test_dir)
        # 虽然尺寸一致，但文件名模式表明是图册
        result = self.assembler._pre_filter_tiles(images, '测试图册')
        self.assertFalse(result)

    def test_tile_coordinate_accepted(self):
        """坐标格式文件名应通过预筛"""
        for row in range(2):
            for col in range(2):
                _make_img(os.path.join(self.test_dir, f'map_{row}_{col}.jpg'), 500, 500)
        images = self.assembler._scan_images(self.test_dir)
        result = self.assembler._pre_filter_tiles(images)
        self.assertTrue(result)

    def test_album_folder_name_rejected(self):
        """含图册关键词的文件夹名应被拒绝"""
        for i in range(5):
            _make_img(os.path.join(self.test_dir, f'{i:03d}.jpg'), 500, 500)
        images = self.assembler._scan_images(self.test_dir)
        # 文件夹名含"图册"关键词
        result = self.assembler._pre_filter_tiles(images, '广舆图册')
        self.assertFalse(result)


class TestHeuristicCheckWithPatternDetection(TestCase):
    """_heuristic_check: 结合文件名/文件夹名检测的启发式判断"""

    def setUp(self):
        self.test_dir = tempfile.mkdtemp()
        self.assembler = TileAssembler()

    def tearDown(self):
        shutil.rmtree(self.test_dir)

    def test_sequential_number_returns_false(self):
        """纯序号文件名应判定为图册"""
        for i in range(5):
            _make_img(os.path.join(self.test_dir, f'{i:03d}.jpg'), 500, 500)
        images = self.assembler._scan_images(self.test_dir)
        is_tiled, _, message = self.assembler._heuristic_check(images, '广舆图')
        self.assertFalse(is_tiled)
        self.assertIn('图册', message)

    def test_tile_coordinate_returns_true(self):
        """坐标格式文件名应判定为切割"""
        for i in range(4):
            _make_img(os.path.join(self.test_dir, f'tile_{i//2}_{i%2}.jpg'), 500, 500)
        images = self.assembler._scan_images(self.test_dir)
        is_tiled, arrangement, message = self.assembler._heuristic_check(images)
        self.assertTrue(is_tiled)
        self.assertEqual(arrangement, 'horizontal')
        self.assertIn('切割', message)

    def test_album_folder_name_returns_false(self):
        """含图册关键词的文件夹名应判定为图册"""
        for i in range(5):
            _make_img(os.path.join(self.test_dir, f'map{i}.jpg'), 500, 500)
        images = self.assembler._scan_images(self.test_dir)
        is_tiled, _, message = self.assembler._heuristic_check(images, '武汉地图图册')
        self.assertFalse(is_tiled)
        self.assertIn('图册', message)
