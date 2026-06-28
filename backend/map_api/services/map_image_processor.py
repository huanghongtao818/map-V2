"""
地图图片处理服务
统一的图片处理流程：原图 → 高清JPG → 缩略图
"""
import os
import io
import hashlib
import tempfile
from concurrent.futures import ProcessPoolExecutor, as_completed
from typing import Dict, List, Tuple
from PIL import Image
from django.core.files.base import ContentFile

# 解除 PIL 像素限制（处理超大 TIF 扫描件）
Image.MAX_IMAGE_PIXELS = None


class MapImageProcessor:
    """地图图片处理器"""

    # 高清JPG配置（用于前端展示）
    HD_JPG_QUALITY = 95  # 高质量，接近无损
    HD_JPG_MAX_DIM = None  # 不限制尺寸，保留原图分辨率

    # 缩略图配置
    THUMBNAIL_WIDTH = 300
    THUMBNAIL_QUALITY = 85

    # AI识别配置（压缩后发送给AI）
    AI_MAX_SIZE_MB = 4.0  # 4MB - 允许更大文件以保证小字清晰度
    AI_TARGET_DIMENSION = 2800  # 2800px - 提高分辨率以看清角落小字标注
    AI_MIN_DIMENSION = 1900  # 1900px - 确保压缩后短边足够高，小字仍可识别
    AI_JPG_QUALITY = 95  # 95质量 - 接近无损，保证文字清晰

    @staticmethod
    def process_for_storage(image_path: str, output_filename: str) -> Dict:
        """
        处理图片用于存储（前端展示）

        流程：
        1. 如果是TIF/TIFF，转换为高清JPG
        2. 如果是其他格式，转换为高清JPG
        3. 返回处理后的图片信息

        Args:
            image_path: 原始图片路径
            output_filename: 输出文件名

        Returns:
            {
                'success': bool,
                'output_path': str,  # 处理后的图片路径（临时文件）
                'file_hash': str,   # MD5哈希
                'format': str,      # 原始格式
                'dimensions': tuple,  # 尺寸
                'size_mb': float,   # 文件大小
                'was_converted': bool,  # 是否进行了格式转换
                'error': str        # 错误信息
            }
        """
        try:
            if not os.path.exists(image_path):
                return {'success': False, 'error': '文件不存在'}

            # 获取原始信息
            with Image.open(image_path) as img:
                original_format = img.format
                original_dimensions = img.size
                original_mode = img.mode

            # 获取文件扩展名
            ext = os.path.splitext(image_path)[1].lower()

            # 判断是否需要转换
            needs_conversion = ext in ('.tif', '.tiff', '.png', '.bmp', '.webp') or original_format in ('TIFF', 'PNG', 'BMP', 'WEBP')

            if needs_conversion:
                # 转换为高清JPG
                output_path = MapImageProcessor._convert_to_hd_jpg(image_path)
                was_converted = True
            else:
                # 已经是JPG格式，直接返回
                output_path = image_path
                was_converted = False

            # 计算文件哈希
            file_hash = MapImageProcessor._calculate_file_hash(output_path)

            # 获取文件信息
            file_size = os.path.getsize(output_path) / (1024 * 1024)

            return {
                'success': True,
                'output_path': output_path,
                'file_hash': file_hash,
                'format': original_format,
                'dimensions': original_dimensions,
                'size_mb': round(file_size, 2),
                'was_converted': was_converted
            }

        except Exception as e:
            return {
                'success': False,
                'error': f'图片处理失败: {str(e)}'
            }

    @staticmethod
    def _convert_to_hd_jpg(image_path: str) -> str:
        """
        转换图片为高清JPG

        Args:
            image_path: 原始图片路径

        Returns:
            转换后的图片路径（临时文件）
        """
        with Image.open(image_path) as img:
            # 转换颜色模式
            if img.mode in ('RGBA', 'LA', 'P'):
                # 创建白色背景
                background = Image.new('RGB', img.size, (255, 255, 255))
                if img.mode == 'P':
                    img = img.convert('RGBA')
                mask = img.split()[-1] if img.mode in ('RGBA', 'LA') else None
                background.paste(img, mask=mask)
                img = background
            elif img.mode != 'RGB':
                img = img.convert('RGB')

            # 保存为高清JPG（不缩放，保留原始分辨率）
            output_path = tempfile.mktemp(suffix='.jpg')
            img.save(output_path, 'JPEG', quality=MapImageProcessor.HD_JPG_QUALITY, optimize=True)

            return output_path

    @staticmethod
    def compress_for_ai(image_path: str) -> Tuple[str, bool]:
        """
        压缩图片用于AI识别

        改进的压缩策略：
        1. 检查当前分辨率，如果本身就不高，不压缩
        2. 只有当文件大且分辨率高时才压缩
        3. 保证最小分辨率，避免过度压缩

        Args:
            image_path: 图片路径（应该是高清JPG）

        Returns:
            (compressed_path, was_compressed): 压缩后的路径和是否压缩
        """
        try:
            # 获取文件大小和当前尺寸
            file_size = os.path.getsize(image_path) / (1024 * 1024)

            with Image.open(image_path) as img:
                original_width, original_height = img.size
                min_dim = min(original_width, original_height)
                max_dim = max(original_width, original_height)

                # 策略1: 如果分辨率本身就不高（短边 < 2000px），不压缩
                # 小图片即使文件大（因为质量高），也应该保持原分辨率
                if min_dim < 2000:
                    print(f"[AI图片] 分辨率不高({original_width}x{original_height})，保持原样")
                    return image_path, False

                # 策略2: 如果文件小于阈值，直接返回
                if file_size <= MapImageProcessor.AI_MAX_SIZE_MB:
                    print(f"[AI图片] 文件适中({file_size:.2f}MB)，无需压缩")
                    return image_path, False

                # 策略3: 需要压缩（文件大且分辨率高）
                print(f"[AI图片] 需要压缩: {file_size:.2f}MB, {original_width}x{original_height}")

                # 确保是RGB模式
                if img.mode != 'RGB':
                    img = img.convert('RGB')

                # 计算目标尺寸
                # 如果最大边长超过目标，按比例缩小
                if max_dim > MapImageProcessor.AI_TARGET_DIMENSION:
                    ratio = MapImageProcessor.AI_TARGET_DIMENSION / max_dim
                    new_width = int(original_width * ratio)
                    new_height = int(original_height * ratio)

                    # 确保压缩后短边不低于最小值
                    new_min_dim = min(new_width, new_height)
                    if new_min_dim < MapImageProcessor.AI_MIN_DIMENSION:
                        # 如果压缩后短边太小，则按短边计算
                        ratio = MapImageProcessor.AI_MIN_DIMENSION / min_dim
                        new_width = int(original_width * ratio)
                        new_height = int(original_height * ratio)

                    img = img.resize((new_width, new_height), Image.Resampling.LANCZOS)
                    print(f"[AI图片] 压缩至: {new_width}x{new_height}")

                # 压缩保存
                output_path = tempfile.mktemp(suffix='.jpg')
                img.save(output_path, 'JPEG', quality=MapImageProcessor.AI_JPG_QUALITY, optimize=True)

                new_size = os.path.getsize(output_path) / (1024 * 1024)
                print(f"[AI图片] 压缩结果: {file_size:.2f}MB → {new_size:.2f}MB")

                return output_path, True

        except Exception as e:
            print(f"图片压缩失败: {e}")
            return image_path, False

    @staticmethod
    def _calculate_file_hash(file_path: str) -> str:
        """计算文件MD5哈希"""
        hash_md5 = hashlib.md5()
        with open(file_path, 'rb') as f:
            for chunk in iter(lambda: f.read(4096), b''):
                hash_md5.update(chunk)
        return hash_md5.hexdigest()

    @staticmethod
    def generate_thumbnail(image_path: str, width: int = 300) -> io.BytesIO:
        """
        生成缩略图

        Args:
            image_path: 图片路径
            width: 缩略图宽度

        Returns:
            BytesIO对象，包含缩略图数据
        """
        with Image.open(image_path) as img:
            # 确保是RGB模式
            if img.mode != 'RGB':
                img = img.convert('RGB')

            # 计算缩略图尺寸，保持宽高比
            ratio = width / float(img.size[0])
            height = int(float(img.size[1]) * ratio)

            # 生成缩略图
            img.thumbnail((width, height), Image.Resampling.LANCZOS)

            # 保存到内存
            thumb_io = io.BytesIO()
            img.save(thumb_io, format='JPEG', quality=MapImageProcessor.THUMBNAIL_QUALITY)
            thumb_io.seek(0)

            return thumb_io

    @staticmethod
    def get_image_info(image_path: str) -> Dict:
        """
        获取图片信息

        Returns:
            {
                'format': str,
                'mode': str,
                'dimensions': tuple,
                'size_bytes': int,
                'size_mb': float
            }
        """
        try:
            with Image.open(image_path) as img:
                file_size = os.path.getsize(image_path)
                return {
                    'format': img.format,
                    'mode': img.mode,
                    'dimensions': img.size,
                    'size_bytes': file_size,
                    'size_mb': round(file_size / (1024 * 1024), 2)
                }
        except Exception as e:
            return {'error': str(e)}

    # ============================================================
    # M3 硬化方法：大文件/CMYK/16-bit/并行/损坏兜底
    # ============================================================

    # 巨幅图阈值（长边超过此值先 draft 降采样）
    HUGE_LONG_EDGE = 16000
    # 存储用长边上限（地图小字多，保留更高分辨率）
    STORAGE_MAX_LONG_EDGE = 12000
    # 转换默认长边上限（向后兼容旧调用）
    DEFAULT_MAX_LONG_EDGE = 12000

    @staticmethod
    def convert_to_hd_jpg_safe(
        image_path: str,
        max_long_edge: int = None,
    ) -> Dict:
        """硬化版 TIF→JPG 转换。

        相比 _convert_to_hd_jpg 的增强：
        1. Image.MAX_IMAGE_PIXELS = None（模块级已设）
        2. 巨幅图先 draft() 降采样避免 OOM
        3. 显式 CMYK/16-bit/I;16 模式处理
        4. 输出长边受限（默认 8000px）
        5. 损坏文件返回 success=False 不抛异常
        6. 确定性输出（同输入同输出）

        Args:
            image_path: 原图路径
            max_long_edge: 输出长边上限，默认 8000

        Returns:
            {'success': bool, 'output_path': str, 'was_converted': bool, 'error'?: str}
        """
        if max_long_edge is None:
            max_long_edge = MapImageProcessor.DEFAULT_MAX_LONG_EDGE

        try:
            with Image.open(image_path) as img:
                original_size = img.size
                original_mode = img.mode

                # 巨幅图 draft 降采样（仅 JPEG/TIFF 支持 draft）
                long_edge = max(original_size)
                if long_edge > MapImageProcessor.HUGE_LONG_EDGE:
                    try:
                        # draft 到目标尺寸的 2 倍（保留余量给缩放）
                        target = min(long_edge, max_long_edge * 2)
                        img.draft(None, (target, target))
                        img.load()
                    except Exception:
                        # draft 失败则原样加载（可能慢但不崩）
                        img.load()

                # 颜色模式转换
                if original_mode in ('RGBA', 'LA', 'P'):
                    background = Image.new('RGB', img.size, (255, 255, 255))
                    if original_mode == 'P':
                        img = img.convert('RGBA')
                    mask = img.split()[-1] if img.mode in ('RGBA', 'LA') else None
                    background.paste(img, mask=mask)
                    img = background
                elif original_mode in ('CMYK',):
                    img = img.convert('RGB')
                elif original_mode in ('I;16', 'I', 'F'):
                    # 16-bit/浮点 → 先转 L 再转 RGB
                    img = img.convert('L').convert('RGB')
                elif original_mode != 'RGB':
                    img = img.convert('RGB')

                # 输出尺寸限制
                w, h = img.size
                if max(w, h) > max_long_edge:
                    ratio = max_long_edge / max(w, h)
                    new_size = (int(w * ratio), int(h * ratio))
                    img = img.resize(new_size, Image.Resampling.LANCZOS)

                # 是否实际转换（JPG 输入且未缩放视为未转换）
                was_converted = (
                    os.path.splitext(image_path)[1].lower()
                    not in ('.jpg', '.jpeg')
                    or max(img.size) != max_long_edge
                )
                # 简化：非 jpg 输入即为转换
                was_converted = os.path.splitext(image_path)[1].lower() not in ('.jpg', '.jpeg')

                output_path = tempfile.mktemp(suffix='.jpg')
                img.save(output_path, 'JPEG', quality=MapImageProcessor.HD_JPG_QUALITY, optimize=True)

                return {
                    'success': True,
                    'output_path': output_path,
                    'was_converted': was_converted,
                    'original_size': original_size,
                    'original_mode': original_mode,
                    'output_size': img.size,
                }
        except Exception as e:
            return {
                'success': False,
                'error': f'转换失败: {type(e).__name__}: {e}',
                'output_path': '',
            }

    @staticmethod
    def _convert_one_worker(args):
        """convert_batch 的 worker 函数（模块级可 pickle）"""
        image_path, output_dir = args
        from map_api.services.map_image_processor import MapImageProcessor
        result = MapImageProcessor.convert_to_hd_jpg_safe(image_path)
        if result['success']:
            # 移动到目标输出目录，用原文件名换 .jpg
            base = os.path.splitext(os.path.basename(image_path))[0]
            final_path = os.path.join(output_dir, f"{base}.jpg")
            os.makedirs(output_dir, exist_ok=True)
            # 重命名（tempfile 在 /tmp，移到 output_dir）
            shutil_replace = __import__('shutil').move
            try:
                if os.path.exists(final_path):
                    os.remove(final_path)
                shutil_replace(result['output_path'], final_path)
                result['output_path'] = final_path
            except Exception as e:
                result['success'] = False
                result['error'] = f'移动文件失败: {e}'
        return result

    @staticmethod
    def convert_batch(
        image_paths: List[str],
        output_dir: str,
        workers: int = 4,
    ) -> List[Dict]:
        """批量并行 TIF→JPG 转换。

        Args:
            image_paths: 原图路径列表
            output_dir: 输出目录
            workers: 并行 worker 数

        Returns:
            [{success, output_path, error?}] 列表，顺序与输入一致
        """
        os.makedirs(output_dir, exist_ok=True)
        args_list = [(p, output_dir) for p in image_paths]
        results = [None] * len(args_list)

        if workers <= 1 or len(args_list) <= 1:
            for i, args in enumerate(args_list):
                results[i] = MapImageProcessor._convert_one_worker(args)
        else:
            with ProcessPoolExecutor(max_workers=workers) as executor:
                future_to_idx = {
                    executor.submit(MapImageProcessor._convert_one_worker, args): i
                    for i, args in enumerate(args_list)
                }
                for future in as_completed(future_to_idx):
                    idx = future_to_idx[future]
                    try:
                        results[idx] = future.result()
                    except Exception as e:
                        results[idx] = {
                            'success': False,
                            'error': f'worker 异常: {e}',
                            'output_path': '',
                        }
        return results

