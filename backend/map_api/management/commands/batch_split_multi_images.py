"""
批量拆分多图记录中的独立地图

三阶段执行：
  Phase 1: 文件名分类（无 AI 调用）
  Phase 2: AI 判断（对 ambiguous 图片，可选）
  Phase 3: 执行拆分

用法:
    # 仅输出分类报告
    python manage.py batch_split_multi_images --dry-run

    # 不调 AI，用文件名作标题拆分
    python manage.py batch_split_multi_images --skip-ai

    # 小规模测试
    python manage.py batch_split_multi_images --max-records 3 --skip-ai

    # 指定记录
    python manage.py batch_split_multi_images --record-ids 470,572,894 --skip-ai

    # 带 AI 判断（对 ambiguous 图片）
    python manage.py batch_split_multi_images --delay 3
"""
import os
import time
import logging

from django.core.management.base import BaseCommand
from django.db import transaction

from map_api.models import HistoricalMap, MapImage
from map_api.services.image_classifier import classify_record_images
from map_api.services.map_splitter import split_image_from_record

logger = logging.getLogger(__name__)


# ──────────────────────────────────────────────
# 非地图标题关键词（命中则不拆分）
# ──────────────────────────────────────────────
NON_MAP_TITLE_KEYWORDS = [
    '总序', '序言', '序', '前言', '导言', '引言',
    '目录', '目次', '凡例', '编例', '编辑说明', '出版说明',
    '扉页', '书名页', '版权页', '封底', '封皮',
    '附录', '附表', '附图', '索引',
    '跋', '后记', '结语',
]

# 地图相关关键词（标题或描述中出现则倾向于地图）
MAP_INDICATOR_KEYWORDS = [
    '图', '地图', '舆图', '全图', '详图', '略图', '示意图', '要图',
    '平面图', '立面图', '剖面图', '断面图',
    '分区图', '分县图', '城池图', '堤防图',
    '形势图', '路线图', '街市图', '市街图',
    '地形图', '地质图', '驻防图', '布防图',
    '配备图', '阵地图', '港口图', '水道图', '航道图',
    '测绘', '比例尺', '方位', '经纬',
]


def _is_non_map_title(title: str) -> bool:
    """检查标题是否明确不是地图（如总序、扉页、目录等）"""
    if not title:
        return False
    for kw in NON_MAP_TITLE_KEYWORDS:
        if kw in title:
            return True
    # 纯数字标题也不是地图（可能是页码）
    import re
    if re.match(r'^[\d\s]+$', title.strip()):
        return True
    return False


def _looks_like_map(title: str, description: str) -> bool:
    """检查标题和描述是否看起来像地图内容"""
    combined = f'{title} {description}'
    for kw in MAP_INDICATOR_KEYWORDS:
        if kw in combined:
            return True
    return False


