from rest_framework import serializers
from django.contrib.auth.models import User
from django.conf import settings
from .models import (
    HistoricalMap, MapImage, MapComment, MapCollection, MapViewHistory,
    HistoricalPeriod, GeographicRegion, MapType, MapTheme,
    Cartographer, MapLanguage, ProjectionType, ScaleLevel, PuzzleSession
)

class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ('id', 'username', 'email', 'is_staff')

class HistoricalPeriodSerializer(serializers.ModelSerializer):
    class Meta:
        model = HistoricalPeriod
        fields = '__all__'

class GeographicRegionSerializer(serializers.ModelSerializer):
    parent_name = serializers.CharField(source='parent.name', read_only=True)

    class Meta:
        model = GeographicRegion
        fields = '__all__'

class MapTypeSerializer(serializers.ModelSerializer):
    class Meta:
        model = MapType
        fields = '__all__'

class MapThemeSerializer(serializers.ModelSerializer):
    class Meta:
        model = MapTheme
        fields = '__all__'

class CartographerSerializer(serializers.ModelSerializer):
    class Meta:
        model = Cartographer
        fields = '__all__'

class MapLanguageSerializer(serializers.ModelSerializer):
    class Meta:
        model = MapLanguage
        fields = '__all__'

class ProjectionTypeSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProjectionType
        fields = '__all__'

class ScaleLevelSerializer(serializers.ModelSerializer):
    class Meta:
        model = ScaleLevel
        fields = '__all__'

class MapCommentSerializer(serializers.ModelSerializer):
    user = UserSerializer(read_only=True)

    class Meta:
        model = MapComment
        fields = '__all__'
        read_only_fields = ('created_at',)

class MapImageSerializer(serializers.ModelSerializer):
    """地图多图序列化器"""
    image_url = serializers.SerializerMethodField()
    thumbnail_url = serializers.SerializerMethodField()
    resolution = serializers.CharField(read_only=True)

    class Meta:
        model = MapImage
        fields = ('id', 'page_number', 'image_url', 'thumbnail_url',
                  'resolution', 'file_size', 'original_path',
                  'page_type', 'page_description', 'page_keywords',
                  'rotation', 'created_at')

    def get_image_url(self, obj):
        if obj.image:
            return obj.image.url
        return None

    def get_thumbnail_url(self, obj):
        if obj.thumbnail:
            return obj.thumbnail.url
        return None

class HistoricalMapListSerializer(serializers.ModelSerializer):
    """用于地图列表的简化序列化器"""
    historical_period_name = serializers.CharField(source='historical_period.name', read_only=True)
    map_type_name = serializers.CharField(source='map_type.name', read_only=True)
    cartographer_name = serializers.CharField(source='cartographer.name', read_only=True)
    map_file_url = serializers.SerializerMethodField()
    thumbnail_url = serializers.SerializerMethodField()
    image_count = serializers.SerializerMethodField()
    is_collected = serializers.SerializerMethodField()

    class Meta:
        model = HistoricalMap
        fields = (
            'id', 'title', 'subtitle', 'thumbnail_url', 'map_file_url',
            'historical_period_name', 'map_type_name', 'cartographer_name',
            'average_rating', 'view_count', 'created_at', 'publication_date',
            'image_count', 'is_collected'
        )

    def get_map_file_url(self, obj):
        """返回相对 URL（前端 Vite 代理转发 /media/ 到后端）"""
        if obj.map_file:
            return obj.map_file.url
        return None

    def get_thumbnail_url(self, obj):
        """返回相对 URL"""
        if obj.thumbnail:
            return obj.thumbnail.url
        return None

    def get_image_count(self, obj):
        """返回图片数量，优先使用 annotate 的结果避免额外查询"""
        if hasattr(obj, '_image_count'):
            return obj._image_count
        return obj.images.count()

    def get_is_collected(self, obj):
        """返回当前用户是否已收藏该地图"""
        request = self.context.get('request')
        if not request or not request.user.is_authenticated:
            return False
        # 优先使用 prefetch/annotate 结果避免额外查询
        if hasattr(obj, '_is_collected'):
            return obj._is_collected
        return MapCollection.objects.filter(user=request.user, map=obj).exists()

