"""
批量地图数据处理器
专门用于处理大量地图数据（如1-110个地图）
"""

import json
import re
from typing import Dict, List, Any, Tuple
from collections import defaultdict, Counter

class BatchMapProcessor:
    """批量地图数据处理器"""

    def __init__(self):
        self.processed_maps = []
        self.statistics = {
            'total_count': 0,
            'identified_periods': Counter(),
            'identified_regions': Counter(),
            'identified_types': Counter(),
            'identified_cartographers': Counter(),
            'identified_scales': Counter(),
            'decade_distribution': Counter()
        }

    def process_word_document(self, word_text: str) -> List[Dict[str, Any]]:
        """
        处理包含1-110个地图的Word文档
        自动识别编号分割不同的地图条目
        """
        # 清理文本，移除多余空白
        cleaned_text = re.sub(r'\s+', ' ', word_text.strip())

        # 尝试多种分割方式
        maps_data = []

        # 方法1: 按数字编号分割
        number_pattern = r'(?:^|\n)\s*(\d+)\s*[\.、]\s*'
        if re.search(number_pattern, cleaned_text):
            maps_data = self._split_by_number(cleaned_text, number_pattern)

        # 方法2: 按空行分割（如果编号识别失败）
        elif '\n\n' in cleaned_text:
            maps_data = self._split_by_blank_lines(cleaned_text)

        # 方法3: 按多个连续换行分割
        else:
            maps_data = self._split_by_multiple_newlines(cleaned_text)

        # 后处理每个地图条目
        processed_maps = []
        for idx, map_data in enumerate(maps_data):
            if map_data.strip():
                try:
                    processed_map = self._process_single_map(map_data.strip(), idx + 1)
                    if processed_map:
                        processed_maps.append(processed_map)
                        self._update_statistics(processed_map)
                except Exception as e:
                    print(f"处理第{idx+1}个地图时出错: {str(e)}")
                    continue

        self.processed_maps = processed_maps
        self.statistics['total_count'] = len(processed_maps)

        return processed_maps

    def _split_by_number(self, text: str, pattern: str) -> List[str]:
        """按数字编号分割地图条目"""
        parts = re.split(pattern, text)
        # 过滤掉空字符串和编号本身
        maps = []
        for i in range(1, len(parts), 2):
            if i + 1 < len(parts):
                # parts[i]是编号，parts[i+1]是内容
                map_content = f"{parts[i]}. {parts[i+1]}"
                maps.append(map_content)
        return maps

    def _split_by_blank_lines(self, text: str) -> List[str]:
        """按空行分割地图条目"""
        maps = re.split(r'\n\s*\n', text)
        return [map_text.strip() for map_text in maps if map_text.strip()]

    def _split_by_multiple_newlines(self, text: str) -> List[str]:
        """按多个换行符分割地图条目"""
        maps = re.split(r'\n{2,}', text)
        return [map_text.strip() for map_text in maps if map_text.strip()]

    def _process_single_map(self, map_text: str, map_number: int) -> Dict[str, Any]:
        """处理单个地图条目"""
        lines = [line.strip() for line in map_text.split('\n') if line.strip()]

        if not lines:
            return None

        # 第一行通常是标题（去除编号）
        title = self._extract_title(lines[0])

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
            'file_size': '待上传',
            'color_mode': 'color',
            'source_number': map_number,  # 保存原始编号
            'raw_text': map_text  # 保存原始文本
        }

        # 解析详细信息
        for line in lines[1:]:
            self._extract_detailed_info(line, map_data)

        # 智能补充和标准化
        self._intelligent_completion(map_data, title)
        self._standardize_data(map_data)

        return map_data

    def _extract_title(self, first_line: str) -> str:
        """从第一行提取标题，去除编号"""
        # 移除开头的编号（如 "1."、"1、" 等）
        title = re.sub(r'^\d+\s*[\.、]\s*', '', first_line)
        # 移除其他可能的编号格式
        title = re.sub(r'^\d+\s*[-—]\s*', '', title)
        return title.strip()

    def _extract_detailed_info(self, line: str, map_data: Dict[str, Any]):
        """提取详细信息"""
        line = line.strip()
        if not line:
            return

        # 年代识别（更全面的模式）
        year_patterns = [
            (r'(\d{4})年', lambda m: (m.group(1), m.group(1))),
            (r'(\d{4})', lambda m: (m.group(1), m.group(1))),
            (r'(清|清朝|清代).*?(\d{4})', lambda m: (m.group(2), '清')),
            (r'(明|明朝|明代).*?(\d{4})', lambda m: (m.group(2), '明')),
            (r'(民国).*?(\d{4})', lambda m: (m.group(2), '民国')),
            (r'(\d{4})\s*年?代', lambda m: (m.group(1), self._get_dynasty_from_year(m.group(1)))),
            (r'(康雍乾|康熙|雍正|乾隆|嘉庆|道光|咸丰|同治|光绪|宣统)',
             lambda m: (self._get_kangxi_years(m.group(1)), m.group(1)))
        ]

        for pattern, processor in year_patterns:
            match = re.search(pattern, line)
            if match:
                year, dynasty = processor(match)
                map_data['publication_date'] = f"{year}-01-01"
                map_data['historical_period'] = dynasty
                break

        # 制图者识别
        cartographer_patterns = [
            r'(?:绘|制|绘者|制图者|编绘|编纂|作者|制作人)\s*[：:]\s*([^\s，、；;]+)',
            r'([^\s，、；;]+)(?:绘|制|编绘|编纂)',
            r'制图人[：:]\s*([^\s，、；;]+)',
            r'绘制者[：:]\s*([^\s，、；;]+)'
        ]

        for pattern in cartographer_patterns:
            match = re.search(pattern, line)
            if match:
                map_data['cartographer'] = match.group(1)
                break

        # 地理区域识别
        region_keywords = [
            '省', '府', '县', '州', '厅', '京', '镇', '山', '河', '湖', '海',
            '江', '川', '关', '城', '地区', '区域', '地带', '流域', '平原', '高原'
        ]

        for keyword in region_keywords:
            if keyword in line:
                # 提取包含关键词的地名
                pattern = f'([^，、；;\s{{1,3}}]+?)(?:{keyword})'
                matches = re.findall(pattern, line)
                for match in matches:
                    if len(match) >= 2 and match not in map_data['geographic_regions']:
                        map_data['geographic_regions'].append(match)

        # 地图类型识别
        type_mapping = {
            '地形图': '地形图',
            '政区图': '行政区划图',
            '行政区划': '行政区划图',
            '水系图': '水系图',
            '水利图': '水系图',
            '河流图': '水系图',
            '交通图': '交通图',
            '道路图': '交通图',
            '城市图': '城市图',
            '城镇图': '城市图',
            '都城图': '城市图',
            '军事图': '军事地图',
            '战图': '军事地图',
            '军图': '军事地图',
            '历史图': '历史地图',
            '古地图': '历史地图',
            '舆图': '舆图',
            '地图': '普通地图',
            '全图': '普通地图',
            '总图': '普通地图'
        }

        for keyword, map_type in type_mapping.items():
            if keyword in line:
                map_data['map_type'] = map_type
                break

        # 比例尺识别
        scale_patterns = [
            (r'1\s*[:：]\s*(\d+)', lambda m: f"1:{m.group(1)}"),
            (r'比例\s*[:：]\s*(\d+)', lambda m: f"1:{m.group(1)}"),
            (r'(\d+)\s*万分之?一', lambda m: f"1:{int(m.group(1))*10000}"),
            (r'(\d+)\s*千分之?一', lambda m: f"1:{int(m.group(1))*1000}"),
            (r'(\d+)\s*百分之一', lambda m: f"1:{int(m.group(1))*100}")
        ]

        for pattern, processor in scale_patterns:
            match = re.search(pattern, line)
            if match:
                map_data['scale'] = processor(match)
                # 设置比例尺级别
                scale_num = int(re.findall(r'\d+', map_data['scale'])[0])
                if scale_num <= 50000:
                    map_data['scale_level'] = '大比例尺'
                elif scale_num <= 1000000:
                    map_data['scale_level'] = '中比例尺'
                else:
                    map_data['scale_level'] = '小比例尺'
                break

        # 语言识别
        if re.search(r'[汉汉字中文]', line):
            map_data['language'] = '中文'
        elif re.search(r'[a-zA-Z]', line):
            map_data['language'] = '英文'

        # 如果是描述性内容且没有明确的标识字段，添加到描述
        if not any(keyword in line for keyword in [
            '年', '绘', '制', '比例', '省', '府', '县', '州', '图', '类型', '区域'
        ]) and len(line) > 10:
            if not map_data['description']:
                map_data['description'] = line
            else:
                map_data['description'] += ' ' + line

    def _get_dynasty_from_year(self, year: str) -> str:
        """根据年份判断朝代"""
        year_int = int(year)
        if year_int >= 1644 and year_int <= 1911:
            return '清'
        elif year_int >= 1368 and year_int <= 1644:
            return '明'
        elif year_int >= 1271 and year_int <= 1368:
            return '元'
        elif year_int >= 960 and year_int <= 1279:
            return '宋'
        elif year_int >= 1912 and year_int <= 1949:
            return '民国'
        elif year_int >= 1949:
            return '现代'
        else:
            return '其他'

    def _get_kangxi_years(self, emperor: str) -> str:
        """获取清代皇帝年份"""
        emperor_years = {
            '康熙': '1661',
            '雍正': '1723',
            '乾隆': '1736',
            '嘉庆': '1796',
            '道光': '1821',
            '咸丰': '1851',
            '同治': '1862',
            '光绪': '1875',
            '宣统': '1909',
            '康雍乾': '1661'  # 取康熙开始年份
        }
        return emperor_years.get(emperor, '1700')

    def _intelligent_completion(self, map_data: Dict[str, Any], title: str):
        """智能补充缺失信息"""
        # 从标题提取地理信息
        if not map_data['geographic_regions']:
            region_patterns = [
                r'([^，、；;\s]+?)(?:省|府|县|州|京|镇)',
                r'([^，、；;\s]+?)(?:山|河|湖|海|江|川)',
                r'([^，、；;\s]+?)(?:城|关|地区)',
                r'(北京|上海|天津|重庆|江苏|浙江|安徽|福建|江西|山东|河北|山西|河南|湖北|湖南|广东|广西|海南|四川|贵州|云南|陕西|甘肃|青海|宁夏|新疆|辽宁|吉林|黑龙江|内蒙古|西藏|广西)'
            ]

            for pattern in region_patterns:
                matches = re.findall(pattern, title)
                for match in matches:
                    if match not in map_data['geographic_regions']:
                        map_data['geographic_regions'].append(match)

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
            # 从标题提取关键词
            title_keywords = re.findall(r'([^，、；:\s]+)', title)
            keywords.extend([kw for kw in title_keywords if len(kw) > 1])
            map_data['keywords'] = '，'.join(filter(None, keywords))[:500]  # 限制长度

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

        # 设置文件信息
        map_data['file_format'] = 'JPG'
        map_data['resolution'] = '待测量'
        map_data['file_size'] = '待上传'

    def _standardize_data(self, map_data: Dict[str, Any]):
        """标准化数据格式"""
        # 标准化地理区域
        if map_data['geographic_regions']:
            # 去重并过滤无效数据
            map_data['geographic_regions'] = list(set([
                region for region in map_data['geographic_regions']
                if region and len(region.strip()) > 0
            ]))

        # 标准化历史时期
        if map_data['historical_period']:
            period_mapping = {
                '清朝': '清',
                '明朝': '明',
                '元朝': '元',
                '宋朝': '宋',
                '民国时期': '民国'
            }
            map_data['historical_period'] = period_mapping.get(
                map_data['historical_period'],
                map_data['historical_period']
            )

        # 限制字段长度
        if map_data['title'] and len(map_data['title']) > 200:
            map_data['title'] = map_data['title'][:200]

        if map_data['subtitle'] and len(map_data['subtitle']) > 200:
            map_data['subtitle'] = map_data['subtitle'][:200]

    def _update_statistics(self, map_data: Dict[str, Any]):
        """更新统计信息"""
        if map_data['historical_period']:
            self.statistics['identified_periods'][map_data['historical_period']] += 1

        for region in map_data['geographic_regions']:
            self.statistics['identified_regions'][region] += 1

        if map_data['map_type']:
            self.statistics['identified_types'][map_data['map_type']] += 1

        if map_data['cartographer']:
            self.statistics['identified_cartographers'][map_data['cartographer']] += 1

        if map_data['scale']:
            self.statistics['identified_scales'][map_data['scale']] += 1

        if map_data['publication_date']:
            decade = map_data['publication_date'][:3] + '0年代'
            self.statistics['decade_distribution'][decade] += 1

    def generate_code_tables(self) -> Dict[str, Any]:
        """基于处理过的数据生成码表"""
        code_tables = {
            'historical_periods': {
                'description': '基于实际数据生成的历史时期码表',
                'values': []
            },
            'geographic_regions': {
                'description': '基于实际数据生成的地理区域码表',
                'values': []
            },
            'map_types': {
                'description': '基于实际数据生成的地图类型码表',
                'values': []
            },
            'cartographers': {
                'description': '基于实际数据生成的制图者码表',
                'values': []
            },
            'scales': {
                'description': '基于实际数据生成的比例尺码表',
                'values': []
            }
        }

        # 生成历史时期码表
        for period, count in self.statistics['identified_periods'].most_common():
            code_tables['historical_periods']['values'].append({
                'name': period,
                'count': count,
                'description': f'{period}（{count}个地图）'
            })

        # 生成地理区域码表
        for region, count in self.statistics['identified_regions'].most_common(50):  # 限制前50个
            code_tables['geographic_regions']['values'].append({
                'name': region,
                'count': count,
                'description': f'{region}（{count}个地图）'
            })

        # 生成地图类型码表
        for map_type, count in self.statistics['identified_types'].most_common():
            code_tables['map_types']['values'].append({
                'name': map_type,
                'count': count,
                'description': f'{map_type}（{count}个地图）'
            })

        # 生成制图者码表
        for cartographer, count in self.statistics['identified_cartographers'].most_common(30):  # 限制前30个
            code_tables['cartographers']['values'].append({
                'name': cartographer,
                'count': count,
                'description': f'{cartographer}（{count}个地图）'
            })

        # 生成比例尺码表
        for scale, count in self.statistics['identified_scales'].most_common():
            code_tables['scales']['values'].append({
                'name': scale,
                'count': count,
                'description': f'{scale}（{count}个地图）'
            })

        return code_tables

    def export_to_json(self, filename: str = None) -> str:
        """导出处理结果到JSON文件"""
        if filename is None:
            filename = f'processed_maps_{len(self.processed_maps)}items.json'

        export_data = {
            'metadata': {
                'total_count': len(self.processed_maps),
                'processing_date': self._get_current_time(),
                'statistics': dict(self.statistics)
            },
            'maps': self.processed_maps,
            'code_tables': self.generate_code_tables()
        }

        with open(filename, 'w', encoding='utf-8') as f:
            json.dump(export_data, f, ensure_ascii=False, indent=2)

        return filename

    def _get_current_time(self) -> str:
        """获取当前时间字符串"""
        from datetime import datetime
        return datetime.now().strftime('%Y-%m-%d %H:%M:%S')

    def print_summary(self):
        """打印处理摘要"""
        print("=" * 50)
        print("地图数据处理摘要")
        print("=" * 50)
        print(f"总处理地图数量: {self.statistics['total_count']}")
        print(f"识别的历史时期: {len(self.statistics['identified_periods'])}")
        print(f"识别的地理区域: {len(self.statistics['identified_regions'])}")
        print(f"识别的地图类型: {len(self.statistics['identified_types'])}")
        print(f"识别的制图者: {len(self.statistics['identified_cartographers'])}")

        print("\n历史时期分布:")
        for period, count in self.statistics['identified_periods'].most_common():
            print(f"  {period}: {count}个")

        print("\n地图类型分布:")
        for map_type, count in self.statistics['identified_types'].most_common():
            print(f"  {map_type}: {count}个")

        print("\n年代分布:")
        for decade, count in self.statistics['decade_distribution'].most_common():
            print(f"  {decade}: {count}个")

        print("=" * 50)