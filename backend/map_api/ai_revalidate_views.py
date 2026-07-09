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
from django.core.files.base import ContentFile
from django.db import transaction
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated, IsAdminUser
from rest_framework.response import Response
from rest_framework import status

from .models import HistoricalMap, MapImage, AIRecognitionHistory
from .models_scan import MapScanItem
from .services.ai_analyzer_v2 import MapAIAnalyzerV2


@api_view(['POST'])
@permission_classes([IsAdminUser])
@csrf_exempt
def ai_revalidate_map(request, map_id: int):
    """
    AI重新识别地图

    POST /api/maps/{id}/ai-revalidate/

    Body:
        {
            "depth": "cover_only" | "sampled" | "full"  (默认 cover_only)
        }

    对已有地图记录进行AI重新识别，返回新旧数据对比。
    多图记录支持三种深度：仅封面、抽样识别、逐页识别。
    """
    try:
        # 获取地图记录
        map_obj = HistoricalMap.objects.get(id=map_id)

        # 获取识别深度参数
        depth = request.data.get('depth', 'cover_only')
        valid_depths = ['cover_only', 'sampled', 'full']
        if depth not in valid_depths:
            depth = 'cover_only'

        # 调用AI识别
        analyzer = MapAIAnalyzerV2()
        if not analyzer.is_configured():
            return Response(
                {"error": "AI服务未配置"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

        # 多图记录 + 非封面深度 → 走多图识别
        if map_obj.is_multi_image and depth != 'cover_only':
            result = analyzer.analyze_multi_image_map(map_obj, depth=depth)
            if result['error']:
                return Response(
                    {"error": result['error']},
                    status=status.HTTP_500_INTERNAL_SERVER_ERROR
                )

            new_data = result['record_data']
            confidence = result['confidence']
            page_results = result['page_results']
            overall_description = result['overall_description']

            old_data = _extract_map_data(map_obj)
            diff = _calculate_data_diff(old_data, new_data)

            # 将逐页结果和元数据存入 diff_summary，确保落库（无需改模型）
            diff['recognition_type'] = 'record'
            diff['depth'] = depth
            diff['page_results'] = page_results
            diff['overall_description'] = overall_description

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
                "depth": depth,
                "old_data": old_data,
                "new_data": new_data,
                "diff": diff,
                "confidence": confidence,
                "ai_model": analyzer.MODEL_NAME,
                "page_results": page_results,
                "overall_description": overall_description,
            })

        # 单图 或 cover_only → 走原有逻辑
        image_path = _get_map_image_path(map_obj)
        if not image_path:
            return Response(
                {"error": "无法获取地图图片路径"},
                status=status.HTTP_400_BAD_REQUEST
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

        # 标记识别类型，方便前端区分
        diff['recognition_type'] = 'record'
        diff['depth'] = 'cover_only'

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
            "depth": "cover_only",
            "old_data": old_data,
            "new_data": new_data,
            "diff": diff,
            "confidence": confidence,
            "ai_model": analyzer.MODEL_NAME,
            "page_results": [],
            "overall_description": "",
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
                        'publisher', 'scale', 'coverage_area', 'coordinates',
                        'version', 'related_events', 'cultural_context']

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

        # 更新 color_mode（choice 字段，限制值域）
        if 'color_mode' in accepted_fields and 'color_mode' in new_data:
            cm = new_data['color_mode']
            if cm in ('color', 'bw'):
                map_obj.color_mode = cm
                updated_fields.append('color_mode')

        # 更新逐页识别结果（新增）
        page_results_data = data.get('page_results')
        if page_results_data and isinstance(page_results_data, list):
            from .models import MapImage
            for page_result in page_results_data:
                page_num = page_result.get('page_number')
                if not page_num:
                    continue
                try:
                    img = MapImage.objects.get(map=map_obj, page_number=page_num)
                    if page_result.get('page_type'):
                        img.page_type = page_result['page_type']
                    if page_result.get('page_description'):
                        img.page_description = page_result['page_description']
                    if page_result.get('page_keywords'):
                        img.page_keywords = page_result['page_keywords']
                    img.save(update_fields=['page_type', 'page_description', 'page_keywords'])
                except MapImage.DoesNotExist:
                    pass
            updated_fields.append('page_results')

        # 更新识别深度标记（优先用前端传值，其次从历史记录取）
        depth = data.get('depth') or history.diff_summary.get('depth', 'cover_only')
        map_obj.ai_recognition_depth = depth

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
                "old_data": record.old_data,
                "new_data": record.new_data,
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


