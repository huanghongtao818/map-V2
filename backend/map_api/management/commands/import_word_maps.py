"""
Django管理命令：从Word文档批量导入地图数据
支持补全缺失字段，使用占位图片路径
使用方法：
python manage.py import_word_maps --word_file "胡存璐（1-110）.docx"
python manage.py import_word_maps --word_file "胡存璐（1-110）.docx" --start_number 1
"""
import json
import re
import os
from datetime import datetime
from typing import Dict, List, Any
from django.core.management.base import BaseCommand
from django.db import transaction
from django.core.files.base import ContentFile
from map_api.models import (
    HistoricalMap, HistoricalPeriod, GeographicRegion, MapType,
    MapTheme, Cartographer, MapLanguage, ProjectionType, ScaleLevel
)


class WordMapImporter:
    """从Word文档导入地图数据的增强版导入器"""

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
        self.map_counter = 0  # 用于生成图片文件名

    def parse_word_document(self, word_file_path: str, start_number: int = 1) -> List[Dict[str, Any]]:
        """
        解析Word文档，提取地图信息
        word_file_path: Word文档路径
        start_number: 图片文件名起始编号
        """
        try:
            from docx import Document
        except ImportError:
            raise ImportError("请先安装 python-docx: pip install python-docx")

        doc = Document(word_file_path)
        self.map_counter = start_number - 1

        # 提取所有文本
        full_text = '\n'.join([para.text for para in doc.paragraphs])
        
        # 按编号分割地图条目（1. 2. 3. 等格式）
        maps_data = []
        
        # 使用正则表达式分割：匹配 "数字. " 或 "数字、"
        pattern = r'(\d+)[\.、]\s*'
        entries = re.split(pattern, full_text)
        
        # 处理分割后的条目（entries中奇数为编号，偶数为内容）
        for i in range(1, len(entries), 2):
            if i + 1 < len(entries):
                map_number = int(entries[i])
                map_content = entries[i + 1].strip()
                
                if map_content:
                    map_data = self._parse_single_map_entry(map_content, map_number)
                    if map_data:
                        maps_data.append(map_data)
        
        # 如果正则分割失败，尝试按空行分割
        if not maps_data:
            entries = re.split(r'\n\s*\n', full_text.strip())
            for idx, entry in enumerate(entries):
                if entry.strip():
                    map_data = self._parse_single_map_entry(entry.strip(), idx + 1)
                    if map_data:
                        maps_data.append(map_data)

        return maps_data

    def _parse_single_map_entry(self, content: str, map_number: int) -> Dict[str, Any]:
        """解析单个地图条目"""
        lines = [line.strip() for line in content.split('\n') if line.strip()]
        
        if not lines:
            return None

        # 第一行通常是标题
        title = lines[0].strip()
        
        # 生成占位图片路径
        self.map_counter += 1
        image_filename = f"map{self.map_counter:03d}.jpg"
        map_file_path = f"maps/{image_filename}"
        thumbnail_path = f"thumbnails/{image_filename}"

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
            'language': '中文',  # 默认中文
            'projection': '未知投影',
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
            'resolution': '待测量',
            'file_size': '待上传',
            'color_mode': 'color',
            'map_file_path': map_file_path,  # 占位路径
            'thumbnail_path': thumbnail_path,  # 占位路径
            'source_number': map_number
        }

        # 解析所有行，提取信息
        description_lines = []
        for line in lines[1:]:
            extracted = self._extract_field_info(line, map_data)
            if not extracted:
                description_lines.append(line)
        
        # 合并描述信息
        if description_lines:
            map_data['description'] = ' '.join(description_lines)

        # 智能补全缺失信息
        self._intelligent_completion(map_data, title, content)

        return map_data

    def _extract_field_info(self, line: str, map_data: Dict[str, Any]) -> bool:
        """从文本行中提取字段信息，返回是否成功提取"""
        line_lower = line.lower()
        
        # 年代/日期匹配
        year_patterns = [
            r'(\d{4})\s*年',
            r'(\d{4})',
            r'(清|明|宋|元|唐|汉|秦)(?:朝|代).*?(\d{4})',
            r'民国.*?(\d{4})',
            r'(\d{1,2})世纪'
        ]
        for pattern in year_patterns:
            match = re.search(pattern, line)
            if match:
                if len(match.groups()) > 1:
                    dynasty = match.group(1)
                    year = match.group(2)
                    map_data['historical_period'] = self._map_dynasty_to_period(dynasty)
                else:
                    year = match.group(1)
                    if len(year) == 4:
                        map_data['publication_date'] = f"{year}-01-01"
                        map_data['historical_period'] = self._year_to_period(year)
                return True

        # 历史时期匹配（不包含年份）
        period_patterns = {
            '先秦': ['先秦', '春秋', '战国'],
            '秦汉': ['秦汉', '秦朝', '汉朝'],
            '魏晋南北朝': ['魏晋', '南北朝', '三国'],
            '隋唐': ['隋唐', '隋朝', '唐朝'],
            '五代十国': ['五代', '十国'],
            '宋': ['宋朝', '北宋', '南宋'],
            '元': ['元朝', '元代'],
            '明': ['明朝', '明代'],
            '清': ['清朝', '清代'],
            '民国': ['民国'],
            '现代': ['现代', '当代', '新中国']
        }
        for period, keywords in period_patterns.items():
            if any(kw in line for kw in keywords):
                map_data['historical_period'] = period
                return True

        # 制图者匹配
        if any(keyword in line for keyword in ['绘', '制', '绘者', '制图者', '编绘', '编', '作', '作者']):
            # 提取制图者姓名
            patterns = [
                r'([^\s，、；;:：]+?)(?:绘|制|编|作|者)',
                r'(?:绘|制|编|作者)[：:]\s*([^\s，、；;]+)',
                r'([A-Z][a-z]+\s+[A-Z][a-z]+)',  # 英文姓名
            ]
            for pattern in patterns:
                match = re.search(pattern, line)
                if match:
                    name = match.group(1).strip()
                    if name and len(name) < 50:  # 过滤过长的匹配
                        map_data['cartographer'] = name
                        return True

        # 地理区域匹配
        region_keywords = {
            '武汉': ['武汉', '汉口', '汉阳', '武昌'],
            '湖北': ['湖北', '鄂'],
            '北京': ['北京', '京师', '京城', '北平'],
            '上海': ['上海', '申城'],
            '广东': ['广东', '粤'],
            '四川': ['四川', '蜀'],
            '江苏': ['江苏', '苏'],
            '浙江': ['浙江', '浙'],
            '山东': ['山东', '鲁'],
            '河南': ['河南', '豫'],
            '湖南': ['湖南', '湘'],
            '安徽': ['安徽', '皖'],
            '江西': ['江西', '赣'],
            '福建': ['福建', '闽'],
            '广西': ['广西', '桂'],
            '云南': ['云南', '滇'],
            '贵州': ['贵州', '黔'],
            '陕西': ['陕西', '秦', '陕'],
            '甘肃': ['甘肃', '陇', '甘'],
            '新疆': ['新疆', '新'],
            '西藏': ['西藏', '藏'],
            '内蒙古': ['内蒙古', '蒙'],
            '宁夏': ['宁夏', '宁'],
            '青海': ['青海', '青'],
            '东北': ['东北', '东三省'],
            '华北': ['华北'],
            '华东': ['华东'],
            '华南': ['华南'],
            '华中': ['华中'],
            '西南': ['西南'],
            '西北': ['西北'],
            '长江': ['长江', '长江流域'],
            '黄河': ['黄河', '黄河流域'],
            '珠江': ['珠江', '珠江流域'],
            '全国': ['全国', '中国', '中华', '全境']
        }
        
        for region, keywords in region_keywords.items():
            if any(kw in line for kw in keywords):
                if region not in map_data['geographic_regions']:
                    map_data['geographic_regions'].append(region)
                return True

        # 地图类型匹配
        type_keywords = {
            '地形图': ['地形图', '地形'],
            '行政区划图': ['政区图', '行政区', '行政图', '区划图'],
            '水系图': ['水系图', '水系', '水网'],
            '交通图': ['交通图', '交通', '道路图', '路线图'],
            '城市图': ['城市图', '城图', '城市', '城'],
            '军事地图': ['军事图', '军图', '军事', '战略图'],
            '历史地图': ['历史图', '历史地图'],
            '舆图': ['舆图', '古地图'],
            '普通地图': ['地图'],
            '专题地图': ['专题图', '专题'],
            '航海图': ['航海图', '海图', '航线图'],
            '经济地图': ['经济图', '经济'],
            '人口地图': ['人口图', '人口'],
            '资源地图': ['资源图', '资源'],
            '气候地图': ['气候图', '气候'],
            '地质图': ['地质图', '地质']
        }
        
        for map_type, keywords in type_keywords.items():
            if any(kw in line for kw in keywords):
                map_data['map_type'] = map_type
                return True

        # 比例尺匹配
        scale_patterns = [
            r'1\s*[:：]\s*(\d+)',
            r'比例\s*[:：]\s*(\d+)',
            r'(\d+)\s*万分?之?一',
            r'(\d+)\s*百万分之?一',
            r'比例尺[:：]\s*1\s*[:：]\s*(\d+)'
        ]
        for pattern in scale_patterns:
            match = re.search(pattern, line)
            if match:
                scale_num = match.group(1)
                map_data['scale'] = f"1:{scale_num}"
                map_data['scale_level'] = self._calculate_scale_level(scale_num)
                return True

        # 语言识别
        if re.search(r'[汉字中文]', line):
            map_data['language'] = '中文'
            return True
        elif re.search(r'[a-zA-Z]{3,}', line):
            if 'english' in line_lower or 'eng' in line_lower:
                map_data['language'] = '英文'
            return True

        return False

    def _intelligent_completion(self, map_data: Dict[str, Any], title: str, content: str):
        """智能补全缺失信息"""
        
        # 从标题中提取地理信息
        if not map_data['geographic_regions']:
            region_keywords = {
                '武汉': ['武汉', '汉口', '汉阳', '武昌'],
                '北京': ['北京', '京师', '京城'],
                '上海': ['上海', '申'],
                '广东': ['广东', '粤'],
                '江苏': ['江苏', '苏'],
                '浙江': ['浙江', '浙'],
                '湖北': ['湖北', '鄂'],
                '四川': ['四川', '蜀'],
                '长江': ['长江'],
                '黄河': ['黄河'],
                '全国': ['全国', '中国', '中华']
            }
            
            for region, keywords in region_keywords.items():
                if any(kw in title for kw in keywords):
                    map_data['geographic_regions'].append(region)
                    break

        # 从标题中提取地图类型
        if not map_data['map_type']:
            type_keywords = {
                '城市图': ['城图', '城市'],
                '交通图': ['交通', '道路'],
                '地形图': ['地形'],
                '水系图': ['水系', '水'],
                '行政区划图': ['政区', '区划'],
                '历史地图': ['历史']
            }
            
            for map_type, keywords in type_keywords.items():
                if any(kw in title for kw in keywords):
                    map_data['map_type'] = map_type
                    break
            
            if not map_data['map_type']:
                map_data['map_type'] = '专题地图'

        # 补全描述
        if not map_data['description']:
            desc_parts = []
            if map_data['historical_period']:
                desc_parts.append(f"{map_data['historical_period']}时期")
            if map_data['geographic_regions']:
                desc_parts.append(f"{'、'.join(map_data['geographic_regions'])}地区")
            desc_parts.append(f"标题为《{title}》的地图")
            map_data['description'] = '，'.join(desc_parts) + '。'

        # 生成关键词
        if not map_data['keywords']:
            keywords = []
            if map_data['historical_period']:
                keywords.append(map_data['historical_period'])
            keywords.extend(map_data['geographic_regions'])
            if map_data['map_type']:
                keywords.append(map_data['map_type'])
            if map_data['cartographer']:
                keywords.append(map_data['cartographer'])
            keywords.append(title)
            map_data['keywords'] = '，'.join(filter(None, keywords))

        # 设置默认值
        if not map_data['historical_period']:
            map_data['historical_period'] = '其他'
        
        if not map_data['geographic_regions']:
            map_data['geographic_regions'] = ['全国']
        
        if not map_data['projection']:
            map_data['projection'] = '未知投影'
        
        if not map_data['scale_level']:
            map_data['scale_level'] = '未知级别'
        
        if not map_data['publisher']:
            if map_data['cartographer']:
                map_data['publisher'] = map_data['cartographer']
            else:
                map_data['publisher'] = '未知'

        # 设置覆盖区域
        if not map_data['coverage_area'] and map_data['geographic_regions']:
            map_data['coverage_area'] = '、'.join(map_data['geographic_regions'])

    def _map_dynasty_to_period(self, dynasty: str) -> str:
        """将朝代名称映射到历史时期"""
        mapping = {
            '秦': '秦汉',
            '汉': '秦汉',
            '魏晋': '魏晋南北朝',
            '南北朝': '魏晋南北朝',
            '三国': '魏晋南北朝',
            '隋': '隋唐',
            '唐': '隋唐',
            '宋': '宋',
            '元': '元',
            '明': '明',
            '清': '清'
        }
        return mapping.get(dynasty, '其他')

    def _year_to_period(self, year: str) -> str:
        """根据年份确定历史时期"""
        year_int = int(year)
        if year_int < 221:
            return '先秦'
        elif 221 <= year_int <= 220:
            return '秦汉'
        elif 220 <= year_int <= 589:
            return '魏晋南北朝'
        elif 581 <= year_int <= 907:
            return '隋唐'
        elif 907 <= year_int <= 979:
            return '五代十国'
        elif 960 <= year_int <= 1279:
            return '宋'
        elif 1271 <= year_int <= 1368:
            return '元'
        elif 1368 <= year_int <= 1644:
            return '明'
        elif 1644 <= year_int <= 1911:
            return '清'
        elif 1912 <= year_int <= 1949:
            return '民国'
        else:
            return '现代'

    def _calculate_scale_level(self, scale_num_str: str) -> str:
        """根据比例尺数值计算比例尺级别"""
        try:
            scale_num = int(scale_num_str)
            if scale_num <= 10000:
                return '大比例尺'
            elif scale_num <= 1000000:
                return '中比例尺'
            else:
                return '小比例尺'
        except:
            return '未知级别'

    def import_to_database(self, maps_data: List[Dict[str, Any]]) -> List[int]:
        """将地图数据批量插入数据库"""
        created_map_ids = []

        with transaction.atomic():
            for idx, map_data in enumerate(maps_data):
                try:
                    # 创建或获取分类对象
                    period = self._get_or_create_period(map_data.get('historical_period', '其他'))
                    regions = self._get_or_create_regions(map_data.get('geographic_regions', []))
                    map_type = self._get_or_create_map_type(map_data.get('map_type', '专题地图'))
                    themes = self._get_or_create_themes(map_data.get('themes', []))
                    cartographer = self._get_or_create_cartographer(map_data.get('cartographer'))
                    language = self._get_or_create_language(map_data.get('language', '中文'))
                    projection = self._get_or_create_projection(map_data.get('projection', '未知投影'))
                    scale_level = self._get_or_create_scale_level(map_data.get('scale_level', '未知级别'))

                    # 创建地图对象
                    # 注意：map_file字段在创建时可以为空，后续再上传真实文件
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
                        resolution=map_data.get('resolution', '待测量'),
                        file_size=map_data.get('file_size', '待上传'),
                        color_mode=map_data.get('color_mode', 'color')
                    )

                    # 设置多对多关系
                    if regions:
                        historical_map.geographic_regions.set(regions)
                    if themes:
                        historical_map.themes.set(themes)

                    # 注意：map_file字段暂时留空，后续可以通过管理界面或脚本批量上传
                    # 文件路径信息已保存在map_data['map_file_path']中，可用于后续匹配上传

                    created_map_ids.append(historical_map.id)
                    print(f"✅ 成功创建地图: {historical_map.title} (ID: {historical_map.id}, 占位文件: {map_data.get('map_file_path', '待上传')})")

                except Exception as e:
                    print(f"❌ 创建地图失败 (第{idx+1}条 - {map_data.get('title', '未知')}): {str(e)}")
                    import traceback
                    traceback.print_exc()
                    continue

        return created_map_ids

    def _get_or_create_period(self, name: str):
        """获取或创建历史时期"""
        if not name:
            return None

        if name in self.created_categories['periods']:
            return self.created_categories['periods'][name]

        # 尝试从现有数据中查找匹配的时期
        period = HistoricalPeriod.objects.filter(name__icontains=name).first()
        if not period:
            period, created = HistoricalPeriod.objects.get_or_create(
                name=name,
                defaults={'description': f'{name}时期的地图', 'order': HistoricalPeriod.objects.count() + 1}
            )
        self.created_categories['periods'][name] = period
        return period

    def _get_or_create_regions(self, names: List[str]):
        """获取或创建地理区域"""
        regions = []
        for name in names:
            if not name:
                continue
            if name in self.created_categories['regions']:
                regions.append(self.created_categories['regions'][name])
            else:
                region = GeographicRegion.objects.filter(name__icontains=name).first()
                if not region:
                    region, created = GeographicRegion.objects.get_or_create(
                        name=name,
                        defaults={'description': f'{name}地区', 'order': GeographicRegion.objects.count() + 1}
                    )
                self.created_categories['regions'][name] = region
                regions.append(region)
        return regions

    def _get_or_create_map_type(self, name: str):
        """获取或创建地图类型"""
        if not name:
            return None

        if name in self.created_categories['types']:
            return self.created_categories['types'][name]

        map_type = MapType.objects.filter(name__icontains=name).first()
        if not map_type:
            map_type, created = MapType.objects.get_or_create(
                name=name,
                defaults={'description': f'{name}类地图', 'order': MapType.objects.count() + 1}
            )
        self.created_categories['types'][name] = map_type
        return map_type

    def _get_or_create_themes(self, names: List[str]):
        """获取或创建地图主题"""
        themes = []
        for name in names:
            if not name:
                continue
            if name in self.created_categories['themes']:
                themes.append(self.created_categories['themes'][name])
            else:
                theme = MapTheme.objects.filter(name__icontains=name).first()
                if not theme:
                    theme, created = MapTheme.objects.get_or_create(
                        name=name,
                        defaults={'description': f'{name}主题', 'order': MapTheme.objects.count() + 1}
                    )
                self.created_categories['themes'][name] = theme
                themes.append(theme)
        return themes

    def _get_or_create_cartographer(self, name: str):
        """获取或创建制图者"""
        if not name:
            return None

        if name in self.created_categories['cartographers']:
            return self.created_categories['cartographers'][name]

        cartographer = Cartographer.objects.filter(name__icontains=name).first()
        if not cartographer:
            cartographer, created = Cartographer.objects.get_or_create(
                name=name,
                defaults={'type': 'person', 'description': f'制图者：{name}'}
            )
        self.created_categories['cartographers'][name] = cartographer
        return cartographer

    def _get_or_create_language(self, name: str):
        """获取或创建语言"""
        if not name:
            return None

        if name in self.created_categories['languages']:
            return self.created_categories['languages'][name]

        language = MapLanguage.objects.filter(name__icontains=name).first()
        if not language:
            language_code = self._get_language_code(name)
            language, created = MapLanguage.objects.get_or_create(
                name=name,
                defaults={'code': language_code}
            )
        self.created_categories['languages'][name] = language
        return language

    def _get_or_create_projection(self, name: str):
        """获取或创建投影方式"""
        if not name:
            return None

        if name in self.created_categories['projections']:
            return self.created_categories['projections'][name]

        projection = ProjectionType.objects.filter(name__icontains=name).first()
        if not projection:
            projection, created = ProjectionType.objects.get_or_create(
                name=name,
                defaults={'description': f'{name}投影方式'}
            )
        self.created_categories['projections'][name] = projection
        return projection

    def _get_or_create_scale_level(self, name: str):
        """获取或创建比例尺级别"""
        if not name:
            return None

        if name in self.created_categories['scales']:
            return self.created_categories['scales'][name]

        scale_level = ScaleLevel.objects.filter(name__icontains=name).first()
        if not scale_level:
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
            '俄文': 'ru',
            '西班牙文': 'es',
            '葡萄牙文': 'pt',
            '意大利文': 'it',
            '阿拉伯文': 'ar',
            '拉丁文': 'la'
        }
        return language_codes.get(name, 'zh')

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


