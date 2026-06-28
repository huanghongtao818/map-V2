"""
地图扫描任务API视图
"""
import os
import json
from django.db import transaction
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_exempt
from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated, AllowAny
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image

from map_api.models_scan import MapScanTask, MapScanItem
from map_api.models import HistoricalMap
from map_api.services.scanner import MapDirectoryScanner
from map_api.services.ai_analyzer import MapAIAnalyzer
from map_api.serializers import (
    MapScanTaskSerializer, MapScanItemSerializer,
    MapScanTaskCreateSerializer, HistoricalMapDetailSerializer,
    HistoricalMapListSerializer
)


@method_decorator(csrf_exempt, name='dispatch')
class MapScanTaskViewSet(viewsets.ModelViewSet):
    """地图扫描任务视图集"""
    queryset = MapScanTask.objects.all()
    permission_classes = [AllowAny]  # 根据需要调整权限
    lookup_field = 'task_id'  # 使用task_id而不是pk作为URL参数

    def get_serializer_class(self):
        if self.action == 'create':
            return MapScanTaskCreateSerializer
        return MapScanTaskSerializer

    def create(self, request, *args, **kwargs):
        """重写创建方法，返回完整的任务信息"""
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        if request.user.is_authenticated:
            instance = serializer.save(created_by=request.user)
        else:
            instance = serializer.save()

        # 返回完整的序列化数据
        output_serializer = MapScanTaskSerializer(instance)
        return Response(output_serializer.data, status=status.HTTP_201_CREATED)

    @action(detail=False, methods=['post'])
    def validate_directory(self, request):
        """验证目录是否可访问"""
        directory = request.data.get('directory')

        if not directory:
            return Response({
                'valid': False,
                'error': '目录路径不能为空'
            }, status=status.HTTP_400_BAD_REQUEST)

        is_valid, error = MapDirectoryScanner.validate_directory(directory)

        if is_valid:
            # 估算扫描时间
            estimate = MapDirectoryScanner.estimate_scan_time(directory)
            return Response({
                'valid': True,
                'estimate': estimate
            })
        else:
            return Response({
                'valid': False,
                'error': error
            }, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=True, methods=['post'])
    def start_scan(self, request, task_id=None):
        """启动扫描任务"""
        task = self.get_object()

        if task.status not in ['pending', 'failed']:
            return Response({
                'error': f'任务状态为 {task.get_status_display()}，无法启动扫描'
            }, status=status.HTTP_400_BAD_REQUEST)

        try:
            # 创建扫描器
            scanner = MapDirectoryScanner(task)

            # 执行扫描
            folder_count, folders = scanner.scan()

            # 创建扫描项
            items_created = scanner.create_scan_items()

            # 更新任务状态
            if items_created > 0:
                task.status = 'processing'
            else:
                task.status = 'completed'
                if scanner.errors:
                    task.error_log = '\n'.join(scanner.errors)

            task.save()

            serializer = MapScanTaskSerializer(task)
            return Response({
                'success': True,
                'task': serializer.data,
                'folders_found': folder_count,
                'items_created': items_created,
                'errors': scanner.errors
            })

        except Exception as e:
            task.status = 'failed'
            task.error_log = str(e)
            task.save()
            return Response({
                'error': str(e)
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    @action(detail=True, methods=['post'])
    def pause(self, request, task_id=None):
        """暂停任务"""
        task = self.get_object()

        if task.status not in ['scanning', 'processing']:
            return Response({
                'error': f'任务状态为 {task.get_status_display()}，无法暂停'
            }, status=status.HTTP_400_BAD_REQUEST)

        task.status = 'paused'
        task.save(update_fields=['status'])

        serializer = MapScanTaskSerializer(task)
        return Response({
            'success': True,
            'task': serializer.data
        })

    @action(detail=True, methods=['post'])
    def resume(self, request, task_id=None):
        """继续任务"""
        task = self.get_object()

        if task.status != 'paused':
            return Response({
                'error': f'任务状态为 {task.get_status_display()}，无法继续'
            }, status=status.HTTP_400_BAD_REQUEST)

        task.status = 'processing'
        task.save(update_fields=['status'])

        serializer = MapScanTaskSerializer(task)
        return Response({
            'success': True,
            'task': serializer.data
        })

    @action(detail=True, methods=['post'])
    def process_next(self, request, task_id=None):
        """处理下一个待识别项"""
        task = self.get_object()

        if task.status != 'processing':
            return Response({
                'error': f'任务状态为 {task.get_status_display()}，无法处理'
            }, status=status.HTTP_400_BAD_REQUEST)

        # 获取下一个待处理项
        next_item = task.items.filter(status='pending').first()

        if not next_item:
            # 检查是否所有任务都完成
            pending_count = task.items.filter(status__in=['pending', 'processing']).count()
            if pending_count == 0:
                task.status = 'completed'
                task.completed_at = timezone.now()
                task.save(update_fields=['status', 'completed_at'])

                serializer = MapScanTaskSerializer(task)
                return Response({
                    'success': True,
                    'complete': True,
                    'task': serializer.data
                })

            return Response({
                'error': '没有待处理的项'
            }, status=status.HTTP_400_BAD_REQUEST)

        # 处理扫描项
        analyzer = MapAIAnalyzer()
        success, error = analyzer.process_scan_item(next_item)

        # 更新任务统计
        task.update_progress()

        serializer = MapScanTaskSerializer(task)
        item_serializer = MapScanItemSerializer(next_item)

        return Response({
            'success': success,
            'task': serializer.data,
            'item': item_serializer.data,
            'error': error if not success else None
        })

    @action(detail=True, methods=['post'])
    def retry_failed(self, request, task_id=None):
        """重试失败的项"""
        task = self.get_object()

        failed_items = task.items.filter(status='failed')
        count = failed_items.count()

        if count == 0:
            return Response({
                'success': True,
                'message': '没有失败的项需要重试'
            })

        # 重置状态为待处理
        failed_items.update(status='pending', retry_count=0)

        serializer = MapScanTaskSerializer(task)
        return Response({
            'success': True,
            'message': f'已重置 {count} 个失败项',
            'task': serializer.data
        })

    @action(detail=True, methods=['get'])
    def items(self, request, task_id=None):
        """获取任务的扫描项列表"""
        task = self.get_object()

        # 过滤参数
        status_filter = request.query_params.get('status')
        items = task.items.all()

        if status_filter:
            items = items.filter(status=status_filter)

        serializer = MapScanItemSerializer(items, many=True)
        return Response({
            'items': serializer.data,
            'total': items.count()
        })

    @action(detail=True, methods=['post'])
    def confirm_all(self, request, task_id=None):
        """确认所有成功的扫描项（标记为已完成）"""
        task = self.get_object()

        # 获取所有已完成的扫描项
        completed_items = task.items.filter(status='completed')

        count = completed_items.count()

        serializer = MapScanTaskSerializer(task)
        return Response({
            'success': True,
            'confirmed_count': count,
            'task': serializer.data
        })

    @action(detail=True, methods=['post'])
    def delete_task(self, request, task_id=None):
        """删除单个任务及其相关数据"""
        task = self.get_object()

        delete_options = request.data.get('options', {})
        delete_items = delete_options.get('deleteItems', True)
        delete_maps = delete_options.get('deleteMaps', False)

        deleted_items = 0
        deleted_maps = 0

        with transaction.atomic():
            # 删除相关的地图记录
            if delete_maps:
                items_with_maps = task.items.filter(map_record__isnull=False)
                map_ids = list(items_with_maps.values_list('map_record_id', flat=True))
                deleted_maps = HistoricalMap.objects.filter(id__in=map_ids).delete()[0]

            # 删除扫描项
            if delete_items:
                deleted_items = task.items.count()
                task.items.all().delete()

            # 删除任务本身
            task.delete()

        return Response({
            'success': True,
            'deleted': 1,
            'itemsDeleted': deleted_items,
            'mapsDeleted': deleted_maps
        })

    @action(detail=False, methods=['post'])
    def batch_clean(self, request):
        """批量清理任务"""
        task_ids = request.data.get('taskIds', [])
        clean_options = request.data.get('options', {})
        clean_scope = request.data.get('scope', 'selected')
        keep_recent = request.data.get('keepRecent', 10)

        delete_items = clean_options.get('deleteItems', True)
        delete_maps = clean_options.get('deleteMaps', False)

        # 构建要删除的任务查询集
        if clean_scope == 'selected':
            tasks = MapScanTask.objects.filter(task_id__in=task_ids)
        elif clean_scope == 'old_failed':
            # 删除30天前的失败任务
            from datetime import timedelta
            cutoff = timezone.now() - timedelta(days=30)
            tasks = MapScanTask.objects.filter(
                status='failed',
                created_at__lt=cutoff
            )
        elif clean_scope == 'all_old':
            # 删除7天前的所有任务，保留最近的N个
            from datetime import timedelta
            cutoff = timezone.now() - timedelta(days=7)
            tasks = MapScanTask.objects.filter(created_at__lt=cutoff)
            if keep_recent > 0:
                # 排除最近的N个任务
                recent_ids = MapScanTask.objects.filter(
                    created_at__gte=cutoff
                ).order_by('-created_at').values_list('task_id', flat=True)[:keep_recent]
                tasks = tasks.exclude(task_id__in=list(recent_ids))
        else:
            tasks = MapScanTask.objects.none()

        count = tasks.count()
        deleted_items = 0
        deleted_maps = 0

        with transaction.atomic():
            # 删除相关的地图记录
            if delete_maps:
                items_with_maps = MapScanItem.objects.filter(
                    task__in=tasks,
                    map_record__isnull=False
                )
                map_ids = list(items_with_maps.values_list('map_record_id', flat=True))
                if map_ids:
                    deleted_maps = HistoricalMap.objects.filter(id__in=map_ids).delete()[0]

            # 删除扫描项
            if delete_items:
                deleted_items = MapScanItem.objects.filter(task__in=tasks).delete()[0]

            # 删除任务
            tasks.delete()

        return Response({
            'success': True,
            'deleted': count,
            'itemsDeleted': deleted_items,
            'mapsDeleted': deleted_maps
        })


@method_decorator(csrf_exempt, name='dispatch')
class MapScanItemViewSet(viewsets.ModelViewSet):
    """扫描单项视图集"""
    queryset = MapScanItem.objects.all()
    serializer_class = MapScanItemSerializer
    permission_classes = [AllowAny]

    @action(detail=True, methods=['get'])
    def map_detail(self, request, pk=None):
        """获取关联的地图详情"""
        item = self.get_object()

        if not item.map_record:
            return Response({
                'error': '该扫描项未关联地图记录'
            }, status=status.HTTP_404_NOT_FOUND)

        serializer = HistoricalMapDetailSerializer(item.map_record)
        return Response({
            'scan_item': MapScanItemSerializer(item).data,
            'map': serializer.data
        })

    @action(detail=True, methods=['post'])
    def reprocess(self, request, pk=None):
        """重新处理该扫描项"""
        item = self.get_object()

        if item.status == 'processing':
            return Response({
                'error': '该扫描项正在处理中'
            }, status=status.HTTP_400_BAD_REQUEST)

        # 重置状态
        item.status = 'pending'
        item.retry_count = 0
        item.error_message = ''
        item.save(update_fields=['status', 'retry_count', 'error_message'])

        # 处理
        analyzer = MapAIAnalyzer()
        success, error = analyzer.process_scan_item(item)

        serializer = MapScanItemSerializer(item)
        return Response({
            'success': success,
            'item': serializer.data,
            'error': error if not success else None
        })
