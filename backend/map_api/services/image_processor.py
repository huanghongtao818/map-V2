"""
地图图片预处理服务
解决大文件、多格式、切片地图的处理问题
"""
import os
import io
import math
from PIL import Image, ImageStat
from pathlib import Path


class MapImageType:
    """地图图片类型"""
    SINGLE_PAGE = "single"      # 单页完整地图
    TILED_MAP = "tiled"         # 切片地图
    OVERSIZED = "oversized"     # 超大图（需要切片处理）
    GEOTIFF = "geotiff"         # 地理信息格式


class ImagePreprocessor:
    """图片预处理器"""

    # AI API 输入限制
    MAX_AI_SIZE_MB = 20
    MAX_AI_DIMENSION = 8000
    OPTIMAL_DIMENSION = 4000  # 最佳识别尺寸
    MIN_TILE_SIZE = 1000      # 最小块大小

    # 支持的格式
    SUPPORTED_FORMATS = {'.jpg', '.jpeg', '.png', '.tif', '.tiff', '.webp'}

    def __init__(self, image_path: str):
        self.image_path = image_path
        self.image = None
        self.original_size = 0
        self.image_type = None

    def analyze(self) -> dict:
        """分析图片类型和特征"""
        if not os.path.exists(self.image_path):
            return {'error': '文件不存在'}

        # 获取文件大小
        self.original_size = os.path.getsize(self.image_path)
        size_mb = self.original_size / (1024 * 1024)

        # 打开图片
        try:
            self.image = Image.open(self.image_path)
            width, height = self.image.size
            format_name = self.image.format
            mode = self.image.mode

            # 检测是否是切片地图
            is_tiled = self._detect_tiled_map()

            # 判断处理策略
            strategy = self._determine_strategy(size_mb, width, height, is_tiled)

            return {
                'success': True,
                'file_size_mb': round(size_mb, 2),
                'dimensions': {'width': width, 'height': height},
                'format': format_name,
                'mode': mode,
                'is_tiled': is_tiled,
                'estimated_tiles': self._estimate_tile_count(width, height) if is_tiled else 1,
                'strategy': strategy,
                'image_type': self._get_image_type(strategy, is_tiled)
            }
        except Exception as e:
            return {'error': str(e)}

    def _detect_tiled_map(self) -> bool:
        """检测是否是切片地图

        切片地图特征：
        1. 文件名包含数字模式：map_01.jpg, map_02.jpg 或 tile_0_0.jpg
        2. 同目录下有相似命名的文件
        3. 图片尺寸较小（通常 < 2000px）
        """
        filename = os.path.basename(self.image_path)
        name, ext = os.path.splitext(filename)

        # 检查文件名模式
        tiled_patterns = [
            '_\d+$',           # map_01, map_02
            '_\d+_\d+$',       # tile_0_0, tile_0_1
            '-part\d+$',       # map-part1, map-part2
            r'\d+$',           # map1, map2 (需要验证)
        ]

        import re
        for pattern in tiled_patterns:
            if re.search(pattern, name):
                # 进一步检查：查找同目录下的相似文件
                return self._verify_tiled_files(filename)

        return False

    def _verify_tiled_files(self, filename: str) -> bool:
        """验证是否真的是切片地图（查找相邻切片）"""
        directory = os.path.dirname(self.image_path)
        name = os.path.basename(filename).split('.')[0]

        # 提取基础名称
        base_name = name
        for i in range(len(name)):
            if name[i:].isdigit() or name[i] in ['_', '-']:
                base_name = name[:i]
                if i > 2:  # 确保有足够的基础名称
                    break

        # 查找相似文件
        try:
            files = [f for f in os.listdir(directory) if f.startswith(base_name)]
            return len(files) >= 2  # 至少2个文件才算切片
        except:
            return False

    def _determine_strategy(self, size_mb: float, width: int, height: int, is_tiled: bool) -> str:
        """确定处理策略"""
        if is_tiled:
            return "tile_assembly"

        if size_mb > self.MAX_AI_SIZE_MB:
            return "compress_and_resize"

        if width > self.MAX_AI_DIMENSION or height > self.MAX_AI_DIMENSION:
            return "resize_for_ai"

        if size_mb > 10:  # 超过10MB也压缩一下
            return "compress"

        return "direct_ai"

    def _get_image_type(self, strategy: str, is_tiled: bool) -> str:
        """获取地图类型"""
        if is_tiled:
            return MapImageType.TILED_MAP
        if strategy == "compress_and_resize":
            return MapImageType.OVERSIZED
        if self.image and self.image.format == 'TIFF':
            return MapImageType.GEOTIFF
        return MapImageType.SINGLE_PAGE

    def _estimate_tile_count(self, width: int, height: int) -> int:
        """估算切片数量"""
        # 假设每个切片约 1000-1500px
        tile_size = 1200
        cols = math.ceil(width / tile_size)
        rows = math.ceil(height / tile_size)
        return cols * rows

    def prepare_for_ai(self) -> dict:
        """为AI识别准备图片

        Returns:
            {
                'success': bool,
                'processed_path': str,  # 处理后的图片路径
                'tiles': list,           # 如果是切片，返回切片列表
                'metadata': dict         # 元数据
            }
        """
        analysis = self.analyze()
        if 'error' in analysis:
            return analysis

        strategy = analysis['strategy']

        if strategy == 'direct_ai':
            return self._prepare_direct()
        elif strategy == 'compress':
            return self._prepare_compress()
        elif strategy == 'resize_for_ai':
            return self._prepare_resize()
        elif strategy == 'compress_and_resize':
            return self._prepare_compress_resize()
        elif strategy == 'tile_assembly':
            return self._prepare_tile_assembly(analysis)

        return {'error': f'未知策略: {strategy}'}

    def _prepare_direct(self) -> dict:
        """直接使用原图"""
        return {
            'success': True,
            'processed_path': self.image_path,
            'tiles': None,
            'metadata': {'strategy': 'direct'}
        }

    def _prepare_compress(self) -> dict:
        """压缩图片"""
        output_path = self._get_temp_path('_compressed.jpg')

        # JPEG 压缩，质量 85%
        self.image.save(output_path, 'JPEG', quality=85, optimize=True)

        new_size = os.path.getsize(output_path) / (1024 * 1024)
        return {
            'success': True,
            'processed_path': output_path,
            'tiles': None,
            'metadata': {
                'strategy': 'compress',
                'original_mb': round(self.original_size / (1024 * 1024), 2),
                'compressed_mb': round(new_size, 2),
                'compression_ratio': round((1 - new_size / (self.original_size / (1024 * 1024))) * 100, 1)
            }
        }

    def _prepare_resize(self) -> dict:
        """调整大小到AI最佳尺寸"""
        output_path = self._get_temp_path('_resized.jpg')

        # 计算缩放比例
        width, height = self.image.size
        max_dim = max(width, height)
        scale = min(1.0, self.OPTIMAL_DIMENSION / max_dim)

        new_width = int(width * scale)
        new_height = int(height * scale)

        # 调整大小
        resized = self.image.resize((new_width, new_height), Image.Resampling.LANCZOS)
        resized.save(output_path, 'JPEG', quality=90, optimize=True)

        return {
            'success': True,
            'processed_path': output_path,
            'tiles': None,
            'metadata': {
                'strategy': 'resize',
                'original_size': (width, height),
                'resized_size': (new_width, new_height),
                'scale_factor': round(scale, 3)
            }
        }

    def _prepare_compress_resize(self) -> dict:
        """压缩并调整大小"""
        output_path = self._get_temp_path('_processed.jpg')

        # 先计算目标尺寸
        width, height = self.image.size

        # 确保不超过最大尺寸
        max_dim = max(width, height)
        if max_dim > self.MAX_AI_DIMENSION:
            scale = self.MAX_AI_DIMENSION / max_dim
            width = int(width * scale)
            height = int(height * scale)

        # 如果仍然太大，继续缩小
        while max(width, height) > self.OPTIMAL_DIMENSION:
            width = int(width * 0.8)
            height = int(height * 0.8)

        # 转换模式（如果是 RGBA 或其他模式）
        if self.image.mode in ('RGBA', 'LA', 'P'):
            # 创建白色背景
            background = Image.new('RGB', self.image.size, (255, 255, 255))
            if self.image.mode == 'P':
                self.image = self.image.convert('RGBA')
            background.paste(self.image, mask=self.image.split()[-1] if self.image.mode in ('RGBA', 'LA') else None)
            self.image = background

        # 调整大小
        resized = self.image.resize((width, height), Image.Resampling.LANCZOS)

        # 保存为压缩的 JPEG
        resized.save(output_path, 'JPEG', quality=85, optimize=True)

        new_size = os.path.getsize(output_path) / (1024 * 1024)

        return {
            'success': True,
            'processed_path': output_path,
            'tiles': None,
            'metadata': {
                'strategy': 'compress_and_resize',
                'original_size': self.image.size,
                'processed_size': (width, height),
                'original_mb': round(self.original_size / (1024 * 1024), 2),
                'processed_mb': round(new_size, 2)
            }
        }

    def _prepare_tile_assembly(self, analysis: dict) -> dict:
        """准备切片地图的拼合

        策略：
        1. 检测所有切片文件
        2. 识别切片的排列方式
        3. 拼接成完整地图
        4. 如果拼接后仍然太大，则分块识别
        """
        directory = os.path.dirname(self.image_path)
        filename = os.path.basename(self.image_path)

        # 查找所有切片
        tiles_info = self._discover_tiles(directory, filename)

        if not tiles_info or len(tiles_info) < 2:
            # 单个文件，按正常处理
            return self._prepare_resize()

        # 拼接地图
        assembled_path = self._assemble_tiles(tiles_info)

        if not assembled_path:
            return {'error': '切片拼接失败'}

        # 检查拼接后的大小
        assembled_size = os.path.getsize(assembled_path) / (1024 * 1024)
        img = Image.open(assembled_path)
        width, height = img.size

        # 如果拼接后仍然太大，返回分块识别策略
        if assembled_size > self.MAX_AI_SIZE_MB or max(width, height) > self.MAX_AI_DIMENSION:
            return {
                'success': True,
                'processed_path': assembled_path,
                'tiles': self._create_ai_tiles(assembled_path),
                'metadata': {
                    'strategy': 'tile_assembly_with_ai_tiles',
                    'original_tiles': len(tiles_info),
                    'assembled_size': (width, height),
                    'ai_tiles': '需要分块AI识别'
                }
            }

        return {
            'success': True,
            'processed_path': assembled_path,
            'tiles': None,
            'metadata': {
                'strategy': 'tile_assembly',
                'tile_count': len(tiles_info),
                'assembled_size': (width, height)
            }
        }

    def _discover_tiles(self, directory: str, filename: str) -> list:
        """发现所有切片文件"""
        name = os.path.splitext(filename)[0]
        ext = os.path.splitext(filename)[1]

        # 尝试匹配模式
        import re
        tiles = []

        # 模式1: name_01.ext, name_02.ext
        pattern1 = re.compile(r'^' + re.escape(name) + r'_(\d+)' + re.escape(ext) + '$')
        # 模式2: name_0_0.ext, name_0_1.ext
        pattern2 = re.compile(r'^' + re.escape(name) + r'_(\d+)_(\d+)' + re.escape(ext) + '$')

        try:
            for f in os.listdir(directory):
                match1 = pattern1.match(f)
                match2 = pattern2.match(f)

                if match1:
                    num = int(match1.group(1))
                    tiles.append({
                        'path': os.path.join(directory, f),
                        'index': num,
                        'row': None,
                        'col': None
                    })
                elif match2:
                    row = int(match2.group(1))
                    col = int(match2.group(2))
                    tiles.append({
                        'path': os.path.join(directory, f),
                        'index': row * 100 + col,  # 用于排序
                        'row': row,
                        'col': col
                    })
        except:
            pass

        return sorted(tiles, key=lambda x: x['index']) if tiles else []

    def _assemble_tiles(self, tiles_info: list) -> str:
        """拼接切片"""
        if not tiles_info:
            return None

        try:
            # 加载第一个切片获取尺寸
            first_img = Image.open(tiles_info[0]['path'])
            tile_width, tile_height = first_img.size

            # 判断网格布局
            if tiles_info[0]['row'] is not None:
                # 有行列信息，直接拼接
                rows = {}
                for tile in tiles_info:
                    row = tile['row']
                    if row not in rows:
                        rows[row] = []
                    rows[row].append(tile)

                max_row = max(rows.keys())
                max_col = max(max(t['col'] for t in rows[r]) for r in rows)

                full_width = (max_col + 1) * tile_width
                full_height = (max_row + 1) * tile_height

                # 创建空白画布
                assembled = Image.new('RGB', (full_width, full_height))
                first_img.close()

                # 粘贴每个切片
                for tile in tiles_info:
                    img = Image.open(tile['path'])
                    x = tile['col'] * tile_width
                    y = tile['row'] * tile_height
                    assembled.paste(img, (x, y))
                    img.close()
            else:
                # 没有行列信息，尝试智能排列
                # 假设是按顺序排列的，计算行列数
                count = len(tiles_info)
                cols = math.ceil(math.sqrt(count))

                full_width = cols * tile_width
                rows = math.ceil(count / cols)
                full_height = rows * tile_height

                assembled = Image.new('RGB', (full_width, full_height))
                first_img.close()

                for i, tile in enumerate(tiles_info):
                    img = Image.open(tile['path'])
                    x = (i % cols) * tile_width
                    y = (i // cols) * tile_height
                    assembled.paste(img, (x, y))
                    img.close()

            # 保存拼接结果
            output_path = self._get_temp_path('_assembled.jpg')
            assembled.save(output_path, 'JPEG', quality=90)
            first_img.close()
            assembled.close()

            return output_path
        except Exception as e:
            print(f"拼接失败: {e}")
            return None

    def _create_ai_tiles(self, image_path: str) -> list:
        """将大图切分成适合AI识别的小块"""
        img = Image.open(image_path)
        width, height = img.size

        # 计算切片数量
        tile_size = self.OPTIMAL_DIMENSION
        cols = math.ceil(width / tile_size)
        rows = math.ceil(height / tile_size)

        tiles = []
        for row in range(rows):
            for col in range(cols):
                left = col * tile_size
                top = row * tile_size
                right = min(left + tile_size, width)
                bottom = min(top + tile_size, height)

                tile = img.crop((left, top, right, bottom))
                tile_path = self._get_temp_path(f'_tile_{row}_{col}.jpg')
                tile.save(tile_path, 'JPEG', quality=90)
                tile.close()

                tiles.append({
                    'path': tile_path,
                    'row': row,
                    'col': col,
                    'position': (left, top, right, bottom)
                })

        img.close()
        return tiles

    def _get_temp_path(self, suffix: str) -> str:
        """生成临时文件路径"""
        import tempfile
        name = os.path.splitext(os.path.basename(self.image_path))[0]
        temp_dir = tempfile.gettempdir()
        return os.path.join(temp_dir, f'map_scan_{name}{suffix}')


class TiffConverter:
    """TIF/TIFF 格式转换器"""

    @staticmethod
    def convert_to_jpeg(tiff_path: str, output_path: str = None,
                        quality: int = 90, max_dimension: int = 8000) -> dict:
        """转换 TIFF 为 JPEG

        TIFF 格式特点：
        - 支持多页（multi-page）
        - 支持多种压缩方式（LZW, ZIP, JPEG等）
        - 可能包含地理信息（GeoTIFF）
        - 颜色深度高（16bit, 32bit）

        Args:
            tiff_path: 源 TIFF 文件路径
            output_path: 输出 JPG 路径，None 则自动生成临时文件
            quality: JPEG 质量 (1-100)，推荐 90(AI识别) 或 95(高清存档)
            max_dimension: 最大边长像素，None 表示不缩放保留原始分辨率
        """
        if not output_path:
            import tempfile
            name = os.path.splitext(os.path.basename(tiff_path))[0]
            output_path = os.path.join(tempfile.gettempdir(), f'{name}_converted.jpg')

        try:
            with Image.open(tiff_path) as img:
                # 处理多页 TIFF
                page_count = 0
                try:
                    while True:
                        page_count += 1
                        img.seek(page_count)
                except EOFError:
                    pass

                # 如果是多页，只处理第一页
                if page_count > 1:
                    img.seek(0)

                # 转换颜色模式
                if img.mode in ('RGBA', 'LA', 'P'):
                    background = Image.new('RGB', img.size, (255, 255, 255))
                    if img.mode == 'P':
                        img = img.convert('RGBA')
                    background.paste(img, mask=img.split()[-1] if img.mode in ('RGBA', 'LA') else None)
                    img = background
                elif img.mode not in ('RGB', 'L'):
                    img = img.convert('RGB')

                # 调整大小（如果需要）
                width, height = img.size
                if max_dimension and max(width, height) > max_dimension:
                    scale = max_dimension / max(width, height)
                    img = img.resize((int(width * scale), int(height * scale)), Image.Resampling.LANCZOS)

                # 保存为 JPEG
                img.save(output_path, 'JPEG', quality=quality, optimize=True)

                original_size = os.path.getsize(tiff_path) / (1024 * 1024)
                converted_size = os.path.getsize(output_path) / (1024 * 1024)

                return {
                    'success': True,
                    'output_path': output_path,
                    'page_count': page_count,
                    'original_dimensions': (width, height),
                    'original_mb': round(original_size, 2),
                    'converted_mb': round(converted_size, 2),
                    'compression_ratio': round((1 - converted_size / original_size) * 100, 1)
                }
        except Exception as e:
            return {'error': str(e)}


class TileAssembler:
    """切割地图检测与拼装器"""

    IMAGE_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.gif', '.bmp', '.tiff', '.tif', '.webp'}

    def __init__(self, ai_api_key: str = '', ai_base_url: str = ''):
        self.ai_api_key = ai_api_key
        self.ai_base_url = ai_base_url

    def check_and_assemble(self, folder_path: str, folder_name: str = '') -> dict:
        """
        检测文件夹是否包含切割地图，如果是则拼装。

        Returns:
            {'is_tiled': bool, 'assembled_path': str|None, 'tile_count': int,
             'image_path': str, 'message': str}
            - is_tiled=True: assembled_path 为拼装后的路径
            - is_tiled=False: image_path 为主图路径
        """
        # 1. 扫描文件夹中的所有图片
        images = self._scan_images(folder_path)
        if len(images) <= 1:
            return {
                'is_tiled': False,
                'assembled_path': None,
                'tile_count': len(images),
                'image_path': images[0] if images else None,
                'message': '单图文件夹'
            }

        # 2. 快速预筛：尺寸差异过大则判定为独立图片
        if not self._pre_filter_tiles(images, folder_name):
            main = self._select_main_image(images, folder_name)
            return {
                'is_tiled': False,
                'assembled_path': None,
                'tile_count': len(images),
                'image_path': main,
                'message': f'多图但尺寸差异大({len(images)}张)，视为独立图片'
            }

        # 3. AI 判断是否为切割地图
        is_tiled, arrangement, message = self._ai_check_tiles(images, folder_name)

        if not is_tiled:
            main = self._select_main_image(images, folder_name)
            return {
                'is_tiled': False,
                'assembled_path': None,
                'tile_count': len(images),
                'image_path': main,
                'message': f'AI判断非切割: {message}'
            }

        # 4. 拼装
        assembled_path = self._assemble(images, folder_name, arrangement)
        if assembled_path:
            return {
                'is_tiled': True,
                'assembled_path': assembled_path,
                'tile_count': len(images),
                'image_path': assembled_path,
                'message': f'已拼装{len(images)}张切割图片 ({arrangement})'
            }
        else:
            main = self._select_main_image(images, folder_name)
            return {
                'is_tiled': False,
                'assembled_path': None,
                'tile_count': len(images),
                'image_path': main,
                'message': '拼装失败，使用主图'
            }

    # --------------------------------------------------
    # 步骤 1: 扫描图片
    # --------------------------------------------------
    def _scan_images(self, folder_path: str) -> list:
        """扫描文件夹中所有图片，按文件名排序"""
        images = []
        try:
            for f in os.listdir(folder_path):
                if f.startswith('.') or f.startswith('._'):
                    continue
                ext = os.path.splitext(f)[1].lower()
                if ext in self.IMAGE_EXTENSIONS:
                    full = os.path.join(folder_path, f)
                    if os.path.isfile(full):
                        images.append(full)
        except Exception:
            pass
        return sorted(images)

    # --------------------------------------------------
    # 步骤 2: 预筛 —— 尺寸一致性检查
    # --------------------------------------------------
    def _pre_filter_tiles(self, images: list, folder_name: str = '') -> bool:
        """
        快速判断是否可能是切割地图。
        如果图片尺寸差异过大（宽高比 > 3倍），则不太可能是切割地图。
        """
        try:
            # 新增：文件名模式快速判断
            pattern_info = self._detect_filename_pattern(images)
            if pattern_info['confidence'] >= 0.8:
                # 高置信度的页码模式 → 非切割
                if pattern_info['pattern'] in ('page_number', 'sequential_number'):
                    print(f"[TileAssembler] {pattern_info['hint']}")
                    return False

            # 新增：文件夹名判断
            folder_hint = self._check_folder_name_hint(folder_name)
            if folder_hint['is_album_hint'] and folder_hint['confidence'] >= 0.7:
                print(f"[TileAssembler] {folder_hint['reason']}")
                return False

            dims = []
            for p in images:
                with Image.open(p) as img:
                    dims.append((img.width, img.height))

            if not dims:
                return False

            widths = [d[0] for d in dims]
            heights = [d[1] for d in dims]

            # 宽度和高度同时差异超过 3 倍 → 不可能是一致的切割
            if max(widths) / min(widths) > 3 and max(heights) / min(heights) > 3:
                return False

            # 超过 60% 的图片尺寸接近（±30%）→ 通过预筛
            avg_w = sum(widths) / len(widths)
            avg_h = sum(heights) / len(heights)
            similar = sum(
                1 for w, h in dims
                if abs(w - avg_w) / avg_w < 0.3 and abs(h - avg_h) / avg_h < 0.3
            )
            return similar / len(dims) >= 0.6
        except Exception:
            return False

    # --------------------------------------------------
    # 步骤 3: AI 判断
    # --------------------------------------------------
    def _ai_check_tiles(self, images: list, folder_name: str) -> tuple:
        """
        用 AI 判断这些图片是否是同一张大地图的切割片段。
        Returns: (is_tiled: bool, arrangement: str, message: str)
        """
        if not self.ai_api_key:
            return self._heuristic_check(images, folder_name)

        import requests
        import json

        # 取前 5 张图片压缩后发给 AI（增加上下文）
        samples = images[:min(5, len(images))]
        contents = []
        for path in samples:
            try:
                b64 = self._compress_for_ai(path)
                if b64:
                    contents.append({
                        "type": "image",
                        "source": {"type": "base64", "media_type": "image/jpeg", "data": b64}
                    })
            except Exception:
                continue

        if not contents:
            return self._heuristic_check(images, folder_name)

        contents.append({
            "type": "text",
            "text": (
                f"以上 {len(samples)} 张图片来自文件夹「{folder_name}」"
                f"（共 {len(images)} 张图片）。\n\n"
                "请判断它们是以下哪种情况：\n"
                "1. **切割地图**：同一张大地图被分割成的多个片段，边缘的地理特征（道路、河流、边界）"
                "可以连续拼接成完整的地图。\n"
                "2. **图册/书页**：同一图册/书籍的不同页面，每页是独立的地图或内容，"
                "通常有页码、不同的标题或内容不连续。\n\n"
                "判断标准：\n"
                "- 如果图片边缘的地理特征可以连续对齐 → 切割地图 (is_tiled=true)\n"
                "- 如果每页内容不同或有页码标注 → 图册页面 (is_tiled=false)\n"
                "- 如果文件夹名包含'图册'、'图集'、'书'等关键词 → 倾向于图册 (is_tiled=false)\n"
                "- 如果文件名是纯序号(001, 002)而非坐标格式 → 倾向于图册 (is_tiled=false)\n\n"
                "请严格按以下 JSON 格式回答，不要添加其他文字：\n"
                '{"is_tiled": true或false, '
                '"arrangement": "horizontal或grid", '
                '"confidence": 0.0到1.0, '
                '"reason": "简要说明判断依据，特别说明是否看到连续的地理特征"}'
            )
        })

        try:
            resp = requests.post(
                f"{self.ai_base_url}/v1/messages",
                headers={
                    "x-api-key": self.ai_api_key,
                    "anthropic-version": "2023-06-01",
                    "content-type": "application/json"
                },
                json={"model": "glm-4.7", "max_tokens": 500,
                      "messages": [{"role": "user", "content": contents}]},
                timeout=(15, 30)
            )
            resp.raise_for_status()
            text = resp.json().get("content", [{}])[0].get("text", "")
            print(f"[TileAssembler] AI判断: {text[:200]}")

            # 解析 JSON
            text = text.strip()
            for prefix in ("```json", "```"):
                if text.startswith(prefix):
                    text = text[len(prefix):]
            if text.endswith("```"):
                text = text[:-3]

            start, end = text.find('{'), text.rfind('}') + 1
            if start >= 0 and end > start:
                data = json.loads(text[start:end])
                is_tiled = data.get('is_tiled', False)
                arrangement = data.get('arrangement', 'horizontal')
                reason = data.get('reason', '')
                confidence = data.get('confidence', 0.5)

                if is_tiled and confidence >= 0.5:
                    return True, arrangement, reason
                return False, '', reason

        except Exception as e:
            print(f"[TileAssembler] AI判断失败: {e}")

        return self._heuristic_check(images, folder_name)

    def _heuristic_check(self, images: list, folder_name: str = '') -> tuple:
        """无 AI 时的启发式判断"""
        try:
            # 1. 文件名模式优先判断
            pattern_info = self._detect_filename_pattern(images)
            if pattern_info['confidence'] >= 0.8:
                if 'coordinate' in pattern_info['pattern'] or 'tile' in pattern_info['pattern']:
                    return True, 'horizontal', f"{pattern_info['hint']}"
                else:  # page_number, sequential_number
                    return False, '', f"{pattern_info['hint']}，判定为图册"

            # 2. 文件夹名判断
            folder_hint = self._check_folder_name_hint(folder_name)
            if folder_hint['is_album_hint']:
                return False, '', folder_hint['reason']

            # 3. 尺寸判断（降低置信度）
            dims = set()
            for p in images:
                with Image.open(p) as img:
                    dims.add((img.width, img.height))
            if len(dims) == 1 and len(images) >= 2:
                return True, 'horizontal', f'{len(images)}张图片尺寸一致，启发式判定为切割（低置信度）'
            return False, '', '尺寸不一致或图片太少'
        except Exception:
            return False, '', '启发式检查异常'

    # --------------------------------------------------
    # 步骤 4: 拼装
    # --------------------------------------------------
    def _assemble(self, images: list, folder_name: str, arrangement: str) -> str:
        """将多张图片拼装为一张高清 JPG"""
        if len(images) < 2:
            return None
        try:
            import tempfile

            # 加载所有图片，统一转 RGB
            tiles = []
            for p in images:
                img = Image.open(p)
                if img.mode != 'RGB':
                    if img.mode in ('RGBA', 'LA', 'P'):
                        bg = Image.new('RGB', img.size, (255, 255, 255))
                        if img.mode == 'P':
                            img = img.convert('RGBA')
                        mask = img.split()[-1] if img.mode in ('RGBA', 'LA') else None
                        bg.paste(img, mask=mask)
                        img = bg
                    else:
                        img = img.convert('RGB')
                tiles.append(img)
                print(f"  加载切片: {os.path.basename(p)} {img.size[0]}x{img.size[1]}")

            if arrangement == 'horizontal':
                result = self._assemble_horizontal(tiles)
            else:
                result = self._assemble_grid(tiles)

            if result is None:
                for t in tiles:
                    t.close()
                return None

            # 保存高清 JPG
            safe_name = "".join(c for c in folder_name if c.isalnum() or c in ('-', '_', '·'))[:30]
            output_path = os.path.join(tempfile.gettempdir(), f'assembled_{safe_name}.jpg')
            result.save(output_path, 'JPEG', quality=95, optimize=True)

            output_mb = os.path.getsize(output_path) / (1024 * 1024)
            print(f"[TileAssembler] 拼装完成: {len(tiles)}张 → {result.size[0]}x{result.size[1]}, {output_mb:.1f}MB")

            for t in tiles:
                t.close()
            result.close()
            return output_path

        except Exception as e:
            print(f"[TileAssembler] 拼装失败: {e}")
            return None

    def _assemble_horizontal(self, tiles: list) -> Image.Image:
        """横向拼接（中国历史地图横轴长卷）"""
        target_h = tiles[0].size[1]
        resized = []
        for t in tiles:
            if t.size[1] != target_h:
                ratio = target_h / t.size[1]
                resized.append(t.resize((int(t.size[0] * ratio), target_h), Image.Resampling.LANCZOS))
            else:
                resized.append(t)

        total_w = sum(t.size[0] for t in resized)
        canvas = Image.new('RGB', (total_w, target_h), (255, 255, 255))
        x = 0
        for t in resized:
            canvas.paste(t, (x, 0))
            x += t.size[0]
        return canvas

    def _assemble_grid(self, tiles: list) -> Image.Image:
        """网格拼接"""
        import math
        n = len(tiles)
        cols = math.ceil(math.sqrt(n))
        rows = math.ceil(n / cols)
        tw, th = tiles[0].size
        resized = []
        for t in tiles:
            if t.size != (tw, th):
                resized.append(t.resize((tw, th), Image.Resampling.LANCZOS))
            else:
                resized.append(t)
        canvas = Image.new('RGB', (cols * tw, rows * th), (255, 255, 255))
        for i, t in enumerate(resized):
            canvas.paste(t, ((i % cols) * tw, (i // cols) * th))
        return canvas

    # --------------------------------------------------
    # 工具方法
    # --------------------------------------------------
    # 文件名模式检测
    # --------------------------------------------------
    def _detect_filename_pattern(self, images: list) -> dict:
        """检测文件名模式，辅助判断是否为图册

        Returns:
            {'pattern': str, 'confidence': float, 'hint': str}
        """
        import re

        names = [os.path.splitext(os.path.basename(p))[0] for p in images]

        # 模式1: 纯数字序号 (001, 002) → 倾向于图册
        if all(re.match(r'^\d{1,4}$', n) for n in names):
            return {
                'pattern': 'sequential_number',
                'confidence': 0.8,
                'hint': '文件名为纯序号，倾向于图册页面'
            }

        # 模式2: 包含页码关键词 (page, 页) → 图册
        if any(re.search(r'(page|页|p\.?\d+)', n, re.I) for n in names):
            return {
                'pattern': 'page_number',
                'confidence': 0.8,
                'hint': '文件名包含页码标识，确认为图册页面'
            }

        # 模式3: 坐标格式 (0_0, 1_2) → 切割地图
        if all(re.match(r'.*_\d+_\d+$', n) for n in names):
            return {
                'pattern': 'tile_coordinate',
                'confidence': 0.9,
                'hint': '文件名为坐标格式，确认为切割地图'
            }

        # 模式4: tile前缀 → 切割地图
        if all(re.match(r'tile.*_\d+', n, re.I) for n in names):
            return {
                'pattern': 'tile_prefix',
                'confidence': 0.8,
                'hint': '文件名含tile前缀，倾向于切割地图'
            }

        return {'pattern': 'unknown', 'confidence': 0.5, 'hint': '无法从文件名判断'}

    # --------------------------------------------------
    # 文件夹名关键词检测
    # --------------------------------------------------
    def _check_folder_name_hint(self, folder_name: str) -> dict:
        """检查文件夹名是否暗示图册类型

        Returns:
            {'is_album_hint': bool, 'confidence': float, 'reason': str}
        """
        if not folder_name:
            return {'is_album_hint': False, 'confidence': 0, 'reason': '无文件夹名'}

        folder_lower = folder_name.lower()

        # 图册关键词
        album_keywords = ['图册', '图集', '地图集', '书', '图志', '图谱',
                          'album', 'atlas', 'collection']
        for kw in album_keywords:
            if kw in folder_lower:
                return {
                    'is_album_hint': True,
                    'confidence': 0.7,
                    'reason': f'文件夹名含"{kw}"，倾向于图册'
                }

        # 局部/详情关键词（可能包含主图+局部图）
        detail_keywords = ['局部', '详情', 'detail', '细节', '放大']
        for kw in detail_keywords:
            if kw in folder_lower:
                return {
                    'is_album_hint': True,
                    'confidence': 0.6,
                    'reason': f'文件夹名含"{kw}"，可能包含主图+局部图'
                }

        return {'is_album_hint': False, 'confidence': 0, 'reason': '文件夹名无特殊提示'}

    # --------------------------------------------------
    # 主图选择
    # --------------------------------------------------
    def _select_main_image(self, images: list, folder_name: str) -> str:
        """多图但非切割时，选一张主图"""
        PATTERNS = ['map', '地图', 'image', 'img', 'main', '主图', 'cover', '封面']
        for pat in PATTERNS:
            for p in images:
                if pat in os.path.splitext(os.path.basename(p))[0].lower():
                    return p
        fb = (folder_name or '').lower()
        for p in images:
            nb = os.path.splitext(os.path.basename(p))[0].lower()
            if fb and (nb in fb or fb in nb):
                return p
        return images[0]

    def _compress_for_ai(self, image_path: str, max_dim: int = 2000) -> str:
        """压缩图片用于 AI API，返回 base64"""
        import base64
        with Image.open(image_path) as img:
            if img.mode != 'RGB':
                if img.mode in ('RGBA', 'LA', 'P'):
                    bg = Image.new('RGB', img.size, (255, 255, 255))
                    if img.mode == 'P':
                        img = img.convert('RGBA')
                    mask = img.split()[-1] if img.mode in ('RGBA', 'LA') else None
                    bg.paste(img, mask=mask)
                    img = bg
                else:
                    img = img.convert('RGB')
            if max(img.size) > max_dim:
                ratio = max_dim / max(img.size)
                img = img.resize((int(img.size[0] * ratio), int(img.size[1] * ratio)),
                                 Image.Resampling.LANCZOS)
            buf = io.BytesIO()
            img.save(buf, format='JPEG', quality=80)
            return base64.b64encode(buf.getvalue()).decode('utf-8')
