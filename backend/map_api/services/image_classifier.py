"""
图片分类器：基于文件名模式判断 MapImage 是切图(tile)还是独立地图(independent)

三层分类策略：
  tile       — 明确切图（位置词分幅），不调 AI
  independent — 明确独立地图（含年份+地名），直接拆分
  ambiguous  — 待定（纯编号、CM1U/IMG序列等），需 AI 判断

重要：纯编号(001/002)和CM1U/IMG序列不能简单判为切图！
  - 纯编号可能是图集/志书的独立页面（如 ID=8336 清代交通图，43张编号页面均为独立地图）
  - CM1U/IMG 序列可能包含不同地图的切图子组（如 ID=8301 日制汉口全图素材，
    CM1U0621-0646 是一组切图，CM1U0647-0655 是另一组切图）
  - 只有位置词(左上/右上/中下等)才是明确的"同一地图分幅"标志
"""
import os
import re
from collections import Counter, defaultdict
from typing import Dict, List, Optional, Tuple

# ──────────────────────────────────────────────
# 明确切图模式（只有位置词是真正确定的切图标志）
# 其他模式一律走 ambiguous → AI 判断
# ──────────────────────────────────────────────

TILE_POSITION_WORDS = ['左上', '右上', '右下', '左下', '中上', '中下', '正面', '背面']


def _has_position_word(basename: str) -> bool:
    """检查文件名是否包含位置词（切图分幅标志）"""
    for word in TILE_POSITION_WORDS:
        # 位置词必须作为文件名的开头或跟在分隔符后
        # 避免误判如"左上角村地图"这种含位置词的正常地名
        # 但实际上正常地图名很少以位置词开头，而切图文件名就是"左上.tif"、"右上1.tif"
        if basename.startswith(word):
            return True
        if re.match(rf'^.*[_\-\s]{word}', basename):
            return True
    return False


# ──────────────────────────────────────────────
# 独立地图文件名指示（命中 → independent）
# ──────────────────────────────────────────────

# 年份模式（1500-2025）
YEAR_PATTERN = re.compile(r'(?:1[5-9]\d{2}|20[0-2]\d)')

# 地理关键词
GEO_KEYWORDS = [
    '府', '县', '省', '城', '镇', '江', '河', '湖', '海', '山',
    '堤', '桥', '路', '街', '港', '埠', '洲', '湾', '渡', '口',
    '垸', '堡', '寨', '关', '隘',
]

# 地图相关词汇
MAP_KEYWORDS = [
    '地图', '舆图', '全图', '详图', '略图', '示意图', '要图',
    '分区图', '分县图', '城池图', '堤防图', '形势图', '路线图',
    '街市图', '市街图', '地形图', '地质图', '驻防图', '布防图',
    '配备图', '阵地图', '港口图', '水道图', '航道图',
]


def _has_chinese(text: str) -> bool:
    """检查字符串是否包含中文字符"""
    return bool(re.search(r'[一-鿿]', text))


def _chinese_char_count(text: str) -> int:
    """统计中文字符数"""
    return len(re.findall(r'[一-鿿]', text))


def _extract_prefix_and_number(basename: str) -> Tuple[str, Optional[str]]:
    """
    从文件名（无扩展名）提取前缀和尾部数字。
    '1935九江县全圖' → ('1935九江县全圖', None)
    '五镇三珠1' → ('五镇三珠', '1')
    'CM1U5239' → ('CM1U', '5239')
    '001' → ('', '001')
    """
    m = re.match(r'^(.+?)[\s_\-]?(\d+)$', basename)
    if m:
        prefix = m.group(1).rstrip('_- ')
        number = m.group(2)
        if prefix:  # 有非空前缀
            return prefix, number
        else:  # 纯数字
            return '', number
    return basename, None