class HistoricalMapDetailSerializer(serializers.ModelSerializer):
    """用于地图详情的完整序列化器"""
    comments = MapCommentSerializer(many=True, read_only=True)
    historical_period = HistoricalPeriodSerializer(read_only=True)
    geographic_regions = GeographicRegionSerializer(many=True, read_only=True)
    map_type = MapTypeSerializer(read_only=True)
    themes = MapThemeSerializer(many=True, read_only=True)
    cartographer = CartographerSerializer(read_only=True)
    language = MapLanguageSerializer(read_only=True)
    projection = ProjectionTypeSerializer(read_only=True)
    scale_level = ScaleLevelSerializer(read_only=True)
    map_file_url = serializers.SerializerMethodField()
    thumbnail_url = serializers.SerializerMethodField()
    # 覆盖 FileField/ImageField，返回相对 URL（前端 Vite 代理 /media/ 到后端）
    map_file = serializers.SerializerMethodField()
    thumbnail = serializers.SerializerMethodField()
    # 多图支持
    images = serializers.SerializerMethodField()
    image_count = serializers.SerializerMethodField()
    is_collected = serializers.SerializerMethodField()

    class Meta:
        model = HistoricalMap
        fields = '__all__'
        read_only_fields = ('created_at', 'updated_at', 'view_count',
                          'download_count', 'average_rating')

    def get_map_file(self, obj):
        if obj.map_file:
            return obj.map_file.url
        return None

    def get_thumbnail(self, obj):
        if obj.thumbnail:
            return obj.thumbnail.url
        return None

    def get_map_file_url(self, obj):
        """返回相对 URL（前端 Vite 代理转发 /media/ 到后端）"""
        if obj.map_file:
            return obj.map_file.url
        return None

    def get_thumbnail_url(self, obj):
        """返回相对 URL"""
        if obj.thumbnail:
            return obj.thumbnail.url
        return None

    def get_images(self, obj):
        """返回地图关联的多图列表"""
        qs = obj.images.all().order_by('page_number')
        return MapImageSerializer(qs, many=True, context=self.context).data

    def get_image_count(self, obj):
        """返回图片数量"""
        return obj.images.count()

    def get_is_collected(self, obj):
        """返回当前用户是否已收藏该地图"""
        request = self.context.get('request')
        if not request or not request.user.is_authenticated:
            return False
        return MapCollection.objects.filter(user=request.user, map=obj).exists()

class HistoricalMapCreateUpdateSerializer(serializers.ModelSerializer):
    """用于创建和更新地图的序列化器"""
    class Meta:
        model = HistoricalMap
        fields = '__all__'
        read_only_fields = ('created_at', 'updated_at', 'view_count', 
                          'download_count', 'average_rating',
                          'file_format', 'resolution', 'file_size')

    def validate(self, data):
        """验证数据的完整性"""
        if self.instance is None:  # 创建新地图时
            if 'map_file' not in data:
                raise serializers.ValidationError("必须上传地图文件")
        return data

class MapCollectionSerializer(serializers.ModelSerializer):
    map = HistoricalMapListSerializer(read_only=True)
    user = UserSerializer(read_only=True)
    
    class Meta:
        model = MapCollection
        fields = '__all__'
        read_only_fields = ('collected_at',)

class MapViewHistorySerializer(serializers.ModelSerializer):
    map = HistoricalMapListSerializer(read_only=True)
    user = UserSerializer(read_only=True)
    
    class Meta:
        model = MapViewHistory
        fields = '__all__'
        read_only_fields = ('viewed_at',)

