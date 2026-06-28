from django.core.management.base import BaseCommand
from django.core.management import call_command

class Command(BaseCommand):
    help = '加载历史地图系统的初始化数据'

    def handle(self, *args, **kwargs):
        fixtures = [
            'historical_periods.json',
            'geographic_regions.json',
            'map_types_and_themes.json',
            'languages_projections_scales.json',
            'cartographers.json'
        ]

        for fixture in fixtures:
            self.stdout.write(f'正在加载 {fixture}...')
            try:
                call_command('loaddata', fixture)
                self.stdout.write(self.style.SUCCESS(f'成功加载 {fixture}'))
            except Exception as e:
                self.stdout.write(self.style.ERROR(f'加载 {fixture} 失败: {str(e)}'))

        self.stdout.write(self.style.SUCCESS('所有初始化数据加载完成！'))
