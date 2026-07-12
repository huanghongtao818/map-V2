from django.contrib import admin
from .models import (
    HistoricalMap, MapImage, MapComment, MapCollection, MapViewHistory,
    HistoricalPeriod, GeographicRegion, MapType, MapTheme,
    Cartographer, MapLanguage, ProjectionType, ScaleLevel, PuzzleSession
)

@admin.register(HistoricalPeriod)
class HistoricalPeriodAdmin(admin.ModelAdmin):
    list_display = ('name', 'order')
    search_fields = ('name', 'description')
    ordering = ('order',)

@admin.register(GeographicRegion)
class GeographicRegionAdmin(admin.ModelAdmin):
    list_display = ('name', 'parent', 'order')
    list_filter = ('parent',)
    search_fields = ('name', 'description')
    ordering = ('order',)

@admin.register(MapType)
class MapTypeAdmin(admin.ModelAdmin):
    list_display = ('name', 'order')
    search_fields = ('name', 'description')
    ordering = ('order',)

@admin.register(MapTheme)
class MapThemeAdmin(admin.ModelAdmin):
    list_display = ('name', 'order')
    search_fields = ('name', 'description')
    ordering = ('order',)

@admin.register(Cartographer)
class CartographerAdmin(admin.ModelAdmin):
    list_display = ('name', 'type', 'period')
    list_filter = ('type',)
    search_fields = ('name', 'description', 'period')
    ordering = ('name',)

@admin.register(MapLanguage)
class MapLanguageAdmin(admin.ModelAdmin):
    list_display = ('name', 'code')
    search_fields = ('name', 'code')
    ordering = ('name',)

@admin.register(ProjectionType)
class ProjectionTypeAdmin(admin.ModelAdmin):
    list_display = ('name',)
    search_fields = ('name', 'description')
    ordering = ('name',)

@admin.register(ScaleLevel)
class ScaleLevelAdmin(admin.ModelAdmin):
    list_display = ('name', 'range_start', 'range_end')
    search_fields = ('name', 'description')
    ordering = ('range_start',)

class MapImageInline(admin.TabularInline):
    model = MapImage
    extra = 0
    readonly_fields = ('image_width', 'image_height', 'file_size', 'file_hash',
                       'original_path', 'created_at')
    fields = ('page_number', 'image', 'thumbnail', 'image_width', 'image_height',
              'file_size', 'original_path', 'created_at')


@admin.register(HistoricalMap)
class HistoricalMapAdmin(admin.ModelAdmin):
    list_display = ('title', 'historical_period', 'map_type', 'cartographer',
                   'publication_date', 'view_count', 'average_rating')
    list_filter = ('historical_period', 'map_type', 'language', 'color_mode',
                  'themes', 'geographic_regions', 'scale_level')
    search_fields = ('title', 'description', 'keywords', 'cartographer__name', 'publisher')
    filter_horizontal = ('geographic_regions', 'themes')
    readonly_fields = ('view_count', 'download_count', 'average_rating',
                      'created_at', 'updated_at', 'file_format', 'resolution',
                      'file_size')
    inlines = [MapImageInline]
    fieldsets = (
        ('基本信息', {
            'fields': ('title', 'subtitle', 'description', 'keywords')
        }),
        ('分类信息', {
            'fields': ('historical_period', 'geographic_regions', 'map_type',
                      'themes', 'cartographer', 'language', 'projection',
                      'scale_level')
        }),
        ('制图信息', {
            'fields': ('publisher', 'publication_date', 'version', 'copyright_info')
        }),
        ('地理信息', {
            'fields': ('coverage_area', 'coordinates', 'scale')
        }),
        ('历史信息', {
            'fields': ('related_events', 'cultural_context')
        }),
        ('文件信息', {
            'fields': ('map_file', 'thumbnail', 'color_mode')
        }),
        ('技术信息', {
            'fields': ('file_format', 'resolution', 'file_size'),
            'classes': ('collapse',),
            'description': '这些信息将根据上传的文件自动生成'
        }),
        ('统计信息', {
            'fields': ('view_count', 'download_count', 'average_rating'),
            'classes': ('collapse',)
        }),
        ('时间信息', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )

@admin.register(MapComment)
class MapCommentAdmin(admin.ModelAdmin):
    list_display = ('map', 'user', 'rating', 'created_at')
    list_filter = ('rating', 'created_at')
    search_fields = ('user__username', 'map__title', 'content')
    readonly_fields = ('created_at',)

@admin.register(MapCollection)
class MapCollectionAdmin(admin.ModelAdmin):
    list_display = ('user', 'map', 'collected_at')
    list_filter = ('collected_at',)
    search_fields = ('user__username', 'map__title')
    readonly_fields = ('collected_at',)

@admin.register(MapViewHistory)
class MapViewHistoryAdmin(admin.ModelAdmin):
    list_display = ('user', 'map', 'viewed_at')
    list_filter = ('viewed_at',)
    search_fields = ('user__username', 'map__title')
    readonly_fields = ('viewed_at',)


@admin.register(PuzzleSession)
class PuzzleSessionAdmin(admin.ModelAdmin):
    list_display = ('name', 'map', 'user', 'is_completed', 'created_at', 'updated_at')
    list_filter = ('is_completed', 'created_at')
    search_fields = ('name', 'map__title', 'user__username')
    readonly_fields = ('created_at', 'updated_at', 'state')

# 自定义管理站点标题和头部
admin.site.site_header = '湖北历史地图资源库管理系统'
admin.site.site_title = '湖北历史地图资源库'
admin.site.index_title = '管理面板'
