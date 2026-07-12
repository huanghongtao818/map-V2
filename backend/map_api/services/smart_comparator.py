"""
智能比对服务 - 上传重复图片时保留更优数据

当上传的图片与已有记录（file_hash 相同）重复时，不再简单跳过，
而是将 AI 新识别结果与旧记录逐字段比对，保留更好的版本。

核心思路：
- AI 模型不断改进，重新识别可能获得更好的结果
- 但旧记录可能经过人工修正，也不应被轻易覆盖
- 通过评分机制，对每个字段独立判断哪个版本更优
- 平局时保留旧值（稳定优先）
"""
import re
from typing import Dict, List, Optional, Tuple


# 占位符值列表 - 这些值表示"没有真实数据"
PLACEHOLDERS = {
    'title': ['未识别标题', '未命名地图', '未知地图', '待识别', '地图', '图片', 'image', 'map'],
    'description': ['暂无描述', '待补充', '暂无简介', '无', ''],
    'keywords': ['待补充', '无', ''],
    'cartographer': ['未识别', '未明确标注', '未标注', '未知', '无', '不详', ''],
    'scale': ['未明确标注', '未标注', '未知', '无', '待测量', ''],
    'publisher': ['未识别', '未知', '无', ''],
    'coverage_area': ['未识别', '未知', '无', ''],
    'historical_period': ['未知', '待定', '不详', '其他', ''],
    'map_type': ['其他', '未知', '待分类', ''],
}

# 具体的地图类型（优先级高于通用类型）
SPECIFIC_MAP_TYPES = [
    '政区图', '城市图', '地形图', '水系图', '交通图', '军事图', '航海图', '舆图',
]

# 历史时期特异性模式（从高到低）
PERIOD_SPECIFICITY = [
    (r'[\d{2,4}]年', 3),            # 具体年份：1947年
    (r'[明清民国].*[年间世]', 3),     # 带年号：清光绪年间
    (r'[明清民国].*[\d]', 3),        # 朝代+数字：清1908年
    (r'民国时期', 2),                 # 民国时期
    (r'[明清]代', 1),                 # 仅朝代：清代
    (r'近代|古代|现代', 0.5),         # 宽泛时期
]


