"""
地图批量导入工具
支持从Word文档信息或JSON格式批量导入地图数据
"""

import json
import re
from datetime import datetime
from typing import Dict, List, Any
from django.core.management.base import BaseCommand
from django.db import transaction
from map_api.models import (
    HistoricalMap, HistoricalPeriod, GeographicRegion, MapType,
    MapTheme, Cartographer, MapLanguage, ProjectionType, ScaleLevel
)


class MapDataImporter:
    """地图数据导入器"""

    def __init__(self):
        self.created_categories = {
            'periods': {},
            'regions': {},
            'types': {},
            'themes': {},
            'cartographers': {},
            'languages': {},
            'projections': {},
            'scales': {}
        }

    def parse_word_content(self, word_text: str) -> List[Dict[str, Any]]:
        """
        解析Word文档内容，提取地图信息
        word_text: 从Word文档复制的文本内容
        """
        maps_data = []

        # 按地图分割文本（假设每个地图信息之间有空行分隔）
        map_entries = re.split(r'\n\s*\n', word_text.strip())

        for entry in map_entries:
            if not entry.strip():
                continue

            map_data = self._parse_single_map_entry(entry)
            if map_data:
                maps_data.append(map_data)

        return maps_data

    def _parse_single_map_entry(self, entry: str) -> Dict[str, Any]:
        """解析单个地图条目"""
        lines = [line.strip() for line in entry.split('\n') if line.strip()]

        if not lines:
            return None

        # 尝试从第一行提取标题
        title = lines[0]

        # 初始化地图数据
        map_data = {
            'title': title,
            'subtitle': '',
            'description': '',
            'keywords': '',
            'historical_period': '',
            'geographic_regions': [],
            'map_type': '',
            'themes': [],
            'cartographer': '',
            'language': '',
            'projection': '',
            'scale_level': '',
            'publisher': '',
            'publication_date': None,
            'version': '',
            'copyright_info': '',
            'coverage_area': '',
            'coordinates': '',
            'scale': '',
            'related_events': '',
            'cultural_context': '',
            'file_format': 'JPG',
            'resolution': '未知',
            'file_size': '未知',
            'color_mode': 'color',
            'map_file': None,  # 后续手动添加
            'thumbnail': None
        }

        # 解析详细信息
        for line in lines[1:]:
            self._extract_field_info(line, map_data)

        # 智能补充缺失信息
        self._intelligent_completion(map_data, title)

        return map_data

    def _extract_field_info(self, line: str, map_data: Dict[str, Any]):
        """从文本行中提取字段信息"""
        # 尝试匹配各种字段模式

        # 年代匹配
        year_patterns = [
            r'(\d{4})年',
            r'(\d{4})',
            r'清(?:朝|代).*?(\d{4})',
            r'明(?:朝|代).*?(\d{4})',
            r'民国.*?(\d{4})'
        ]
        for pattern in year_patterns:
            match = re.search(pattern, line)
            if match:
                year = match.group(1)
                map_data['publication_date'] = f"{year}-01-01"
                # 设置历史时期
                if year >= '1644' and year <= '1911':
                    map_data['historical_period'] = '清代'
                elif year >= '1368' and year <= '1644':
                    map_data['historical_period'] = '明代'
                elif year >= '1912' and year <= '1949':
                    map_data['historical_period'] = '民国'
                break

        # 制图者匹配
        if any(keyword in line for keyword in ['绘', '制', '绘者', '制图者', '编绘', '编']):
            names = re.findall(r'([^\s，、；;]+)(?:绘|制|编)', line)
            if names:
                map_data['cartographer'] = names[0]

        # 地理区域匹配
        region_keywords = ['省', '府', '县', '州', '京', '镇', '山', '河', '湖', '海']
        regions = []
        for keyword in region_keywords:
            if keyword in line:
                # 提取包含关键词的地名
                matches = re.findall(r'([^，、；;\s]+?)(?:省|府|县|州|京|镇|山|河|湖|海)', line)
                regions.extend(matches)
        map_data['geographic_regions'] = regions

        # 地图类型匹配
        type_keywords = {
            '地形图': '地形图',
            '政区图': '行政区划图',
            '水系图': '水系图',
            '交通图': '交通图',
            '城市图': '城市图',
            '军事图': '军事地图',
            '历史图': '历史地图',
            '舆图': '舆图',
            '地图': '普通地图'
        }
        for keyword, map_type in type_keywords.items():
            if keyword in line:
                map_data['map_type'] = map_type
                break

        # 比例尺匹配
        scale_patterns = [
            r'1:(\d+)',
            r'比例\s*[:：]\s*(\d+)',
            r'(\d+)万分之?一'
        ]
        for pattern in scale_patterns:
            match = re.search(pattern, line)
            if match:
                scale = match.group(1)
                map_data['scale'] = f"1:{scale}"
                # 设置比例尺级别
                if len(scale) <= 5:
                    map_data['scale_level'] = '大比例尺'
                elif len(scale) <= 6:
                    map_data['scale_level'] = '中比例尺'
                else:
                    map_data['scale_level'] = '小比例尺'
                break

        # 语言识别
        if re.search(r'[汉字中文]', line):
            map_data['language'] = '中文'
        elif re.search(r'[a-zA-Z]', line):
            map_data['language'] = '英文'

        # 描述信息（如果没有明确字段，整行作为描述）
        if not any(keyword in line for keyword in ['年', '绘', '制', '比例', '省', '府', '图']):
            if not map_data['description']:
                map_data['description'] = line
            else:
                map_data['description'] += ' ' + line

    def _intelligent_completion(self, map_data: Dict[str, Any], title: str):
        """智能补充缺失信息"""

        # 根据标题补充信息
        if not map_data['geographic_regions']:
            # 从标题中提取地理信息
            region_patterns = [
                r'([^，、；;\s]+)(?:省|府|县|州|京)',
                r'([^，、；;\s]+)(?:山|河|湖|海)',
                r'([^，、；;\s]+)(?:城|镇)'
            ]
            for pattern in region_patterns:
                matches = re.findall(pattern, title)
                if matches:
                    map_data['geographic_regions'].extend(matches)

        # 生成关键词
        if not map_data['keywords']:
            keywords = []
            keywords.append(map_data['historical_period'])
            keywords.extend(map_data['geographic_regions'])
            keywords.append(map_data['map_type'])
            if map_data['cartographer']:
                keywords.append(map_data['cartographer'])
            map_data['keywords'] = '，'.join(filter(None, keywords))

        # 生成描述
        if not map_data['description']:
            desc_parts = []
            if map_data['historical_period']:
                desc_parts.append(f"{map_data['historical_period']}时期")
            if map_data['geographic_regions']:
                desc_parts.append(f"{map_data['geographic_regions'][0]}地区")
            if map_data['map_type']:
                desc_parts.append(map_data['map_type'])
            desc_parts.append(f"标题为《{title}》")
            map_data['description'] = '，'.join(desc_parts) + '。'

        # 设置默认值
        if not map_data['projection']:
            map_data['projection'] = '未知投影'

        if not map_data['publisher']:
            if map_data['cartographer']:
                map_data['publisher'] = map_data['cartographer']
            else:
                map_data['publisher'] = '未知'

        # 设置文件信息（占位符）
        map_data['file_format'] = 'JPG'
        map_data['resolution'] = '待测量'
        map_data['file_size'] = '待上传'

    def json_to_database(self, json_data: List[Dict[str, Any]]) -> List[int]:
        """将JSON数据批量插入数据库，返回创建的地图ID列表"""
        created_map_ids = []

        with transaction.atomic():
            for idx, map_data in enumerate(json_data):
                try:
                    # 创建或获取分类对象
                    period = self._get_or_create_period(map_data.get('historical_period'))
                    regions = self._get_or_create_regions(map_data.get('geographic_regions', []))
                    map_type = self._get_or_create_map_type(map_data.get('map_type'))
                    themes = self._get_or_create_themes(map_data.get('themes', []))
                    cartographer = self._get_or_create_cartographer(map_data.get('cartographer'))
                    language = self._get_or_create_language(map_data.get('language'))
                    projection = self._get_or_create_projection(map_data.get('projection'))
                    scale_level = self._get_or_create_scale_level(map_data.get('scale_level'))

                    # 创建地图对象（不直接写入 map_file，避免占位路径触发文件检查）
                    historical_map = HistoricalMap.objects.create(
                        title=map_data.get('title', f'地图_{idx+1}'),
                        subtitle=map_data.get('subtitle', ''),
                        description=map_data.get('description', ''),
                        keywords=map_data.get('keywords', ''),
                        historical_period=period,
                        map_type=map_type,
                        cartographer=cartographer,
                        language=language,
                        projection=projection,
                        scale_level=scale_level,
                        publisher=map_data.get('publisher', ''),
                        publication_date=self._parse_date(map_data.get('publication_date')),
                        version=map_data.get('version', ''),
                        copyright_info=map_data.get('copyright_info', ''),
                        coverage_area=map_data.get('coverage_area', ''),
                        coordinates=map_data.get('coordinates', ''),
                        scale=map_data.get('scale', ''),
                        related_events=map_data.get('related_events', ''),
                        cultural_context=map_data.get('cultural_context', ''),
                        file_format=map_data.get('file_format', 'JPG'),
                        resolution=map_data.get('resolution', '未知'),
                        file_size=map_data.get('file_size', '未知'),
                        color_mode=map_data.get('color_mode', 'color'),
                        thumbnail=map_data.get('thumbnail')
                    )

                    # 设置多对多关系
                    if regions:
                        historical_map.geographic_regions.set(regions)
                    if themes:
                        historical_map.themes.set(themes)

                    # 如提供了占位文件路径，仅设置 FileField 的 name，不读物理文件
                    map_file_path = map_data.get('map_file')
                    if map_file_path:
                        historical_map.map_file.name = map_file_path
                        historical_map.save(update_fields=['map_file'])

                    created_map_ids.append(historical_map.id)
                    print(f"✅ 成功创建地图: {historical_map.title} (ID: {historical_map.id})")

                except Exception as e:
                    print(f"❌ 创建地图失败 (第{idx+1}条): {str(e)}")
                    continue

        return created_map_ids

    def _get_or_create_period(self, name: str) -> HistoricalPeriod:
        """获取或创建历史时期"""
        if not name:
            return None

        if name in self.created_categories['periods']:
            return self.created_categories['periods'][name]

        period, created = HistoricalPeriod.objects.get_or_create(
            name=name,
            defaults={'description': f'{name}时期的地图', 'order': HistoricalPeriod.objects.count()}
        )
        self.created_categories['periods'][name] = period
        return period

    def _get_or_create_regions(self, names: List[str]) -> List[GeographicRegion]:
        """获取或创建地理区域"""
        regions = []
        for name in names:
            if not name:
                continue
            if name in self.created_categories['regions']:
                regions.append(self.created_categories['regions'][name])
            else:
                region, created = GeographicRegion.objects.get_or_create(
                    name=name,
                    defaults={'description': f'{name}地区', 'order': GeographicRegion.objects.count()}
                )
                self.created_categories['regions'][name] = region
                regions.append(region)
        return regions

    def _get_or_create_map_type(self, name: str) -> MapType:
        """获取或创建地图类型"""
        if not name:
            return None

        if name in self.created_categories['types']:
            return self.created_categories['types'][name]

        map_type, created = MapType.objects.get_or_create(
            name=name,
            defaults={'description': f'{name}类地图', 'order': MapType.objects.count()}
        )
        self.created_categories['types'][name] = map_type
        return map_type

    def _get_or_create_themes(self, names: List[str]) -> List[MapTheme]:
        """获取或创建地图主题"""
        themes = []
        for name in names:
            if not name:
                continue
            if name in self.created_categories['themes']:
                themes.append(self.created_categories['themes'][name])
            else:
                theme, created = MapTheme.objects.get_or_create(
                    name=name,
                    defaults={'description': f'{name}主题', 'order': MapTheme.objects.count()}
                )
                self.created_categories['themes'][name] = theme
                themes.append(theme)
        return themes

    def _get_or_create_cartographer(self, name: str) -> Cartographer:
        """获取或创建制图者"""
        if not name:
            return None

        if name in self.created_categories['cartographers']:
            return self.created_categories['cartographers'][name]

        cartographer, created = Cartographer.objects.get_or_create(
            name=name,
            defaults={'type': 'person', 'description': f'制图者：{name}'}
        )
        self.created_categories['cartographers'][name] = cartographer
        return cartographer

    def _get_or_create_language(self, name: str) -> MapLanguage:
        """获取或创建语言"""
        if not name:
            return None

        if name in self.created_categories['languages']:
            return self.created_categories['languages'][name]

        language, created = MapLanguage.objects.get_or_create(
            name=name,
            defaults={'code': self._get_language_code(name)}
        )
        self.created_categories['languages'][name] = language
        return language

    def _get_or_create_projection(self, name: str) -> ProjectionType:
        """获取或创建投影方式"""
        if not name:
            return None

        if name in self.created_categories['projections']:
            return self.created_categories['projections'][name]

        projection, created = ProjectionType.objects.get_or_create(
            name=name,
            defaults={'description': f'{name}投影方式'}
        )
        self.created_categories['projections'][name] = projection
        return projection

    def _get_or_create_scale_level(self, name: str) -> ScaleLevel:
        """获取或创建比例尺级别"""
        if not name:
            return None

        if name in self.created_categories['scales']:
            return self.created_categories['scales'][name]

        scale_level, created = ScaleLevel.objects.get_or_create(
            name=name,
            defaults={'description': f'{name}级别地图'}
        )
        self.created_categories['scales'][name] = scale_level
        return scale_level

    def _get_language_code(self, name: str) -> str:
        """获取语言代码"""
        language_codes = {
            '中文': 'zh',
            '英文': 'en',
            '日文': 'ja',
            '韩文': 'ko',
            '法文': 'fr',
            '德文': 'de',
            '俄文': 'ru'
        }
        return language_codes.get(name, 'unknown')

    def _parse_date(self, date_str: str):
        """解析日期字符串"""
        if not date_str:
            return None

        try:
            if isinstance(date_str, str) and len(date_str) == 10:
                return datetime.strptime(date_str, '%Y-%m-%d').date()
            return None
        except:
            return None


