"""
地图图片拆分服务

从多图 HistoricalMap 记录中将一张 MapImage 拆分到新的独立记录。
核心逻辑提取自 ai_revalidate_views.ai_revalidate_and_detach()，
移除 HTTP 依赖，使其可被管理命令和 API 共用。

关键原则：
  - 原图文件必须物理复制（不能只改 FK），因为文件路径含记录 ID，
    旧记录删除时文件会级联丢失
  - 反向拆分：从最大 page_number 开始，避免重编号影响后续操作
"""
import logging
import os
from dataclasses import dataclass, field
from datetime import datetime

from django.core.files.base import ContentFile
from django.db import transaction

logger = logging.getLogger(__name__)


@dataclass
class SplitResult:
    """拆分操作结果"""
    new_map_id: int = 0
    new_map_title: str = ''
    confidence: float = 0.0
    ai_model: str = ''
    remaining_count: int = 0
    error: str = ''

    @property
    def success(self) -> bool:
        return not self.error


def _derive_title_from_filename(original_path: str) -> str:
    """
    从 original_path 文件名推导标题。

    规则：
    - 去扩展名
    - 去末尾序号（如 '1935九江县全圖' → 保留，'五镇三珠1' → '五镇三珠'）
    - 如果去序号后为空，保留原始文件名
    """
    fname = os.path.basename(original_path) if original_path else ''
    basename = os.path.splitext(fname)[0]
    if not basename:
        return '未命名地图'

    # 去末尾的数字（序号）
    import re
    stripped = re.sub(r'[\s_\-]?\d+$', '', basename)
    return stripped if stripped else basename