class Command(BaseCommand):
    help = '从Word文档批量导入地图数据'

    def add_arguments(self, parser):
        parser.add_argument(
            '--word_file',
            type=str,
            help='Word文档路径',
            required=True
        )
        parser.add_argument(
            '--start_number',
            type=int,
            help='图片文件名起始编号（默认1）',
            default=1
        )
        parser.add_argument(
            '--preview',
            action='store_true',
            help='仅预览，不导入数据库'
        )
        parser.add_argument(
            '--output_json',
            type=str,
            help='将解析结果输出到JSON文件'
        )

    def handle(self, *args, **options):
        word_file = options['word_file']
        start_number = options['start_number']
        preview = options['preview']
        output_json = options.get('output_json')

        if not os.path.exists(word_file):
            self.stdout.write(self.style.ERROR(f'文件不存在: {word_file}'))
            return

        self.stdout.write(f'正在解析Word文档: {word_file}')
        
        importer = WordMapImporter()
        
        try:
            maps_data = importer.parse_word_document(word_file, start_number)
            self.stdout.write(self.style.SUCCESS(f'成功解析 {len(maps_data)} 个地图'))
            
            # 如果指定了输出JSON，保存解析结果
            if output_json:
                with open(output_json, 'w', encoding='utf-8') as f:
                    json.dump(maps_data, f, ensure_ascii=False, indent=2)
                self.stdout.write(self.style.SUCCESS(f'解析结果已保存到: {output_json}'))
            
            # 预览模式
            if preview:
                self.stdout.write('\n=== 预览前5个地图 ===')
                for i, map_data in enumerate(maps_data[:5]):
                    self.stdout.write(f'\n{i+1}. {map_data["title"]}')
                    self.stdout.write(f'   历史时期: {map_data.get("historical_period", "未知")}')
                    self.stdout.write(f'   地理区域: {", ".join(map_data.get("geographic_regions", []))}')
                    self.stdout.write(f'   地图类型: {map_data.get("map_type", "未知")}')
                    self.stdout.write(f'   图片路径: {map_data.get("map_file_path", "未知")}')
                return
            
            # 导入数据库
            self.stdout.write('\n开始导入数据库...')
            created_ids = importer.import_to_database(maps_data)
            
            self.stdout.write(
                self.style.SUCCESS(
                    f'\n✅ 导入完成！成功创建 {len(created_ids)} 个地图记录'
                )
            )
            if created_ids:
                self.stdout.write(f'创建的地图ID范围: {min(created_ids)} - {max(created_ids)}')
                
        except Exception as e:
            self.stdout.write(self.style.ERROR(f'❌ 导入失败: {str(e)}'))
            import traceback
            traceback.print_exc()
            raise

