from rest_framework import viewsets, permissions, filters, status
from rest_framework import mixins
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.response import Response
from django.db.models import Avg, Count, Q, F
from django.utils import timezone
from django.shortcuts import get_object_or_404
from django.views.decorators.csrf import csrf_exempt
from django_filters import rest_framework as django_filters
from .models import (
    HistoricalMap, MapImage, MapComment, MapCollection, MapViewHistory,
    HistoricalPeriod, GeographicRegion, MapType, MapTheme,
    Cartographer, MapLanguage, ProjectionType, ScaleLevel
)
from .serializers import (
    HistoricalMapListSerializer,
    HistoricalMapDetailSerializer,
    HistoricalMapCreateUpdateSerializer,
    MapCommentSerializer,
    MapCollectionSerializer,
    MapViewHistorySerializer,
    HistoricalPeriodSerializer,
    GeographicRegionSerializer,
    MapTypeSerializer,
    MapThemeSerializer,
    CartographerSerializer,
    MapLanguageSerializer,
    ProjectionTypeSerializer,
    ScaleLevelSerializer,
    CategoryStatsSerializer
)

class HistoricalMapFilter(django_filters.FilterSet):
    """地图过滤器"""
    historical_period = django_filters.NumberFilter(field_name='historical_period__id')
    historical_period_search = django_filters.CharFilter(field_name='historical_period__name', lookup_expr='icontains')
    geographic_region = django_filters.NumberFilter(field_name='geographic_regions__id')
    map_type = django_filters.NumberFilter(field_name='map_type__id')
    theme = django_filters.NumberFilter(field_name='themes__id')
    cartographer = django_filters.NumberFilter(field_name='cartographer__id')
    language = django_filters.NumberFilter(field_name='language__id')
    projection = django_filters.NumberFilter(field_name='projection__id')
    scale_level = django_filters.NumberFilter(field_name='scale_level__id')
    min_rating = django_filters.NumberFilter(field_name='average_rating', lookup_expr='gte')
    max_rating = django_filters.NumberFilter(field_name='average_rating', lookup_expr='lte')
    start_date = django_filters.DateFilter(field_name='publication_date', lookup_expr='gte')
    end_date = django_filters.DateFilter(field_name='publication_date', lookup_expr='lte')

    class Meta:
        model = HistoricalMap
        fields = ['historical_period', 'historical_period_search', 'geographic_region', 'map_type', 'theme',
                 'cartographer', 'language', 'projection', 'scale_level',
                 'min_rating', 'max_rating', 'start_date', 'end_date']

