"""
去重审计服务

扫描地图目录，基于 MD5 字节级哈希识别重复文件，
按路径优先级（编年序列 > 顶层独有 > 顶层重复）选定 canonical。

输出：
- canonical: 唯一文件清单
- duplicates: 重复清单（带对应 canonical 路径）
- tile_folders: 疑似切片文件夹清单
- summary: 统计汇总
"""
import csv
import hashlib
import json
import os
import re
from typing import Dict, List, Optional

from PIL import Image


# 支持的图片扩展名
IMAGE_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.tif', '.tiff', '.bmp', '.webp'}

# 路径优先级关键词（数值越小优先级越高）
CHRONOLOGY_KEYWORD = '01武汉历史地图编年序列'


def _path_priority(path: str) -> int:
    """返回路径优先级，数值越小越优先成为 canonical。

    P0: 编年序列目录内
    P1: 顶层独有目录内（非编年序列）
    P2: 其他（顶层与编年序列重复的）
    """
    if CHRONOLOGY_KEYWORD in path:
        return 0
    return 1


def _is_image(filename: str) -> bool:
    ext = os.path.splitext(filename)[1].lower()
    return ext in IMAGE_EXTENSIONS


def _looks_like_tile_sequence(filenames: List[str]) -> bool:
    """判断文件名列表是否像切片连续编号序列。

    匹配模式：IMG_\\d+, CM1U\\d+, 纯数字序号, tile_\\d+_\\d+
    """
    patterns = [
        re.compile(r'^IMG[_-]?\d+$', re.IGNORECASE),
        re.compile(r'^CM1U\d+$', re.IGNORECASE),
        re.compile(r'^\d+$'),
        re.compile(r'^tile[_-]?\d+[_-]?\d+$', re.IGNORECASE),
        # 文件名含连续编号后缀（如 汉口图1, 汉口图2）
        re.compile(r'^.*\d+$'),
    ]
    if not filenames:
        return False
    # 至少 80% 文件名匹配编号模式
    matched = sum(1 for f in filenames if any(p.match(os.path.splitext(f)[0]) for p in patterns[:4]))
    return matched / len(filenames) >= 0.8


