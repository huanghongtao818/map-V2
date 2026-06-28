"""
元数据解析服务

优先级：
  1. Word 文档（.docx）→ 标题/描述以 Word 为准，AI 仅补分类
  2. AI 识别 → 调用 MapAIAnalyzer
  3. 文件夹名兜底解析 → 正则提取年份+标题

提供：
  - parse_folder_name(folder_name) → {year, title, source_note?}
  - resolve_metadata(folder_path, image_path, ai_analyzer) → 完整元数据
"""
import os
import re
from typing import Dict, Optional, Tuple

from .word_importer import WordMapImporter


_FOLDER_NAME_RE = re.compile(r'^(\d{4})\s*(.+?)(\d*)$')
# 括号内来源标注（中英文括号）
_PAREN_RE = re.compile(r'[（(]([^)）]*)[)）]')


def parse_folder_name(folder_name: str) -> Dict:
    """从文件夹名解析年份和标题。

    示例：
      "1933汉口市全图3" → {year: 1933, title: "汉口市全图"}
      "1735武昌（法）1" → {year: 1735, title: "武昌", source_note: "法"}
      "乾隆湖北巡抚..." → {year: None, title: "乾隆湖北巡抚..."}

    Args:
        folder_name: 文件夹名

    Returns:
        {year: int|None, title: str, source_note?: str}
    """
    name = folder_name.strip()
    m = _FOLDER_NAME_RE.match(name)
    if not m:
        return {'year': None, 'title': name}

    year_str, body, trailing = m.groups()
    try:
        year = int(year_str)
    except ValueError:
        year = None

    # 提取括号内来源标注
    source_note = None
    paren_match = _PAREN_RE.search(body)
    if paren_match:
        source_note = paren_match.group(1).strip()
        # 去掉括号部分
        body = _PAREN_RE.sub('', body)

    title = body.strip()
    # 去掉末尾可能残留的空格和数字（trailing 已由正则捕获，但 body 内可能还有）
    title = re.sub(r'\s+', '', title)

    result = {'year': year, 'title': title or name}
    if source_note:
        result['source_note'] = source_note
    return result


def resolve_metadata(
    folder_path: str,
    image_path: str,
    ai_analyzer=None,
) -> Dict:
    """解析地图元数据，优先 Word → AI → 文件夹名兜底。

    Args:
        folder_path: 地图文件夹路径
        image_path: 代表图路径（供 AI 识别）
        ai_analyzer: MapAIAnalyzer 实例（可 mock）

    Returns:
        {
            title, description, year?, source: 'word'|'ai'|'folder_name',
            map_type?, historical_period?, geographic_regions?,
            ai_confidence?, ai_result?
        }
    """
    # 1. 查找 .docx
    docx_path = _find_docx(folder_path)

    if docx_path:
        # Word 优先：标题/描述来自 Word，不调 AI 取标题
        importer = WordMapImporter()
        word_data = importer.read_word_doc(docx_path)
        result = {
            'title': word_data.get('title', ''),
            'description': word_data.get('description', ''),
            'source': 'word',
            'docx_path': docx_path,
        }
        # AI 仅补充分类（可选，不阻塞）。Word 优先时不调 AI 取标题。
        # 注：当前 MapAIAnalyzer 只有 analyze_map_image（含标题），
        # Word 优先场景下不调用它以避免覆盖 Word 标题。
        # 如未来需要 AI 补分类，可单独实现 classify_only 方法。
        return result

    # 2. 无 Word → AI 识别
    if ai_analyzer and ai_analyzer.is_configured():
        try:
            # 大图分区域识别（拼合后 >6000px 时走 overview + 角落裁剪）
            if hasattr(ai_analyzer, 'analyze_large_map') and _is_large_map(image_path):
                ai_data, confidence, err = ai_analyzer.analyze_large_map(
                    image_path, os.path.basename(folder_path)
                )
            else:
                ai_data, confidence, err = ai_analyzer.analyze_map_image(
                    image_path, os.path.basename(folder_path)
                )
            if ai_data:
                return {
                    'title': ai_data.get('title') or parse_folder_name(os.path.basename(folder_path))['title'],
                    'description': ai_data.get('description', ''),
                    'year': ai_data.get('year'),
                    'map_type': ai_data.get('map_type'),
                    'historical_period': ai_data.get('historical_period'),
                    'geographic_regions': ai_data.get('geographic_regions'),
                    'source': 'ai',
                    'ai_confidence': confidence,
                    'ai_result': ai_data,
                }
        except Exception:
            pass  # AI 失败，走兜底

    # 3. 文件夹名兜底
    parsed = parse_folder_name(os.path.basename(folder_path))
    return {
        'title': parsed['title'],
        'description': '',
        'year': parsed.get('year'),
        'source': 'folder_name',
        'source_note': parsed.get('source_note'),
    }


def _find_docx(folder_path: str) -> Optional[str]:
    """在文件夹中查找 .docx 文件（跳过 ~$ 临时文件）"""
    if not os.path.isdir(folder_path):
        return None
    for f in os.listdir(folder_path):
        if f.lower().endswith('.docx') and not f.startswith('~$') and not f.startswith('.'):
            return os.path.join(folder_path, f)
    return None


def _is_large_map(image_path: str, threshold: int = 6000) -> bool:
    """判断图片是否为大图（拼合后常见 >6000px），需分区域识别。"""
    try:
        from PIL import Image
        with Image.open(image_path) as img:
            w, h = img.size
            return max(w, h) > threshold
    except Exception:
        return False