class HistoricalMapViewSet(viewsets.ModelViewSet):
    """历史地图的视图集"""
    queryset = HistoricalMap.objects.all()
    filter_backends = [django_filters.DjangoFilterBackend,
                      filters.SearchFilter, filters.OrderingFilter]
    filterset_class = HistoricalMapFilter
    search_fields = [
        'title', 'subtitle', 'description', 'keywords',
        'coverage_area', 'publisher', 'related_events', 'cultural_context',
        'cartographer__name',
        'historical_period__name',
        'map_type__name',
        'themes__name',
        'geographic_regions__name',
        'language__name',
    ]
    ordering_fields = ['created_at', 'view_count', 'average_rating', 'publication_date']
    ordering = ['-created_at']

    def get_queryset(self):
        qs = super().get_queryset()
        if self.action == 'retrieve':
            qs = qs.prefetch_related('images')
        elif self.action == 'list':
            qs = qs.annotate(_image_count=Count('images'))
        return qs

    def get_serializer_context(self):
        """添加request到序列化器上下文"""
        context = super().get_serializer_context()
        context['request'] = self.request
        return context

    def get_serializer_class(self):
        if self.action == 'list':
            return HistoricalMapListSerializer
        elif self.action == 'retrieve':
            return HistoricalMapDetailSerializer
        elif self.action in ['create', 'update', 'partial_update']:
            return HistoricalMapCreateUpdateSerializer
        return HistoricalMapDetailSerializer

    def list(self, request, *args, **kwargs):
        """重写列表方法以返回正确的响应格式"""
        queryset = self.filter_queryset(self.get_queryset()).distinct()
        page = self.paginate_queryset(queryset)

        if page is not None:
            serializer = self.get_serializer(page, many=True)
            response = self.get_paginated_response(serializer.data)
            return Response({
                'data': response.data['results'],
                'total': response.data['count'],
                'page': int(request.query_params.get('page', 1)),
                'page_size': len(page)
            })

        serializer = self.get_serializer(queryset, many=True)
        return Response({
            'data': serializer.data,
            'total': len(serializer.data),
            'page': 1,
            'page_size': len(serializer.data)
        })

    def retrieve(self, request, *args, **kwargs):
        """获取单个地图详情，并增加浏览次数"""
        instance = self.get_object()
        # 原子更新浏览次数，避免并发竞态
        HistoricalMap.objects.filter(pk=instance.pk).update(view_count=F('view_count') + 1)
        instance.refresh_from_db()

        if request.user.is_authenticated:
            # upsert：同一用户同一地图只保留一条记录，更新浏览时间
            MapViewHistory.objects.update_or_create(
                user=request.user, map=instance,
                defaults={'viewed_at': timezone.now()}
            )

        serializer = self.get_serializer(instance)
        return Response({
            'data': serializer.data
        })

    @action(detail=True, methods=['post'])
    def toggle_collection(self, request, pk=None):
        """切换收藏状态"""
        if not request.user.is_authenticated:
            return Response({'error': '请先登录'}, status=status.HTTP_401_UNAUTHORIZED)

        map_instance = self.get_object()
        collection, created = MapCollection.objects.get_or_create(
            user=request.user,
            map=map_instance
        )

        if not created:
            collection.delete()
            return Response({'status': 'uncollected'})

        return Response({'status': 'collected'})

    @action(detail=True, methods=['get'], url_path='images/(?P<page_number>\\d+)')
    def get_image_page(self, request, pk=None, page_number=None):
        """获取多图地图的指定页图片信息"""
        from .serializers import MapImageSerializer
        map_instance = self.get_object()
        try:
            image = MapImage.objects.get(map=map_instance, page_number=int(page_number))
        except MapImage.DoesNotExist:
            return Response({'error': f'第 {page_number} 页不存在'}, status=status.HTTP_404_NOT_FOUND)
        serializer = MapImageSerializer(image, context=self.get_serializer_context())
        return Response({'data': serializer.data})

    @action(detail=True, methods=['get'], url_path='images/(?P<page_number>\\d+)/download')
    def download_image_page(self, request, pk=None, page_number=None):
        """下载多图地图的指定页原图"""
        from django.http import FileResponse
        map_instance = self.get_object()
        try:
            image = MapImage.objects.get(map=map_instance, page_number=int(page_number))
        except MapImage.DoesNotExist:
            return Response({'error': f'第 {page_number} 页不存在'}, status=status.HTTP_404_NOT_FOUND)

        map_instance.download_count += 1
        map_instance.save(update_fields=['download_count'])

        return FileResponse(
            open(image.image.path, 'rb'),
            as_attachment=True,
            filename=f'{map_instance.title}_第{page_number}页.jpg'
        )

    @action(detail=False, methods=['get'])
    def categories(self, request):
        """获取所有分类信息"""
        return Response({
            'data': {
                'historical_periods': HistoricalPeriodSerializer(HistoricalPeriod.objects.all(), many=True).data,
                'geographic_regions': GeographicRegionSerializer(GeographicRegion.objects.all(), many=True).data,
                'map_types': MapTypeSerializer(MapType.objects.all(), many=True).data,
                'themes': MapThemeSerializer(MapTheme.objects.all(), many=True).data,
                'cartographers': CartographerSerializer(Cartographer.objects.all(), many=True).data,
                'languages': MapLanguageSerializer(MapLanguage.objects.all(), many=True).data,
                'projections': ProjectionTypeSerializer(ProjectionType.objects.all(), many=True).data,
                'scale_levels': ScaleLevelSerializer(ScaleLevel.objects.all(), many=True).data,
            }
        })

    @action(detail=False, methods=['get'])
    def stats(self, request):
        """获取地图统计信息"""
        total_maps = HistoricalMap.objects.count()
        
        # 使用聚合查询并处理可能的空值
        by_period = HistoricalMap.objects.values(
            'historical_period__name'
        ).annotate(count=Count('id'))
        
        by_type = HistoricalMap.objects.values(
            'map_type__name'
        ).annotate(count=Count('id'))
        
        by_language = HistoricalMap.objects.values(
            'language__name'
        ).annotate(count=Count('id'))
        
        rating_distribution = MapComment.objects.values(
            'rating'
        ).annotate(count=Count('id')).order_by('rating')

        return Response({
            'data': {
                'total_maps': total_maps,
                'by_period': [
                    {
                        'category': item['historical_period__name'] or '未分类',
                        'count': item['count'],
                        'percentage': (item['count'] / total_maps * 100) if total_maps > 0 else 0
                    }
                    for item in by_period
                ],
                'by_type': [
                    {
                        'category': item['map_type__name'] or '未分类',
                        'count': item['count'],
                        'percentage': (item['count'] / total_maps * 100) if total_maps > 0 else 0
                    }
                    for item in by_type
                ],
                'by_language': [
                    {
                        'category': item['language__name'] or '未分类',
                        'count': item['count'],
                        'percentage': (item['count'] / total_maps * 100) if total_maps > 0 else 0
                    }
                    for item in by_language
                ],
                'rating_distribution': [
                    {
                        'rating': item['rating'],
                        'count': item['count']
                    }
                    for item in rating_distribution
                ]
            }
        })