def split_image_from_record(
    source_map,
    page_number: int,
    ai_data: dict = None,
    confidence: float = 0.0,
    ai_model: str = '',
) -> SplitResult:
    """
    将一张 MapImage 从源记录拆分到新记录。

    Args:
        source_map: HistoricalMap 实例（源记录，必须 >1 张图）
        page_number: 要拆分的页码
        ai_data: AI 识别结果 dict（可含 title/description/keywords 等），
                 None 则从文件名推导标题
        confidence: AI 置信度
        ai_model: AI 模型名

    Returns:
        SplitResult
    """
    from map_api.models import (
        HistoricalMap, MapImage, HistoricalPeriod, MapType,
        Cartographer, MapLanguage, ProjectionType, GeographicRegion,
    )

    result = SplitResult()

    # ── 验证 ──
    if not source_map or not source_map.pk:
        result.error = '源记录不存在'
        return result

    total_images = source_map.images.count()
    if total_images <= 1:
        result.error = f'源记录只有{total_images}张图片，无法分离'
        return result

    try:
        map_image = MapImage.objects.get(map=source_map, page_number=page_number)
    except MapImage.DoesNotExist:
        result.error = f'第{page_number}页不存在'
        return result

    # ── 确定标题 ──
    if ai_data and ai_data.get('title'):
        title = ai_data['title']
    else:
        title = _derive_title_from_filename(map_image.original_path or '')

    try:
        with transaction.atomic():
            # ── 创建新 HistoricalMap ──
            new_map = HistoricalMap(
                title=title,
                subtitle=(ai_data or {}).get('subtitle', ''),
                description=(ai_data or {}).get('description', ''),
                keywords=(ai_data or {}).get('keywords', ''),
                publisher=(ai_data or {}).get('publisher', ''),
                scale=(ai_data or {}).get('scale', ''),
                coverage_area=(ai_data or {}).get('coverage_area', ''),
                coordinates=source_map.coordinates,  # AI 不识别坐标，保留原值
                related_events=(ai_data or {}).get('related_events', ''),
                cultural_context=(ai_data or {}).get('cultural_context', ''),
                color_mode=((ai_data or {}).get('color_mode', '') or source_map.color_mode),
                source_folder=source_map.source_folder,
                source_type='single',
                ai_recognition_depth='cover_only',
                ai_model_version=ai_model or source_map.ai_model_version,
            )

            # 日期
            pub_date_str = (ai_data or {}).get('publication_date', '')
            if pub_date_str:
                for fmt in ['%Y-%m-%d', '%Y/%m/%d', '%Y年%m月%d日']:
                    try:
                        new_map.publication_date = datetime.strptime(pub_date_str, fmt).date()
                        break
                    except (ValueError, TypeError):
                        continue

            # 先保存以获取主键
            new_map.save()

            # FK 字段（通过名称查找或创建）
            if (ai_data or {}).get('historical_period'):
                new_map.historical_period = HistoricalPeriod.objects.filter(
                    name=ai_data['historical_period']
                ).first() or HistoricalPeriod.objects.create(name=ai_data['historical_period'])

            if (ai_data or {}).get('map_type'):
                new_map.map_type = MapType.objects.filter(
                    name=ai_data['map_type']
                ).first() or MapType.objects.create(name=ai_data['map_type'])

            if (ai_data or {}).get('cartographer'):
                new_map.cartographer = Cartographer.objects.filter(
                    name=ai_data['cartographer']
                ).first() or Cartographer.objects.create(
                    name=ai_data['cartographer'], type='person'
                )

            if (ai_data or {}).get('language'):
                new_map.language = MapLanguage.objects.filter(
                    name=ai_data['language']
                ).first() or MapLanguage.objects.create(
                    name=ai_data['language'], code='unknown'
                )

            if (ai_data or {}).get('projection'):
                new_map.projection = ProjectionType.objects.filter(
                    name=ai_data['projection']
                ).first() or ProjectionType.objects.create(name=ai_data['projection'])

            # M2M 字段
            if (ai_data or {}).get('geographic_regions'):
                regions_data = ai_data['geographic_regions']
                if isinstance(regions_data, str):
                    regions_data = [regions_data]
                region_instances = []
                for name in regions_data:
                    r = GeographicRegion.objects.filter(name=name).first()
                    if not r:
                        r = GeographicRegion.objects.create(name=name)
                    region_instances.append(r)
                new_map.geographic_regions.set(region_instances)

            # ── 复制原图文件到新记录 ──
            # 读取原始图片文件
            original_image_content = None
            original_image_ext = 'jpg'
            try:
                map_image.image.open('rb')
                original_image_content = map_image.image.read()
                map_image.image.close()
                img_name = map_image.image.name
                original_image_ext = img_name.rsplit('.', 1)[-1] if '.' in img_name else 'jpg'
            except Exception as e:
                logger.error(f'读取原图失败: {e}')

            original_thumb_content = None
            try:
                map_image.thumbnail.open('rb')
                original_thumb_content = map_image.thumbnail.read()
                map_image.thumbnail.close()
            except Exception:
                pass

            # 缓存旧 MapImage 元数据
            old_img_meta = {
                'original_path': map_image.original_path,
                'file_hash': map_image.file_hash,
                'file_size': map_image.file_size,
                'page_description': map_image.page_description,
                'page_keywords': map_image.page_keywords,
                'page_type': map_image.page_type,
                'rotation': map_image.rotation,
                'image_width': map_image.image_width,
                'image_height': map_image.image_height,
                'resolution': map_image.resolution,
            }

            if original_image_content:
                # 1. 设置 new_map.map_file（全分辨率原图）
                new_map.map_file.save(
                    f'{new_map.title}_{new_map.id}.{original_image_ext}',
                    ContentFile(original_image_content),
                    save=False,
                )

                # 2. 删除旧 MapImage，在新记录目录下重建
                map_image.delete()

                new_map_image = MapImage(
                    map=new_map,
                    page_number=1,
                    original_path=old_img_meta['original_path'],
                    file_hash=old_img_meta['file_hash'],
                    file_size=old_img_meta['file_size'],
                    page_description=old_img_meta['page_description'],
                    page_keywords=old_img_meta['page_keywords'],
                    page_type=old_img_meta['page_type'],
                    rotation=old_img_meta['rotation'],
                    image_width=old_img_meta['image_width'],
                    image_height=old_img_meta['image_height'],
                )
                new_map_image.image.save(
                    f'page_1.{original_image_ext}',
                    ContentFile(original_image_content),
                    save=False,
                )
                if original_thumb_content:
                    new_map_image.thumbnail.save(
                        f'page_1_thumb.jpg',
                        ContentFile(original_thumb_content),
                        save=False,
                    )
                new_map_image.save()

                # 3. 保存 new_map（自动生成缩略图和文件元数据）
                new_map.save()
            else:
                # 降级：仅改 FK
                map_image.map = new_map
                map_image.page_number = 1
                map_image.save(update_fields=['map', 'page_number'])
                new_map.save()

            # ── 原记录剩余图片重排页码 ──
            remaining_images = source_map.images.order_by('page_number')
            for idx, img in enumerate(remaining_images, start=1):
                if img.page_number != idx:
                    img.page_number = idx
                    img.save(update_fields=['page_number'])

            # ── 更新原记录 ──
            first_remaining = remaining_images.first()
            if first_remaining:
                first_img_content = None
                first_img_ext = 'jpg'
                try:
                    first_remaining.image.open('rb')
                    first_img_content = first_remaining.image.read()
                    first_remaining.image.close()
                    first_name = first_remaining.image.name
                    first_img_ext = first_name.rsplit('.', 1)[-1] if '.' in first_name else 'jpg'
                except Exception:
                    pass

                if first_img_content:
                    if source_map.thumbnail:
                        try:
                            source_map.thumbnail.delete(save=False)
                        except Exception:
                            pass
                        source_map.thumbnail = None
                    source_map.map_file.save(
                        f'{source_map.title}_{source_map.id}.{first_img_ext}',
                        ContentFile(first_img_content),
                        save=False,
                    )

            remaining_count = source_map.images.count()
            source_map.source_type = 'single' if remaining_count == 1 else 'multi_independent'
            source_map.save()

            result.new_map_id = new_map.id
            result.new_map_title = new_map.title
            result.confidence = confidence
            result.ai_model = ai_model
            result.remaining_count = remaining_count
            return result

    except Exception as e:
        logger.exception(f'拆分失败: source_map={source_map.id}, page={page_number}')
        result.error = str(e)
        return result