def classify_image_by_filename(fname: str) -> str:
    """
    基于文件名分类图片。

    Args:
        fname: 文件名（含扩展名，如 '1935九江县全圖.jpg'）

    Returns:
        'tile' | 'independent' | 'ambiguous'

    分类逻辑：
      tile       — 位置词分幅（左上/右上/中下等开头的文件名）
      independent — 含年份+中文地名，或含地图/地理关键词
      ambiguous  — 其余所有情况（纯编号、CM1U/IMG、哈希名等均走 AI）
    """
    basename = os.path.splitext(fname)[0]

    # ── 规则 1：位置词 → tile（最确定的切图标志）──
    if _has_position_word(basename):
        return 'tile'

    # ── 规则 2：独立地图特征 → independent ──
    # 2a: 含年份+中文字符(≥2字)
    has_year = bool(YEAR_PATTERN.search(basename))
    chinese_len = _chinese_char_count(basename)
    if has_year and chinese_len >= 2:
        return 'independent'

    # 2b: 含地理关键词且文件名足够长（>4字符）
    if len(basename) > 4:
        for kw in GEO_KEYWORDS:
            if kw in basename:
                return 'independent'

    # 2c: 含地图相关词
    for kw in MAP_KEYWORDS:
        if kw in basename:
            return 'independent'

    # ── 规则 3：其余 → ambiguous（需 AI 判断）──
    # 这包括：纯编号(001/002)、CM1U/IMG序列、下载编号、扫描编号、
    # 未标题、哈希名、PPN编号、QQ/微信图片、随机字母数字串等
    # 这些都不能简单判为切图——它们可能是独立地图（如志书页面），
    # 也可能是切图子组的一部分，需要 AI 看图判断
    return 'ambiguous'


def _extract_common_prefix_group(basenames: List[str]) -> Dict[str, List[int]]:
    """
    将文件名按"前缀+数字"分组。

    Returns:
        {prefix: [index_in_basenames_list, ...]}
    """
    groups = defaultdict(list)
    for i, bn in enumerate(basenames):
        prefix, number = _extract_prefix_and_number(bn)
        # 只分组有数字后缀的，且前缀有实际内容
        if number is not None and len(prefix) >= 2:
            groups[prefix].append(i)
    return dict(groups)


def classify_record_images(map_images) -> Dict:
    """
    对一条多图记录的所有图片进行分类。

    Args:
        map_images: MapImage QuerySet（一条 HistoricalMap 的所有图片）

    Returns:
        {
            'tile_pages': [page_number, ...],
            'independent_pages': [page_number, ...],
            'ambiguous_pages': [page_number, ...],
            'groups': [
                {'prefix': str, 'pages': [int, ...], 'count': int, 'classification': str},
                ...
            ],
            'images': [
                {'page_number': int, 'filename': str, 'classification': str},
                ...
            ],
        }
    """
    # 收集图片信息
    image_infos = []
    for img in map_images.order_by('page_number'):
        fname = os.path.basename(img.original_path or '') if img.original_path else ''
        if not fname and img.image:
            fname = os.path.basename(img.image.name)
        classification = classify_image_by_filename(fname)
        image_infos.append({
            'page_number': img.page_number,
            'filename': fname,
            'basename': os.path.splitext(fname)[0] if fname else '',
            'classification': classification,
        })

    # ── 同前缀分组：检测"五镇三珠1/2/3"模式 ──
    # 如果多张图片共享同一中文前缀且仅尾数不同，它们很可能是同一地图的切图
    # 但注意：也可能是同一系列的不同地图（如"汉口武昌汉阳城市图1-19"可能是19幅独立图）
    # 这里仅标记分组信息，不改变 individual classification —— 具体判断留给 AI
    basenames = [info['basename'] for info in image_infos]
    prefix_groups = _extract_common_prefix_group(basenames)

    # 构建分组信息（用于报告和后续 AI 判断）
    group_list = []
    for prefix, indices in sorted(prefix_groups.items()):
        if len(indices) >= 2:
            pages = [image_infos[i]['page_number'] for i in indices]
            classifications = set(image_infos[i]['classification'] for i in indices)
            group_list.append({
                'prefix': prefix,
                'pages': sorted(pages),
                'classification': ','.join(sorted(classifications)),
                'count': len(indices),
            })

    # 汇总
    tile_pages = []
    independent_pages = []
    ambiguous_pages = []

    for info in image_infos:
        cls = info['classification']
        pn = info['page_number']
        if cls == 'tile':
            tile_pages.append(pn)
        elif cls == 'independent':
            independent_pages.append(pn)
        else:
            ambiguous_pages.append(pn)

    return {
        'tile_pages': sorted(tile_pages),
        'independent_pages': sorted(independent_pages),
        'ambiguous_pages': sorted(ambiguous_pages),
        'groups': group_list,
        'images': image_infos,
    }
