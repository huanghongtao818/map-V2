"""
地图API视图
包含地图数据导入、解析等功能
"""

from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework import status
from django.http import JsonResponse
import json

from .map_importer import MapDataImporter


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def import_maps(request):
    """批量导入地图数据"""
    try:
        data = request.data

        # 验证数据格式
        if 'maps' not in data or not data['maps']:
            return Response(
                {'error': '请提供有效的地图数据'},
                status=status.HTTP_400_BAD_REQUEST
            )

        maps_data = data['maps']
        importer = MapDataImporter()

        # 批量导入数据
        created_ids = importer.json_to_database(maps_data)

        return Response({
            'success': True,
            'message': f'成功导入 {len(created_ids)} 个地图',
            'data': {
                'count': len(created_ids),
                'created_ids': created_ids,
                'maps': maps_data[:len(created_ids)]
            }
        })

    except json.JSONDecodeError:
        return Response(
            {'error': 'JSON格式错误'},
            status=status.HTTP_400_BAD_REQUEST
        )
    except Exception as e:
        return Response(
            {'error': f'导入失败: {str(e)}'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def parse_word_content(request):
    """解析Word文档内容"""
    try:
        word_content = request.data.get('word_content', '')

        if not word_content.strip():
            return Response(
                {'error': '请提供Word文档内容'},
                status=status.HTTP_400_BAD_REQUEST
            )

        importer = MapDataImporter()
        maps_data = importer.parse_word_content(word_content)

        return Response({
            'success': True,
            'message': f'成功解析 {len(maps_data)} 个地图',
            'data': {
                'maps': maps_data
            }
        })

    except Exception as e:
        return Response(
            {'error': f'解析失败: {str(e)}'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def get_import_template(request):
    """获取导入模板"""
    try:
        template = [
            {
                "title": "示例地图标题",
                "subtitle": "副标题（可选）",
                "description": "地图描述信息",
                "keywords": "关键词1，关键词2，关键词3",
                "historical_period": "历史时期",
                "geographic_regions": ["区域1", "区域2"],
                "map_type": "地图类型",
                "themes": ["主题1", "主题2"],
                "cartographer": "制图者",
                "language": "中文",
                "projection": "投影方式",
                "scale_level": "比例尺级别",
                "publisher": "出版商",
                "publication_date": "2024-01-01",
                "version": "版本",
                "copyright_info": "版权信息",
                "coverage_area": "覆盖区域",
                "coordinates": "经纬度范围",
                "scale": "1:50000",
                "related_events": "相关事件",
                "cultural_context": "文化背景"
            }
        ]

        return Response({
            'success': True,
            'template': template
        })

    except Exception as e:
        return Response(
            {'error': f'获取模板失败: {str(e)}'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )


@api_view(['GET'])
def import_status(request):
    """获取导入状态（用于进度跟踪）"""
    # 这里可以实现导入进度跟踪逻辑
    return Response({
        'success': True,
        'status': 'ready',
        'message': '导入系统已就绪'
    })