class MapCommentViewSet(viewsets.ModelViewSet):
    """地图评论的视图集"""
    serializer_class = MapCommentSerializer
    permission_classes = [permissions.IsAuthenticatedOrReadOnly]
    pagination_class = None  # 禁用分页，返回所有评论

    def get_queryset(self):
        """根据地图ID获取评论"""
        map_id = self.kwargs.get('map_id') or self.request.query_params.get('map')
        if map_id:
            return MapComment.objects.filter(map_id=map_id).select_related('user', 'map')
        return MapComment.objects.none()

    def get_serializer_context(self):
        """添加request到序列化器上下文"""
        context = super().get_serializer_context()
        context['request'] = self.request
        return context

    def list(self, request, *args, **kwargs):
        """重写列表方法以返回正确的响应格式"""
        queryset = self.get_queryset().order_by('-created_at')
        serializer = self.get_serializer(queryset, many=True)
        return Response({
            'data': serializer.data,
            'total': len(serializer.data)
        })

    def perform_create(self, serializer):
        """创建评论时自动关联当前用户和地图"""
        map_id = self.kwargs.get('map_id') or self.request.data.get('map')
        map_instance = get_object_or_404(HistoricalMap, id=map_id)
        
        serializer.save(
            user=self.request.user,
            map=map_instance
        )
        
        # 更新地图的平均评分
        avg_rating = MapComment.objects.filter(map=map_instance).aggregate(Avg('rating'))
        map_instance.average_rating = avg_rating['rating__avg'] or 0.0
        map_instance.save()

    def create(self, request, *args, **kwargs):
        """重写创建方法以返回正确的响应格式"""
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        self.perform_create(serializer)
        return Response({
            'data': serializer.data,
            'message': '评论创建成功'
        }, status=status.HTTP_201_CREATED)

    def update(self, request, *args, **kwargs):
        """重写更新方法以返回正确的响应格式"""
        partial = kwargs.pop('partial', False)
        instance = self.get_object()
        serializer = self.get_serializer(instance, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)
        self.perform_update(serializer)
        return Response({
            'data': serializer.data,
            'message': '评论更新成功'
        })

    def destroy(self, request, *args, **kwargs):
        """重写删除方法以返回正确的响应格式"""
        instance = self.get_object()
        map_instance = instance.map
        self.perform_destroy(instance)
        
        # 更新地图的平均评分
        avg_rating = MapComment.objects.filter(map=map_instance).aggregate(Avg('rating'))
        map_instance.average_rating = avg_rating['rating__avg'] or 0.0
        map_instance.save()
        
        return Response({
            'message': '评论删除成功'
        }, status=status.HTTP_200_OK)

class MapCollectionViewSet(mixins.ListModelMixin,
                          mixins.DestroyModelMixin,
                          viewsets.GenericViewSet):
    """用户收藏的视图集 — 支持列表和删除"""
    serializer_class = MapCollectionSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        """只返回当前用户的收藏"""
        return MapCollection.objects.filter(user=self.request.user)

    def get_serializer_context(self):
        """添加request到序列化器上下文"""
        context = super().get_serializer_context()
        context['request'] = self.request
        return context

    def list(self, request, *args, **kwargs):
        """重写列表方法以返回正确的响应格式"""
        queryset = self.filter_queryset(self.get_queryset())
        page = self.paginate_queryset(queryset)

        if page is not None:
            serializer = self.get_serializer(page, many=True)
            response = self.get_paginated_response(serializer.data)
            return Response({
                'data': response.data['results'],
                'total': response.data['count'],
                'page': int(request.query_params.get('page', 1)),
                'page_size': len(page)
            })

        serializer = self.get_serializer(queryset, many=True)
        return Response({
            'data': serializer.data,
            'total': len(serializer.data),
            'page': 1,
            'page_size': len(serializer.data)
        })

    def destroy(self, request, *args, **kwargs):
        """删除收藏（取消收藏）"""
        instance = self.get_object()
        self.perform_destroy(instance)
        return Response({'status': 'uncollected'}, status=status.HTTP_200_OK)

