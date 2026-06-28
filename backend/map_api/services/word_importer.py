"""
Word+AI 地图导入服务
从Word文档提取人工确认的信息，结合AI图片分析，批量导入地图记录
"""
import os
import re
import json
import time
import base64
import shutil
from datetime import datetime
from typing import Dict, List, Optional, Tuple
from docx import Document
from PIL import Image
from django.core.files.base import File
from django.utils import timezone

from map_api.services.map_image_processor import MapImageProcessor


class WordMapImporter:
    """Word+AI 地图导入器"""

    # 支持的图片扩展名
    IMAGE_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.gif', '.bmp', '.tiff', '.tif', '.webp'}

    # AI分类提示词（Word+图片综合分析）
    CLASSIFICATION_PROMPT = """你是一位专业的历史地图研究专家。

【人工确认的信息】
标题: {word_title}
描述: {word_description}

请结合以上人工确认的信息和图片内容，完成以下分类任务：

1. **确定地图类型**（map_type）：
   优先根据描述文字判断，其次看图片内容。从以下标准类型中选择：
   政区图、城市图、地形图、水系图、交通图、军事图、航海图、专题地图、舆图

2. **确定历史时期**（historical_period）：
   从描述文字中提取具体年代，如"清康熙八年（1669）"→"清康熙八年（1669年）"

3. **提取地理区域**（geographic_regions）：
   从描述和图片中提取涉及的地理区域列表

4. **生成关键词**（keywords）：
   3-5个核心关键词，逗号分隔

5. **检查图片角落标注**：
   仍然检查图片四角是否有类型标注（如"城池图"、"名山图"），如果有，应在map_type中体现

6. **补充说明**（supplement）：
   从图片中观察到但描述中未提及的细节（如方向标注、特殊符号等）

请严格按以下JSON格式输出：

{{
  "map_type": "标准类型名",
  "historical_period": "具体年代",
  "geographic_regions": ["区域1", "区域2"],
  "keywords": "关键词1,关键词2,关键词3",
  "corner_annotation": "角落标注内容或无",
  "supplement": "图片补充观察"
}}"""

    def __init__(self):
        self.api_base_url = os.environ.get(
            'ANTHROPIC_BASE_URL', 'https://api.minimaxi.com/anthropic'
        )
        self.api_key = os.environ.get('ANTHROPIC_AUTH_TOKEN', '')
        self.model_name = "MiniMax-M3"
        self.results = []
        self.log_dir = None

    def is_configured(self) -> bool:
        return bool(self.api_key)

    # ========== 目录扫描 ==========

    def scan_folders(self, root_dir: str, skip_no_image: bool = True) -> List[Dict]:
        """
        扫描目录，发现所有含Word文档的子文件夹

        Returns:
            [{'folder_name', 'folder_path', 'docx_path', 'image_files'}]
        """
        folders = []
        for dirpath, dirnames, filenames in os.walk(root_dir):
            # 跳过日志目录
            if 'import_logs' in dirpath:
                continue

            docx_files = [f for f in filenames if f.endswith('.docx')]
            if not docx_files:
                continue

            image_files = [
                f for f in filenames
                if os.path.splitext(f)[1].lower() in self.IMAGE_EXTENSIONS
                and not f.startswith('._')
            ]

            if skip_no_image and not image_files:
                print(f"[跳过] 无图片: {os.path.basename(dirpath)}")
                continue

            folders.append({
                'folder_name': os.path.basename(dirpath),
                'folder_path': dirpath,
                'docx_path': os.path.join(dirpath, docx_files[0]),
                'image_files': sorted(image_files),
            })

        print(f"[扫描] 发现 {len(folders)} 个含Word文档的文件夹")
        return folders

    # ========== Word文档读取 ==========

    def read_word_doc(self, docx_path: str) -> Dict:
        """
        读取Word文档，提取标题和描述

        Returns:
            {'title': str, 'description': str}
        """
        doc = Document(docx_path)
        paragraphs = [p.text.strip() for p in doc.paragraphs if p.text.strip()]

        raw_title = paragraphs[0] if len(paragraphs) > 0 else ''
        description = paragraphs[1] if len(paragraphs) > 1 else ''

        title = self._clean_title(raw_title)

        return {
            'title': title,
            'description': description,
            'raw_title': raw_title,
        }

    def _clean_title(self, raw_title: str) -> str:
        """
        清理Word文档中的标题

        处理格式:
        - "167、《武汉投递分区邮局地图》释文" → "武汉投递分区邮局地图"
        - "2.释图-九域守令图（局部）" → "九域守令图（局部）"
        - "汉阳府境总图" → "汉阳府境总图"（保持不变）
        - "《民军布防图》释文" → "民军布防图"
        """
        title = raw_title

        # 去掉 "数字、《" 前缀，如 "167、《xxx》"
        m = re.match(r'^\d+[、.]\s*《(.+?)》', title)
        if m:
            title = m.group(1)
        else:
            # 去掉 《》 包裹
            m = re.match(r'^《(.+?)》', title)
            if m:
                title = m.group(1)

        # 去掉 "数字.释图-" 前缀，如 "2.释图-九域守令图"
        m = re.match(r'^\d+\.释图[-—]?(.+)', title)
        if m:
            title = m.group(1)

        # 去掉 "释文" 后缀
        title = re.sub(r'[·]*\s*释文\s*$', '', title)

        return title.strip()

    # ========== 图片选择 ==========

    def select_main_image(self, folder_path: str, image_files: List[str], title: str) -> Optional[str]:
        """
        选择主图

        优先级:
        1. 文件名包含标题关键词的图片
        2. 最大文件
        3. 第一个图片
        """
        if not image_files:
            return None

        # 优先选文件名匹配标题的
        title_clean = re.sub(r'[（）()\s]', '', title)
        for img in image_files:
            img_clean = re.sub(r'[（）()\s]', '', os.path.splitext(img)[0])
            if title_clean and title_clean in img_clean:
                return os.path.join(folder_path, img)

        # 选最大文件
        best = max(image_files, key=lambda f: os.path.getsize(os.path.join(folder_path, f)))
        return os.path.join(folder_path, best)

    # ========== AI分析 ==========

    def analyze_with_word_context(
        self, image_path: str, word_title: str, word_description: str
    ) -> Tuple[Optional[Dict], Optional[str]]:
        """
        使用Word文本+图片进行AI综合分析

        Returns:
            (result_dict, error_message)
        """
        # 压缩图片
        compressed_path, was_compressed = MapImageProcessor.compress_for_ai(image_path)

        # base64编码
        try:
            with open(compressed_path, 'rb') as f:
                image_data = f.read()
            image_base64 = base64.b64encode(image_data).decode('utf-8')
        finally:
            if was_compressed and os.path.exists(compressed_path):
                try:
                    os.unlink(compressed_path)
                except:
                    pass

        # 构建提示词
        prompt = self.CLASSIFICATION_PROMPT.format(
            word_title=word_title,
            word_description=word_description
        )

        # 调用API
        headers = {
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json"
        }

        payload = {
            "model": self.model_name,
            "max_tokens": 1500,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "image",
                            "source": {
                                "type": "base64",
                                "media_type": "image/jpeg",
                                "data": image_base64
                            }
                        },
                        {
                            "type": "text",
                            "text": prompt
                        }
                    ]
                }
            ]
        }

        try:
            import requests
            response = requests.post(
                f"{self.api_base_url}/v1/messages",
                headers=headers,
                json=payload,
                timeout=60
            )

            if response.status_code != 200:
                return None, f"API错误 {response.status_code}: {response.text[:200]}"

            data = response.json()
            ai_text = data['content'][0]['text']

            # 解析JSON
            return self._parse_ai_result(ai_text), None

        except Exception as e:
            return None, f"AI分析异常: {str(e)}"

    def _parse_ai_result(self, ai_text: str) -> Optional[Dict]:
        """解析AI返回的JSON"""
        import json as json_mod

        text = ai_text.strip()
        # 去掉markdown代码块
        if text.startswith("```"):
            text = text[3:]
        if text.endswith("```"):
            text = text[:-3]
        text = text.strip()

        # 替换中文引号
        for cq, eq in {'"': '"', '"': '"', ''': "'", ''': "'", '「': '"', '」': '"', '『': '"', '』': '"'}.items():
            text = text.replace(cq, eq)

        # 提取JSON
        start = text.find('{')
        end = text.rfind('}') + 1
        if start >= 0 and end > start:
            text = text[start:end]

        try:
            data = json_mod.loads(text)
            # 验证必要字段
            for field in ['map_type', 'historical_period']:
                if field not in data:
                    data[field] = ''
            if 'geographic_regions' not in data:
                data['geographic_regions'] = []
            if 'keywords' not in data:
                data['keywords'] = ''
            return data
        except json_mod.JSONDecodeError as e:
            print(f"[JSON解析失败] {e}")
            print(f"  原文: {text[:300]}")
            return None

    # ========== 入库 ==========

    def _get_or_create_period(self, name: str):
        from map_api.models import HistoricalPeriod
        if not name:
            return None
        period, _ = HistoricalPeriod.objects.get_or_create(
            name=name,
            defaults={'description': f'{name}时期', 'order': 0}
        )
        return period

    def _get_or_create_map_type(self, name: str):
        from map_api.models import MapType
        if not name:
            name = '舆图'
        map_type, _ = MapType.objects.get_or_create(
            name=name,
            defaults={'description': f'{name}类', 'order': 0}
        )
        return map_type

    def _get_or_create_regions(self, names: list):
        from map_api.models import GeographicRegion
        regions = []
        for name in names:
            if name:
                region, _ = GeographicRegion.objects.get_or_create(
                    name=name,
                    defaults={'description': f'{name}地区', 'order': 0}
                )
                regions.append(region)
        return regions

    def _get_or_create_cartographer(self, name: str):
        from map_api.models import Cartographer
        if not name:
            return None
        cartographer, _ = Cartographer.objects.get_or_create(
            name=name,
            defaults={'type': 'person', 'description': f'制图者：{name}'}
        )
        return cartographer

    def _get_or_create_language(self, name: str = '中文'):
        from map_api.models import MapLanguage
        language, _ = MapLanguage.objects.get_or_create(
            name=name,
            defaults={'code': 'zh'}
        )
        return language

    def import_folder(self, folder_info: Dict) -> Dict:
        """
        导入单个文件夹

        Returns:
            {'success': bool, 'error': str, 'map_id': int, 'duration': float}
        """
        start_time = time.time()
        from map_api.models import HistoricalMap

        folder_name = folder_info['folder_name']
        folder_path = folder_info['folder_path']
        docx_path = folder_info['docx_path']
        image_files = folder_info['image_files']

        try:
            # 1. 读取Word
            word_data = self.read_word_doc(docx_path)
            title = word_data['title']
            description = word_data['description']

            if not title:
                return {'success': False, 'error': 'Word文档无标题', 'duration': time.time() - start_time}

            print(f"[导入] {folder_name} → {title}")

            # 2. 选择主图
            if not image_files:
                return {'success': False, 'error': '无图片文件', 'duration': time.time() - start_time}

            main_image = self.select_main_image(folder_path, image_files, title)
            if not main_image or not os.path.exists(main_image):
                return {'success': False, 'error': f'主图不存在: {main_image}', 'duration': time.time() - start_time}

            # 3. 去重检测
            process_result = MapImageProcessor.process_for_storage(main_image, f"{title}_temp.jpg")
            if not process_result.get('success'):
                return {'success': False, 'error': f'图片处理失败: {process_result.get("error")}', 'duration': time.time() - start_time}

            jpg_path = process_result['output_path']
            file_hash = process_result.get('file_hash', '')
            was_converted = process_result.get('was_converted', False)

            # 查找已有记录（就地更新，不删除）
            existing_map = None
            if file_hash:
                existing_map = HistoricalMap.objects.filter(file_hash=file_hash).first()
                if existing_map:
                    print(f"  [就地更新] {existing_map.title} → {title} (ID:{existing_map.id})")

            # 4. AI分析（Word+图片）
            ai_result, ai_error = self.analyze_with_word_context(
                jpg_path, title, description
            )

            if ai_error or ai_result is None:
                if ai_error:
                    print(f"  [AI警告] {ai_error}")
                else:
                    print(f"  [AI警告] AI返回结果解析失败，使用默认分类")
                ai_result = {'map_type': '舆图', 'historical_period': '', 'geographic_regions': [], 'keywords': ''}

            # 5. 入库（创建或就地更新）
            safe_title = "".join(c for c in title if c.isalnum() or c in ('-', '_', '（', '）', '·'))[:50]

            period = self._get_or_create_period(ai_result.get('historical_period', ''))
            regions = self._get_or_create_regions(ai_result.get('geographic_regions', []))
            map_type = self._get_or_create_map_type(ai_result.get('map_type', '舆图'))
            language = self._get_or_create_language('中文')

            # 合并描述：Word描述 + AI补充
            full_description = description
            supplement = ai_result.get('supplement', '')
            if supplement:
                full_description = f"{description}\n\n[图片观察]{supplement}"

            if existing_map:
                # 就地更新已有记录
                existing_map.title = title
                existing_map.description = full_description
                existing_map.keywords = ai_result.get('keywords', '')
                existing_map.historical_period = period
                existing_map.map_type = map_type
                existing_map.cartographer = None
                existing_map.language = language
                existing_map.coverage_area = ', '.join(ai_result.get('geographic_regions', []))
                existing_map.source_path = main_image
                existing_map.source_folder = folder_name
                map_record = existing_map
            else:
                # 创建新记录
                map_record = HistoricalMap(
                    title=title,
                    subtitle='',
                    description=full_description,
                    keywords=ai_result.get('keywords', ''),
                    historical_period=period,
                    map_type=map_type,
                    cartographer=None,
                    language=language,
                    publisher='',
                    scale='',
                    coverage_area=', '.join(ai_result.get('geographic_regions', [])),
                    file_format='JPG',
                    resolution='待测量',
                    file_size='待上传',
                    color_mode='color',
                    file_hash=file_hash,
                    source_path=main_image,
                    source_folder=folder_name,
                )

            map_record.save()

            # 保存图片
            final_filename = f"{safe_title}_{map_record.id}.jpg"
            with open(jpg_path, 'rb') as f:
                map_record.map_file.save(final_filename, File(f), save=False)

            # 清理临时文件
            if was_converted and os.path.exists(jpg_path):
                os.unlink(jpg_path)

            map_record.save()

            if regions:
                map_record.geographic_regions.set(regions)

            duration = time.time() - start_time
            print(f"  [完成] ID:{map_record.id} 类型:{map_type.name} ({duration:.1f}s)")

            return {
                'success': True,
                'map_id': map_record.id,
                'title': title,
                'map_type': map_type.name,
                'duration': duration,
                'ai_result': ai_result,
            }

        except Exception as e:
            import traceback
            traceback.print_exc()
            return {'success': False, 'error': str(e), 'duration': time.time() - start_time}

    # ========== 日志 ==========

    def setup_logging(self, log_dir: str):
        self.log_dir = log_dir
        os.makedirs(log_dir, exist_ok=True)

    def log_result(self, folder_name: str, result: Dict):
        if not self.log_dir:
            return

        log_entry = {
            'folder': folder_name,
            'timestamp': datetime.now().isoformat(),
            **result
        }

        # 写入单文件日志
        safe_name = re.sub(r'[/:*?"<>|]', '_', folder_name)
        log_path = os.path.join(self.log_dir, f"{safe_name}.json")
        with open(log_path, 'w', encoding='utf-8') as f:
            json.dump(log_entry, f, ensure_ascii=False, indent=2)

        self.results.append(log_entry)

    def write_summary(self):
        if not self.log_dir:
            return

        total = len(self.results)
        success = sum(1 for r in self.results if r.get('success') and not r.get('skipped'))
        skipped = sum(1 for r in self.results if r.get('skipped'))
        failed = sum(1 for r in self.results if not r.get('success'))
        total_duration = sum(r.get('duration', 0) for r in self.results)

        summary = {
            'total': total,
            'success': success,
            'skipped': skipped,
            'failed': failed,
            'total_duration': round(total_duration, 1),
            'average_duration': round(total_duration / total, 1) if total else 0,
            'failed_folders': [r['folder'] for r in self.results if not r.get('success')],
            'timestamp': datetime.now().isoformat(),
        }

        summary_path = os.path.join(self.log_dir, 'import_summary.json')
        with open(summary_path, 'w', encoding='utf-8') as f:
            json.dump(summary, f, ensure_ascii=False, indent=2)

        print(f"\n{'=' * 50}")
        print(f"导入完成: 成功={success} 跳过={skipped} 失败={failed}")
        print(f"总耗时: {total_duration:.1f}s 平均: {summary['average_duration']}s/张")
        if failed > 0:
            print(f"失败列表: {summary['failed_folders']}")
        print(f"日志: {self.log_dir}")
        print(f"{'=' * 50}")
