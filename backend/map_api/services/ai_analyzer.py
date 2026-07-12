"""
AI地图识别服务
使用MiniMax-M3模型识别地图图片，提取元数据
"""
import os
import json
import base64
import time
import shutil
from typing import Dict, Optional, Tuple
from django.conf import settings
from django.utils import timezone
from django.core.files.base import File
from PIL import Image
import io
import requests


class MapAIAnalyzer:
    """地图AI识别器

    使用 MiniMax-M3 模型进行图像识别，独立于 Claude Code 等服务使用的 ANTHROPIC_* 配置。
    如需覆盖默认配置，可设置环境变量：
    - AI_RECOGNITION_API_KEY: MiniMax API Key
    - AI_RECOGNITION_API_BASE_URL: API Base URL
    - AI_RECOGNITION_MODEL: 模型名称
    """

    # MiniMax 专用配置（硬编码默认值避免重启后环境变量丢失导致 401）
    API_BASE_URL = os.environ.get('AI_RECOGNITION_API_BASE_URL', 'https://api.minimaxi.com/anthropic')
    API_KEY = os.environ.get('AI_RECOGNITION_API_KEY', 'sk-cp-2Ib_j83iMl8UeiDtI59mw_hxvIUUXJIuB8qjfOpPTotKS7JkLdrNJ4Jvt3eJ-m_wIVy9uNerMyQc6P626-piQcPGdTc4ZJfgfxQtEcruIgeT3klPJGGm6jc')
    MODEL_NAME = os.environ.get('AI_RECOGNITION_MODEL', 'MiniMax-M3')

    # 识别提示词
    RECOGNITION_PROMPT = """你是一位专业的历史地图研究专家。请仔细分析这张历史地图图片，提取以下信息。

【分析重点】
**请特别仔细检查图片的所有角落和边缘区域**，寻找可能的小字标注，这些标注往往指示地图的真实类型。中国历史地图常在图框的四角标注地图类型，如"城池图"、"名山图"等。

【OCR提取的文字】
{ocr_text}

【分析任务】
请综合以下信息完成分析：

1. **检查所有角落标注**（非常重要！）：
   - **仔细检查四个角落**：右上角、右下角、左上角、左下角
   - **检查图框边缘**：寻找可能的小字类型标注
   - 常见的角落标注包括：城池图、名山图、政区图、县境图、府图、水道图、山川图等
   - 这些标注通常字体较小，需要放大查看

2. **确定地图标题**：
   - 顶部中央的大标题
   - 如果发现角落类型标注，应在标题或类型中体现

3. **确定地图类型**（优先级）：
   **优先使用角落标注**：
   - 有"城池图"、"城图"标注 → 城市图
   - 有"名山图"、"山川图"、"地形图" → 地形图
   - 有"政区图"、"县图"、"府图"、"县境图" → 政区图
   - 有"水道图"、"江河图" → 水系图
   - 有"交通图"、"道路图" → 交通图
   - 无明确标注时根据图片内容判断

4. **其他信息**：
   - 历史时期：从文字中识别
   - 地理区域：从地名中推断
   - 制图者/机构：从文字中识别
   - 比例尺：从文字中识别
   - 地图简介：描述绘制风格、主要内容、地理特征（100-200字）
   - 关键词：3-5个核心关键词

【地图类型选项】
地形图、政区图、交通图、军事图、城市图、水系图、航海图、专题地图、舆图

【输出格式】
严格按照以下JSON格式输出，注意：
- JSON字符串值内禁止使用英文双引号"，如需引用请使用中文引号「」或书名号《》
- 只输出JSON，不要输出任何其他文字

{{
  "title": "地图标题（如发现角落标注可附在标题后）",
  "historical_period": "历史时期",
  "geographic_regions": ["区域1", "区域2"],
  "map_type": "根据角落标注优先，无标注则根据内容判断",
  "cartographer": "制图者或留空",
  "scale": "比例尺或留空",
  "description": "地图简介，包括是否发现角落标注",
  "keywords": "关键词1,关键词2,关键词3"
}}
"""

    def __init__(self):
        self.api_base_url = self.API_BASE_URL
        self.api_key = self.API_KEY

    # 大图分区域识别参数
    LARGE_MAP_THRESHOLD = 6000  # 超过此长边视为大图，需分区域识别
    OVERVIEW_MAX_EDGE = 5000    # overview 缩放到此长边（MiniMax/Anthropic 兼容 API 通常 ≤8000）
    CORNER_CROP_SIZE = 1500     # 角落裁剪边长（原生分辨率，捕捉小字标注）

    def is_configured(self) -> bool:
        """检查API是否已配置"""
        return bool(self.api_key)

    def _is_large_map(self, image_path: str) -> bool:
        """判断图片是否为大图（拼合后常见 >6000px），需分区域识别。"""
        try:
            with Image.open(image_path) as img:
                w, h = img.size
                return max(w, h) > self.LARGE_MAP_THRESHOLD
        except Exception:
            return False

    def _generate_large_map_inputs(self, image_path: str) -> list:
        """为大图生成 AI 输入：1 个 overview + 4 个角落高分辨率裁剪。

        策略：
          - overview：整图缩放到 ≤5000px，供 AI 看整体结构/大标题
          - 4 角落裁剪：原生分辨率 1500x1500，捕捉角落小字标注
          （历史地图常在四角标注类型，如"城池图"、"名山图"）

        Args:
            image_path: 大图路径

        Returns:
            [overview_path, corner_tl, corner_tr, corner_bl, corner_br]
        """
        import tempfile
        os.makedirs('/tmp/ai_large_map', exist_ok=True)
        base = os.path.splitext(os.path.basename(image_path))[0]
        paths = []

        with Image.open(image_path) as img:
            w, h = img.size
            # 1. overview：缩放到 ≤OVERVIEW_MAX_EDGE
            overview_path = os.path.join('/tmp/ai_large_map', f"{base}_overview.jpg")
            overview = img.copy()
            if max(w, h) > self.OVERVIEW_MAX_EDGE:
                ratio = self.OVERVIEW_MAX_EDGE / max(w, h)
                overview = overview.resize(
                    (int(w * ratio), int(h * ratio)), Image.Resampling.LANCZOS
                )
            if overview.mode != 'RGB':
                overview = overview.convert('RGB')
            overview.save(overview_path, 'JPEG', quality=90, optimize=True)
            paths.append(overview_path)

            # 2. 四角裁剪（原生分辨率）
            crop_w = min(self.CORNER_CROP_SIZE, w)
            crop_h = min(self.CORNER_CROP_SIZE, h)
            corners = [
                ('tl', (0, 0)),                       # 左上
                ('tr', (w - crop_w, 0)),              # 右上
                ('bl', (0, h - crop_h)),              # 左下
                ('br', (w - crop_w, h - crop_h)),     # 右下
            ]
            for name, (x0, y0) in corners:
                crop_path = os.path.join('/tmp/ai_large_map', f"{base}_corner_{name}.jpg")
                crop = img.crop((x0, y0, x0 + crop_w, y0 + crop_h))
                if crop.mode != 'RGB':
                    crop = crop.convert('RGB')
                crop.save(crop_path, 'JPEG', quality=95, optimize=True)
                paths.append(crop_path)

        return paths

    def analyze_large_map(self, image_path: str, folder_name: str = None) -> Tuple[Optional[Dict], Optional[float], Optional[str]]:
        """大图分区域识别：发送 overview + 4 角落裁剪给 AI。

        适用于拼合后的大图（>6000px），避免单纯缩放丢失角落小字标注。

        Args:
            image_path: 大图路径
            folder_name: 文件夹名（上下文）

        Returns:
            (parsed_data, confidence, error)
        """
        if not self.is_configured():
            return None, None, "AI API 未配置"

        try:
            inputs = self._generate_large_map_inputs(image_path)
            if len(inputs) < 2:
                # 退化到普通识别
                return self.analyze_map_image(image_path, folder_name)

            # 构建多图消息（overview + 4 角落）
            content_blocks = []
            for i, p in enumerate(inputs):
                with open(p, 'rb') as f:
                    b64 = base64.b64encode(f.read()).decode('utf-8')
                if i == 0:
                    label = "这是地图的整体概览图（缩放版）"
                else:
                    label = f"这是地图的一个角落高分辨率裁剪（原生分辨率），用于识别角落小字标注"
                content_blocks.append({
                    "type": "image",
                    "source": {"type": "base64", "media_type": "image/jpeg", "data": b64}
                })
                content_blocks.append({"type": "text", "text": label})

            # 增强 prompt：说明多图策略
            enhanced_prompt = """你是一位专业的历史地图研究专家。我将提供一张地图的整体概览图和4个角落的高分辨率裁剪。

【多图说明】
- 第1张是整体概览图，用于识别大标题、整体布局、主要地理特征
- 后续4张是四角的高分辨率裁剪，用于识别角落的小字类型标注（中国历史地图常在四角标注类型，如"城池图"、"名山图"）

【分析任务】
1. 从概览图识别：大标题、整体布局、地理区域、历史时期
2. 从角落裁剪识别：小字类型标注（城池图/名山图/政区图/水道图等）
3. 综合判断地图类型（角落标注优先）

【地图类型选项】
地形图、政区图、交通图、军事图、城市图、水系图、航海图、专题地图、舆图

【输出格式】
只输出JSON，字符串值内禁止用英文双引号：
{
  "title": "地图标题",
  "historical_period": "历史时期",
  "geographic_regions": ["区域1"],
  "map_type": "类型",
  "cartographer": "",
  "scale": "",
  "description": "描述，注明是否发现角落标注",
  "keywords": "关键词1,关键词2"
}"""
            if folder_name:
                enhanced_prompt = f"【文件夹名】: {folder_name}\n\n{enhanced_prompt}"

            content_blocks.append({"type": "text", "text": enhanced_prompt})

            headers = {
                "x-api-key": self.api_key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json"
            }
            payload = {
                "model": self.MODEL_NAME,
                "max_tokens": 2000,
                "messages": [{"role": "user", "content": content_blocks}]
            }
            if self.MODEL_NAME.startswith('MiniMax'):
                payload["thinking"] = {"type": "adaptive"}

            url = f"{self.api_base_url}/v1/messages"
            response = requests.post(url, headers=headers, json=payload, timeout=(30, 180))
            if response.status_code != 200:
                return None, None, f"API错误({response.status_code}): {response.text[:200]}"

            data = response.json()
            content = data.get("content", [])
            result = ""
            for item in content if isinstance(content, list) else []:
                if isinstance(item, dict) and item.get("type") == "text":
                    result = item.get("text", "")
                    break

            if not result:
                return None, None, "AI返回空结果"

            parsed_data, confidence = self._parse_ai_result(result)
            if parsed_data:
                parsed_data = self._convert_to_simplified(parsed_data)
                return parsed_data, confidence, None
            return None, None, "AI结果解析失败"
        except Exception as e:
            return None, None, f"大图识别失败: {type(e).__name__}: {e}"
        finally:
            # 清理临时裁剪文件
            for p in inputs if 'inputs' in dir() else []:
                try:
                    if os.path.exists(p):
                        os.unlink(p)
                except Exception:
                    pass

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
            # 处理地理区域列表
            regions = data.get('geographic_regions')
            if regions and isinstance(regions, list):
                data['geographic_regions'] = [convert(r, 'zh-cn') if isinstance(r, str) else r for r in regions]
        except ImportError:
            print("[繁简转换] zhconv未安装，跳过繁简转换")
        except Exception as e:
            print(f"[繁简转换] 转换失败: {e}")
        return data

    def _extract_text_by_ocr(self, image_base64: str) -> str:
        """
        使用AI-OCR专业模型提取图片中的所有文字

        Args:
            image_base64: base64编码的图片数据

        Returns:
            提取的文字内容
        """
        # 使用智谱AI的messages endpoint，指定glm-ocr模型
        ocr_url = "https://open.bigmodel.cn/api/paas/v4/messages"

        ocr_prompt = """请仔细识别这张图片中的所有文字，特别注意：
1. 四个角落的文字（可能很小）
2. 顶部中央的大标题
3. 任何地图类型标注（如"城池图"、"名山图"、"政区图"等）

请按位置列出你看到的所有文字：
【顶部中央】：
【右上角】：
【左上角】：
【右下角】：
【左下角】：
【其他】："""

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }

        payload = {
            "model": "glm-ocr",
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:image/jpeg;base64,{image_base64}"
                            }
                        },
                        {
                            "type": "text",
                            "text": ocr_prompt
                        }
                    ]
                }
            ],
            "max_tokens": 2000
        }

        try:
            print("[AI-OCR] 正在调用专业OCR模型...")
            response = requests.post(
                ocr_url,
                headers=headers,
                json=payload,
                timeout=30
            )

            print(f"[AI-OCR] API响应状态码: {response.status_code}")

            if response.status_code == 200:
                result = response.json()
                content = result.get("choices", [{}])[0].get("message", {}).get("content", "")

                if content:
                    print(f"[AI-OCR] 提取成功，长度: {len(content)}")
                    return content.strip()
                else:
                    print("[AI-OCR] 响应格式异常")
                    return ""
            else:
                print(f"[AI-OCR] API错误: {response.status_code}")
                print(f"[AI-OCR] 错误内容: {response.text[:500]}")
                return ""

        except Exception as e:
            print(f"[AI-OCR] 调用失败: {e}")
            import traceback
            traceback.print_exc()
            return ""

    def analyze_map_image(self, image_path: str, folder_name: str = None) -> Tuple[Optional[Dict], Optional[float], Optional[str]]:
        """
        分析地图图片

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

        # 读取并编码图片
        try:
            image_data = self._encode_image(image_path)
        except Exception as e:
            return None, None, f"读取图片失败: {str(e)}"

        # AI-OCR暂时禁用（API endpoint配置中），改用直接分析
        ocr_text = None
        print("[AI分析] 将直接分析图片（OCR功能待配置）")

        # 调用AI API，传入文件名上下文和OCR结果
        try:
            result = self._call_ai_api(image_data, folder_name, filename, ocr_text)
            if result:
                parsed_data, confidence = self._parse_ai_result(result)
                if parsed_data:
                    # 繁体字转简体字（AI可能返回繁体，统一转为大陆简体）
                    parsed_data = self._convert_to_simplified(parsed_data)
                    # 如果AI识别的标题与文件名完全不相关，降低置信度
                    if not self._is_title_relevant(parsed_data.get('title', ''), folder_name, filename):
                        confidence = max(0.3, confidence - 0.5)  # 大幅降低置信度
                    return parsed_data, confidence, None
                else:
                    return None, None, "AI返回结果解析失败（AI返回内容无法解析为JSON，请检查模型和API配置）"
            else:
                return None, None, "AI API返回空结果"
        except Exception as e:
            error_msg = str(e)
            # 提取更友好的错误信息
            if '400' in error_msg and '模型不存在' in error_msg:
                return None, None, f"AI模型不存在: 当前模型={self.MODEL_NAME}, API={self.api_base_url}，请检查 AI_RECOGNITION_MODEL 和 AI_RECOGNITION_API_BASE_URL 环境变量"
            elif '401' in error_msg or 'authentication' in error_msg.lower():
                return None, None, f"AI API认证失败，请检查 API Key 配置（当前使用 {self.api_base_url}）"
            return None, None, f"AI识别失败: {error_msg}"

    def _encode_image(self, image_path: str) -> str:
        """
        将图片编码为base64，用于AI识别

        流程：
        1. 使用 MapImageProcessor 压缩图片（目标约2MB）
        2. 转换为base64
        """
        try:
            from map_api.services.map_image_processor import MapImageProcessor

            # 压缩图片用于AI识别（约2MB）
            compressed_path, was_compressed = MapImageProcessor.compress_for_ai(image_path)

            # 读取并编码为base64
            with open(compressed_path, 'rb') as f:
                image_data = f.read()

            # 清理临时压缩文件
            if was_compressed and os.path.exists(compressed_path):
                try:
                    os.unlink(compressed_path)
                except:
                    pass

            return base64.b64encode(image_data).decode('utf-8')

        except Exception as e:
            print(f"图片处理失败，使用原始数据: {e}")
            # 降级到原始读取方式
            with open(image_path, 'rb') as f:
                image_data = f.read()
            return base64.b64encode(image_data).decode('utf-8')

    def _call_ai_api(self, image_base64: str, folder_name: str = None, filename: str = None, ocr_text: str = None) -> Optional[str]:
        """
        调用MiniMax-M3 API

        Args:
            image_base64: base64编码的图片数据
            folder_name: 文件夹名称（作为上下文）
            filename: 文件名（作为上下文）
            ocr_text: OCR提取的文字内容（作为上下文）

        Returns:
            AI返回的文本内容
        """
        # 构建增强的提示词，包含文件名上下文和OCR结果
        enhanced_prompt = self.RECOGNITION_PROMPT

        context_parts = []
        if folder_name:
            context_parts.append(f"【文件所在文件夹名称】: {folder_name}")
        if filename:
            context_parts.append(f"【图片文件名称】: {filename}")

        context_info = "\n".join(context_parts) if context_parts else ""

        # 准备OCR文字内容
        if ocr_text:
            ocr_section = f"\n{ocr_text}\n"
            print("[AI分析] 将使用OCR提取的文字作为上下文")
        else:
            ocr_section = "\n（OCR未能提取到文字，将仅凭图片分析）\n"

        # 使用Prompt模板，插入OCR文字
        enhanced_prompt = self.RECOGNITION_PROMPT.format(ocr_text=ocr_section)

        # 添加文件名等上下文
        if context_info:
            enhanced_prompt = f"""你是一位专业的历史地图研究专家。请分析这张地图图片，提取以下信息。

