"""
按 source_folder 批量合并重复的 HistoricalMap 记录

同一文件夹下被分批入库的多条记录，合并为一条：
- 选出信息最完整的作为主记录
- 其他记录的 map_file 转为 MapImage 挂到主记录下
- 关联数据（评论/收藏/浏览历史等）迁移到主记录
- 删除多余记录

用法:
  # 预览所有可合并的文件夹
  python manage.py merge_folder_duplicates --dry-run

  # 只处理指定文件夹
  python manage.py merge_folder_duplicates --folder "1927木兰山-军事秘密1" --dry-run
  python manage.py merge_folder_duplicates --folder "1927木兰山-军事秘密1"

  # 限制每组最大合并数（防止误合并不相关的记录）
  python manage.py merge_folder_duplicates --dry-run --max-merge 10
"""

from django.core.management.base import BaseCommand
from django.core.files.base import ContentFile
from django.db.models import Count, Q
from django.db import transaction

from map_api.models import (
    HistoricalMap, MapImage, MapComment, MapCollection,
    MapViewHistory, AIRecognitionHistory, PuzzleSession,
)


# source_path 中位置关键字的排序权重
POSITION_ORDER = {
    '右上': 1, '右下': 2, '中上': 3, '中下': 4, '左上': 5, '左下': 6,
    '上': 7, '下': 8, '左': 9, '右': 10,
}

# 选主记录时，优先考虑的 map_type 名称
PREFERRED_MAP_TYPES = ['军事图', '地形图', '城市图', '政区图', '水系图']


def position_sort_key(hmap):
    """按 source_path 中的位置关键字排序"""
    path = hmap.source_path or ''
    for keyword, order in POSITION_ORDER.items():
        if keyword in path:
            return order
    return 99  # 无位置关键字的排最后


def _normalize_title(title):
    """标准化标题：去掉数字、标点、空格，保留核心文字"""
    import re
    # 去掉数字和常见标点
    t = re.sub(r'[\d\-\(\)（）\[\]【】]', '', title)
    # 去掉常见后缀
    for suffix in ['图', '地图', '省图', '全图', '总图', '城池图']:
        t = t.replace(suffix, '')
    return t.strip()


def _title_similarity(t1, t2):
    """计算两个标题的相似度（0-1），基于共有字符占比"""
    if not t1 or not t2:
        return 0.0
    set1, set2 = set(t1), set(t2)
    if not set1 or not set2:
        return 0.0
    intersection = set1 & set2
    union = set1 | set2
    return len(intersection) / len(union)


def select_primary(maps_in_folder):
    """选出信息最完整的记录作为主记录"""
    if len(maps_in_folder) == 1:
        return maps_in_folder[0]

    # 计算每条记录的"完整性得分"
    def score(m):
        s = 0
        # 优先具体类型
        if m.map_type and m.map_type.name in PREFERRED_MAP_TYPES:
            s += 100
        # 标题信息量：标题越长/越具体越好（如"木兰山军事地图" > "木兰山"）
        s += min(len(m.title or ''), 100)
        # description 越长越好
        s += min(len(m.description or ''), 500)
        # 有副标题加分
        if m.subtitle:
            s += 20
        # 有制图者加分
        if m.cartographer_id:
            s += 10
        # 有关键词加分
        if m.keywords:
            s += 10
        # id 越小越早入库，同等条件下优先
        s += (10000 - m.id) * 0.001
        return s

    return max(maps_in_folder, key=score)


def create_map_image_from_map_file(primary, source_map, page_number):
    """将 source_map 的 map_file 创建为 MapImage 挂到 primary 下"""
    if not source_map.map_file:
        return None

    # 读取源文件
    try:
        source_map.map_file.open('rb')
        file_content = source_map.map_file.read()
        source_map.map_file.close()
    except Exception:
        return None

    # 确定 page_description
    page_desc = source_map.description[:200] if source_map.description else ''
    page_kw = source_map.keywords[:200] if source_map.keywords else ''

    map_image = MapImage(
        map=primary,
        page_number=page_number,
        original_path=source_map.source_path or '',
        file_hash=source_map.file_hash or '',
        file_size=source_map.file_size or '',
        page_description=page_desc,
        page_keywords=page_kw,
    )

    # 获取文件扩展名
    filename = source_map.map_file.name
    ext = filename.rsplit('.', 1)[-1] if '.' in filename else 'jpg'

    # 保存图片文件
    map_image.image.save(
        f'page_{page_number}.{ext}',
        ContentFile(file_content),
        save=False
    )

    # 生成缩略图：如果源记录有 thumbnail，直接复用
    if source_map.thumbnail:
        try:
            source_map.thumbnail.open('rb')
            thumb_content = source_map.thumbnail.read()
            source_map.thumbnail.close()
            map_image.thumbnail.save(
                f'page_{page_number}_thumb.{ext}',
                ContentFile(thumb_content),
                save=False
            )
        except Exception:
            pass

    map_image.save()
    return map_image