class CategoryStatsSerializer(serializers.Serializer):
    """分类统计信息序列化器"""
    category = serializers.CharField()
    count = serializers.IntegerField()
    percentage = serializers.FloatField()

# 扫描任务相关序列化器
from .models_scan import MapScanTask, MapScanItem

class MapScanItemSerializer(serializers.ModelSerializer):
    """扫描单项序列化器"""
    map_detail = serializers.SerializerMethodField()
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    created_by_name = serializers.CharField(source='edited_by.username', read_only=True)

    class Meta:
        model = MapScanItem
        fields = '__all__'

    def get_map_detail(self, obj):
        if obj.map_record:
            return HistoricalMapListSerializer(obj.map_record, context=self.context).data
        return None

class MapScanTaskSerializer(serializers.ModelSerializer):
    """扫描任务序列化器"""
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    created_by_name = serializers.CharField(source='created_by.username', read_only=True)
    items_count = serializers.IntegerField(source='items.count', read_only=True)
    progress_percentage = serializers.IntegerField(read_only=True)

    class Meta:
        model = MapScanTask
        fields = '__all__'
        read_only_fields = ('task_id', 'created_at', 'started_at', 'completed_at')

class MapScanTaskCreateSerializer(serializers.ModelSerializer):
    """创建扫描任务序列化器"""
    class Meta:
        model = MapScanTask
        fields = (
            'source_directory',
            'skip_existing',
            'auto_confirm_high_confidence',
            'confidence_threshold',
            'max_retries'
        )

    def validate_source_directory(self, value):
        """验证目录路径"""
        if not value:
            raise serializers.ValidationError("目录路径不能为空")
        return value


# 拼图会话相关序列化器
class PuzzleSessionListSerializer(serializers.ModelSerializer):
    """拼图会话列表（轻量）"""
    placed_count = serializers.SerializerMethodField()
    total_count = serializers.SerializerMethodField()
    map_title = serializers.CharField(source='map.title', read_only=True)

    class Meta:
        model = PuzzleSession
        fields = ('id', 'name', 'map', 'map_title', 'is_completed',
                  'placed_count', 'total_count', 'created_at', 'updated_at')

    def get_placed_count(self, obj):
        pieces = obj.state.get('pieces', {})
        return sum(1 for p in pieces.values() if p.get('placed'))

    def get_total_count(self, obj):
        return len(obj.state.get('pieces', {}))


class PuzzleSessionDetailSerializer(serializers.ModelSerializer):
    """拼图会话详情（含完整状态和图片URL）"""
    pieces = serializers.SerializerMethodField()
    images = serializers.SerializerMethodField()
    map_title = serializers.CharField(source='map.title', read_only=True)
    viewport = serializers.SerializerMethodField()

    class Meta:
        model = PuzzleSession
        fields = ('id', 'name', 'map', 'map_title', 'state',
                  'canvas_width', 'canvas_height', 'is_completed',
                  'pieces', 'images', 'viewport',
                  'created_at', 'updated_at')

    def get_pieces(self, obj):
        """返回碎片状态列表（带 image_id）"""
        pieces_data = []
        for image_id, piece_state in obj.state.get('pieces', {}).items():
            pieces_data.append({
                'image_id': int(image_id),
                **piece_state,
            })
        return pieces_data

    def get_images(self, obj):
        """返回地图关联的图片列表"""
        qs = obj.map.images.all().order_by('page_number')
        return MapImageSerializer(qs, many=True, context=self.context).data

    def get_viewport(self, obj):
        """返回视口状态"""
        return obj.state.get('viewport', {'zoom': 1.0, 'panX': 0, 'panY': 0})


class PuzzleSessionUpdateSerializer(serializers.ModelSerializer):
    """更新拼图会话状态"""
    class Meta:
        model = PuzzleSession
        fields = ('state', 'name', 'is_completed', 'canvas_width', 'canvas_height')