{context_info}

{enhanced_prompt}"""

        # Anthropic兼容的API格式（支持 MiniMax / 智谱AI 等）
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
        retry_delay = 2  # 秒

        for attempt in range(max_retries):
            try:
                print(f"API请求尝试 {attempt + 1}/{max_retries}...")
                response = requests.post(
                    url,
                    headers=headers,
                    json=payload,
                    timeout=(30, 120)  # (连接超时, 读取超时)
                )

                print(f"API响应状态码: {response.status_code}")

                if response.status_code != 200:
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
                print(f"API返回数据结构: {list(data.keys()) if isinstance(data, dict) else type(data)}")

                content = data.get("content", [])
                print(f"content字段类型: {type(content)}, 长度: {len(content) if isinstance(content, list) else 'N/A'}")

                # MiniMax-M3 可能返回 thinking + text 两种块，需要找到 text 块
                result = ""
                if isinstance(content, list) and len(content) > 0:
                    for item in content:
                        if isinstance(item, dict):
                            item_type = item.get("type", "")
                            if item_type == "text":
                                result = item.get("text", "")
                                break
                            elif item_type == "thinking":
                                print(f"[thinking块] 长度: {len(item.get('thinking', ''))}")
                    if not result:
                        # 回退：取第一个块的 text 字段
                        first_item = content[0]
                        result = first_item.get("text", "") if isinstance(first_item, dict) else ""
                else:
                    print(f"content格式异常，使用默认值")

                print(f"API返回长度: {len(result)} 字符")
                print(f"API返回前200字符: {result[:200]}")

                # API调用成功后延迟，避免请求过快
                time.sleep(3)
                return result

            except (requests.exceptions.ConnectionError,
                    requests.exceptions.Timeout,
                    requests.exceptions.RequestException) as e:
                error_type = type(e).__name__
                print(f"API请求失败 ({error_type}): {e}")

                if attempt < max_retries - 1:
                    wait_time = retry_delay * (2 ** attempt)  # 指数退避
                    print(f"等待 {wait_time} 秒后重试...")
                    time.sleep(wait_time)
                else:
                    raise Exception(f"API请求失败（已重试{max_retries}次）: {str(e)}")

            except Exception as e:
                import traceback
                print(f"API请求异常: {type(e).__name__}: {e}")
                print(f"异常堆栈: {traceback.format_exc()}")
                raise Exception(f"API请求异常: {str(e)}")

    def _parse_ai_result(self, ai_text: str) -> Tuple[Optional[Dict], Optional[float]]:
        """
        解析AI返回的结果

        Returns:
            (解析后的数据字典, 置信度)
        """
        import re

        # 尝试提取JSON
        json_str = ai_text.strip()

        # 移除可能的markdown代码块标记
        if json_str.startswith("```json"):
            json_str = json_str[7:]
        if json_str.startswith("```"):
            json_str = json_str[3:]
        if json_str.endswith("```"):
            json_str = json_str[:-3]

        json_str = json_str.strip()

        # 记录原始响应用于调试
        print(f"AI返回长度: {len(ai_text)} 字符")
        print(f"AI返回前200字符: {ai_text[:200]}")

        # 第一步：直接尝试解析（最常见的情况，AI返回合法JSON）
        try:
            data = json.loads(json_str)
            print(f"JSON解析成功，包含字段: {list(data.keys())}")
            return self._validate_and_return(data)
        except json.JSONDecodeError:
            pass

        # 第二步：尝试提取 { ... } 范围内的JSON
        start = json_str.find('{')
        end = json_str.rfind('}') + 1
        if start >= 0 and end > start:
            json_candidate = json_str[start:end]
            try:
                data = json.loads(json_candidate)
                print(f"JSON提取后解析成功")
                return self._validate_and_return(data)
            except json.JSONDecodeError:
                pass

        # 第三步：修复AI在JSON字符串值中使用未转义双引号的问题
        # 典型模式: "description": "...未发现"城池图"..." 中的 "城池图" 破坏JSON结构
        # 策略：用正则逐字段提取值，再重新组装合法JSON
        print(f"JSON直接解析失败，尝试修复未转义引号...")
        try:
            fixed_data = self._fix_unescaped_quotes(json_str)
            if fixed_data:
                print(f"JSON修复后解析成功")
                return self._validate_and_return(fixed_data)
        except Exception as e2:
            print(f"JSON修复也失败: {e2}")

        print(f"原始内容: {repr(json_str[:500])}")
        return None, None

    def _validate_and_return(self, data: Dict) -> Tuple[Optional[Dict], Optional[float]]:
        """验证解析后的数据并返回"""
        # 验证必要字段
        required_fields = ['title', 'historical_period', 'geographic_regions',
                         'map_type', 'description', 'keywords']
        for field in required_fields:
            if field not in data:
                data[field] = ''

        # 确保geographic_regions是列表
        if isinstance(data['geographic_regions'], str):
            data['geographic_regions'] = [data['geographic_regions']]

        # 估算置信度（基于填充程度）
        confidence = self._estimate_confidence(data)

        return data, confidence

    def _fix_unescaped_quotes(self, json_str: str) -> Optional[Dict]:
        """
        修复AI返回的JSON中字符串值内包含未转义双引号的问题。

        常见场景: "description": "...未发现"城池图"..."
        策略: 将字符串值内成对出现的短引号内容 "xxx" 替换为 「xxx」
        """
        import re

        # 提取 JSON 范围
        start = json_str.find('{')
        end = json_str.rfind('}') + 1
        if start < 0 or end <= start:
            return None
        json_str = json_str[start:end]

        # 按行处理，识别 "key": "value" 模式
        # 对于每个字符串值，修复其内部的未转义引号
        lines = json_str.split('\n')
        fixed_lines = []

        for line in lines:
            stripped = line.strip()
            # 匹配 "key": "value" 模式（字符串值）
            m = re.match(r'^(\s*"(?:geographic_regions|title|historical_period|map_type|cartographer|scale|description|keywords)"\s*:\s*")(.*)(",?\s*)$', stripped)
            if m:
                prefix = m.group(1)
                value_content = m.group(2)
                suffix = m.group(3)

                # 在值内容中，将成对出现的 "xxx" 替换为 「xxx」
                # 模式：英文双引号包围1-10个非引号字符
                value_content = re.sub(r'"([^"]{1,20})"', r'「\1」', value_content)

                # 重建行，保持缩进
                indent = line[:len(line) - len(line.lstrip())]
                fixed_lines.append(f'{indent}{prefix}{value_content}{suffix}')
            else:
                fixed_lines.append(line)

        fixed_json = '\n'.join(fixed_lines)
        try:
            return json.loads(fixed_json)
        except json.JSONDecodeError:
            # 最后的手段：用正则暴力提取字段
            return self._extract_fields_by_regex(json_str)

    def _extract_fields_by_regex(self, text: str) -> Optional[Dict]:
        """
        当JSON解析完全失败时，用正则从文本中暴力提取各字段值作为最后手段
        """
        import re

        data = {}
        # 提取简单字符串字段
        for field in ['title', 'historical_period', 'map_type', 'cartographer', 'scale', 'keywords']:
            m = re.search(rf'"{field}"\s*:\s*"([^"]*)"', text)
            if m:
                data[field] = m.group(1)

        # 提取 description（可能包含内部引号，使用贪婪+非贪婪混合）
        m = re.search(r'"description"\s*:\s*"(.*?)"\s*,?\s*\n', text, re.DOTALL)
        if not m:
            m = re.search(r'"description"\s*:\s*"(.+)"\s*$', text, re.DOTALL)
        if m:
            data['description'] = m.group(1).strip().rstrip(',')

        # 提取 geographic_regions 数组
        m = re.search(r'"geographic_regions"\s*:\s*\[(.*?)\]', text)
        if m:
            regions = re.findall(r'"([^"]*)"', m.group(1))
            data['geographic_regions'] = regions

        if data.get('title'):
            print(f"正则提取成功: title={data['title']}")
            return data
        return None

    def _estimate_confidence(self, data: Dict) -> float:
        """
        估算识别置信度

        基于数据完整性和质量
        """
        score = 0.0
        max_score = 100.0

        # 标题（必需）- 30分
        if data.get('title') and len(data['title']) > 1:
            score += 30

        # 历史时期 - 15分
        if data.get('historical_period'):
            score += 15

        # 地理区域 - 15分
        if data.get('geographic_regions') and len(data['geographic_regions']) > 0:
            score += 15

        # 地图类型 - 10分
        valid_types = ['地形图', '政区图', '交通图', '军事图', '城市图',
                       '水系图', '航海图', '专题地图', '舆图']
        if data.get('map_type') in valid_types:
            score += 10
        elif data.get('map_type'):
            score += 5

        # 简介质量 - 20分
        desc = data.get('description', '')
        if len(desc) > 50:
            score += 20
        elif len(desc) > 20:
            score += 10
        elif len(desc) > 0:
            score += 5

        # 关键词 - 10分
        keywords = data.get('keywords', '')
        if keywords:
            kw_list = [k.strip() for k in keywords.split(',')]
            if len(kw_list) >= 3:
                score += 10
            elif len(kw_list) >= 1:
                score += 5

        return min(score / max_score, 1.0)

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

    def process_scan_item(self, scan_item) -> Tuple[bool, str]:
        """
        处理单个扫描项

        完整流程：
        1. 切割地图检测与拼装
        2. 图片格式转换（转高清JPG）
        3. 防重复检测
        4. AI识别
        5. 创建地图记录

        Args:
            scan_item: MapScanItem实例

        Returns:
            (是否成功, 错误信息)
        """
        from map_api.models_scan import MapScanItem
        from map_api.models import (
            HistoricalPeriod, GeographicRegion, MapType,
            MapTheme, Cartographer, MapLanguage, ProjectionType, ScaleLevel,
            HistoricalMap
        )
        from map_api.services.image_processor import TileAssembler
        from map_api.services.map_image_processor import MapImageProcessor
        from map_api.services.duplicate_detector import MapDuplicateDetector

        # 标记为处理中
        scan_item.mark_processing()

        # ========== 1. 检查是否为多图模式 ==========
        # 如果同一个文件夹有多个ScanItem，说明这是多图模式，不应该执行拼装
        folder_item_count = scan_item.task.items.filter(folder_path=scan_item.folder_path).count()
        is_multi_image_mode = folder_item_count > 1

        if is_multi_image_mode:
            # 多图模式：跳过拼装检测，直接使用当前图片
            print(f"[多图模式] 文件夹包含{folder_item_count}张图片，跳过拼装检测")
            effective_image = scan_item.image_path
            is_tiled = False
            assembled_image_path = None
        else:
            # 单图模式：执行切割地图检测与拼装
            effective_image = scan_item.image_path
            assembler = TileAssembler(
                ai_api_key=self.api_key,
                ai_base_url=self.api_base_url
            )
            tile_result = assembler.check_and_assemble(
                scan_item.folder_path,
                folder_name=scan_item.folder_name
            )
            if tile_result['message']:
                print(f"[切割检测] {scan_item.folder_name}: {tile_result['message']}")
            effective_image = tile_result['image_path']
            is_tiled = tile_result.get('is_tiled', False)
            assembled_image_path = tile_result.get('assembled_path')  # 拼装文件路径，用于后续清理

        # ========== 2. 图片格式转换（转高清JPG）==========
        # 优先使用扫描阶段预处理好的JPG，避免重复转换
        # 但如果发生了拼装，必须使用拼装后的图片
        safe_title = "".join(c for c in scan_item.folder_name if c.isalnum() or c in ('-', '_', '，', '。', '·'))[:50]

        if is_tiled:
            # 发生了拼装，使用拼装后的JPG（TileAssembler已保存为JPG）
            final_image_path = effective_image
            # 重新计算拼装后图片的哈希
            from map_api.services.map_image_processor import MapImageProcessor
            file_hash = MapImageProcessor._calculate_file_hash(final_image_path)
            was_converted = False  # TileAssembler已经转换为JPG
            print(f"[图片处理] 使用拼装后的JPG: {final_image_path}")
        elif scan_item.processed_jpg_path and os.path.exists(scan_item.processed_jpg_path):
            # 未拼装，使用预处理的JPG
            final_image_path = scan_item.processed_jpg_path
            file_hash = scan_item.original_file_hash
            was_converted = False
            print(f"[图片处理] 使用预处理JPG: {final_image_path}")
        else:
            # 需要转换
            output_filename = f"{safe_title}.jpg"
            process_result = MapImageProcessor.process_for_storage(effective_image, output_filename)

            if not process_result.get('success'):
                scan_item.mark_failed(f"图片处理失败: {process_result.get('error')}")
                return False, f"图片处理失败: {process_result.get('error')}"

            # 获取处理后的图片路径和文件哈希
            final_image_path = process_result['output_path']
            file_hash = process_result.get('file_hash', '')
            was_converted = process_result.get('was_converted', False)

        # ========== 3. AI识别 ==========
        # 注意：防重复检测已在扫描阶段完成（检查原始文件哈希）
        # 这里只需进行AI识别即可
        result, ai_confidence, error = self.analyze_map_image(
            final_image_path,
            folder_name=scan_item.folder_name
        )

        if error:
            scan_item.mark_failed(error)
            return False, error

        if not result:
            scan_item.mark_failed("AI识别返回空结果")
            return False, "AI识别返回空结果"

        # ========== 4. 创建或更新地图记录 ==========
        # 创建或获取分类对象
        period = self._get_or_create_period(result.get('historical_period', '其他'))
        regions = self._get_or_create_regions(result.get('geographic_regions', []))
        map_type = self._get_or_create_map_type(result.get('map_type', '专题地图'))
        cartographer = self._get_or_create_cartographer(result.get('cartographer'))
        language = self._get_or_create_language('中文')

        # 检查是否已有记录需要更新
        existing_map = None
        if file_hash:
            existing_map = HistoricalMap.objects.filter(file_hash=file_hash).first()

        if existing_map:
            # 就地更新已有记录
            existing_map.title = result.get('title', scan_item.folder_name)
            existing_map.subtitle = ''
            existing_map.description = result.get('description', '')
            existing_map.keywords = result.get('keywords', '')
            existing_map.historical_period = period
            existing_map.map_type = map_type
            existing_map.cartographer = cartographer
            existing_map.language = language
            existing_map.publisher = result.get('cartographer', '')
            existing_map.scale = result.get('scale', '')
            existing_map.coverage_area = ', '.join(result.get('geographic_regions', []))
            existing_map.source_path = scan_item.image_path
            existing_map.source_folder = scan_item.folder_name
            map_record = existing_map
            print(f"[更新] 覆盖记录 ID:{existing_map.id} - {existing_map.title}")
        else:
            # 创建新记录
            map_record = HistoricalMap(
                title=result.get('title', scan_item.folder_name),
                subtitle='',
                description=result.get('description', ''),
                keywords=result.get('keywords', ''),
                historical_period=period,
                map_type=map_type,
                cartographer=cartographer,
                language=language,
                publisher=result.get('cartographer', ''),
                scale=result.get('scale', ''),
                coverage_area=', '.join(result.get('geographic_regions', [])),
                file_format='JPG',
                resolution='待测量',
                file_size='待上传',
                color_mode='color',
                file_hash=file_hash,
                source_path=scan_item.image_path,
                source_folder=scan_item.folder_name
            )

        # 保存图片文件
        try:
            # 先保存获取ID（新记录需要ID）
            map_record.save()

            # 生成最终文件名（带ID）
            final_filename = f"{safe_title}_{map_record.id}.jpg"

            # 复制文件到Django FileField
            with open(final_image_path, 'rb') as f:
                map_record.map_file.save(final_filename, File(f), save=False)

            if was_converted:
                print(f"图片已转换并保存: {final_filename}")
            else:
                print(f"图片已保存: {final_filename}")

            # 清理临时文件（只清理本次转换产生的，不清理扫描阶段预处理的）
            if was_converted and os.path.exists(final_image_path):
                try:
                    os.unlink(final_image_path)
                except:
                    pass

            # 清理拼装产生的临时文件（TileAssembler生成的）
            if is_tiled and assembled_image_path and os.path.exists(assembled_image_path):
                try:
                    os.unlink(assembled_image_path)
                    print(f"[清理] 删除拼装临时文件: {assembled_image_path}")
                except:
                    pass

            # 清理扫描阶段的预处理文件（使用后删除）
            if scan_item.processed_jpg_path and os.path.exists(scan_item.processed_jpg_path):
                try:
                    os.unlink(scan_item.processed_jpg_path)
                    # 尝试删除空的临时目录
                    temp_dir = os.path.dirname(scan_item.processed_jpg_path)
                    try:
                        os.rmdir(temp_dir)
                    except:
                        pass
                except:
                    pass

        except Exception as e:
            print(f"图片保存失败: {e}")
            import traceback
            traceback.print_exc()

        # 保存记录（会触发save方法自动处理缩略图和元数据）
        map_record.save()

        # 设置多对多关系
        if regions:
            map_record.geographic_regions.set(regions)

        # 标记完成
        scan_item.mark_completed(result, ai_confidence, map_record)

        return True, ""

    def _get_or_create_period(self, name: str):
        from map_api.models import HistoricalPeriod
        if not name:
            return None
        period, _ = HistoricalPeriod.objects.get_or_create(
            name=name,
            defaults={'description': f'{name}时期', 'order': 0}
        )
        return period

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

    def _get_or_create_map_type(self, name: str):
        from map_api.models import MapType
        if not name:
            name = '专题地图'
        map_type, _ = MapType.objects.get_or_create(
            name=name,
            defaults={'description': f'{name}类', 'order': 0}
        )
        return map_type

    def _get_or_create_cartographer(self, name: str):
        from map_api.models import Cartographer
        if not name:
            return None
        cartographer, _ = Cartographer.objects.get_or_create(
            name=name,
            defaults={'type': 'person', 'description': f'制图者：{name}'}
        )
        return cartographer

    def _get_or_create_language(self, name: str):
        from map_api.models import MapLanguage
        language, _ = MapLanguage.objects.get_or_create(
            name=name,
            defaults={'code': 'zh'}
        )
        return language

    def process_folder_with_word(self, folder_info: dict) -> dict:
        """
        基于Word文档+图片处理地图文件夹
        复用process_scan_item的图片处理、AI调用、入库全套流程

        与process_scan_item的区别：
        - 标题和描述来自Word（人工确认，优先级最高）
        - AI只负责分类（map_type、period、keywords）
        - 遇到重复hash时，删除旧记录用Word版本覆盖

        Args:
            folder_info: {
                'folder_name', 'folder_path',
                'docx_path', 'image_files'
            }

        Returns:
            {'success', 'map_id', 'title', 'map_type', 'duration', 'error'}
        """
        import time
        from docx import Document
        from map_api.models import HistoricalMap
        from map_api.services.map_image_processor import MapImageProcessor

        start_time = time.time()
        folder_name = folder_info['folder_name']
        folder_path = folder_info['folder_path']

        try:
            # ===== 1. 读取Word =====
            word_title, word_description = self._read_word_doc(folder_info['docx_path'])
            if not word_title:
                return {'success': False, 'error': 'Word文档无标题', 'duration': time.time() - start_time}

            print(f"[Word导入] {folder_name} → {word_title}")

            # ===== 2. 选主图 =====
            image_files = folder_info.get('image_files', [])
            if not image_files:
                return {'success': False, 'error': '无图片文件', 'duration': time.time() - start_time}

            main_image = self._select_main_image(folder_path, image_files, word_title)
            if not main_image or not os.path.exists(main_image):
                return {'success': False, 'error': f'主图不存在', 'duration': time.time() - start_time}

            # ===== 3. 图片处理（复用已有逻辑） =====
            safe_title = "".join(c for c in word_title if c.isalnum() or c in ('-', '_', '（', '）', '·'))[:50]
            process_result = MapImageProcessor.process_for_storage(main_image, f"{safe_title}_temp.jpg")

            if not process_result.get('success'):
                return {'success': False, 'error': f"图片处理失败: {process_result.get('error')}", 'duration': time.time() - start_time}

            final_image_path = process_result['output_path']
            file_hash = process_result.get('file_hash', '')
            was_converted = process_result.get('was_converted', False)

            # ===== 4. 去重 → 覆盖旧记录 =====
            if file_hash:
                existing = HistoricalMap.objects.filter(file_hash=file_hash).first()
                if existing:
                    print(f"  [覆盖] 替换AI识别: {existing.title} → {word_title} (ID:{existing.id})")
                    existing.delete()

            # ===== 5. AI分析（图片+Word上下文） =====
            result, ai_confidence, error = self._analyze_with_word_context(
                final_image_path, word_title, word_description, folder_name
            )

            if error or not result:
                # AI失败时用Word内容+默认分类
                print(f"  [AI警告] {error}，使用Word内容+默认分类")
                result = {
                    'map_type': '舆图', 'historical_period': '',
                    'geographic_regions': [], 'keywords': ''
                }
                ai_confidence = 0.3

            # ===== 6. 入库（复用已有的_get_or_create逻辑） =====
            period = self._get_or_create_period(result.get('historical_period', ''))
            regions = self._get_or_create_regions(result.get('geographic_regions', []))
            map_type = self._get_or_create_map_type(result.get('map_type', '舆图'))
            language = self._get_or_create_language('中文')

            # 描述：Word原文 + AI补充
            full_description = word_description
            supplement = result.get('supplement', '')
            if supplement:
                full_description = f"{word_description}\n\n[图片观察]{supplement}"

            map_record = HistoricalMap(
                title=word_title,
                subtitle='',
                description=full_description,
                keywords=result.get('keywords', ''),
                historical_period=period,
                map_type=map_type,
                cartographer=None,
                language=language,
                publisher='',
                scale='',
                coverage_area=', '.join(result.get('geographic_regions', [])),
                file_format='JPG',
                resolution='待测量',
                file_size='待上传',
                color_mode='color',
                file_hash=file_hash,
                source_path=main_image,
                source_folder=folder_name,
            )

            map_record.save()

            # 保存图片文件
            final_filename = f"{safe_title}_{map_record.id}.jpg"
            with open(final_image_path, 'rb') as f:
                map_record.map_file.save(final_filename, File(f), save=False)

            if was_converted and os.path.exists(final_image_path):
                os.unlink(final_image_path)

            map_record.save()
            if regions:
                map_record.geographic_regions.set(regions)

            duration = time.time() - start_time
            print(f"  [完成] ID:{map_record.id} {map_type.name} ({duration:.1f}s)")

            return {
                'success': True, 'map_id': map_record.id,
                'title': word_title, 'map_type': map_type.name,
                'duration': duration, 'ai_result': result,
            }

        except Exception as e:
            import traceback
            traceback.print_exc()
            return {'success': False, 'error': str(e), 'duration': time.time() - start_time}

    def _read_word_doc(self, docx_path: str) -> tuple:
        """读取Word文档，返回(title, description)"""
        import re
        doc = Document(docx_path)
        paragraphs = [p.text.strip() for p in doc.paragraphs if p.text.strip()]

        raw_title = paragraphs[0] if paragraphs else ''
        description = paragraphs[1] if len(paragraphs) > 1 else ''

        # 清理标题
        title = raw_title
        # 去掉 "数字、《xxx》释文" 格式
        m = re.match(r'^\d+[、.]\s*《(.+?)》', title)
        if m:
            title = m.group(1)
        else:
            m = re.match(r'^《(.+?)》', title)
            if m:
                title = m.group(1)
        # 去掉 "数字.释图-" 格式
        m = re.match(r'^\d+\.释图[-—]?(.+)', title)
        if m:
            title = m.group(1)
        # 去掉释文后缀
        title = re.sub(r'[·]*\s*释文\s*$', '', title)

        return title.strip(), description

    def _select_main_image(self, folder_path, image_files, title):
        """选择主图：同名匹配 > 最大文件 > 第一张"""
        import re
        title_clean = re.sub(r'[（）()\s]', '', title)
        for img in image_files:
            img_clean = re.sub(r'[（）()\s]', '', os.path.splitext(img)[0])
            if title_clean and title_clean in img_clean:
                return os.path.join(folder_path, img)
        best = max(image_files, key=lambda f: os.path.getsize(os.path.join(folder_path, f)))
        return os.path.join(folder_path, best)

    def _analyze_with_word_context(self, image_path, word_title, word_description, folder_name):
        """AI分析（图片+Word上下文），只做分类，不生成title/description"""
        from map_api.services.map_image_processor import MapImageProcessor

        # 复用已有的图片压缩和编码逻辑
        compressed_path, was_compressed = MapImageProcessor.compress_for_ai(image_path)
        image_base64 = self._prepare_image_base64(compressed_path)

        # 构建带Word上下文的提示词
        prompt = f"""你是一位专业的历史地图研究专家。