class MapViewHistoryViewSet(mixins.ListModelMixin,
                            mixins.DestroyModelMixin,
                            viewsets.GenericViewSet):
    """浏览历史的视图集 — 支持列表、删除单条和清除全部"""
    serializer_class = MapViewHistorySerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        """只返回当前用户的浏览历史"""
        return MapViewHistory.objects.filter(user=self.request.user)

    def get_serializer_context(self):
        """添加request到序列化器上下文"""
        context = super().get_serializer_context()
        context['request'] = self.request
        return context

    def list(self, request, *args, **kwargs):
        """重写列表方法以返回正确的响应格式"""
        queryset = self.filter_queryset(self.get_queryset())
        page = self.paginate_queryset(queryset)

        if page is not None:
            serializer = self.get_serializer(page, many=True)
            response = self.get_paginated_response(serializer.data)
            return Response({
                'data': response.data['results'],
                'total': response.data['count'],
                'page': int(request.query_params.get('page', 1)),
                'page_size': len(page)
            })

        serializer = self.get_serializer(queryset, many=True)
        return Response({
            'data': serializer.data,
            'total': len(serializer.data),
            'page': 1,
            'page_size': len(serializer.data)
        })

    @action(detail=False, methods=['delete'], url_path='clear_all')
    def clear_all(self, request, pk=None):
        """清除当前用户的所有浏览历史"""
        count, _ = MapViewHistory.objects.filter(user=request.user).delete()
        return Response({'status': 'cleared', 'count': count})

class HistoricalPeriodViewSet(viewsets.ReadOnlyModelViewSet):
    """历史时期视图集"""
    queryset = HistoricalPeriod.objects.all()
    serializer_class = HistoricalPeriodSerializer
    permission_classes = [permissions.IsAuthenticatedOrReadOnly]
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    search_fields = ['name', 'description']
    ordering_fields = ['name', 'order']
    ordering = ['order', 'name']

    def list(self, request, *args, **kwargs):
        """重写列表方法以返回正确的响应格式"""
        queryset = self.filter_queryset(self.get_queryset())
        serializer = self.get_serializer(queryset, many=True)
        return Response({
            'data': serializer.data
        })

class GeographicRegionViewSet(viewsets.ReadOnlyModelViewSet):
    """地理区域视图集"""
    queryset = GeographicRegion.objects.all()
    serializer_class = GeographicRegionSerializer
    permission_classes = [permissions.IsAuthenticatedOrReadOnly]
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    search_fields = ['name', 'description', 'parent__name']
    ordering_fields = ['name', 'order']
    ordering = ['order', 'name']

    def list(self, request, *args, **kwargs):
        """重写列表方法以返回正确的响应格式"""
        queryset = self.filter_queryset(self.get_queryset())
        serializer = self.get_serializer(queryset, many=True)
        return Response({
            'data': serializer.data
        })

class MapTypeViewSet(viewsets.ReadOnlyModelViewSet):
    """地图类型视图集"""
    queryset = MapType.objects.all()
    serializer_class = MapTypeSerializer
    permission_classes = [permissions.IsAuthenticatedOrReadOnly]
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    search_fields = ['name', 'description']
    ordering_fields = ['name', 'order']
    ordering = ['order', 'name']

    def list(self, request, *args, **kwargs):
        """重写列表方法以返回正确的响应格式"""
        queryset = self.filter_queryset(self.get_queryset())
        serializer = self.get_serializer(queryset, many=True)
        return Response({
            'data': serializer.data
        })

class MapThemeViewSet(viewsets.ReadOnlyModelViewSet):
    """地图主题视图集"""
    queryset = MapTheme.objects.all()
    serializer_class = MapThemeSerializer
    permission_classes = [permissions.IsAuthenticatedOrReadOnly]
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    search_fields = ['name', 'description']
    ordering_fields = ['name', 'order']
    ordering = ['order', 'name']

    def list(self, request, *args, **kwargs):
        """重写列表方法以返回正确的响应格式"""
        queryset = self.filter_queryset(self.get_queryset())
        serializer = self.get_serializer(queryset, many=True)
        return Response({
            'data': serializer.data
        })

