"""
增强版AI地图识别服务
使用MiniMax-M3模型，集成图片预处理，支持大文件、多格式、切片地图
"""
import os
import json
import base64
import time
import logging
from typing import Dict, Optional, Tuple, List, Callable
from django.conf import settings
from django.utils import timezone
from PIL import Image
import io
import requests

logger = logging.getLogger(__name__)

# 解除 PIL 对超大图片的像素数限制（历史地图扫描件经常超过默认 178956970 像素）
Image.MAX_IMAGE_PIXELS = None

from .image_processor import ImagePreprocessor, TiffConverter


class MapAIAnalyzerV2:
    """增强版地图AI识别器

    使用 MiniMax-M3 模型进行图像识别，独立于 Claude Code 等服务使用的 ANTHROPIC_* 配置。
    配置方式同 MapAIAnalyzer。
    """

    # MiniMax 专用配置（图像识别独立使用，不受 ANTHROPIC_* 环境变量影响）
    API_BASE_URL = os.environ.get('AI_RECOGNITION_API_BASE_URL', 'https://api.minimaxi.com/anthropic')
    API_KEY = os.environ.get('AI_RECOGNITION_API_KEY', '')
    MODEL_NAME = os.environ.get('AI_RECOGNITION_MODEL', 'MiniMax-M3')

    # 图片配置
    MAX_IMAGE_SIZE_MB = 20
    MAX_DIMENSION = 8000

    # 识别提示词
    RECOGNITION_PROMPT = """你是一位专业的历史地图研究专家。请仔细分析这张地图图片，提取以下信息。

【识别要求】
1. 地图标题：从图中文字识别地图名称
2. 历史时期：识别或推断地图所属年代（如"清光绪年间"、"民国时期"、"1912年"等）
3. 地理区域：地图覆盖的地理范围（城市、省份、区域），如"武汉"、"湖北"、"长江流域"等
4. 地图类型：从以下选择一项 - 地形图、政区图、交通图、军事图、城市图、水系图、航海图、专题地图、舆图
5. 制图者/机构：从图中识别制图者或出版机构名称
6. 比例尺：识别比例尺信息（如"1:50000"）
7. 地图简介：用100-200字描述地图内容、特点、历史价值。基于图中实际内容描述，包括主要地名、地理特征、图例符号等
8. 关键词：提取3-5个核心关键词，用逗号分隔（如：磨山,武汉,地形图,民国,湖北）

【输出格式】
请严格按照以下JSON格式输出，注意：
- JSON字符串值内禁止使用英文双引号"，如需引用请使用中文引号「」或书名号《》
- 只输出JSON，不要添加任何其他文字

{
  "title": "地图标题",
  "historical_period": "历史时期",
  "geographic_regions": ["区域1", "区域2"],
  "map_type": "地图类型",
  "cartographer": "制图者或留空",
  "scale": "比例尺或留空",
  "description": "地图简介，100-200字",
  "keywords": "关键词1,关键词2,关键词3"
}

【注意事项】
- 如果某项信息无法从图中识别，请填写空字符串
- 地理区域可以是一个或多个
- 简介要基于图中实际可见的内容，不要凭空推测未显示的信息
- 地图类型必须从指定选项中选择
- 关键词要精炼，3-5个即可
- 确保输出的是合法的JSON格式
"""

    def __init__(self):
        self.api_base_url = self.API_BASE_URL
        self.api_key = self.API_KEY

    def is_configured(self) -> bool:
        """检查API是否已配置"""
        return bool(self.api_key)

    def _convert_to_simplified(self, data: dict) -> dict:
        """将AI识别结果中的繁体字转为简体字"""
        try:
            from zhconv import convert
            text_fields = ['title', 'description', 'keywords', 'historical_period',
                          'map_type', 'cartographer', 'scale', 'coverage_area', 'publisher']
            for field in text_fields:
                val = data.get(field)
                if val and isinstance(val, str):
                    data[field] = convert(val, 'zh-cn')
            regions = data.get('geographic_regions')
            if regions and isinstance(regions, list):
                data['geographic_regions'] = [convert(r, 'zh-cn') if isinstance(r, str) else r for r in regions]
        except ImportError:
            print("[繁简转换] zhconv未安装，跳过繁简转换")
        except Exception as e:
            print(f"[繁简转换] 转换失败: {e}")
        return data

    def analyze_map_image(self, image_path: str, folder_name: str = None) -> Tuple[Optional[Dict], Optional[float], Optional[str]]:
        """
        分析地图图片（自动处理大文件、多格式）

        Args:
            image_path: 图片文件路径
            folder_name: 文件夹名称（作为上下文线索）

        Returns:
            (识别结果字典, 置信度, 错误信息)
        """
        if not self.is_configured():
            return None, None, "API密钥未配置，请设置 AI_RECOGNITION_API_KEY 或 ANTHROPIC_AUTH_TOKEN 环境变量"

        if not os.path.exists(image_path):
            return None, None, f"图片文件不存在: {image_path}"

        # 提取文件名作为上下文
        if folder_name is None:
            folder_name = os.path.basename(os.path.dirname(image_path))
        filename = os.path.basename(image_path)

        # 1. 预处理图片
        preprocess_result = self._preprocess_image(image_path)
        if not preprocess_result.get('success'):
            return None, None, preprocess_result.get('error', '图片预处理失败')

        processed_path = preprocess_result['processed_path']
        tiles = preprocess_result.get('tiles')
        metadata = preprocess_result.get('metadata', {})

        # 2. 如果有切片（大图分块），分别识别后合并
        if tiles:
            return self._analyze_tiled_map(tiles, metadata, image_path, folder_name, filename)

        # 3. 单图识别
        try:
            image_data = self._encode_image(processed_path)
            result = self._call_ai_api(image_data, folder_name, filename)
            if result:
                parsed_data, confidence = self._parse_ai_result(result)
                if parsed_data:
                    # 繁体字转简体字
                    parsed_data = self._convert_to_simplified(parsed_data)
                    # 如果AI识别的标题与文件名完全不相关，降低置信度
                    if not self._is_title_relevant(parsed_data.get('title', ''), folder_name, filename):
                        confidence = max(0.3, confidence - 0.5)
                    # 添加预处理元数据
                    parsed_data['_preprocessing'] = metadata
                    return parsed_data, confidence, None
                else:
                    return None, None, "AI返回结果解析失败（AI返回内容无法解析为JSON，请检查模型和API配置）"
            else:
                return None, None, "AI API返回空结果"
        except Exception as e:
            error_msg = str(e)
            if '400' in error_msg and '模型不存在' in error_msg:
                return None, None, f"AI模型不存在: 当前模型={self.MODEL_NAME}, API={self.api_base_url}，请检查 AI_RECOGNITION_MODEL 和 AI_RECOGNITION_API_BASE_URL 环境变量"
            elif '401' in error_msg or 'authentication' in error_msg.lower():
                return None, None, f"AI API认证失败，请检查 API Key 配置（当前使用 {self.api_base_url}）"
            return None, None, f"AI识别失败: {error_msg}"
        finally:
            # 清理临时文件
            self._cleanup_temp_files(processed_path, image_path)

    def _preprocess_image(self, image_path: str) -> dict:
        """预处理图片"""
        # 检查是否是 TIFF 格式
        if image_path.lower().endswith(('.tif', '.tiff')):
            convert_result = TiffConverter.convert_to_jpeg(image_path)
            if convert_result.get('success'):
                image_path = convert_result['output_path']
            else:
                return {'error': f'TIFF转换失败: {convert_result.get("error")}'}

        # 使用图片预处理器
        preprocessor = ImagePreprocessor(image_path)
        return preprocessor.prepare_for_ai()

    def _analyze_tiled_map(self, tiles: List[dict], metadata: dict, image_path: str, folder_name: str, filename: str) -> Tuple[Optional[Dict], Optional[float], Optional[str]]:
        """分析切片地图（分别识别后合并结果）"""

        all_results = []

        for tile in tiles:
            try:
                image_data = self._encode_image(tile['path'])
                result = self._call_ai_api(image_data, folder_name, filename)
                if result:
                    parsed_data, _ = self._parse_ai_result(result)
                    if parsed_data:
                        all_results.append({
                            'data': parsed_data,
                            'position': tile['position']
                        })
            except Exception as e:
                print(f"切片识别失败: {e}")
                continue

        if not all_results:
            return None, None, "所有切片识别失败"

        # 合并结果
        merged_result = self._merge_tile_results(all_results)
        merged_result['_preprocessing'] = {
            **metadata,
            'tile_count': len(tiles),
            'successful_tiles': len(all_results)
        }

        # 计算平均置信度
        confidence = min(1.0, 0.5 + (len(all_results) / len(tiles)) * 0.4)

        return merged_result, confidence, None

    def _merge_tile_results(self, results: List[dict]) -> dict:
        """合并多个切片的识别结果"""
        # 使用第一个非空结果作为基础
        base = {}
        for r in results:
            if r['data'].get('title'):
                base = r['data']
                break

        if not base:
            base = results[0]['data']

        # 合并地理区域
        all_regions = set()
        for r in results:
            if r['data'].get('geographic_regions'):
                all_regions.update(r['data']['geographic_regions'])
        if all_regions:
            base['geographic_regions'] = list(all_regions)

        # 合并关键词
        all_keywords = set()
        for r in results:
            if r['data'].get('keywords'):
                all_keywords.update(r['data']['keywords'].split(','))
        if all_keywords:
            # 取前5个关键词
            base['keywords'] = ','.join(list(all_keywords)[:5])

        # 扩展描述信息
        descriptions = []
        for r in results:
            if r['data'].get('description'):
                descriptions.append(r['data']['description'])
        if len(descriptions) > 1:
            base['description'] = ' '.join(descriptions)[:300]  # 限制总长度

        # 添加切片信息
        base['_tile_info'] = {
            'total_tiles': len(results),
            'positions': [r['position'] for r in results]
        }

        return base

    def _encode_image(self, image_path: str) -> str:
        """将图片编码为base64，自动压缩大图"""
        try:
            with Image.open(image_path) as img:
                # 转换为RGB（处理RGBA等格式）
                if img.mode in ('RGBA', 'LA', 'P'):
                    background = Image.new('RGB', img.size, (255, 255, 255))
                    if img.mode == 'P':
                        img = img.convert('RGBA')
                    background.paste(img, mask=img.split()[-1] if img.mode in ('RGBA', 'LA') else None)
                    img = background
                elif img.mode != 'RGB':
                    img = img.convert('RGB')

                # 计算目标尺寸
                max_dimension = 3000
                original_size = os.path.getsize(image_path)

                # 如果图片很大，进行压缩
                if original_size > 2 * 1024 * 1024 or max(img.size) > max_dimension:
                    if max(img.size) > max_dimension:
                        ratio = max_dimension / max(img.size)
                        new_size = (int(img.size[0] * ratio), int(img.size[1] * ratio))
                        img = img.resize(new_size, Image.Resampling.LANCZOS)

                # 压缩为JPEG格式
                output = io.BytesIO()
                img.save(output, format='JPEG', quality=85, optimize=True)
                image_data = output.getvalue()

                encoded_size = len(image_data) / 1024 / 1024
                print(f"图片压缩: {original_size/1024/1024:.2f}MB -> {encoded_size:.2f}MB")

                return base64.b64encode(image_data).decode('utf-8')

        except Exception as e:
            print(f"图片压缩失败，使用原始数据: {e}")
            with open(image_path, 'rb') as f:
                image_data = f.read()
            return base64.b64encode(image_data).decode('utf-8')

    def _call_ai_api(self, image_base64: str, folder_name: str = None, filename: str = None) -> Optional[str]:
        """
        调用AI视觉模型API（支持 MiniMax-M3 / 智谱AI 等 Anthropic 兼容端点）

        Args:
            image_base64: base64编码的图片数据
            folder_name: 文件夹名称（作为上下文）
            filename: 文件名（作为上下文）

        Returns:
            AI返回的文本内容
        """
        # 构建增强的提示词，包含文件名上下文
        enhanced_prompt = self.RECOGNITION_PROMPT

        if folder_name or filename:
            context_info = ""
            if folder_name:
                context_info += f"\n【文件所在文件夹名称】: {folder_name}"
            if filename:
                context_info += f"\n【图片文件名称】: {filename}"

            enhanced_prompt = f"""你是一位专业的历史地图研究专家。请仔细分析这张地图图片，提取以下信息。

{context_info}

【重要提示】
文件夹名称和文件名通常包含地图的实际名称，请优先参考这些信息来确定地图标题和内容。例如，如果文件夹名是"1911湖北通志·夏口厅图"，则地图标题应该是"夏口厅图"或"湖北通志·夏口厅图"，而不是其他无关的名称。

{self.RECOGNITION_PROMPT}"""

        headers = {
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json"
        }

        payload = {
            "model": self.MODEL_NAME,
            "max_tokens": 2000,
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
                            "text": enhanced_prompt
                        }
                    ]
                }
            ]
        }

        # MiniMax-M3 支持深度思考，添加 thinking 参数可获得更好结果
        if self.MODEL_NAME.startswith('MiniMax'):
            payload["thinking"] = {"type": "adaptive"}

        url = f"{self.api_base_url}/v1/messages"

        # 重试机制
        max_retries = 3
        retry_delay = 2

        for attempt in range(max_retries):
            try:
                print(f"API请求尝试 {attempt + 1}/{max_retries}...")
                response = requests.post(
                    url,
                    headers=headers,
                    json=payload,
                    timeout=(30, 120)
                )

                if response.status_code != 200:
                    print(f"API响应状态码: {response.status_code}")
                    print(f"API响应内容: {response.text[:500]}")
                    # 提取API返回的错误信息，拼入异常以便上层识别
                    api_error_msg = ''
                    try:
                        err_data = response.json()
                        api_error_msg = err_data.get('error', {}).get('message', '')
                    except Exception:
                        api_error_msg = response.text[:200]
                    raise Exception(f"API错误({response.status_code}): {api_error_msg}")

                data = response.json()

                # MiniMax-M3 可能返回 thinking + text 两种块，需要找到 text 块
                content = data.get("content", [])
                result = ""
                if isinstance(content, list):
                    for item in content:
                        if isinstance(item, dict) and item.get("type") == "text":
                            result = item.get("text", "")
                            break
                    if not result and content:
                        # 回退：取第一个块的 text 字段
                        result = content[0].get("text", "") if isinstance(content[0], dict) else ""

                # API调用成功后延迟，避免请求过快
                time.sleep(3)
                return result

            except (requests.exceptions.ConnectionError,
                    requests.exceptions.Timeout,
                    requests.exceptions.RequestException) as e:
                error_type = type(e).__name__
                print(f"API请求失败 ({error_type}): {e}")

                if attempt < max_retries - 1:
                    wait_time = retry_delay * (2 ** attempt)
                    print(f"等待 {wait_time} 秒后重试...")
                    time.sleep(wait_time)
                else:
                    raise Exception(f"API请求失败（已重试{max_retries}次）: {str(e)}")

            except Exception as e:
                raise Exception(f"API请求异常: {str(e)}")

    def _parse_ai_result(self, result_text: str) -> Tuple[Optional[Dict], float]:
        """
        解析AI返回的JSON结果

        Returns:
            (解析后的数据字典, 置信度)
        """
        try:
            # 清理可能的前后缀
            result_text = result_text.strip()
            if result_text.startswith('```json'):
                result_text = result_text[7:]
            if result_text.startswith('```'):
                result_text = result_text[3:]
            if result_text.endswith('```'):
                result_text = result_text[:-3]
            result_text = result_text.strip()

            # 记录调试信息
            print(f"AI返回长度: {len(result_text)} 字符")
            print(f"AI返回前200字符: {result_text[:200]}")

            # 解析JSON
            data = json.loads(result_text)
            print(f"JSON解析成功，包含字段: {list(data.keys())}")

            # 估算置信度
            confidence = self._estimate_confidence(data)

            return data, confidence

        except json.JSONDecodeError as e:
            print(f"JSON解析失败: {e}")
            print(f"解析失败时的字符串: {result_text[:500]}")
            return None, 0.0

    def _estimate_confidence(self, data: dict) -> float:
        """估算识别置信度"""
        score = 0.0
        max_score = 6.0

        # 标题（权重最高）
        if data.get('title') and len(data['title']) > 2:
            score += 1.5

        # 历史时期
        if data.get('historical_period'):
            score += 1.0

        # 地理区域
        if data.get('geographic_regions') and len(data['geographic_regions']) > 0:
            score += 1.0

        # 地图类型
        if data.get('map_type') and data['map_type'] != '':
            score += 1.0

        # 描述质量
        if data.get('description') and len(data['description']) > 50:
            score += 1.0

        # 关键词
        if data.get('keywords') and len(data['keywords'].split(',')) >= 3:
            score += 0.5

        return min(1.0, score / max_score)

    def _is_title_relevant(self, ai_title: str, folder_name: str, filename: str) -> bool:
        """
        检查AI识别的标题是否与文件名相关

        Args:
            ai_title: AI识别的标题
            folder_name: 文件夹名称
            filename: 文件名

        Returns:
            True if relevant, False if clearly wrong
        """
        if not ai_title:
            return False

        # 提取关键词（去除常见后缀和扩展名）
        def extract_keywords(text):
            # 移除文件扩展名
            text = os.path.splitext(text)[0]
            # 移除常见的前缀数字
            text = text.lstrip('0123456789.-· ')
            # 移除图片后缀
            for suffix in ['jpg', 'jpeg', 'png', 'tif', 'tiff', '图', '地图', '扫描']:
                text = text.rstrip(suffix)
            return text

        folder_keywords = extract_keywords(folder_name or '')
        file_keywords = extract_keywords(filename or '')
        combined_keywords = (folder_keywords + ' ' + file_keywords).strip()

        if not combined_keywords:
            return True  # 没有上下文信息，无法判断

        # 检查AI标题是否包含文件名中的关键部分
        ai_title_lower = ai_title.lower()
        keywords_lower = combined_keywords.lower()

        # 提取关键词中的核心词汇（长度>=2的汉字或词语）
        import re
        core_words = re.findall(r'[\u4e00-\u9fa5]{2,}', keywords_lower)

        for word in core_words:
            if word in ai_title_lower:
                return True  # 找到匹配，说明相关

        # 没有找到任何匹配，标题可能不相关
        return False

    def _cleanup_temp_files(self, processed_path: str, original_path: str):
        """清理临时文件"""
        try:
            # 只清理处理后的文件，不清理原图
            if processed_path != original_path and os.path.exists(processed_path):
                os.remove(processed_path)

            # 清理可能存在的切片文件
            import tempfile
            temp_dir = tempfile.gettempdir()
            base_name = os.path.splitext(os.path.basename(original_path))[0]

            for f in os.listdir(temp_dir):
                if f.startswith(f'map_scan_{base_name}') and f != os.path.basename(processed_path):
                    try:
                        os.remove(os.path.join(temp_dir, f))
                    except:
                        pass
        except Exception as e:
            print(f"清理临时文件失败: {e}")

    def batch_analyze(self, image_paths: List[str], folder_names: List[str] = None, callback: Callable = None) -> List[dict]:
        """
        批量分析地图图片

        Args:
            image_paths: 图片路径列表
            folder_names: 文件夹名称列表（可选，与image_paths一一对应）
            callback: 进度回调函数 callback(current, total, result)

        Returns:
            结果列表
        """
        results = []
        total = len(image_paths)

        for i, path in enumerate(image_paths):
            folder_name = folder_names[i] if folder_names and i < len(folder_names) else None
            data, confidence, error = self.analyze_map_image(path, folder_name=folder_name)

            result = {
                'path': path,
                'success': error is None,
                'data': data,
                'confidence': confidence,
                'error': error
            }
            results.append(result)

            if callback:
                callback(i + 1, total, result)

        return results

    def process_scan_item(self, scan_item) -> Tuple[bool, Optional[str]]:
        """
        处理扫描项（兼容旧版接口）

        Args:
            scan_item: MapScanItem 实例

        Returns:
            (成功标志, 错误信息)
        """
        from map_api.models_scan import MapScanItem
        from map_api.models import HistoricalMap

        if not isinstance(scan_item, MapScanItem):
            return False, "无效的扫描项"

        try:
            # 标记为处理中
            scan_item.mark_processing()

            # 分析图片（传入文件夹名作为上下文）
            data, confidence, error = self.analyze_map_image(
                scan_item.image_path,
                folder_name=scan_item.folder_name
            )

            if error:
                scan_item.mark_failed(error)
                return False, error

            # 创建或更新地图记录
            map_record = self._create_or_update_map(data, scan_item)
            scan_item.mark_completed(data, confidence, map_record)

            return True, None

        except Exception as e:
            scan_item.mark_failed(str(e))
            return False, str(e)

    def _create_or_update_map(self, ai_data: dict, scan_item) -> Optional:
        """创建或更新地图记录"""
        from map_api.models import HistoricalMap

        # 检查是否已存在同名地图
        existing = HistoricalMap.objects.filter(title=ai_data.get('title')).first()

        if existing:
            # 更新现有记录
            for field, value in ai_data.items():
                if not field.startswith('_') and hasattr(existing, field):
                    setattr(existing, field, value)
            existing.save()
            return existing
        else:
            # 创建新记录
            map_data = {k: v for k, v in ai_data.items() if not k.startswith('_')}

            # 处理图片文件
            if scan_item.image_path and os.path.exists(scan_item.image_path):
                # 这里应该复制图片到media目录，简化处理暂时用路径
                map_data['image'] = scan_item.image_path

            map_record = HistoricalMap.objects.create(**map_data)
            return map_record