class DupAuditor:
    """地图目录去重审计器"""

    # 大图保护：解除 PIL 像素限制（仅用于读取尺寸，不解码全图）
    Image.MAX_IMAGE_PIXELS = None

    def __init__(self):
        self.image_extensions = IMAGE_EXTENSIONS

    def compute_md5(self, file_path: str, chunk_size: int = 8 * 1024 * 1024) -> str:
        """流式计算文件 MD5，避免大 TIF 内存溢出。

        Args:
            file_path: 文件路径
            chunk_size: 分块大小，默认 8MB

        Returns:
            32 位十六进制 MD5 字符串
        """
        h = hashlib.md5()
        with open(file_path, 'rb') as f:
            while True:
                chunk = f.read(chunk_size)
                if not chunk:
                    break
                h.update(chunk)
        return h.hexdigest()

    def _collect_image_files(self, root_dir: str) -> List[Dict]:
        """递归收集所有图片文件，返回 [{path, md5, size}]。"""
        files = []
        for dirpath, dirnames, filenames in os.walk(root_dir):
            # 跳过隐藏目录
            dirnames[:] = [d for d in dirnames if not d.startswith('.') and d != '__pycache__']
            for fname in filenames:
                if fname.startswith('.') or fname.startswith('~$'):
                    continue
                if not _is_image(fname):
                    continue
                fpath = os.path.join(dirpath, fname)
                try:
                    size = os.path.getsize(fpath)
                    md5 = self.compute_md5(fpath)
                    files.append({
                        'path': fpath,
                        'md5': md5,
                        'size': size,
                    })
                except (OSError, PermissionError) as e:
                    # 跳过无法读取的文件
                    continue
        return files

    def _get_image_dimensions(self, path: str) -> Optional[tuple]:
        """安全读取图片尺寸（不解码全图）。"""
        try:
            with Image.open(path) as img:
                return img.size  # (width, height)
        except Exception:
            return None

    def _detect_tile_folders(self, files: List[Dict]) -> List[Dict]:
        """检测疑似切片文件夹。

        判定规则：
        1. 文件夹内图片数 >= 8
        2. 同尺寸比例 >= 80%
        3. 文件名匹配连续编号模式
        """
        # 按文件夹分组
        folder_groups: Dict[str, List[Dict]] = {}
        for f in files:
            folder = os.path.dirname(f['path'])
            folder_groups.setdefault(folder, []).append(f)

        tile_folders = []
        for folder, group in folder_groups.items():
            if len(group) < 8:
                continue

            filenames = [os.path.basename(f['path']) for f in group]
            if not _looks_like_tile_sequence(filenames):
                continue

            # 抽样检查尺寸（前5张 + 最后1张）
            sample = group[:5] + [group[-1]] if len(group) > 5 else group
            dims = [self._get_image_dimensions(f['path']) for f in sample]
            dims_valid = [d for d in dims if d is not None]
            if len(dims_valid) < 2:
                continue
            # 同尺寸比例
            first_dim = dims_valid[0]
            same_count = sum(1 for d in dims_valid if d == first_dim)
            if same_count / len(dims_valid) < 0.8:
                continue

            tile_folders.append({
                'folder_path': folder,
                'image_count': len(group),
                'sample_dimensions': first_dim,
                'total_size_mb': round(sum(f['size'] for f in group) / 1024 / 1024, 1),
            })
        return tile_folders

    def audit(self, root_dir: str) -> Dict:
        """审计整个目录，返回去重结果。

        Args:
            root_dir: 根目录路径

        Returns:
            {
                'canonical': [{path, md5, size}],
                'duplicates': [{path, md5, canonical_path}],
                'tile_folders': [{folder_path, image_count, sample_dimensions, total_size_mb}],
                'summary': {total_files, canonical_count, duplicate_count, tile_folder_count, ...}
            }
        """
        # 1. 收集所有图片文件
        all_files = self._collect_image_files(root_dir)

        # 2. 按 MD5 分组
        md5_groups: Dict[str, List[Dict]] = {}
        for f in all_files:
            md5_groups.setdefault(f['md5'], []).append(f)

        # 3. 每组按路径优先级选 canonical
        canonical = []
        duplicates = []
        for md5, group in md5_groups.items():
            # 按优先级排序：编年序列优先(P0)，其次其他(P1)；同级按路径字母序
            group.sort(key=lambda x: (_path_priority(x['path']), x['path']))
            canon = group[0]
            canonical.append({
                'path': canon['path'],
                'md5': md5,
                'size': canon['size'],
            })
            for dup in group[1:]:
                duplicates.append({
                    'path': dup['path'],
                    'md5': md5,
                    'canonical_path': canon['path'],
                    'size': dup['size'],
                })

        # 4. 检测切片文件夹（基于全部文件，因为切片检测看文件夹结构而非去重）
        tile_folders = self._detect_tile_folders(all_files)

        return {
            'canonical': canonical,
            'duplicates': duplicates,
            'tile_folders': tile_folders,
            'summary': {
                'total_files': len(all_files),
                'canonical_count': len(canonical),
                'duplicate_count': len(duplicates),
                'tile_folder_count': len(tile_folders),
                'total_size_mb': round(sum(f['size'] for f in all_files) / 1024 / 1024, 1),
            },
        }

    def write_csv_reports(self, result: Dict, output_dir: str) -> Dict[str, str]:
        """将审计结果写入 CSV 和 summary.json。

        Args:
            result: audit() 返回的结果字典
            output_dir: 输出目录

        Returns:
            {canonical.csv, duplicates.csv, tile_folders.csv, summary} 各自路径
        """
        os.makedirs(output_dir, exist_ok=True)

        canonical_path = os.path.join(output_dir, 'canonical.csv')
        with open(canonical_path, 'w', encoding='utf-8', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=['path', 'md5', 'size'])
            writer.writeheader()
            for row in result['canonical']:
                writer.writerow(row)

        duplicates_path = os.path.join(output_dir, 'duplicates.csv')
        with open(duplicates_path, 'w', encoding='utf-8', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=['path', 'md5', 'canonical_path', 'size'])
            writer.writeheader()
            for row in result['duplicates']:
                writer.writerow(row)

        tile_path = os.path.join(output_dir, 'tile_folders.csv')
        with open(tile_path, 'w', encoding='utf-8', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=['folder_path', 'image_count', 'sample_dimensions', 'total_size_mb'])
            writer.writeheader()
            for row in result['tile_folders']:
                writer.writerow(row)

        summary_path = os.path.join(output_dir, 'summary.json')
        with open(summary_path, 'w', encoding='utf-8') as f:
            json.dump(result['summary'], f, ensure_ascii=False, indent=2)

        return {
            'canonical.csv': canonical_path,
            'duplicates.csv': duplicates_path,
            'tile_folders.csv': tile_path,
            'summary': summary_path,
        }