class Command(BaseCommand):
    help = '批量拆分多图记录中的独立地图：分类 → AI判断 → 拆分'

    def add_arguments(self, parser):
        parser.add_argument(
            '--dry-run', action='store_true',
            help='仅输出分类报告，不执行拆分',
        )
        parser.add_argument(
            '--skip-ai', action='store_true',
            help='跳过 AI 判断，用文件名作标题拆分（快速模式）',
        )
        parser.add_argument(
            '--max-records', type=int, default=0,
            help='最多处理 N 条记录（0=全部）',
        )
        parser.add_argument(
            '--record-ids', type=str, default='',
            help='仅处理指定 ID 的记录（逗号分隔，如 470,572,894）',
        )
        parser.add_argument(
            '--delay', type=float, default=3.0,
            help='AI 调用间隔秒数（默认 3）',
        )
        parser.add_argument(
            '--min-images', type=int, default=2,
            help='仅处理图片数 ≥ N 的记录（默认 2）',
        )

    def handle(self, *args, **options):
        dry_run = options['dry_run']
        skip_ai = options['skip_ai']
        max_records = options['max_records']
        record_ids_str = options['record_ids']
        delay = options['delay']
        min_images = options['min_images']

        # ── 查询多图记录 ──
        queryset = HistoricalMap.objects.all()

        if record_ids_str:
            record_ids = [int(x.strip()) for x in record_ids_str.split(',') if x.strip()]
            queryset = queryset.filter(id__in=record_ids)
        else:
            # 只取有多图的记录
            multi_ids = []
            for m in queryset.iterator():
                if m.images.count() >= min_images:
                    multi_ids.append(m.id)
            queryset = HistoricalMap.objects.filter(id__in=multi_ids)

        queryset = queryset.order_by('id')

        if max_records > 0:
            queryset = queryset[:max_records]

        total_records = queryset.count()

        self.stdout.write('=' * 70)
        self.stdout.write(self.style.SUCCESS(
            f'批量多图拆分 | 记录数: {total_records} | '
            f'dry-run: {dry_run} | skip-ai: {skip_ai}'
        ))
        self.stdout.write('=' * 70)

        # ── 统计 ──
        total_tiles = 0
        total_independent = 0
        total_ambiguous = 0
        total_split = 0
        total_errors = 0

        for i, source_map in enumerate(queryset.iterator(), start=1):
            image_count = source_map.images.count()
            if image_count < min_images:
                continue

            # Phase 1: 文件名分类
            classification = classify_record_images(source_map.images.all())
            tile_count = len(classification['tile_pages'])
            indep_count = len(classification['independent_pages'])
            ambig_count = len(classification['ambiguous_pages'])

            total_tiles += tile_count
            total_independent += indep_count
            total_ambiguous += ambig_count

            # 记录级分类
            if tile_count == image_count:
                record_type = '全部切图'
            elif indep_count + ambig_count == image_count:
                record_type = '全部可拆'
            else:
                record_type = '混合'

            self.stdout.write(f'\n[{i}/{total_records}] ID={source_map.id} '
                              f'"{source_map.title[:30]}" ({image_count}张) '
                              f'[{record_type}]')
            self.stdout.write(f'  切图={tile_count} 独立={indep_count} '
                              f'待定={ambig_count}')

            # 显示几个独立/待定的文件名
            for info in classification['images']:
                if info['classification'] == 'independent':
                    self.stdout.write(f'  [独立] page_{info["page_number"]}: '
                                      f'{info["filename"][:50]}')
                    if indep_count > 10:
                        # 只显示前5个独立
                        shown = sum(1 for x in classification['images']
                                    if x['classification'] == 'independent'
                                    and x['page_number'] <= info['page_number'])
                        if shown >= 5:
                            remaining = indep_count - 5
                            self.stdout.write(f'  ... +{remaining} more independent')
                            break

            for info in classification['images']:
                if info['classification'] == 'ambiguous':
                    self.stdout.write(f'  [待定] page_{info["page_number"]}: '
                                      f'{info["filename"][:50]}')
                    if ambig_count > 10:
                        shown = sum(1 for x in classification['images']
                                    if x['classification'] == 'ambiguous'
                                    and x['page_number'] <= info['page_number'])
                        if shown >= 5:
                            remaining = ambig_count - 5
                            self.stdout.write(f'  ... +{remaining} more ambiguous')
                            break

            if dry_run:
                # 统计预估
                estimated_splits = indep_count
                if not skip_ai:
                    estimated_splits += ambig_count  # 假设 AI 会将部分 ambiguous 判为 independent
                self.stdout.write(f'  → 预估拆分: {estimated_splits} 张')
                continue

            # ── Phase 2: AI 判断 ambiguous 图片 ──
            ai_results = {}  # page_number -> ai_data
            if not skip_ai and ambig_count > 0:
                from map_api.services.ai_analyzer_v2 import MapAIAnalyzerV2

                analyzer = MapAIAnalyzerV2()
                if not analyzer.is_configured():
                    self.stdout.write(self.style.WARNING(
                        '  AI 服务未配置，跳过 ambiguous 图片的 AI 判断'))
                else:
                    self.stdout.write(f'  AI 判断 {ambig_count} 张待定图片...')
                    for info in classification['images']:
                        if info['classification'] != 'ambiguous':
                            continue
                        pn = info['page_number']
                        try:
                            map_image = MapImage.objects.get(
                                map=source_map, page_number=pn)
                            image_path = map_image.image.path
                        except Exception as e:
                            self.stdout.write(self.style.WARNING(
                                f'    page_{pn}: 图片文件不存在 - {e}'))
                            continue

                        total_pages = source_map.images.count()
                        folder_name = source_map.source_folder or ''

                        try:
                            page_data, error = analyzer._analyze_single_page_detailed(
                                image_path, pn, total_pages, folder_name
                            )
                        except Exception as e:
                            self.stdout.write(self.style.WARNING(
                                f'    page_{pn}: AI 识别异常 - {e}'))
                            time.sleep(delay)
                            continue

                        if error or not page_data:
                            self.stdout.write(self.style.WARNING(
                                f'    page_{pn}: AI 识别失败 - {error}'))
                            time.sleep(delay)
                            continue

                        page_type = page_data.get('page_type', '')
                        ai_title = page_data.get('title', '')
                        ai_description = page_data.get('description', '')
                        ai_map_type = page_data.get('map_type', '')

                        # AI 判断逻辑（保守策略：只有确认是实质地图才拆分）
                        is_independent = False

                        # 1. 排除：明确不是地图的页面
                        NON_MAP_PAGE_TYPES = ('text_page', 'contents', 'back_cover')
                        if page_type in NON_MAP_PAGE_TYPES:
                            is_independent = False
                        # 2. 排除：标题含非地图关键词（总序/扉页/目录/前言等）
                        elif _is_non_map_title(ai_title):
                            is_independent = False
                        # 3. 确认：page_type 为 cover → 完整地图封面
                        elif page_type == 'cover':
                            is_independent = True
                        # 4. 确认：page_type 为 atlas_page 且 AI 识别出地图类型
                        elif page_type == 'atlas_page' and ai_map_type:
                            is_independent = True
                        # 5. 确认：无 page_type 但有标题和描述，且描述提到地图内容
                        elif page_type == '' and ai_title and _looks_like_map(ai_title, ai_description):
                            is_independent = True

                        if is_independent:
                            # 更新 classification
                            for img_info in classification['images']:
                                if img_info['page_number'] == pn:
                                    img_info['classification'] = 'independent'
                                    break
                            # 保存 AI 结果供 Phase 3 使用
                            ai_results[pn] = {
                                'title': page_data.get('title', ''),
                                'subtitle': page_data.get('subtitle', ''),
                                'description': page_data.get('description', ''),
                                'keywords': page_data.get('keywords', ''),
                                'historical_period': page_data.get('historical_period', ''),
                                'map_type': page_data.get('map_type', ''),
                                'geographic_regions': page_data.get('geographic_regions', []),
                                'cartographer': page_data.get('cartographer', ''),
                                'language': page_data.get('language', ''),
                                'scale': page_data.get('scale', ''),
                                'publisher': page_data.get('publisher', ''),
                                'coverage_area': page_data.get('coverage_area', ''),
                                'projection': page_data.get('projection', ''),
                                'publication_date': page_data.get('publication_date', ''),
                                'version': page_data.get('version', ''),
                                'related_events': page_data.get('related_events', ''),
                                'cultural_context': page_data.get('cultural_context', ''),
                                'color_mode': page_data.get('color_mode', ''),
                            }
                            # 同时更新 MapImage 的 page_type/page_description
                            try:
                                map_image.page_type = page_type
                                map_image.page_description = page_data.get('description', '')
                                map_image.page_keywords = page_data.get('keywords', '')
                                map_image.save(update_fields=[
                                    'page_type', 'page_description', 'page_keywords'])
                            except Exception:
                                pass

                            self.stdout.write(f'    page_{pn}: AI判定=独立 '
                                              f'标题="{ai_title[:20]}"')
                        else:
                            self.stdout.write(f'    page_{pn}: AI判定=非地图 '
                                              f'type={page_type}')

                        time.sleep(delay)

            # ── Phase 3: 执行拆分 ──
            # 重新获取当前源记录（可能已被 AI 阶段修改）
            try:
                source_map = HistoricalMap.objects.get(id=source_map.id)
            except HistoricalMap.DoesNotExist:
                self.stdout.write(self.style.ERROR('  源记录已不存在，跳过'))
                continue

            # 收集需要拆分的页码（从最大开始，反向拆分避免重编号问题）
            pages_to_split = []
            for info in classification['images']:
                if info['classification'] == 'independent':
                    pages_to_split.append(info['page_number'])
            pages_to_split.sort(reverse=True)

            if not pages_to_split:
                self.stdout.write(f'  无需拆分')
                continue

            self.stdout.write(f'  开始拆分 {len(pages_to_split)} 张图片...')

            for pn in pages_to_split:
                # 每次重新获取源记录（因为拆分会改变剩余图片）
                try:
                    source_map = HistoricalMap.objects.get(id=source_map.id)
                except HistoricalMap.DoesNotExist:
                    break

                if source_map.images.count() <= 1:
                    # 只剩1张，无法再拆
                    self.stdout.write(f'    page_{pn}: 源记录只剩1张，停止拆分')
                    break

                # 获取 AI 数据（如果有）
                ai_data = ai_results.get(pn)

                # 执行拆分
                result = split_image_from_record(
                    source_map=source_map,
                    page_number=pn,
                    ai_data=ai_data,
                    confidence=0.7 if ai_data else 0.0,
                    ai_model='MiniMax-M3' if ai_data else '',
                )

                if result.success:
                    total_split += 1
                    self.stdout.write(self.style.SUCCESS(
                        f'    page_{pn} → 新记录 ID={result.new_map_id} '
                        f'"{result.new_map_title[:25]}" '
                        f'(剩余{result.remaining_count}张)'))
                else:
                    total_errors += 1
                    self.stdout.write(self.style.ERROR(
                        f'    page_{pn}: 拆分失败 - {result.error}'))

        # ── 汇总 ──
        self.stdout.write('\n' + '=' * 70)
        self.stdout.write(self.style.SUCCESS('处理完成'))
        self.stdout.write(f'  记录数: {total_records}')
        self.stdout.write(f'  切图: {total_tiles} | 独立: {total_independent} | '
                          f'待定: {total_ambiguous}')
        if not dry_run:
            self.stdout.write(f'  已拆分: {total_split} | 失败: {total_errors}')
        else:
            self.stdout.write(f'  (dry-run 模式，未执行拆分)')
        self.stdout.write('=' * 70)