@api_view(['GET'])
@permission_classes([IsAdminUser])
def ai_pending_check(request, map_id: int):
    """
    检查是否有未处理的AI识别结果

    GET /api/maps/{id}/ai-pending-check/

    返回最近一条 pending 状态的识别记录（含完整新旧数据），
    供前端弹窗直接展示，无需重新识别。
    """
    try:
        map_obj = HistoricalMap.objects.get(id=map_id)
    except HistoricalMap.DoesNotExist:
        return Response({"error": "地图不存在"}, status=status.HTTP_404_NOT_FOUND)

    pending = AIRecognitionHistory.objects.filter(
        map_record=map_obj, status='pending'
    ).order_by('-recognized_at').first()

    if not pending:
        return Response({"has_pending": False})

    return Response({
        "has_pending": True,
        "record": {
            "history_id": pending.id,
            "ai_model": pending.ai_model,
            "confidence": pending.confidence,
            "recognized_at": pending.recognized_at.isoformat(),
            "old_data": pending.old_data,
            "new_data": pending.new_data,
            "diff": pending.diff_summary,
        }
    })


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
    """获取地图图片路径（兼容单图和多图记录）"""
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

    # 多图记录：取第1页（封面）
    first_image = map_obj.images.order_by('page_number').first()
    if first_image and first_image.image:
        try:
            return first_image.image.path
        except:
            pass

    return None


def _extract_map_data(map_obj: HistoricalMap) -> dict:
    """从地图对象提取关键数据（委托给 smart_comparator）"""
    from .services.smart_comparator import extract_map_data
    return extract_map_data(map_obj)


def _calculate_data_diff(old_data: dict, new_data: dict) -> dict:
    """计算新旧数据的差异（委托给 smart_comparator）"""
    from .services.smart_comparator import calculate_data_diff
    return calculate_data_diff(old_data, new_data)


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


# ============ 单页识别 ============

