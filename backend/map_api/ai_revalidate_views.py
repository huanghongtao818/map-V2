"""
AI重新识别API
用于对已有地图记录进行AI重新识别校验
支持手动触发、自动校验、批量处理等场景
"""
import os
import json
import time
from typing import Dict, List, Optional, Tuple
from django.conf import settings
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated, IsAdminUser
from rest_framework.response import Response
from rest_framework import status

from .models import HistoricalMap, AIRecognitionHistory
from .models_scan import MapScanItem
from .services.ai_analyzer_v2 import MapAIAnalyzerV2


@api_view(['POST'])
@permission_classes([IsAdminUser])
@csrf_exempt
def ai_revalidate_map(request, map_id: int):
    """
    AI重新识别地图

    POST /api/maps/{id}/ai-revalidate/

    对已有地图记录进行AI重新识别，返回新旧数据对比

    Returns:
        {
            "success": true,
            "history_id": 123,
            "old_data": {...},
            "new_data": {...},
            "diff": {...},
            "confidence": 0.85
        }
    """
    try:
        # 获取地图记录
        map_obj = HistoricalMap.objects.get(id=map_id)

        # 获取图片路径
        image_path = _get_map_image_path(map_obj)
        if not image_path:
            return Response(
                {"error": "无法获取地图图片路径"},
                status=status.HTTP_400_BAD_REQUEST
            )

        # 调用AI识别
        analyzer = MapAIAnalyzerV2()
        if not analyzer.is_configured():
            return Response(
                {"error": "AI服务未配置"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

        # 获取文件夹上下文
        folder_name = map_obj.source_folder or os.path.basename(os.path.dirname(image_path))

        # 执行识别
        new_data, confidence, error = analyzer.analyze_map_image(image_path, folder_name)

        if error:
            return Response(
                {"error": f"AI识别失败: {error}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

        # 提取旧数据
        old_data = _extract_map_data(map_obj)

        # 计算差异
        diff = _calculate_data_diff(old_data, new_data)

        # 创建识别历史记录
        history = AIRecognitionHistory.objects.create(
            map_record=map_obj,
            ai_model=analyzer.MODEL_NAME,
            confidence=confidence,
            old_data=old_data,
            new_data=new_data,
            diff_summary=diff,
            trigger_source='manual',
            status='pending'
        )

        return Response({
            "success": True,
            "history_id": history.id,
            "old_data": old_data,
            "new_data": new_data,
            "diff": diff,
            "confidence": confidence,
            "ai_model": analyzer.MODEL_NAME
        })

    except HistoricalMap.DoesNotExist:
        return Response(
            {"error": "地图不存在"},
            status=status.HTTP_404_NOT_FOUND
        )
    except Exception as e:
        return Response(
            {"error": f"处理失败: {str(e)}"},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )


@api_view(['POST'])
@permission_classes([IsAdminUser])
@csrf_exempt
def ai_apply_revalidation(request, map_id: int):
    """
    应用AI重新识别结果

    POST /api/maps/{id}/ai-apply/

    Body:
        {
            "history_id": 123,
            "accepted_fields": ["title", "description", "historical_period"],
            "rejected": false
        }

    应用AI识别的结果到地图记录
    """
    try:
        data = request.data
        history_id = data.get('history_id')
        accepted_fields = data.get('accepted_fields', [])
        rejected = data.get('rejected', False)

        # 获取历史记录
        history = AIRecognitionHistory.objects.get(id=history_id)

        if rejected:
            # 拒绝AI建议
            history.mark_rejected(request.user, notes='用户拒绝AI建议')
            return Response({
                "success": True,
                "message": "已拒绝AI建议",
                "history_id": history.id
            })

        # 获取地图记录
        map_obj = HistoricalMap.objects.get(id=map_id)

        # 应用变更
        updated_fields = []
        new_data = history.new_data

        # 处理字符串字段
        string_fields = ['title', 'subtitle', 'description', 'keywords',
                        'publisher', 'scale', 'coverage_area', 'coordinates']

        # 处理日期字段
        from datetime import datetime
        date_fields = ['publication_date']

        # 处理外键字段（需要通过名称查找）
        foreign_key_fields = {
            'historical_period': 'HistoricalPeriod',
            'map_type': 'MapType',
            'cartographer': 'Cartographer',
            'language': 'MapLanguage',
            'projection': 'ProjectionType',
        }

        # 处理多对多字段
        many_to_many_fields = {
            'geographic_regions': 'GeographicRegion',
        }

        # 更新字符串字段
        for field in string_fields:
            if field in accepted_fields and field in new_data:
                setattr(map_obj, field, new_data[field])
                updated_fields.append(field)

        # 更新日期字段
        for field in date_fields:
            if field in accepted_fields and field in new_data:
                date_value = new_data.get(field)
                if date_value:
                    try:
                        # 尝试解析日期
                        if isinstance(date_value, str):
                            # 处理各种日期格式
                            for fmt in ['%Y-%m-%d', '%Y/%m/%d', '%Y年%m月%d日']:
                                try:
                                    parsed_date = datetime.strptime(date_value, fmt).date()
                                    setattr(map_obj, field, parsed_date)
                                    updated_fields.append(field)
                                    break
                                except ValueError:
                                    continue
                    except Exception as e:
                        print(f"日期解析失败 {field}: {e}")

        # 更新外键字段
        for field, model_name in foreign_key_fields.items():
            if field in accepted_fields and field in new_data:
                field_value = new_data.get(field)
                if field_value:
                    try:
                        from .models import (
                            HistoricalPeriod, MapType, Cartographer,
                            MapLanguage, ProjectionType
                        )
                        model_class = {
                            'HistoricalPeriod': HistoricalPeriod,
                            'MapType': MapType,
                            'Cartographer': Cartographer,
                            'MapLanguage': MapLanguage,
                            'ProjectionType': ProjectionType,
                        }[model_name]

                        # 通过名称查找或创建
                        if isinstance(field_value, str):
                            instance = model_class.objects.filter(name=field_value).first()
                            if not instance:
                                # 如果不存在，创建新的
                                instance = model_class.objects.create(name=field_value)
                            setattr(map_obj, field, instance)
                            updated_fields.append(field)
                    except Exception as e:
                        print(f"外键字段更新失败 {field}: {e}")

        # 更新多对多字段
        for field, model_name in many_to_many_fields.items():
            if field in accepted_fields and field in new_data:
                regions_data = new_data.get(field)
                if regions_data:
                    try:
                        from .models import GeographicRegion
                        region_instances = []
                        for region_name in regions_data if isinstance(regions_data, list) else [regions_data]:
                            region = GeographicRegion.objects.filter(name=region_name).first()
                            if not region:
                                region = GeographicRegion.objects.create(name=region_name)
                            region_instances.append(region)

                        if region_instances:
                            getattr(map_obj, field).set(region_instances)
                            updated_fields.append(field)
                    except Exception as e:
                        print(f"多对多字段更新失败 {field}: {e}")

        # 保存地图记录
        map_obj.save()

        # 标记历史记录为已应用
        history.mark_applied(updated_fields, request.user)

        return Response({
            "success": True,
            "message": f"成功应用 {len(updated_fields)} 项更新",
            "updated_fields": updated_fields,
            "history_id": history.id
        })

    except AIRecognitionHistory.DoesNotExist:
        return Response(
            {"error": "识别历史记录不存在"},
            status=status.HTTP_404_NOT_FOUND
        )
    except HistoricalMap.DoesNotExist:
        return Response(
            {"error": "地图不存在"},
            status=status.HTTP_404_NOT_FOUND
        )
    except Exception as e:
        return Response(
            {"error": f"应用失败: {str(e)}"},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def ai_revalidate_history(request, map_id: int):
    """
    获取地图的AI识别历史

    GET /api/maps/{id}/ai-history/

    Returns:
        {
            "history": [
                {
                    "id": 123,
                    "ai_model": "MiniMax-M3",
                    "confidence": 0.85,
                    "status": "applied",
                    "recognized_at": "2024-04-12T14:23:00Z",
                    "diff_summary": {...}
                },
                ...
            ]
        }
    """
    try:
        map_obj = HistoricalMap.objects.get(id=map_id)

        history_records = AIRecognitionHistory.objects.filter(
            map_record=map_obj
        ).order_by('-recognized_at')[:20]  # 最近20条

        history_data = []
        for record in history_records:
            history_data.append({
                "id": record.id,
                "ai_model": record.ai_model,
                "confidence": record.confidence,
                "status": record.get_status_display(),
                "recognized_at": record.recognized_at.isoformat(),
                "diff_summary": record.diff_summary,
                "trigger_source": record.get_trigger_source_display(),
            })

        return Response({
            "success": True,
            "history": history_data
        })

    except HistoricalMap.DoesNotExist:
        return Response(
            {"error": "地图不存在"},
            status=status.HTTP_404_NOT_FOUND
        )
    except Exception as e:
        return Response(
            {"error": f"查询失败: {str(e)}"},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )


@api_view(['POST'])
@permission_classes([IsAuthenticated])
@csrf_exempt
def ai_silent_check(request, map_id: int):
    """
    AI静默校验（用于AI讲解员自动触发）

    POST /api/maps/{id}/ai-silent-check/

    后台静默执行AI校验，高置信度自动更新，低置信度记录待审核

    Returns:
        {
            "success": true,
            "has_changes": true,
            "auto_applied": true,
            "message": "发现3处差异，已自动更新"
        }
    """
    try:
        # 获取配置
        AUTO_APPLY_THRESHOLD = getattr(settings, 'AI_AUTO_APPLY_THRESHOLD', 0.85)

        map_obj = HistoricalMap.objects.get(id=map_id)

        # 获取图片路径
        image_path = _get_map_image_path(map_obj)
        if not image_path:
            return Response({
                "success": False,
                "error": "无法获取地图图片路径"
            }, status=status.HTTP_400_BAD_REQUEST)

        # 调用AI识别
        analyzer = MapAIAnalyzerV2()
        if not analyzer.is_configured():
            return Response({
                "success": False,
                "error": "AI服务未配置"
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

        # 获取文件夹上下文
        folder_name = map_obj.source_folder or os.path.basename(os.path.dirname(image_path))

        # 执行识别
        new_data, confidence, error = analyzer.analyze_map_image(image_path, folder_name)

        if error:
            return Response({
                "success": False,
                "error": f"AI识别失败: {error}"
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

        # 提取旧数据
        old_data = _extract_map_data(map_obj)

        # 计算差异
        diff = _calculate_data_diff(old_data, new_data)

        if not diff.get('has_changes'):
            return Response({
                "success": True,
                "has_changes": False,
                "message": "数据一致，无需更新"
            })

        # 创建识别历史记录
        history = AIRecognitionHistory.objects.create(
            map_record=map_obj,
            ai_model=analyzer.MODEL_NAME,
            confidence=confidence,
            old_data=old_data,
            new_data=new_data,
            diff_summary=diff,
            trigger_source='auto_chat',
            status='pending'
        )

        # 根据置信度决定是否自动应用
        if confidence >= AUTO_APPLY_THRESHOLD:
            # 自动应用所有变更
            _apply_ai_changes(map_obj, new_data, history)
            auto_applied = True
            message = f"发现{len(diff.get('changed_fields', []))}处差异，已自动更新"
        else:
            # 记录待审核
            auto_applied = False
            message = f"发现{len(diff.get('changed_fields', []))}处差异，等待审核"

        return Response({
            "success": True,
            "has_changes": True,
            "auto_applied": auto_applied,
            "confidence": confidence,
            "message": message,
            "diff": diff,
            "history_id": history.id
        })

    except HistoricalMap.DoesNotExist:
        return Response({
            "success": False,
            "error": "地图不存在"
        }, status=status.HTTP_404_NOT_FOUND)
    except Exception as e:
        return Response({
            "success": False,
            "error": f"处理失败: {str(e)}"
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


# ============ 辅助函数 ============

def _get_map_image_path(map_obj: HistoricalMap) -> Optional[str]:
    """获取地图图片路径"""
    # 优先从扫描项获取
    scan_item = MapScanItem.objects.filter(map_record=map_obj).first()
    if scan_item and scan_item.image_path:
        return scan_item.image_path

    # 其次尝试map_file
    if map_obj.map_file:
        try:
            return map_obj.map_file.path
        except:
            pass

    return None


def _extract_map_data(map_obj: HistoricalMap) -> dict:
    """从地图对象提取关键数据（委托给 smart_comparator）"""
    from .services.smart_comparator import extract_map_data
    data = extract_map_data(map_obj)
    # 兼容旧逻辑：保留 projection 字段
    data['projection'] = map_obj.projection.name if map_obj.projection else None
    return data


def _calculate_data_diff(old_data: dict, new_data: dict) -> dict:
    """计算新旧数据的差异（委托给 smart_comparator）"""
    from .services.smart_comparator import calculate_data_diff
    result = calculate_data_diff(old_data, new_data)
    # 兼容旧逻辑：保留 projection 字段的比较
    old_proj = old_data.get('projection')
    new_proj = new_data.get('projection')
    if str(old_proj or '').strip() != str(new_proj or '').strip():
        result['has_changes'] = True
        result['changed_fields'].append('projection')
        result['detail']['projection'] = {'old': old_proj, 'new': new_proj}
    return result


def _apply_ai_changes(map_obj: HistoricalMap, new_data: dict, history: AIRecognitionHistory):
    """应用AI识别的变更到地图对象"""
    updated_fields = []

    # 字段映射和处理逻辑与 ai_apply_revalidation 相同
    # 这里简化处理，只更新字符串字段

    string_fields = ['title', 'subtitle', 'description', 'keywords',
                    'publisher', 'scale', 'coverage_area']

    for field in string_fields:
        if field in new_data and new_data[field]:
            setattr(map_obj, field, new_data[field])
            updated_fields.append(field)

    # 处理外键
    if new_data.get('historical_period'):
        from .models import HistoricalPeriod
        period, _ = HistoricalPeriod.objects.get_or_create(
            name=new_data['historical_period']
        )
        map_obj.historical_period = period
        updated_fields.append('historical_period')

    if new_data.get('map_type'):
        from .models import MapType
        map_type, _ = MapType.objects.get_or_create(
            name=new_data['map_type']
        )
        map_obj.map_type = map_type
        updated_fields.append('map_type')

    # 保存并标记历史
    map_obj.save()
    history.mark_applied(updated_fields, None)
