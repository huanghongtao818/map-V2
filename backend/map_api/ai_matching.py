"""
AI识别结果与数据库分类的智能匹配引擎
"""

from difflib import SequenceMatcher
from typing import Optional, List, Dict, Any


class AIMatchingEngine:
    """AI识别结果与数据库分类的智能匹配引擎"""

    def __init__(self):
        """初始化，加载分类数据"""
        from .models import (
            HistoricalPeriod, GeographicRegion, MapType,
            MapTheme, Cartographer, MapLanguage
        )

        self.periods = list(HistoricalPeriod.objects.values('id', 'name'))
        self.regions = list(GeographicRegion.objects.values('id', 'name', 'parent_id'))
        self.types = list(MapType.objects.values('id', 'name'))
        self.themes = list(MapTheme.objects.values('id', 'name'))
        self.cartographers = list(Cartographer.objects.values('id', 'name'))
        self.languages = list(MapLanguage.objects.values('id', 'name', 'code'))

    def calculate_similarity(self, str1: str, str2: str) -> float:
        """计算两个字符串的相似度"""
        if not str1 or not str2:
            return 0.0
        return SequenceMatcher(None, str1.lower(), str2.lower()).ratio()

    def match_period(self, ai_result: str) -> Optional[Dict[str, Any]]:
        """
        匹配历史时期

        Args:
            ai_result: AI识别的历史时期字符串

        Returns:
            匹配结果字典，包含id, name, confidence, match_type
        """
        if not ai_result:
            return None

        # 时期映射表（处理各种表述方式）
        period_mapping = {
            '明': ['明代', '明朝', '明'],
            '清': ['清代', '清朝', '清'],
            '民国': ['民国', '中华民国'],
            '现代': ['现代', '当代', '新中国成立后'],
            '宋元': ['宋元', '宋代', '元代', '宋', '元'],
            '唐': ['唐代', '唐朝', '唐'],
        }

        # 标准化输入
        normalized = ai_result.strip()

        # 1. 直接匹配
        for period in self.periods:
            if period['name'] == normalized:
                return {
                    'id': period['id'],
                    'name': period['name'],
                    'confidence': 1.0,
                    'match_type': 'exact'
                }

        # 2. 映射匹配
        for standard_name, variants in period_mapping.items():
            if any(v in normalized for v in variants):
                for period in self.periods:
                    if standard_name in period['name']:
                        return {
                            'id': period['id'],
                            'name': period['name'],
                            'confidence': 0.95,
                            'match_type': 'mapping'
                        }

        # 3. 模糊匹配
        best_match = None
        best_score = 0

        for period in self.periods:
            score = self.calculate_similarity(normalized, period['name'])
            if score > best_score:
                best_score = score
                best_match = period

        if best_match and best_score > 0.6:
            return {
                'id': best_match['id'],
                'name': best_match['name'],
                'confidence': best_score,
                'match_type': 'fuzzy',
                'ai_suggestion': ai_result
            }

        # 4. 创建新分类建议
        return {
            'id': None,
            'name': ai_result,
            'confidence': 0.5,
            'match_type': 'new',
            'action': 'create_new'
        }

    def match_regions(self, ai_results: List[str]) -> List[Dict[str, Any]]:
        """
        匹配地理区域（多对多）

        Args:
            ai_results: AI识别的地理区域列表

        Returns:
            匹配结果列表
        """
        matched_regions = []

        for ai_region in ai_results:
            if not ai_region:
                continue

            normalized = ai_region.strip()

            # 1. 直接匹配
            found = False
            for region in self.regions:
                if region['name'] == normalized:
                    matched_regions.append({
                        'id': region['id'],
                        'name': region['name'],
                        'confidence': 1.0,
                        'match_type': 'exact'
                    })
                    found = True
                    break

            if found:
                continue

            # 2. 包含匹配（如"湖北"匹配"湖北省"）
            for region in self.regions:
                if normalized in region['name'] or region['name'] in normalized:
                    matched_regions.append({
                        'id': region['id'],
                        'name': region['name'],
                        'confidence': 0.9,
                        'match_type': 'contains',
                        'ai_suggestion': ai_region
                    })
                    found = True
                    break

            if found:
                continue

            # 3. 模糊匹配
            best_match = None
            best_score = 0

            for region in self.regions:
                score = self.calculate_similarity(normalized, region['name'])
                if score > best_score:
                    best_score = score
                    best_match = region

            if best_match and best_score > 0.5:
                matched_regions.append({
                    'id': best_match['id'],
                    'name': best_match['name'],
                    'confidence': best_score,
                    'match_type': 'fuzzy',
                    'ai_suggestion': ai_region
                })
            else:
                # 4. 建议创建新区域
                matched_regions.append({
                    'id': None,
                    'name': ai_region,
                    'confidence': 0.4,
                    'match_type': 'new',
                    'action': 'create_new'
                })

        return matched_regions

    def match_type(self, ai_result: str) -> Optional[Dict[str, Any]]:
        """
        匹配地图类型

        Args:
            ai_result: AI识别的地图类型

        Returns:
            匹配结果
        """
        if not ai_result:
            return None

        # 类型关键词映射
        type_keywords = {
            '行政区划图': ['政区', '行政区划', '省图', '府县图', '州县图'],
            '地形图': ['地形', '地势', '地貌', '高程', '等高线'],
            '水系图': ['水系', '河流', '湖泊', '水利', '堤防', '江图', '河图'],
            '交通图': ['交通', '道路', '铁路', '航运', '航线', '驿站'],
            '城市图': ['城市', '城图', '街道', '城市规划', '市政', '城区'],
            '军事地图': ['军事', '防务', '要塞', '兵要', '战区', '防区'],
            '历史地图': ['历史', '古迹', '遗址', '沿革'],
            '舆图': ['舆图', '全图', '总图', '一统图'],
            '建筑图': ['建筑', '会馆', '寺庙', '宫观', '园林'],
            '地图集': ['地图集', '图册', '图志'],
        }

        normalized = ai_result.strip()

        # 1. 直接匹配
        for map_type in self.types:
            if map_type['name'] == normalized:
                return {
                    'id': map_type['id'],
                    'name': map_type['name'],
                    'confidence': 1.0,
                    'match_type': 'exact'
                }

        # 2. 关键词匹配
        for type_name, keywords in type_keywords.items():
            if any(kw in normalized for kw in keywords):
                for map_type in self.types:
                    if type_name == map_type['name'] or type_name in map_type['name']:
                        return {
                            'id': map_type['id'],
                            'name': map_type['name'],
                            'confidence': 0.9,
                            'match_type': 'keyword'
                        }

        # 3. 模糊匹配
        best_match = None
        best_score = 0

        for map_type in self.types:
            score = self.calculate_similarity(normalized, map_type['name'])
            if score > best_score:
                best_score = score
                best_match = map_type

        if best_match and best_score > 0.6:
            return {
                'id': best_match['id'],
                'name': best_match['name'],
                'confidence': best_score,
                'match_type': 'fuzzy',
                'ai_suggestion': ai_result
            }

        # 4. 创建新分类建议
        return {
            'id': None,
            'name': ai_result,
            'confidence': 0.5,
            'match_type': 'new',
            'action': 'create_new'
        }

    def match_language(self, ai_result: str) -> Optional[Dict[str, Any]]:
        """
        匹配语言

        Args:
            ai_result: AI识别的语言

        Returns:
            匹配结果
        """
        if not ai_result:
            return None

        # 语言映射
        language_map = {
            '中文': ['中文', '汉语', 'Chinese', '中'],
            '英文': ['英文', '英语', 'English', '英'],
            '日文': ['日文', '日语', 'Japanese', '日'],
            '法文': ['法文', '法语', 'French', '法'],
            '德文': ['德文', '德语', 'German', '德'],
            '俄文': ['俄文', '俄语', 'Russian', '俄'],
            '拉丁文': ['拉丁文', '拉丁语', 'Latin'],
        }

        normalized = ai_result.strip().lower()

        # 1. 直接匹配
        for lang in self.languages:
            if lang['name'] == ai_result or lang.get('code', '').lower() == normalized:
                return {
                    'id': lang['id'],
                    'name': lang['name'],
                    'code': lang.get('code', ''),
                    'confidence': 1.0,
                    'match_type': 'exact'
                }

        # 2. 关键词匹配
        for lang_name, keywords in language_map.items():
            if any(kw.lower() in normalized for kw in keywords):
                for lang in self.languages:
                    if lang['name'] == lang_name:
                        return {
                            'id': lang['id'],
                            'name': lang['name'],
                            'code': lang.get('code', ''),
                            'confidence': 1.0,
                            'match_type': 'keyword'
                        }

        return None

    def match_cartographer(self, ai_result: str) -> Optional[Dict[str, Any]]:
        """
        匹配制图者

        Args:
            ai_result: AI识别的制图者

        Returns:
            匹配结果
        """
        if not ai_result or ai_result in ['未识别', '未知', '无', '']:
            return None

        normalized = ai_result.strip()

        # 1. 直接匹配
        for cartographer in self.cartographers:
            if cartographer['name'] == normalized:
                return {
                    'id': cartographer['id'],
                    'name': cartographer['name'],
                    'confidence': 1.0,
                    'match_type': 'exact'
                }

        # 2. 模糊匹配
        best_match = None
        best_score = 0

        for cartographer in self.cartographers:
            score = self.calculate_similarity(normalized, cartographer['name'])
            if score > best_score:
                best_score = score
                best_match = cartographer

        if best_match and best_score > 0.7:
            return {
                'id': best_match['id'],
                'name': best_match['name'],
                'confidence': best_score,
                'match_type': 'fuzzy',
                'ai_suggestion': ai_result
            }

        # 3. 创建新制图者建议
        return {
            'id': None,
            'name': ai_result,
            'confidence': 0.5,
            'match_type': 'new',
            'action': 'create_new'
        }

    def process_recognition_result(self, ai_result: Dict[str, Any]) -> Dict[str, Any]:
        """
        处理完整的AI识别结果，进行智能匹配

        Args:
            ai_result: AI识别结果字典

        Returns:
            包含匹配信息的完整结果
        """
        result = ai_result.copy()

        # 匹配各个分类字段
        result['matched_period'] = self.match_period(ai_result.get('historical_period'))
        result['matched_regions'] = self.match_regions(ai_result.get('geographic_regions', []))
        result['matched_type'] = self.match_type(ai_result.get('map_type'))
        result['matched_language'] = self.match_language(ai_result.get('language'))
        result['matched_cartographer'] = self.match_cartographer(ai_result.get('cartographer'))

        # 计算整体匹配质量
        matched_count = sum([
            1 if result['matched_period'] else 0,
            1 if result['matched_regions'] else 0,
            1 if result['matched_type'] else 0,
            1 if result['matched_language'] else 0,
        ])

        result['match_quality'] = {
            'matched_count': matched_count,
            'total_fields': 4,
            'percentage': (matched_count / 4) * 100,
            'needs_review': matched_count < 3 or ai_result.get('confidence', 0) < 0.7
        }

        return result