@api_view(['POST'])
@permission_classes([IsAdminUser])
@csrf_exempt
def ai_revalidate_page(request, map_id: int, page_number: int):
    """
    AI识别地图的某一页（详细版，返回与封面识别同等的丰富字段）

    POST /api/maps/{id}/ai-revalidate-page/{page_number}/

    对多图记录的指定页面单独执行 AI 详细识别，返回：
    - 记录级字段对比（title, period, regions, type, cartographer, scale, description, keywords）
    - 页面级字段对比（page_type, page_description, page_keywords）
    - 地名列表

    用户确认后再调用 ai-apply 端点保存。
    """
    from .models import MapImage
    from .services.smart_comparator import calculate_data_diff, extract_map_data

    try:
        map_obj = HistoricalMap.objects.get(id=map_id)
    except HistoricalMap.DoesNotExist:
        return Response({"error": "地图不存在"}, status=status.HTTP_404_NOT_FOUND)

    try:
        map_image = MapImage.objects.get(map=map_obj, page_number=page_number)
    except MapImage.DoesNotExist:
        return Response(
            {"error": f"第{page_number}页不存在"},
            status=status.HTTP_404_NOT_FOUND
        )

    # 获取图片路径
    try:
        image_path = map_image.image.path
    except Exception:
        return Response(
            {"error": f"第{page_number}页图片文件不存在"},
            status=status.HTTP_400_BAD_REQUEST
        )

    # 调用 AI 详细识别（使用 DETAILED_PAGE_PROMPT，返回与封面识别同等的丰富字段）
    analyzer = MapAIAnalyzerV2()
    if not analyzer.is_configured():
        return Response({"error": "AI服务未配置"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    total_pages = map_obj.images.count()
    folder_name = map_obj.source_folder or ''

    page_data, error = analyzer._analyze_single_page_detailed(
        image_path, page_number, total_pages, folder_name
    )

    if error or not page_data:
        return Response(
            {"error": f"AI识别失败: {error or '返回空结果'}"},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )

    # 使用 AI 返回的置信度（来自 _estimate_confidence），不再硬编码
    confidence = page_data.pop('_confidence', None) or 0.7

    # === 记录级数据对比 ===
    old_record_data = extract_map_data(map_obj)
    # 从 AI 结果中提取记录级字段（与 RECOGNITION_PROMPT 输出格式对齐）
    new_record_data = {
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
    record_diff = calculate_data_diff(old_record_data, new_record_data)

    # === 页面级数据对比 ===
    old_page_data = {
        'page_type': map_image.page_type or '',
        'page_description': map_image.page_description or '',
        'page_keywords': map_image.page_keywords or '',
    }
    new_page_data = {
        'page_type': page_data.get('page_type', ''),
        'page_description': page_data.get('page_description', ''),
        'page_keywords': page_data.get('page_keywords', ''),
    }
    page_diff = calculate_data_diff(old_page_data, new_page_data)

    # 合并 diff：记录级 + 页面级
    combined_diff = {
        'has_changes': record_diff['has_changes'] or page_diff['has_changes'],
        'changed_fields': record_diff['changed_fields'] + [
            f'page:{f}' for f in page_diff['changed_fields']
        ],
        'detail': {
            **record_diff['detail'],
            **{f'page:{k}': v for k, v in page_diff['detail'].items()},
        },
        # 结构化存储，方便前端分组展示
        'record_diff': record_diff,
        'page_diff': page_diff,
        'recognition_type': 'page',
        'page_number': page_number,
        'depth': 'current_page',
    }

    # 合并 old_data / new_data（记录级 + 页面级，方便前端统一展示）
    combined_old = {**old_record_data, **old_page_data}
    combined_new = {**new_record_data, **new_page_data, 'place_names': page_data.get('place_names', [])}

    # 创建识别历史记录（审计追踪，供 ai-apply 端点使用）
    history = AIRecognitionHistory.objects.create(
        map_record=map_obj,
        ai_model=analyzer.MODEL_NAME,
        confidence=confidence,
        old_data=combined_old,
        new_data=combined_new,
        diff_summary=combined_diff,
        trigger_source='manual',
        status='pending'
    )

    return Response({
        "success": True,
        "history_id": history.id,
        "page_number": page_number,
        "old_data": combined_old,
        "new_data": combined_new,
        "diff": combined_diff,
        "place_names": page_data.get('place_names', []),
        "confidence": confidence,
        "ai_model": analyzer.MODEL_NAME,
    })


# ============ AI识别并另存为新记录 ============

@api_view(['POST'])
@permission_classes([IsAdminUser])
@csrf_exempt
def ai_revalidate_and_detach(request, map_id: int, page_number: int):
    """
    AI识别指定页并另存为新记录（从原记录分离）

    POST /api/maps/{id}/images/{page_number}/ai-revalidate-and-detach/

    Body:
        {
            "history_id": 123,      // 可选：复用已有识别结果（来自 ai_revalidate_page）
                                     // 不传则自动执行AI识别
        }

    流程:
    1. 获取/执行AI识别结果
    2. 用AI识别的元数据创建新 HistoricalMap
    3. 将该 MapImage 从原记录移到新记录
    4. 原记录剩余图片重排页码，更新 source_type 和缩略图
    5. 返回新记录ID
    """
    from .models import (
        HistoricalPeriod, MapType, Cartographer, MapLanguage,
        ProjectionType, GeographicRegion, MapTheme,
    )
    from .services.smart_comparator import extract_map_data, calculate_data_diff

    try:
        source_map = HistoricalMap.objects.get(id=map_id)
    except HistoricalMap.DoesNotExist:
        return Response({"error": "地图不存在"}, status=status.HTTP_404_NOT_FOUND)

    try:
        map_image = MapImage.objects.get(map=source_map, page_number=page_number)
    except MapImage.DoesNotExist:
        return Response({"error": f"第{page_number}页不存在"}, status=status.HTTP_404_NOT_FOUND)

    # 校验原记录至少还剩1张图
    total_images = source_map.images.count()
    if total_images <= 1:
        return Response(
            {"error": "原记录只有1张图片，无法分离"},
            status=status.HTTP_400_BAD_REQUEST,
        )

    # ---- 获取AI识别结果 ----
    history_id = request.data.get('history_id')
    ai_data = None
    confidence = 0.0
    ai_model = ''

    if history_id:
        # 复用已有识别结果
        try:
            history = AIRecognitionHistory.objects.get(id=history_id, map_record=source_map)
            ai_data = history.new_data
            confidence = history.confidence
            ai_model = history.ai_model
        except AIRecognitionHistory.DoesNotExist:
            return Response(
                {"error": "识别历史记录不存在或不属于该地图"},
                status=status.HTTP_400_BAD_REQUEST,
            )
    else:
        # 执行AI识别
        try:
            image_path = map_image.image.path
        except Exception:
            return Response(
                {"error": f"第{page_number}页图片文件不存在"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        analyzer = MapAIAnalyzerV2()
        if not analyzer.is_configured():
            return Response({"error": "AI服务未配置"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

        total_pages = source_map.images.count()
        folder_name = source_map.source_folder or ''

        page_data, error = analyzer._analyze_single_page_detailed(
            image_path, page_number, total_pages, folder_name
        )

        if error or not page_data:
            return Response(
                {"error": f"AI识别失败: {error or '返回空结果'}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        confidence = page_data.pop('_confidence', None) or 0.7
        ai_model = analyzer.MODEL_NAME

        # 转换为统一格式（与 new_data 格式对齐）
        ai_data = {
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

    with transaction.atomic():
        # ---- 创建新 HistoricalMap，使用AI识别的元数据 ----
        new_map = HistoricalMap(
            title=ai_data.get('title') or f"{source_map.title}(分离)",
            subtitle=ai_data.get('subtitle', ''),
            description=ai_data.get('description', ''),
            keywords=ai_data.get('keywords', ''),
            publisher=ai_data.get('publisher', ''),
            scale=ai_data.get('scale', ''),
            coverage_area=ai_data.get('coverage_area', ''),
            coordinates=source_map.coordinates,  # AI不识别坐标，保留原值
            related_events=ai_data.get('related_events', ''),
            cultural_context=ai_data.get('cultural_context', ''),
            color_mode=ai_data.get('color_mode', '') or source_map.color_mode,
            source_folder=source_map.source_folder,
            source_type='single',
            ai_recognition_depth='cover_only',
            ai_model_version=ai_model or source_map.ai_model_version,
        )

        # 日期
        pub_date_str = ai_data.get('publication_date', '')
        if pub_date_str:
            from datetime import datetime
            for fmt in ['%Y-%m-%d', '%Y/%m/%d', '%Y年%m月%d日']:
                try:
                    new_map.publication_date = datetime.strptime(pub_date_str, fmt).date()
                    break
                except (ValueError, TypeError):
                    continue

        # 先保存以获取主键（FK需要id），map_file 暂不设置
        new_map.save()

        # FK 字段：通过名称查找或创建
        if ai_data.get('historical_period'):
            new_map.historical_period = HistoricalPeriod.objects.filter(
                name=ai_data['historical_period']
            ).first() or HistoricalPeriod.objects.create(name=ai_data['historical_period'])

        if ai_data.get('map_type'):
            new_map.map_type = MapType.objects.filter(
                name=ai_data['map_type']
            ).first() or MapType.objects.create(name=ai_data['map_type'])

        if ai_data.get('cartographer'):
            new_map.cartographer = Cartographer.objects.filter(
                name=ai_data['cartographer']
            ).first() or Cartographer.objects.create(
                name=ai_data['cartographer'], type='person'
            )

        if ai_data.get('language'):
            new_map.language = MapLanguage.objects.filter(
                name=ai_data['language']
            ).first() or MapLanguage.objects.create(
                name=ai_data['language'], code='unknown'
            )

        if ai_data.get('projection'):
            new_map.projection = ProjectionType.objects.filter(
                name=ai_data['projection']
            ).first() or ProjectionType.objects.create(name=ai_data['projection'])

        # M2M 字段
        if ai_data.get('geographic_regions'):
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

        # ---- 将原图文件复制到新记录 ----
        # 核心原则：原图（MapImage.image）是全分辨率文件（如6386x9129），
        # 必须完整复制到新记录的 map_file 和新 MapImage.image，
        # 否则前端单图模式只能显示缩略图（糊的），多图模式也无法放大看高清。

        # 1) 复制原图 → new_map.map_file（单图模式显示用，save() 自动生成缩略图和元数据）
        # 2) 复制原图 → 新 MapImage.image（多图模式画廊 / 全屏放大用）
        # 3) 复制缩略图 → 新 MapImage.thumbnail
        # 不能只改 FK：旧文件路径 map_images/{旧id}/page_N.jpg 与新 id 不对应，
        # 旧记录删除时文件会级联丢失。

        # 读取原始图片文件
        original_image_content = None
        original_image_ext = 'jpg'
        try:
            map_image.image.open('rb')
            original_image_content = map_image.image.read()
            map_image.image.close()
            # 获取扩展名
            img_name = map_image.image.name
            original_image_ext = img_name.rsplit('.', 1)[-1] if '.' in img_name else 'jpg'
        except Exception as e:
            import logging
            logging.getLogger(__name__).error(f'读取原图失败: {e}')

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
            # -- 1. 设置 new_map.map_file（全分辨率原图，单图模式显示 & 放大用） --
            # save() 方法会自动从 map_file 生成缩略图和元数据
            new_map.map_file.save(
                f'{new_map.title}_{new_map.id}.{original_image_ext}',
                ContentFile(original_image_content),
                save=False,
            )
            # 注意：不手动设置 file_format/resolution/file_size，
            # 让 save() 方法从 map_file 自动提取（更可靠）

            # -- 2. 删除旧的 MapImage，在新记录目录下重建 --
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
            # 保存图片文件到新目录 map_images/{新id}/page_1.jpg（全分辨率原图）
            new_map_image.image.save(
                f'page_1.{original_image_ext}',
                ContentFile(original_image_content),
                save=False,
            )
            # 保存缩略图
            if original_thumb_content:
                new_map_image.thumbnail.save(
                    f'page_1_thumb.jpg',
                    ContentFile(original_thumb_content),
                    save=False,
                )
            new_map_image.save()

            # -- 3. 保存 new_map（save() 会从 map_file 自动生成缩略图和文件元数据） --
            new_map.save()
        else:
            # 无法读取原图文件时，降级：仅改 FK（文件路径不对应但 URL 仍可访问）
            map_image.map = new_map
            map_image.page_number = 1
            map_image.save(update_fields=['map', 'page_number'])
            new_map.save()

        # ---- 原记录剩余图片重排页码 ----
        remaining_images = source_map.images.order_by('page_number')
        for idx, img in enumerate(remaining_images, start=1):
            if img.page_number != idx:
                img.page_number = idx
                img.save(update_fields=['page_number'])

        # ---- 更新原记录：map_file、缩略图、source_type ----
        first_remaining = remaining_images.first()

        # 原记录 map_file：复制剩余第一张图的全分辨率原图
        # （确保只剩1张图时单图模式能正常显示；多图模式则 map_file 作为封面）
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
                # 清除旧缩略图，让 save() 从新的 map_file 重新生成
                if source_map.thumbnail:
                    try:
                        source_map.thumbnail.delete(save=False)
                    except Exception:
                        pass
                    source_map.thumbnail = None
                # 保存全分辨率原图到 map_file，save() 会自动生成缩略图和文件元数据
                source_map.map_file.save(
                    f'{source_map.title}_{source_map.id}.{first_img_ext}',
                    ContentFile(first_img_content),
                    save=False,
                )

        remaining_count = source_map.images.count()
        source_map.source_type = 'single' if remaining_count == 1 else 'multi_independent'
        # save() 会从 map_file 自动生成缩略图（如果 thumbnail 为空）和文件元数据
        source_map.save()

        # ---- 标记原识别历史为已拒绝（如果有的话） ----
        if history_id:
            try:
                history = AIRecognitionHistory.objects.get(id=history_id)
                history.status = 'rejected'
                history.review_notes = '已另存为新记录，原记录未修改'
                history.save(update_fields=['status', 'review_notes'])
            except AIRecognitionHistory.DoesNotExist:
                pass

    return Response({
        "success": True,
        "new_map_id": new_map.id,
        "new_map_title": new_map.title,
        "confidence": confidence,
        "ai_model": ai_model,
        "remaining_count": remaining_count,
    })