class Command(BaseCommand):
    help = '按 source_folder 批量合并重复的 HistoricalMap 记录'

    def add_arguments(self, parser):
        parser.add_argument(
            '--dry-run', action='store_true',
            help='只预览不执行'
        )
        parser.add_argument(
            '--folder', type=str, default='',
            help='只处理指定文件夹'
        )
        parser.add_argument(
            '--max-merge', type=int, default=50,
            help='每组最大合并记录数（默认50，防止误操作）'
        )
        parser.add_argument(
            '--min-count', type=int, default=2,
            help='最少多少条记录才触发合并（默认2）'
        )
        parser.add_argument(
            '--exclude-folder', type=str, action='append', default=[],
            help='排除指定文件夹（可多次使用）'
        )
        parser.add_argument(
            '--force', action='store_true',
            help='强制合并，跳过标题差异安全检查'
        )
        parser.add_argument(
            '--title-threshold', type=float, default=0.3,
            help='标题相似度阈值（0-1），低于此值认为不是同一组地图（默认0.3）'
        )

    def handle(self, *args, **options):
        dry_run = options['dry_run']
        folder_filter = options['folder']
        max_merge = options['max_merge']
        min_count = options['min_count']
        exclude_folders = options['exclude_folder']
        force = options['force']
        title_threshold = options['title_threshold']

        # 1. 按 source_folder 分组统计
        qs = HistoricalMap.objects.values('source_folder').annotate(
            cnt=Count('id')
        ).filter(
            cnt__gte=min_count,
            source_folder__isnull=False,
        ).exclude(source_folder='').order_by('-cnt')

        if folder_filter:
            qs = qs.filter(source_folder=folder_filter)

        if exclude_folders:
            qs = qs.exclude(source_folder__in=exclude_folders)

        folders = list(qs)
        if not folders:
            self.stdout.write(self.style.WARNING('没有找到可合并的文件夹'))
            return

        self.stdout.write(f'\n找到 {len(folders)} 个可合并的文件夹:\n')

        # 2. 预览阶段：打印每个文件夹的合并计划
        total_merge_count = 0
        total_survivor_count = 0
        folders_to_process = []

        for f in folders:
            folder_name = f['source_folder']
            count = f['cnt']

            if count > max_merge:
                self.stdout.write(self.style.WARNING(
                    f'  ⚠ [{folder_name}] 有 {count} 条记录，超过 --max-merge={max_merge}，跳过'
                ))
                continue

            maps_in_folder = list(
                HistoricalMap.objects.filter(source_folder=folder_name).order_by('id')
            )
            primary = select_primary(maps_in_folder)
            duplicates = [m for m in maps_in_folder if m.id != primary.id]

            # 标题相似度安全检查
            if not force and duplicates:
                primary_title = _normalize_title(primary.title)
                low_similarity = []
                for dup in duplicates:
                    dup_title = _normalize_title(dup.title)
                    sim = _title_similarity(primary_title, dup_title)
                    if sim < title_threshold:
                        low_similarity.append((dup.id, dup.title, sim))

                if low_similarity:
                    self.stdout.write(self.style.WARNING(
                        f'  ⚠ [{folder_name}] 标题差异过大，跳过（用 --force 强制合并）:'
                    ))
                    self.stdout.write(f'    主记录: ID={primary.id} "{primary.title}"')
                    for dup_id, dup_title, sim in low_similarity:
                        self.stdout.write(f'    差异: ID={dup_id} "{dup_title}" (相似度={sim:.2f})')
                    continue

            self.stdout.write(
                f'  [{folder_name}] {count} 条 → 保留 ID={primary.id} "{primary.title}" '
                f'(type={primary.map_type.name if primary.map_type else "无"})'
            )
            for dup in duplicates:
                self.stdout.write(
                    f'    合并 ID={dup.id} "{dup.title}" '
                    f'(type={dup.map_type.name if dup.map_type else "无"})'
                )

            total_merge_count += count
            total_survivor_count += 1
            folders_to_process.append((folder_name, primary, duplicates, maps_in_folder))

        self.stdout.write(f'\n汇总: {total_merge_count} 条记录 → {total_survivor_count} 条（删除 {total_merge_count - total_survivor_count} 条）')

        if dry_run:
            self.stdout.write(self.style.SUCCESS('\n[dry-run] 预览完成，未执行任何修改'))
            return

        # 3. 执行合并
        self.stdout.write('\n开始执行合并...\n')
        success_count = 0
        error_count = 0

        for folder_name, primary, duplicates, maps_in_folder in folders_to_process:
            try:
                self._merge_one_folder(primary, duplicates)
                success_count += 1
                self.stdout.write(self.style.SUCCESS(
                    f'  ✓ [{folder_name}] 合并完成'
                ))
            except Exception as e:
                error_count += 1
                self.stdout.write(self.style.ERROR(
                    f'  ✗ [{folder_name}] 合并失败: {e}'
                ))

        self.stdout.write(f'\n合并完成: {success_count} 成功, {error_count} 失败')

    @transaction.atomic
    def _merge_one_folder(self, primary, duplicates):
        """合并一个文件夹下的重复记录"""
        if not duplicates:
            return

        # 1. 为主记录的 map_file 创建 MapImage (page_number=1)
        if primary.images.count() == 0 and primary.map_file:
            mi = create_map_image_from_map_file(primary, primary, page_number=1)
            if mi:
                self.stdout.write(f'    主记录 ID={primary.id} map_file → MapImage page=1')

        # 2. 合并 M2M 关系
        for dup in duplicates:
            regions = dup.geographic_regions.all()
            if regions.exists():
                primary.geographic_regions.add(*regions)
            themes = dup.themes.all()
            if themes.exists():
                primary.themes.add(*themes)

        # 3. 迁移关联数据
        dup_ids = [d.id for d in duplicates]

        # MapComment
        comment_count = MapComment.objects.filter(map_id__in=dup_ids).update(map=primary)
        if comment_count:
            self.stdout.write(f'    迁移 {comment_count} 条评论')

        # MapCollection (需处理 unique_together)
        migrated_colls = 0
        deleted_colls = 0
        for coll in MapCollection.objects.filter(map_id__in=dup_ids):
            if MapCollection.objects.filter(user=coll.user, map=primary).exists():
                coll.delete()
                deleted_colls += 1
            else:
                coll.map = primary
                coll.save(update_fields=['map'])
                migrated_colls += 1
        if migrated_colls or deleted_colls:
            self.stdout.write(f'    收藏: 迁移 {migrated_colls}, 删除重复 {deleted_colls}')

        # MapViewHistory
        history_count = MapViewHistory.objects.filter(map_id__in=dup_ids).update(map=primary)
        if history_count:
            self.stdout.write(f'    迁移 {history_count} 条浏览历史')

        # AIRecognitionHistory
        ai_count = AIRecognitionHistory.objects.filter(map_record_id__in=dup_ids).update(map_record=primary)
        if ai_count:
            self.stdout.write(f'    迁移 {ai_count} 条AI识别历史')

        # PuzzleSession
        puzzle_count = PuzzleSession.objects.filter(map_id__in=dup_ids).update(map=primary)
        if puzzle_count:
            self.stdout.write(f'    迁移 {puzzle_count} 条拼图会话')

        # 4. 迁移图片：按位置排序
        next_page = primary.images.count() + 1
        sorted_duplicates = sorted(duplicates, key=position_sort_key)

        for dup in sorted_duplicates:
            # reparent 已有 MapImage
            for img in dup.images.all().order_by('page_number'):
                img.map = primary
                img.page_number = next_page
                img.save(update_fields=['map', 'page_number'])
                next_page += 1

            # dup 的 map_file 也转为 MapImage
            if dup.map_file:
                mi = create_map_image_from_map_file(primary, dup, page_number=next_page)
                if mi:
                    self.stdout.write(
                        f'    ID={dup.id} map_file → MapImage page={next_page}'
                    )
                next_page += 1

        # 5. 更新主记录
        primary.source_type = 'multi_independent'
        primary.save(update_fields=['source_type'])

        # 6. 删除多余记录
        for dup in duplicates:
            self.stdout.write(f'    删除 ID={dup.id} "{dup.title}"')
            dup.delete()