class SmartMapComparator:
    """地图数据智能比对器"""

    def __init__(self, confidence_threshold: float = 0.5, low_confidence_penalty: float = 0.7):
        """
        Args:
            confidence_threshold: 置信度阈值，低于此值的新结果会被惩罚
            low_confidence_penalty: 低置信度惩罚系数（0-1）
        """
        self.confidence_threshold = confidence_threshold
        self.low_confidence_penalty = low_confidence_penalty

    def compare_and_merge(
        self,
        existing_map,
        new_ai_data: dict,
        new_ai_confidence: float,
        new_ai_model: str,
    ) -> dict:
        """
        比对现有记录与新AI结果，生成合并计划。

        Args:
            existing_map: HistoricalMap 实例
            new_ai_data: AI识别结果字典
            new_ai_confidence: AI置信度
            new_ai_model: AI模型名称

        Returns:
            合并计划字典
        """
        # 提取旧数据
        old_data = extract_map_data(existing_map)

        # 计算低置信度惩罚
        penalty = 1.0
        if new_ai_confidence < self.confidence_threshold:
            penalty = self.low_confidence_penalty

        # 逐字段比较
        field_details = {}
        fields_updated = []
        fields_kept = []

        # 可比对的文本字段及其评分函数
        text_fields = {
            'title': self._score_title,
            'description': self._score_description,
            'keywords': self._score_keywords,
            'historical_period': self._score_period,
            'map_type': self._score_map_type,
            'cartographer': self._score_cartographer,
            'scale': self._score_text_field,
            'coverage_area': self._score_text_field,
            'publisher': self._score_text_field,
        }

        for field_name, score_fn in text_fields.items():
            old_val = old_data.get(field_name, '') or ''
            new_val = new_ai_data.get(field_name, '') or ''

            # 字符串化
            old_str = str(old_val).strip()
            new_str = str(new_val).strip()

            # 完全相同则跳过
            if old_str == new_str:
                fields_kept.append(field_name)
                continue

            old_score = score_fn(old_str)
            new_score = score_fn(new_str) * penalty

            if new_score > old_score:
                winner = 'new'
                fields_updated.append(field_name)
                reason = self._generate_reason(field_name, old_str, new_str, old_score, new_score, winner)
            else:
                winner = 'old'
                fields_kept.append(field_name)
                reason = self._generate_reason(field_name, old_str, new_str, old_score, new_score, winner)

            field_details[field_name] = {
                'winner': winner,
                'old_value': old_str,
                'new_value': new_str,
                'old_score': round(old_score, 3),
                'new_score': round(new_score, 3),
                'reason': reason,
            }

        # 处理 geographic_regions（取并集）
        old_regions = old_data.get('geographic_regions', []) or []
        new_regions = new_ai_data.get('geographic_regions', []) or []
        region_result = self._merge_regions(old_regions, new_regions)

        if region_result['changed']:
            fields_updated.append('geographic_regions')
            field_details['geographic_regions'] = {
                'winner': 'merge',
                'old_value': old_regions,
                'new_value': new_regions,
                'merged_value': region_result['merged'],
                'old_score': len(old_regions),
                'new_score': len(new_regions),
                'reason': region_result['reason'],
            }
        else:
            fields_kept.append('geographic_regions')

        # 总体判定
        overall_verdict = 'updated' if fields_updated else 'kept_original'

        return {
            'overall_verdict': overall_verdict,
            'fields_updated': fields_updated,
            'fields_kept': fields_kept,
            'field_details': field_details,
            'ai_confidence': new_ai_confidence,
            'ai_model': new_ai_model,
        }

    def apply_merge(self, existing_map, merge_plan: dict) -> int:
        """
        将合并计划应用到数据库记录，并创建 AIRecognitionHistory。

        Returns:
            AIRecognitionHistory 的 ID
        """
        from map_api.models import AIRecognitionHistory, HistoricalPeriod, MapType, Cartographer, MapLanguage, GeographicRegion
        from django.utils import timezone

        if merge_plan['overall_verdict'] != 'updated':
            return None

        # 先保存旧数据快照（用于历史记录）
        old_data = extract_map_data(existing_map)

        # 应用更新的字段
        field_details = merge_plan['field_details']
        new_ai_data = {}  # 用于历史记录

        for field_name in merge_plan['fields_updated']:
            detail = field_details[field_name]

            if field_name == 'geographic_regions':
                # 区域用并集结果
                merged_regions = detail['merged_value']
                existing_map.geographic_regions.set(
                    GeographicRegion.objects.get_or_create(name=r)[0]
                    for r in merged_regions
                )
                new_ai_data[field_name] = detail['new_value']
                continue

            winner = detail['winner']
            if winner != 'new':
                continue

            new_val = detail['new_value']

            if field_name == 'historical_period':
                period, _ = HistoricalPeriod.objects.get_or_create(name=new_val)
                existing_map.historical_period = period
            elif field_name == 'map_type':
                map_type, _ = MapType.objects.get_or_create(name=new_val)
                existing_map.map_type = map_type
            elif field_name == 'cartographer':
                if new_val:
                    cartographer, _ = Cartographer.objects.get_or_create(name=new_val)
                    existing_map.cartographer = cartographer
                else:
                    existing_map.cartographer = None
            else:
                # 简单文本字段
                setattr(existing_map, field_name, new_val)

            new_ai_data[field_name] = new_val

        # 更新 AI 元数据
        existing_map.ai_model_version = merge_plan['ai_model']
        existing_map.ai_last_check_at = timezone.now()
        existing_map.save()

        # 创建历史记录
        history = AIRecognitionHistory.objects.create(
            map_record=existing_map,
            ai_model=merge_plan['ai_model'],
            confidence=merge_plan['ai_confidence'],
            old_data=old_data,
            new_data=new_ai_data,
            diff_summary={
                'fields_updated': merge_plan['fields_updated'],
                'fields_kept': merge_plan['fields_kept'],
                'field_details': {
                    k: {'winner': v['winner'], 'reason': v['reason']}
                    for k, v in merge_plan['field_details'].items()
                },
            },
            trigger_source='upload_rerecognize',
            status='applied',
            applied_fields=merge_plan['fields_updated'],
            applied_at=timezone.now(),
        )

        return history.id

    # ============ 评分函数 ============

    def _score_title(self, value: str) -> float:
        """标题评分：占位符→0，短/通用→低，含地名具体→高"""
        if not value or self._is_placeholder(value, 'title'):
            return 0.0

        score = 0.3  # 有内容基础分

        # 长度加分（具体标题通常较长）
        length = len(value)
        if length >= 4:
            score += min(0.3, length / 20)
        elif length <= 2:
            score -= 0.1  # 太短的标题可能不好

        # 含有中文地名关键词加分
        if re.search(r'[一-鿿]{2,}(省|市|县|府|州|镇|区|图|志)', value):
            score += 0.3

        # 含有年份加分（更具体）
        if re.search(r'\d{2,4}年', value):
            score += 0.1

        return min(1.0, score)

    def _score_description(self, value: str) -> float:
        """描述评分：越长越详细分数越高"""
        if not value or self._is_placeholder(value, 'description'):
            return 0.0

        length = len(value)
        if length < 5:
            return 0.1
        elif length < 20:
            return 0.3
        elif length < 50:
            return 0.5
        elif length < 100:
            return 0.7
        elif length < 200:
            return 0.85
        else:
            return 1.0

    def _score_keywords(self, value: str) -> float:
        """关键词评分：数量越多越好"""
        if not value or self._is_placeholder(value, 'keywords'):
            return 0.0

        # 按逗号/中文逗号分隔
        keywords = re.split(r'[,，、]', value)
        keywords = [k.strip() for k in keywords if k.strip()]
        count = len(keywords)

        if count == 0:
            return 0.0
        elif count == 1:
            return 0.2
        elif count == 2:
            return 0.4
        elif count == 3:
            return 0.6
        elif count == 4:
            return 0.8
        else:
            return 1.0

    def _score_period(self, value: str) -> float:
        """历史时期评分：越具体越高"""
        if not value or self._is_placeholder(value, 'historical_period'):
            return 0.0

        for pattern, score in PERIOD_SPECIFICITY:
            if re.search(pattern, value):
                return score

        # 默认：有内容但不匹配任何模式
        return 0.5

    def _score_map_type(self, value: str) -> float:
        """地图类型评分：具体类型 > 通用类型"""
        if not value or self._is_placeholder(value, 'map_type'):
            return 0.0

        if value in SPECIFIC_MAP_TYPES:
            return 1.0
        else:
            return 0.3  # 通用类型（如"专题地图"）

    def _score_cartographer(self, value: str) -> float:
        """制图者评分：有真实姓名 > 占位符"""
        if not value or self._is_placeholder(value, 'cartographer'):
            return 0.0

        length = len(value)
        if length >= 3:
            return 1.0
        elif length >= 2:
            return 0.8
        else:
            return 0.5

    def _score_text_field(self, value: str) -> float:
        """通用文本字段评分：有内容 > 空/占位符"""
        if not value or self._is_placeholder(value, 'general'):
            return 0.0

        # 有内容就给分，内容越详细越高
        length = len(value)
        if length < 3:
            return 0.3
        elif length < 10:
            return 0.6
        else:
            return 1.0

    # ============ 辅助函数 ============

    def _is_placeholder(self, value: str, field_name: str) -> bool:
        """检测是否为占位符值"""
        if not value:
            return True

        val_lower = value.strip().lower()

        # 检查字段特定的占位符
        placeholders = PLACEHOLDERS.get(field_name, [])
        for ph in placeholders:
            if ph and val_lower == ph.lower():
                return True

        # 通用占位符检测
        general_placeholders = ['null', 'none', 'n/a', '-', '无', '未知', '待定']
        if val_lower in general_placeholders:
            return True

        return False

    def _merge_regions(self, old_regions: list, new_regions: list) -> dict:
        """合并地理区域（取并集）"""
        old_set = set(r for r in old_regions if r and not self._is_placeholder(r, 'general'))
        new_set = set(r for r in new_regions if r and not self._is_placeholder(r, 'general'))

        merged = old_set | new_set  # 并集
        changed = merged != old_set

        if changed:
            added = new_set - old_set
            reason = f'区域并集合并，新增: {", ".join(added)}' if added else '区域无变化'
        else:
            reason = '区域信息一致'

        return {
            'merged': sorted(list(merged)),
            'changed': changed,
            'reason': reason,
        }

    def _generate_reason(self, field_name: str, old_val: str, new_val: str,
                         old_score: float, new_score: float, winner: str) -> str:
        """生成人类可读的比对原因"""
        field_labels = {
            'title': '标题',
            'description': '描述',
            'keywords': '关键词',
            'historical_period': '历史时期',
            'map_type': '地图类型',
            'cartographer': '制图者',
            'scale': '比例尺',
            'coverage_area': '覆盖区域',
            'publisher': '出版者',
        }
        label = field_labels.get(field_name, field_name)

        old_is_ph = self._is_placeholder(old_val, field_name)
        new_is_ph = self._is_placeholder(new_val, field_name)

        if winner == 'new':
            if old_is_ph:
                return f'旧{label}为占位符，采用新值'
            elif field_name == 'description':
                return f'新{label}更详细({len(new_val)}字 vs {len(old_val)}字)'
            elif field_name == 'keywords':
                old_count = len([k for k in re.split(r'[,，、]', old_val) if k.strip()])
                new_count = len([k for k in re.split(r'[,，、]', new_val) if k.strip()])
                return f'新{label}更丰富({new_count}个 vs {old_count}个)'
            elif field_name == 'historical_period':
                return f'新{label}更具体'
            else:
                return f'新{label}质量更优'
        else:
            if new_is_ph:
                return f'新{label}为占位符，保留旧值'
            elif field_name == 'description':
                return f'旧{label}更详细({len(old_val)}字 vs {len(new_val)}字)'
            elif field_name == 'keywords':
                old_count = len([k for k in re.split(r'[,，、]', old_val) if k.strip()])
                new_count = len([k for k in re.split(r'[,，、]', new_val) if k.strip()])
                return f'旧{label}更丰富({old_count}个 vs {new_count}个)'
            else:
                return f'旧{label}质量更优，保留原值'


