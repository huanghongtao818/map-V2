"""
Django管理命令：导出地图数据为JSON
使用方法：
python manage.py export_map --map_id 8
"""
import json
from django.core.management.base import BaseCommand
from map_api.models import HistoricalMap
from map_api.serializers import HistoricalMapDetailSerializer
from django.test import RequestFactory


class Command(BaseCommand):
    help = '导出指定地图的完整JSON数据'

    def add_arguments(self, parser):
        parser.add_argument(
            '--map_id',
            type=int,
            help='要导出的地图ID',
            required=True
        )
        parser.add_argument(
            '--output',
            type=str,
            help='输出文件路径',
            default=None
        )

    def handle(self, *args, **options):
        map_id = options['map_id']
        output_file = options['output']
        
        try:
            map_obj = HistoricalMap.objects.get(id=map_id)
            factory = RequestFactory()
            request = factory.get('/')
            serializer = HistoricalMapDetailSerializer(map_obj, context={'request': request})
            
            # 转换为JSON字符串
            json_data = json.dumps(serializer.data, ensure_ascii=False, indent=2)
            
            # 输出到控制台
            self.stdout.write(json_data)
            
            # 如果指定了输出文件，则保存到文件
            if output_file:
                with open(output_file, 'w', encoding='utf-8') as f:
                    f.write(json_data)
                self.stdout.write(self.style.SUCCESS(f'\n数据已保存到: {output_file}'))
            else:
                # 默认保存到项目根目录
                default_file = f'map_id_{map_id}_full_data.json'
                with open(default_file, 'w', encoding='utf-8') as f:
                    f.write(json_data)
                self.stdout.write(self.style.SUCCESS(f'\n数据已保存到: {default_file}'))
                
        except HistoricalMap.DoesNotExist:
            self.stdout.write(self.style.ERROR(f'错误: 找不到id={map_id}的地图记录'))
        except Exception as e:
            self.stdout.write(self.style.ERROR(f'错误: {str(e)}'))
            import traceback
            traceback.print_exc()