def validate_recognition_result(result: Dict[str, Any]) -> Dict[str, Any]:
    """
    验证AI识别结果

    Args:
        result: AI识别结果

    Returns:
        验证结果，包含是否有效、错误和警告信息
    """
    errors = []
    warnings = []

    # 必填字段检查
    if not result.get('title'):
        errors.append({
            'type': 'MISSING_TITLE',
            'message': '未能识别地图标题，请手动输入',
            'field': 'title',
            'severity': 'error'
        })

    # 置信度检查
    confidence = result.get('confidence', 0)
    if confidence < 0.5:
        warnings.append({
            'type': 'LOW_CONFIDENCE',
            'message': f'识别置信度较低 ({confidence:.0%})，建议人工审核',
            'severity': 'warning'
        })
    elif confidence < 0.7:
        warnings.append({
            'type': 'MEDIUM_CONFIDENCE',
            'message': f'识别置信度中等 ({confidence:.0%})，建议检查',
            'severity': 'info'
        })

    # 分类完整性检查
    if not result.get('historical_period'):
        warnings.append({
            'type': 'MISSING_PERIOD',
            'message': '未能识别历史时期，建议手动选择',
            'field': 'historical_period',
            'severity': 'warning'
        })

    if not result.get('geographic_regions'):
        warnings.append({
            'type': 'MISSING_REGIONS',
            'message': '未能识别地理区域，建议手动输入',
            'field': 'geographic_regions',
            'severity': 'warning'
        })

    if not result.get('map_type'):
        warnings.append({
            'type': 'MISSING_TYPE',
            'message': '未能识别地图类型，建议手动选择',
            'field': 'map_type',
            'severity': 'warning'
        })

    return {
        'is_valid': len(errors) == 0,
        'errors': errors,
        'warnings': warnings,
        'requires_manual_review': len(warnings) > 0 or confidence < 0.7
    }