class CartographerViewSet(viewsets.ReadOnlyModelViewSet):
    """制图者视图集"""
    queryset = Cartographer.objects.all()
    serializer_class = CartographerSerializer
    permission_classes = [permissions.IsAuthenticatedOrReadOnly]
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    search_fields = ['name', 'description', 'period']
    ordering_fields = ['name', 'type', 'period']
    ordering = ['name']

    def list(self, request, *args, **kwargs):
        """重写列表方法以返回正确的响应格式"""
        queryset = self.filter_queryset(self.get_queryset())
        serializer = self.get_serializer(queryset, many=True)
        return Response({
            'data': serializer.data
        })

class MapLanguageViewSet(viewsets.ReadOnlyModelViewSet):
    """地图语言视图集"""
    queryset = MapLanguage.objects.all()
    serializer_class = MapLanguageSerializer
    permission_classes = [permissions.IsAuthenticatedOrReadOnly]
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    search_fields = ['name', 'code']
    ordering_fields = ['name', 'code']
    ordering = ['name']

    def list(self, request, *args, **kwargs):
        """重写列表方法以返回正确的响应格式"""
        queryset = self.filter_queryset(self.get_queryset())
        serializer = self.get_serializer(queryset, many=True)
        return Response({
            'data': serializer.data
        })

class ProjectionTypeViewSet(viewsets.ReadOnlyModelViewSet):
    """投影方式视图集"""
    queryset = ProjectionType.objects.all()
    serializer_class = ProjectionTypeSerializer
    permission_classes = [permissions.IsAuthenticatedOrReadOnly]
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    search_fields = ['name', 'description']
    ordering_fields = ['name']
    ordering = ['name']

    def list(self, request, *args, **kwargs):
        """重写列表方法以返回正确的响应格式"""
        queryset = self.filter_queryset(self.get_queryset())
        serializer = self.get_serializer(queryset, many=True)
        return Response({
            'data': serializer.data
        })

class ScaleLevelViewSet(viewsets.ReadOnlyModelViewSet):
    """比例尺级别视图集"""
    queryset = ScaleLevel.objects.all()
    serializer_class = ScaleLevelSerializer
    permission_classes = [permissions.IsAuthenticatedOrReadOnly]
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    search_fields = ['name', 'description']
    ordering_fields = ['name', 'range_start', 'range_end']
    ordering = ['range_start']

    def list(self, request, *args, **kwargs):
        """重写列表方法以返回正确的响应格式"""
        queryset = self.filter_queryset(self.get_queryset())
        serializer = self.get_serializer(queryset, many=True)
        return Response({
            'data': serializer.data
        })


# ============ 图片旋转 API ============

@api_view(['POST'])
@permission_classes([permissions.IsAuthenticated])
def map_image_rotate(request, map_id: int, page_number: int):
    """
    保存地图图片的旋转角度

    POST /api/maps/{map_id}/images/{page_number}/rotate/

    Body: { "rotation": 90 }  (0/90/180/270)

    注意：需要先执行 migration 0021 才能使用此接口
    """
    try:
        map_obj = HistoricalMap.objects.get(id=map_id)
    except HistoricalMap.DoesNotExist:
        return Response({"error": "地图不存在"}, status=status.HTTP_404_NOT_FOUND)

    try:
        MapImage.objects.get(map=map_obj, page_number=page_number)
    except MapImage.DoesNotExist:
        return Response({"error": f"第{page_number}页不存在"}, status=status.HTTP_404_NOT_FOUND)

    rotation = request.data.get('rotation')
    if rotation is None:
        return Response({"error": "缺少 rotation 参数"}, status=status.HTTP_400_BAD_REQUEST)

    # 规范化到 0/90/180/270
    try:
        rotation = int(rotation) % 360
        rotation = round(rotation / 90) * 90
    except (ValueError, TypeError):
        return Response({"error": "rotation 必须是整数"}, status=status.HTTP_400_BAD_REQUEST)

    # 安全写入：检查 rotation 列是否存在（migration 未执行时降级处理）
    try:
        MapImage.objects.filter(map=map_obj, page_number=page_number).update(rotation=rotation)
    except Exception:
        # migration 未执行，rotation 列不存在 — 用 raw SQL 兼容
        return Response({
            "success": False,
            "error": "旋转保存功能需要先执行数据库迁移（migration 0021）",
        }, status=status.HTTP_503_SERVICE_UNAVAILABLE)

    return Response({
        "success": True,
        "page_number": page_number,
        "rotation": rotation,
    })
