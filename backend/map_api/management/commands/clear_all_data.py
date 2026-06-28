"""
清除所有地图数据
用于重新扫描前清理数据库
"""
from django.core.management.base import BaseCommand
from django.db import connection
from map_api.models import (
    HistoricalMap, HistoricalPeriod, GeographicRegion, MapType,
    MapTheme, Cartographer, MapLanguage, ProjectionType, ScaleLevel
)
from map_api.models_scan import MapScanTask, MapScanItem


class Command(BaseCommand):
    help = '清除所有地图相关数据（用于重新扫描）'

    def add_arguments(self, parser):
        parser.add_argument(
            '--confirm',
            action='store_true',
            help='确认执行清除操作（必须指定此参数才会真正执行）',
        )

    def handle(self, *args, **options):
        if not options.get('confirm'):
            self.stdout.write(self.style.ERROR('危险操作！请添加 --confirm 参数来确认执行'))
            self.stdout.write('示例: python manage.py clear_all_data --confirm')
            return

        self.stdout.write('=' * 50)
        self.stdout.write(self.style.WARNING('开始清除所有地图数据...'))
        self.stdout.write('=' * 50)

        # 统计清除前的数据量
        stats_before = {
            'maps': HistoricalMap.objects.count(),
            'periods': HistoricalPeriod.objects.count(),
            'regions': GeographicRegion.objects.count(),
            'types': MapType.objects.count(),
            'scan_tasks': MapScanTask.objects.count(),
            'scan_items': MapScanItem.objects.count(),
        }

        self.stdout.write(f'清除前统计: {stats_before}')

        # 按顺序删除（考虑外键依赖）
        deleted_counts = {}

        # 1. 删除扫描项和任务
        deleted_counts['scan_items'] = MapScanItem.objects.all().delete()[0]
        deleted_counts['scan_tasks'] = MapScanTask.objects.all().delete()[0]

        # 2. 删除地图记录
        deleted_counts['maps'] = HistoricalMap.objects.all().delete()[0]

        # 3. 删除分类数据
        deleted_counts['periods'] = HistoricalPeriod.objects.all().delete()[0]
        deleted_counts['regions'] = GeographicRegion.objects.all().delete()[0]
        deleted_counts['types'] = MapType.objects.all().delete()[0]
        deleted_counts['cartographers'] = Cartographer.objects.all().delete()[0]
        deleted_counts['languages'] = MapLanguage.objects.all().delete()[0]
        deleted_counts['projections'] = ProjectionType.objects.all().delete()[0]
        deleted_counts['scales'] = ScaleLevel.objects.all().delete()[0]
        deleted_counts['themes'] = MapTheme.objects.all().delete()[0]

        # 4. 重置自增ID序列
        self.stdout.write('重置数据库自增序列...')
        with connection.cursor() as cursor:
            for table in [
                'map_api_historicalmap',
                'map_api_historicalperiod',
                'map_api_geographicregion',
                'map_api_maptype',
                'map_api_cartographer',
                'map_api_maplanguage',
                'map_api_projectiontype',
                'map_api_scalelevel',
                'map_api_maptheme',
                'map_api_mapscantask',
                'map_api_mapscanitem',
            ]:
                try:
                    cursor.execute(f"ALTER SEQUENCE {table}_id_seq RESTART WITH 1")
                except Exception:
                    pass  # SQLite等不支持SEQUENCE

        # 统计结果
        self.stdout.write('=' * 50)
        self.stdout.write(self.style.SUCCESS('数据清除完成！'))
        self.stdout.write('=' * 50)
        self.stdout.write('删除统计:')
        for key, value in deleted_counts.items():
            self.stdout.write(f'  {key}: {value}')

        # 验证清除结果
        stats_after = {
            'maps': HistoricalMap.objects.count(),
            'periods': HistoricalPeriod.objects.count(),
            'regions': GeographicRegion.objects.count(),
            'types': MapType.objects.count(),
            'scan_tasks': MapScanTask.objects.count(),
            'scan_items': MapScanItem.objects.count(),
        }
        self.stdout.write(f'\\n清除后统计: {stats_after}')

        if sum(stats_after.values()) == 0:
            self.stdout.write(self.style.SUCCESS('✓ 所有数据已完全清除'))
        else:
            self.stdout.write(self.style.WARNING(f'⚠ 还有 {sum(stats_after.values())} 条数据残留'))