【人工确认的信息】
标题: {word_title}
描述: {word_description}

请结合以上人工确认的信息和图片内容，完成以下分类任务：

1. **地图类型**(map_type)：优先根据描述判断，从以下选：政区图、城市图、地形图、水系图、交通图、军事图、航海图、专题地图、舆图
2. **历史时期**(historical_period)：从描述文字中提取具体年代
3. **地理区域**(geographic_regions)：提取涉及的地理区域
4. **关键词**(keywords)：3-5个核心关键词，逗号分隔
5. **图片补充**(supplement)：图片中观察到但描述中未提及的细节

请严格按JSON格式输出：
{{"map_type":"类型","historical_period":"时期","geographic_regions":["区域1"],"keywords":"关键词","supplement":"补充"}}"""

        headers = {
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json"
        }

        payload = {
            "model": self.MODEL_NAME,
            "max_tokens": 1000,
            "messages": [{
                "role": "user",
                "content": [
                    {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": image_base64}},
                    {"type": "text", "text": prompt}
                ]
            }]
        }

        try:
            import requests
            response = requests.post(
                f"{self.api_base_url}/v1/messages",
                headers=headers, json=payload, timeout=60
            )
            if response.status_code != 200:
                return None, 0, f"API错误 {response.status_code}"

            data = response.json()
            ai_text = data['content'][0]['text']

            # 复用已有的JSON解析逻辑
            parsed = self._parse_ai_response(ai_text)
            if parsed:
                return parsed, 0.8, None
            return None, 0, 'JSON解析失败'

        except Exception as e:
            return None, 0, str(e)
