"""
文件夹四类分类器

决策树：
  D 重复：所有图片 MD5 都已在 existing_md5_set
  A 切片：图片数≥8 + 同尺寸率≥80% + 文件名连续编号
  C 多图独立：图片数≥3 + (尺寸差异大 或 文件夹名含来源关键词 或 文件名无连续编号)
  B 单图：兜底
"""
import hashlib
import os
import re
from typing import Dict, List, Optional, Set, Tuple

from PIL import Image

Image.MAX_IMAGE_PIXELS = None

IMAGE_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.tif', '.tiff', '.bmp', '.webp'}

# 多图独立型文件夹名关键词
MULTI_IMAGE_KEYWORDS = ['图册', '图集', '合集', '供图', '提供', '发来', '采集']

# 切片文件名编号模式
TILE_PATTERNS = [
    re.compile(r'^IMG[_-]?\d+$', re.IGNORECASE),
    re.compile(r'^CM1U\d+$', re.IGNORECASE),
    re.compile(r'^\d+$'),
    re.compile(r'^tile[_-]?\d+[_-]?\d+$', re.IGNORECASE),
]


def _is_image(filename: str) -> bool:
    return os.path.splitext(filename)[1].lower() in IMAGE_EXTENSIONS


def _compute_md5(file_path: str, chunk_size: int = 8 * 1024 * 1024) -> str:
    h = hashlib.md5()
    with open(file_path, 'rb') as f:
        while True:
            chunk = f.read(chunk_size)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def _looks_like_tile_sequence(filenames: List[str]) -> bool:
    """判断文件名列表是否像切片连续编号序列（≥80% 匹配编号模式）"""
    if not filenames:
        return False
    basenames = [os.path.splitext(f)[0] for f in filenames]
    matched = sum(1 for b in basenames if any(p.match(b) for p in TILE_PATTERNS))
    return matched / len(basenames) >= 0.8


def _get_image_size(path: str) -> Optional[Tuple[int, int]]:
    try:
        with Image.open(path) as img:
            return img.size
    except Exception:
        return None


def _size_variation_coeff(sizes: List[Tuple[int, int]]) -> float:
    """尺寸变异系数 = 标准差/均值。> 0.3 视为差异大。"""
    if len(sizes) < 2:
        return 0.0
    # 用面积做统计
    areas = [w * h for w, h in sizes]
    mean = sum(areas) / len(areas)
    if mean == 0:
        return 0.0
    var = sum((a - mean) ** 2 for a in areas) / len(areas)
    std = var ** 0.5
    return std / mean


def classify_folder(
    folder_path: str,
    existing_md5_set: Optional[Set[str]] = None,
) -> Tuple[str, Dict]:
    """对叶子文件夹分类。

    Args:
        folder_path: 文件夹路径
        existing_md5_set: 已入库的 MD5 集合（用于 D 类判定）

    Returns:
        (category, info)
        category: 'A' | 'B' | 'C' | 'D'
        info: {
            image_count, has_docx, docx_path, image_files,
            is_tile, md5_set, ...
        }
    """
    existing_md5_set = existing_md5_set or set()

    try:
        files = sorted(os.listdir(folder_path))
    except OSError:
        return 'B', {'image_count': 0, 'has_docx': False, 'docx_path': '', 'image_files': [], 'is_tile': False, 'md5_set': set()}

    image_files = [f for f in files if _is_image(f) and not f.startswith('.') and not f.startswith('._')]
    docx_file = next((f for f in files if f.lower().endswith('.docx') and not f.startswith('~$')), None)

    info = {
        'image_count': len(image_files),
        'has_docx': docx_file is not None,
        'docx_path': os.path.join(folder_path, docx_file) if docx_file else '',
        'image_files': image_files,
        'is_tile': False,
        'md5_set': set(),
    }

    if not image_files:
        return 'B', info

    # 1. D 类重复检查：所有图片 MD5 都已在 existing_md5_set
    md5s = set()
    for f in image_files:
        try:
            md5s.add(_compute_md5(os.path.join(folder_path, f)))
        except OSError:
            continue
    info['md5_set'] = md5s

    if md5s and md5s.issubset(existing_md5_set):
        return 'D', info

    # 2. A 类切片检查
    if len(image_files) >= 8 and _looks_like_tile_sequence(image_files):
        # 抽样检查尺寸（前5张 + 最后1张）
        sample_files = image_files[:5] + [image_files[-1]] if len(image_files) > 5 else image_files
        sample_sizes = [_get_image_size(os.path.join(folder_path, f)) for f in sample_files]
        valid_sizes = [s for s in sample_sizes if s is not None]
        if len(valid_sizes) >= 2:
            first = valid_sizes[0]
            same_ratio = sum(1 for s in valid_sizes if s == first) / len(valid_sizes)
            if same_ratio >= 0.8:
                info['is_tile'] = True
                info['sample_dimensions'] = first
                return 'A', info

    # 3. C 类多图独立检查
    if len(image_files) >= 3:
        folder_name = os.path.basename(folder_path)
        has_multi_keyword = any(kw in folder_name for kw in MULTI_IMAGE_KEYWORDS)
        # 检查尺寸差异
        sample_files = image_files[:10]
        sample_sizes = [_get_image_size(os.path.join(folder_path, f)) for f in sample_files]
        valid_sizes = [s for s in sample_sizes if s is not None]
        size_var = _size_variation_coeff(valid_sizes) if len(valid_sizes) >= 2 else 0.0
        # 文件名是否无连续编号
        not_sequential = not _looks_like_tile_sequence(image_files)

        if has_multi_keyword or (size_var > 0.3 and not_sequential) or (not_sequential and len(image_files) >= 5 and size_var > 0.1):
            return 'C', info

    # 4. B 类单图（兜底）
    return 'B', info
