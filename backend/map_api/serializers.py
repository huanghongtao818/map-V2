from rest_framework import serializers
from django.contrib.auth.models import User
from django.conf import settings
from .models import (
    HistoricalMap, MapComment, MapCollection, MapViewHistory,
    HistoricalPeriod, GeographicRegion, MapType, MapTheme,
    Cartographer, MapLanguage, ProjectionType, ScaleLevel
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

class HistoricalMapListSerializer(serializers.ModelSerializer):
    """用于地图列表的简化序列化器"""
    historical_period_name = serializers.CharField(source='historical_period.name', read_only=True)
    map_type_name = serializers.CharField(source='map_type.name', read_only=True)
    cartographer_name = serializers.CharField(source='cartographer.name', read_only=True)
    map_file_url = serializers.SerializerMethodField()
    thumbnail_url = serializers.SerializerMethodField()

    class Meta:
        model = HistoricalMap
        fields = (
            'id', 'title', 'subtitle', 'thumbnail_url', 'map_file_url',
            'historical_period_name', 'map_type_name', 'cartographer_name',
            'average_rating', 'view_count', 'created_at', 'publication_date'
        )

    def get_map_file_url(self, obj):
        if obj.map_file:
            request = self.context.get('request')
            if request:
                return request.build_absolute_uri(obj.map_file.url)
            return obj.map_file.url
        return None

    def get_thumbnail_url(self, obj):
        if obj.thumbnail:
            request = self.context.get('request')
            if request:
                return request.build_absolute_uri(obj.thumbnail.url)
            return obj.thumbnail.url
        return None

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
    
    class Meta:
        model = HistoricalMap
        fields = '__all__'
        read_only_fields = ('created_at', 'updated_at', 'view_count', 
                          'download_count', 'average_rating')

    def get_map_file_url(self, obj):
        if obj.map_file:
            request = self.context.get('request')
            if request:
                return request.build_absolute_uri(obj.map_file.url)
            return obj.map_file.url
        return None

    def get_thumbnail_url(self, obj):
        if obj.thumbnail:
            request = self.context.get('request')
            if request:
                return request.build_absolute_uri(obj.thumbnail.url)
            return obj.thumbnail.url
        return None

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