def create_sample_json():
    """创建示例JSON数据"""
    sample_data = [
        {
            "title": "大清万年一统地理全图",
            "subtitle": "清代全国舆图",
            "description": "清代康熙年间绘制的全国地图，展现了清朝鼎盛时期的疆域版图。",
            "keywords": "清代,全国地图,康熙,疆域,舆图",
            "historical_period": "清代",
            "geographic_regions": ["全国", "京城", "各省"],
            "map_type": "行政区划图",
            "themes": ["政治", "疆域"],
            "cartographer": "黄宗羲",
            "language": "中文",
            "projection": "未知投影",
            "scale_level": "小比例尺",
            "publisher": "黄宗羲",
            "publication_date": "1708-01-01",
            "version": "初版",
            "copyright_info": "公有领域",
            "coverage_area": "大清帝国全境",
            "coordinates": "东经73°-135°，北纬18°-54°",
            "scale": "1:3000000",
            "related_events": "康熙帝统一台湾，平定准噶尔",
            "cultural_context": "清代鼎盛时期，疆域辽阔，政治稳定",
            "file_format": "JPG",
            "resolution": "未知",
            "file_size": "待上传",
            "color_mode": "color"
        },
        {
            "title": "北京城图",
            "subtitle": "明清北京城市布局图",
            "description": "详细描绘明清时期北京城的城市布局，包括皇宫、街道、重要建筑等。",
            "keywords": "北京,明清,城市,皇宫,街道",
            "historical_period": "明代",
            "geographic_regions": ["北京", "京城"],
            "map_type": "城市图",
            "themes": ["城市", "建筑"],
            "cartographer": "徐霞客",
            "language": "中文",
            "projection": "未知投影",
            "scale_level": "大比例尺",
            "publisher": "徐霞客",
            "publication_date": "1630-01-01",
            "version": "手绘版",
            "copyright_info": "公有领域",
            "coverage_area": "北京城及其周边",
            "coordinates": "东经116.3°-116.5°，北纬39.8°-40.0°",
            "scale": "1:50000",
            "related_events": "明代北京城市建设和完善",
            "cultural_context": "明代政治文化中心，城市规划达到很高水平",
            "file_format": "JPG",
            "resolution": "未知",
            "file_size": "待上传",
            "color_mode": "color"
        }
    ]

    with open('sample_maps.json', 'w', encoding='utf-8') as f:
        json.dump(sample_data, f, ensure_ascii=False, indent=2)

    print("✅ 示例JSON文件已创建: sample_maps.json")


if __name__ == "__main__":
    # 创建示例数据
    create_sample_json()