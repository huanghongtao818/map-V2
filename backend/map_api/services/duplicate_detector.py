"""
地图重复检测服务 v3
使用文件MD5哈希进行可靠的重复检测

检测策略（按优先级）：
1. 文件MD5哈希 - 100%准确，相同文件必有相同哈希
2. 源文件路径 - 同一扫描源的重复
3. 元数据组合 - 仅作参考，可能是不同时期版本
"""
import os
import hashlib
from typing import List, Dict
from django.db.models import Q
from map_api.models import HistoricalMap


class MapDuplicateDetector:
    """地图重复检测器"""

    def __init__(self):
        """初始化检测器"""
        pass

    def check_duplicates(self, map_data: dict, image_path: str = None) -> dict:
        """
        检测地图是否与现有记录重复

        Args:
            map_data: 地图数据字典
            image_path: 图片文件路径

        Returns:
            {
                'is_duplicate': bool,
                'confidence': float,
                'duplicate_type': str,
                'existing_maps': [...],
                'reason': str
            }
        """
        duplicates = []
        max_confidence = 0
        reasons = []

        # 1. 检查文件MD5哈希（最高优先级 - 100%准确）
        if image_path and os.path.exists(image_path):
            file_hash = self._calculate_file_hash(image_path)
            # 查询相同文件哈希的记录
            hash_matches = HistoricalMap.objects.filter(file_hash=file_hash)
            for map_obj in hash_matches:
                confidence = 1.0  # 100% 相同文件
                duplicates.append({
                    'id': map_obj.id,
                    'title': map_obj.title,
                    'reason': '文件完全相同（MD5哈希匹配）',
                    'confidence': confidence,
                    'match_type': 'file_hash'
                })
                max_confidence = confidence
                reasons.append('文件哈希相同')

        # 2. 检查源文件路径（扫描入库的记录）
        source_path = map_data.get('source_path', '')
        source_folder = map_data.get('source_folder', '')
        if source_path or source_folder:
            path_matches = HistoricalMap.objects.filter(
                Q(source_path=source_path) | Q(source_folder=source_folder)
            )
            for map_obj in path_matches:
                if not any(d['id'] == map_obj.id for d in duplicates):
                    confidence = 0.90  # 高置信度 - 同一源
                    duplicates.append({
                        'id': map_obj.id,
                        'title': map_obj.title,
                        'reason': '来自相同的原始源路径',
                        'confidence': confidence,
                        'match_type': 'source_path'
                    })
                    max_confidence = max(max_confidence, confidence)
                    reasons.append('相同源路径')

        # 3. 检查元数据组合（最宽松 - 仅作参考）
        # 只有当前两个方法都没检测到重复时，才检查元数据
        if not duplicates:
            title = map_data.get('title', '').strip()
            cartographer_name = map_data.get('cartographer', '')
            publication_year = map_data.get('publication_year')
            map_type = map_data.get('map_type', '')

            if title and cartographer_name:
                # 构建 Q 对象
                query = Q(title__icontains=title) & Q(cartographer__name=cartographer_name)

                if publication_year:
                    try:
                        from datetime import date
                        year = int(publication_year)
                        query &= Q(publication_date__year=year)
                    except:
                        pass

                if map_type:
                    query &= Q(map_type__name=map_type)

                metadata_matches = HistoricalMap.objects.filter(query)
                for map_obj in metadata_matches:
                    confidence = 0.50  # 低置信度 - 仅作参考
                    duplicates.append({
                        'id': map_obj.id,
                        'title': map_obj.title,
                        'reason': '元数据相似（需人工确认，可能是不同时期版本）',
                        'confidence': confidence,
                        'match_type': 'metadata'
                    })
                    max_confidence = max(max_confidence, confidence)
                    reasons.append('元数据相似')

        # 判定是否为重复
        # 文件哈希相同 = 100%重复（跳过）
        # 源路径相同 = 90%可能重复（跳过）
        # 仅元数据相似 = 50%可能重复（警告但不跳过）
        is_duplicate = max_confidence >= 0.80

        # 确定重复类型
        if is_duplicate:
            if max_confidence >= 1.0:
                duplicate_type = 'exact_file'  # 完全相同的文件
            elif max_confidence >= 0.90:
                duplicate_type = 'same_source'  # 相同来源
            else:
                duplicate_type = 'metadata_match'  # 元数据匹配

        return {
            'is_duplicate': is_duplicate,
            'confidence': max_confidence,
            'duplicate_type': duplicate_type,
            'existing_maps': duplicates,
            'reason': '; '.join(set(reasons)) if reasons else '未发现重复'
        }

    def _calculate_file_hash(self, file_path: str) -> str:
        """计算文件MD5哈希"""
        hash_md5 = hashlib.md5()
        with open(file_path, 'rb') as f:
            for chunk in iter(lambda: f.read(4096), b''):
                hash_md5.update(chunk)
        return hash_md5.hexdigest()

    def batch_check_duplicates(self, maps_data: List[dict]) -> Dict[str, dict]:
        """批量检测重复"""
        results = {}
        for map_data in maps_data:
            filename = map_data.get('filename', 'unknown')
            image_path = map_data.get('image_path', '')
            result = self.check_duplicates(map_data, image_path)
            results[filename] = result
        return results


def get_duplicate_action_suggestions(duplicate_result: dict) -> List[str]:
    """根据重复检测结果提供建议操作"""
    suggestions = []

    if not duplicate_result['is_duplicate']:
        return ['正常入库']

    dup_type = duplicate_result['duplicate_type']
    match_type = duplicate_result.get('existing_maps', [{}])[0].get('match_type', '') if duplicate_result.get('existing_maps') else ''

    if dup_type == 'exact_file' or match_type == 'file_hash':
        suggestions = [
            '跳过：文件完全相同，已存在于数据库中',
            '说明：这是完全相同的文件，无需重复入库'
        ]
    elif dup_type == 'same_source' or match_type == 'source_path':
        suggestions = [
            '跳过：来自相同的源路径，可能是重复扫描',
            '说明：建议确认是否为重复扫描'
        ]
    else:  # metadata_match
        suggestions = [
            '正常入库：仅元数据相似，可能是不同时期版本',
            '说明：同一地图的不同时期版本可以共存',
            '建议：在标题或描述中标注具体时期'
        ]

    return suggestions


def calculate_file_hash_info(image_path: str) -> dict:
    """
    计算文件的各种信息，用于调试和验证

    Returns:
        {
            'md5': str,
            'size_bytes': int,
            'size_mb': float,
            'exists': bool
        }
    """
    try:
        if not os.path.exists(image_path):
            return {'exists': False, 'error': '文件不存在'}

        # MD5
        md5_hash = hashlib.md5()
        file_size = 0

        with open(image_path, 'rb') as f:
            for chunk in iter(lambda: f.read(4096), b''):
                md5_hash.update(chunk)
                file_size += len(chunk)

        return {
            'exists': True,
            'md5': md5_hash.hexdigest(),
            'size_bytes': file_size,
            'size_mb': round(file_size / (1024 * 1024), 2)
        }
    except Exception as e:
        return {'exists': False, 'error': str(e)}
