"""
入库管线服务

协调四类分流（A/B/C/D）+ 拼合 + TIF→JPG + 元数据解析 + 入库。

  A 切片 → TileStitcher.stitch → 入库 1 条 (source_type=tile_stitched)
  B 单图 → MapImageProcessor.convert_to_hd_jpg_safe → 入库 1 条 (single)
  C 多图独立 → 逐图 convert → 入库 N 条 (multi_independent)
  C 多图绑定 → 1 条 HistoricalMap + N 条 MapImage (multi_independent)
  D 重复 → 跳过，不入库
"""
import hashlib
import os
from typing import Dict, Optional, Set

from .folder_classifier import classify_folder, _compute_md5
from .map_image_processor import MapImageProcessor
from .metadata_resolver import resolve_metadata, parse_folder_name
from .tile_stitcher import TileStitcher


class IngestionPipeline:
    """地图入库管线"""

    def __init__(self, ai_analyzer=None):
        self.stitcher = TileStitcher()
        self.image_processor = MapImageProcessor
        self.metadata_resolver = _MetadataResolverProxy()
        # 实例化真实 AI 识别器（可注入 mock 供测试）
        if ai_analyzer is not None:
            self.ai_analyzer = ai_analyzer
        else:
            try:
                from .ai_analyzer import MapAIAnalyzer
                self.ai_analyzer = MapAIAnalyzer()
            except Exception:
                self.ai_analyzer = None

    def process_folder(
        self,
        folder_path: str,
        existing_md5_set: Optional[Set[str]] = None,
        multi_image_mode: str = 'separate',
    ) -> Dict:
        """处理一个叶子文件夹：分类 → 转换/拼合 → 元数据 → 入库。

        Args:
            folder_path: 文件夹路径
            existing_md5_set: 已入库的 MD5 集合（D 类判定用）
            multi_image_mode: C类处理方式 — 'separate'(逐图入库,默认) | 'bound'(1条记录+N张图)

        Returns:
            {category, success, records_created, skipped_as_duplicate?, error?}
        """
        existing_md5_set = existing_md5_set or set()
        category, info = classify_folder(folder_path, existing_md5_set)

        # C 类根据 multi_image_mode 选择处理器
        if category == 'C' and multi_image_mode == 'bound':
            handler = self._process_c_bound
        else:
            dispatch = {
                'A': self._process_a,
                'B': self._process_b,
                'C': self._process_c,
                'D': self._process_d,
            }
            handler = dispatch.get(category, self._process_b)
        try:
            return handler(folder_path, info)
        except Exception as e:
            return {
                'category': category,
                'success': False,
                'records_created': 0,
                'error': f'{type(e).__name__}: {e}',
            }

    # ------------------------------------------------------------
    # A 类：切片拼合后入库 1 条
    # ------------------------------------------------------------
    def _process_a(self, folder_path: str, info: Dict) -> Dict:
        folder_name = os.path.basename(folder_path)
        output_path = self._stitched_output_path(folder_path)

        stitch_result = self.stitcher.stitch(folder_path, output_path)
        if not stitch_result['success']:
            return {
                'category': 'A', 'success': False, 'records_created': 0,
                'error': f"拼合失败: {stitch_result.get('error')}",
                'stitch_result': stitch_result,
            }

        # 元数据（用拼合后的图）
        meta = self.metadata_resolver.resolve_metadata(
            folder_path=folder_path,
            image_path=output_path,
            ai_analyzer=self.ai_analyzer,
        )

        record = self._create_record(
            title=meta.get('title') or parse_folder_name(folder_name)['title'],
            description=meta.get('description', ''),
            year=meta.get('year'),
            source_image_path=output_path,
            source_type='tile_stitched',
            source_tiles_dir=folder_path,
            tile_count=stitch_result.get('tile_count'),
            stitch_method=stitch_result.get('method'),
            original_md5=self._compute_folder_md5_signature(folder_path),
            source_folder=folder_name,
        )
        return {
            'category': 'A', 'success': True, 'records_created': 1,
            'map_id': record.id if record else None,
            'stitch_result': stitch_result,
        }

    # ------------------------------------------------------------
    # B 类：单图入库 1 条
    # ------------------------------------------------------------
    def _process_b(self, folder_path: str, info: Dict) -> Dict:
        folder_name = os.path.basename(folder_path)
        image_files = info.get('image_files', [])
        if not image_files:
            return {'category': 'B', 'success': False, 'records_created': 0, 'error': '无图片'}
        main_image = image_files[0]
        image_path = os.path.join(folder_path, main_image)

        # TIF→JPG 转换（若是 TIF/PNG/BMP）
        ext = os.path.splitext(main_image)[1].lower()
        if ext in ('.tif', '.tiff', '.png', '.bmp', '.webp'):
            conv = self.image_processor.convert_to_hd_jpg_safe(image_path)
            if not conv['success']:
                return {'category': 'B', 'success': False, 'records_created': 0,
                        'error': f"转换失败: {conv.get('error')}"}
            stored_path = conv['output_path']
        else:
            stored_path = image_path

        meta = self.metadata_resolver.resolve_metadata(
            folder_path=folder_path, image_path=stored_path, ai_analyzer=self.ai_analyzer,
        )

        record = self._create_record(
            title=meta.get('title') or parse_folder_name(folder_name)['title'],
            description=meta.get('description', ''),
            year=meta.get('year'),
            source_image_path=image_path,
            source_type='single',
            source_folder=folder_name,
            original_md5=_compute_md5(image_path),
        )
        return {
            'category': 'B', 'success': True, 'records_created': 1,
            'map_id': record.id if record else None,
        }

    # ------------------------------------------------------------
    # C 类：多图独立，逐图入库
    # ------------------------------------------------------------
    def _process_c(self, folder_path: str, info: Dict) -> Dict:
        folder_name = os.path.basename(folder_path)
        image_files = info.get('image_files', [])
        records = 0
        for img_file in image_files:
            image_path = os.path.join(folder_path, img_file)
            ext = os.path.splitext(img_file)[1].lower()
            if ext in ('.tif', '.tiff', '.png', '.bmp', '.webp'):
                conv = self.image_processor.convert_to_hd_jpg_safe(image_path)
                if not conv['success']:
                    continue
                stored_path = conv['output_path']
            else:
                stored_path = image_path

            meta = self.metadata_resolver.resolve_metadata(
                folder_path=folder_path, image_path=stored_path, ai_analyzer=self.ai_analyzer,
            )
            base_title = meta.get('title') or parse_folder_name(folder_name)['title']
            # C 类标题加序号
            img_base = os.path.splitext(img_file)[0]
            title = f"{base_title}-{img_base}"

            self._create_record(
                title=title,
                description=meta.get('description', ''),
                year=meta.get('year'),
                source_image_path=image_path,
                source_type='multi_independent',
                source_folder=folder_name,
                original_md5=_compute_md5(image_path),
            )
            records += 1
        return {'category': 'C', 'success': True, 'records_created': records}

    # ------------------------------------------------------------
    # C 类绑定模式：1 条 HistoricalMap + N 条 MapImage
    # ------------------------------------------------------------
    def _process_c_bound(self, folder_path: str, info: Dict) -> Dict:
        """C 类多图绑定模式：创建 1 条 HistoricalMap + N 条 MapImage"""
        from map_api.models import MapImage

        folder_name = os.path.basename(folder_path)
        image_files = info.get('image_files', [])
        if not image_files:
            return {'category': 'C', 'success': False, 'records_created': 0, 'error': '无图片'}

        # 用第一张图作为封面 + 元数据来源
        main_image = image_files[0]
        main_image_path = os.path.join(folder_path, main_image)

        ext = os.path.splitext(main_image)[1].lower()
        if ext in ('.tif', '.tiff', '.png', '.bmp', '.webp'):
            conv = self.image_processor.convert_to_hd_jpg_safe(main_image_path)
            if not conv['success']:
                return {'category': 'C', 'success': False, 'records_created': 0,
                        'error': f"主图转换失败: {conv.get('error')}"}
            stored_path = conv['output_path']
        else:
            stored_path = main_image_path

        meta = self.metadata_resolver.resolve_metadata(
            folder_path=folder_path, image_path=stored_path, ai_analyzer=self.ai_analyzer,
        )

        # 保存所有图片原始路径
        all_image_paths = [os.path.join(folder_path, f) for f in image_files]

        record = self._create_record(
            title=meta.get('title') or parse_folder_name(folder_name)['title'],
            description=meta.get('description', '') + f'，共{len(image_files)}张图片（多图记录）',
            year=meta.get('year'),
            source_image_path=main_image_path,
            source_type='multi_independent',
            source_folder=folder_name,
            original_md5=self._compute_folder_md5_signature(folder_path),
            additional_images=';'.join(all_image_paths),
        )

        # 为每张图片创建 MapImage 记录
        images_created = 0
        for page_num, img_file in enumerate(image_files, 1):
            image_path = os.path.join(folder_path, img_file)
            try:
                self._create_map_image(record, image_path, page_num)
                images_created += 1
            except Exception:
                pass  # 单张失败不影响其余

        return {
            'category': 'C', 'success': True,
            'records_created': 1,
            'images_created': images_created,
            'map_id': record.id if record else None,
        }

    def _create_map_image(self, hmap, image_path: str, page_number: int):
        """为多图记录创建单张 MapImage（转换 + 缩略图 + 入库）"""
        from map_api.models import MapImage
        from django.core.files.base import ContentFile

        # 转换为 JPG
        ext = os.path.splitext(image_path)[1].lower()
        if ext in ('.tif', '.tiff', '.png', '.bmp', '.webp'):
            conv = self.image_processor.convert_to_hd_jpg_safe(image_path)
            if not conv['success']:
                raise RuntimeError(f"转换失败: {conv.get('error')}")
            jpg_path = conv['output_path']
        else:
            jpg_path = image_path

        try:
            # 生成缩略图
            thumb_io = self.image_processor.generate_thumbnail(jpg_path)

            # 计算哈希
            file_hash = self.image_processor._calculate_file_hash(jpg_path)

            # 获取尺寸和文件大小
            from PIL import Image as PILImage
            with PILImage.open(jpg_path) as img:
                w, h = img.size

            size_bytes = os.path.getsize(jpg_path)
            if size_bytes < 1024 * 1024:
                file_size_str = f'{size_bytes / 1024:.1f}KB'
            else:
                file_size_str = f'{size_bytes / (1024 * 1024):.1f}MB'

            # 创建记录
            map_image = MapImage(
                map=hmap,
                page_number=page_number,
                original_path=image_path,
                file_hash=file_hash,
                image_width=w,
                image_height=h,
                file_size=file_size_str,
            )

            with open(jpg_path, 'rb') as f:
                map_image.image.save(
                    f'page_{page_number}.jpg',
                    ContentFile(f.read()),
                    save=False,
                )

            map_image.thumbnail.save(
                f'page_{page_number}_thumb.jpg',
                ContentFile(thumb_io.read()),
                save=False,
            )

            map_image.save()
        finally:
            # 清理临时文件
            if ext in ('.tif', '.tiff', '.png', '.bmp', '.webp'):
                try:
                    os.unlink(jpg_path)
                except OSError:
                    pass
    # ------------------------------------------------------------
    def _process_d(self, folder_path: str, info: Dict) -> Dict:
        return {
            'category': 'D', 'success': True, 'records_created': 0,
            'skipped_as_duplicate': True,
        }

    # ------------------------------------------------------------
    # 辅助
    # ------------------------------------------------------------
    def _stitched_output_path(self, folder_path: str) -> str:
        folder_name = os.path.basename(folder_path)
        safe = "".join(c for c in folder_name if c.isalnum() or c in '-_')[:50]
        return os.path.join('/tmp', f"stitched_{safe}.jpg")

    def _compute_folder_md5_signature(self, folder_path: str) -> str:
        """计算文件夹内所有图片的合并 MD5 签名（用于去重）"""
        h = hashlib.md5()
        for f in sorted(os.listdir(folder_path)):
            if f.startswith('.'):
                continue
            ext = os.path.splitext(f)[1].lower()
            if ext in ('.jpg', '.jpeg', '.png', '.tif', '.tiff', '.bmp'):
                fpath = os.path.join(folder_path, f)
                try:
                    with open(fpath, 'rb') as fp:
                        h.update(fp.read())
                except OSError:
                    continue
        return h.hexdigest()

    def _create_record(self, **kwargs):
        """创建 HistoricalMap 记录"""
        from map_api.models import HistoricalMap
        title = kwargs.pop('title', 'untitled')
        description = kwargs.pop('description', '')
        year = kwargs.pop('year', None)
        source_image_path = kwargs.pop('source_image_path', '')
        source_type = kwargs.pop('source_type', 'single')
        source_folder = kwargs.pop('source_folder', '')
        original_md5 = kwargs.pop('original_md5', '')
        tile_count = kwargs.pop('tile_count', None)
        stitch_method = kwargs.pop('stitch_method', '')
        source_tiles_dir = kwargs.pop('source_tiles_dir', '')
        additional_images = kwargs.pop('additional_images', '')

        return HistoricalMap.objects.create(
            title=title,
            description=description,
            keywords='',
            source_type=source_type,
            source_tiles_dir=source_tiles_dir,
            tile_count=tile_count,
            stitch_method=stitch_method,
            original_file_hash=original_md5,
            source_path=source_image_path,
            source_folder=source_folder,
            file_hash=original_md5,
            additional_images=additional_images,
        )


class _MetadataResolverProxy:
    """resolve_metadata 的代理，便于测试时 mock"""
    def resolve_metadata(self, folder_path, image_path, ai_analyzer=None):
        return resolve_metadata(folder_path, image_path, ai_analyzer)