def extract_map_data(map_obj) -> dict:
    """从地图对象提取关键数据（供比对和历史记录使用）"""
    return {
        'title': map_obj.title or '',
        'subtitle': map_obj.subtitle or '',
        'description': map_obj.description or '',
        'keywords': map_obj.keywords or '',
        'historical_period': map_obj.historical_period.name if map_obj.historical_period else '',
        'map_type': map_obj.map_type.name if map_obj.map_type else '',
        'geographic_regions': list(map_obj.geographic_regions.values_list('name', flat=True)) if map_obj.geographic_regions.exists() else [],
        'cartographer': map_obj.cartographer.name if map_obj.cartographer else '',
        'language': map_obj.language.name if map_obj.language else '',
        'scale': map_obj.scale or '',
        'publisher': map_obj.publisher or '',
        'coverage_area': map_obj.coverage_area or '',
        'projection': map_obj.projection.name if map_obj.projection else '',
        'publication_date': str(map_obj.publication_date) if map_obj.publication_date else '',
        'version': map_obj.version or '',
        'related_events': map_obj.related_events or '',
        'cultural_context': map_obj.cultural_context or '',
        'color_mode': map_obj.color_mode or '',
    }


def calculate_data_diff(old_data: dict, new_data: dict) -> dict:
    """计算新旧数据的差异"""
    changed_fields = []
    diff_detail = {}

    comparable_fields = [
        'title', 'subtitle', 'description', 'keywords',
        'historical_period', 'map_type', 'geographic_regions',
        'cartographer', 'language', 'scale', 'publisher',
        'coverage_area', 'projection', 'publication_date',
        'version', 'related_events', 'cultural_context', 'color_mode',
    ]

    for field in comparable_fields:
        old_val = old_data.get(field)
        new_val = new_data.get(field)

        if isinstance(old_val, list) and isinstance(new_val, list):
            if set(old_val) != set(new_val):
                changed_fields.append(field)
                diff_detail[field] = {'old': old_val, 'new': new_val}
        elif str(old_val or '').strip() != str(new_val or '').strip():
            changed_fields.append(field)
            diff_detail[field] = {'old': old_val, 'new': new_val}

    return {
        'has_changes': len(changed_fields) > 0,
        'changed_fields': changed_fields,
        'detail': diff_detail,
    }
