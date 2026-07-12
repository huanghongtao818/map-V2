from django.db import models
from django.contrib.auth.models import User
from django.core.files.base import ContentFile
from PIL import Image
from io import BytesIO
import os

class HistoricalPeriod(models.Model):
    """历史时期分类"""
    name = models.CharField('时期名称', max_length=100)
    description = models.TextField('描述', blank=True)
    order = models.IntegerField('排序', default=0)

    class Meta:
        verbose_name = '历史时期'
        verbose_name_plural = '历史时期'
        ordering = ['order']

    def __str__(self):
        return self.name

class GeographicRegion(models.Model):
    """地理区域分类"""
    name = models.CharField('区域名称', max_length=100)
    parent = models.ForeignKey('self', verbose_name='上级区域', 
                             on_delete=models.CASCADE, null=True, blank=True,
                             related_name='children')
    description = models.TextField('描述', blank=True)
    order = models.IntegerField('排序', default=0)

    class Meta:
        verbose_name = '地理区域'
        verbose_name_plural = '地理区域'
        ordering = ['order']

    def __str__(self):
        if self.parent:
            return f"{self.parent.name} - {self.name}"
        return self.name

class MapType(models.Model):
    """地图类型"""
    name = models.CharField('类型名称', max_length=100)
    description = models.TextField('描述', blank=True)
    order = models.IntegerField('排序', default=0)

    class Meta:
        verbose_name = '地图类型'
        verbose_name_plural = '地图类型'
        ordering = ['order']

    def __str__(self):
        return self.name

class MapTheme(models.Model):
    """地图主题"""
    name = models.CharField('主题名称', max_length=100)
    description = models.TextField('描述', blank=True)
    order = models.IntegerField('排序', default=0)

    class Meta:
        verbose_name = '地图主题'
        verbose_name_plural = '地图主题'
        ordering = ['order']

    def __str__(self):
        return self.name

class Cartographer(models.Model):
    """制图者/出版者"""
    name = models.CharField('名称', max_length=100)
    type = models.CharField('类型', max_length=50, choices=[
        ('person', '个人'),
        ('organization', '机构')
    ])
    description = models.TextField('描述', blank=True)
    period = models.CharField('活跃时期', max_length=100, blank=True)

    class Meta:
        verbose_name = '制图者/出版者'
        verbose_name_plural = '制图者/出版者'
        ordering = ['name']

    def __str__(self):
        return self.name

class MapLanguage(models.Model):
    """地图语言"""
    name = models.CharField('语言名称', max_length=50)
    code = models.CharField('语言代码', max_length=10)

    class Meta:
        verbose_name = '地图语言'
        verbose_name_plural = '地图语言'
        ordering = ['name']

    def __str__(self):
        return self.name

class ProjectionType(models.Model):
    """投影方式"""
    name = models.CharField('投影名称', max_length=100)
    description = models.TextField('描述', blank=True)

    class Meta:
        verbose_name = '投影方式'
        verbose_name_plural = '投影方式'
        ordering = ['name']

    def __str__(self):
        return self.name

class ScaleLevel(models.Model):
    """比例尺级别"""
    name = models.CharField('级别名称', max_length=50)
    description = models.TextField('描述', blank=True)
    range_start = models.IntegerField('范围起始', null=True, blank=True)
    range_end = models.IntegerField('范围结束', null=True, blank=True)

    class Meta:
        verbose_name = '比例尺级别'
        verbose_name_plural = '比例尺级别'
        ordering = ['range_start']

    def __str__(self):
        return self.name

def map_file_path(instance, filename):
    """生成地图文件的存储路径"""
    ext = filename.split('.')[-1]
    new_filename = f"{instance.title}_{instance.id}.{ext}"
    return os.path.join('maps', new_filename)

def thumbnail_path(instance, filename):
    """生成缩略图的存储路径"""
    ext = filename.split('.')[-1]
    new_filename = f"{instance.title}_{instance.id}_thumb.{ext}"
    return os.path.join('thumbnails', new_filename)

class HistoricalMap(models.Model):
    """历史地图模型"""
    
    # 基本信息
    title = models.CharField('标题', max_length=200)
    subtitle = models.CharField('副标题', max_length=200, blank=True)
    description = models.TextField('描述')
    keywords = models.CharField('关键词', max_length=500)
    
    # 分类信息
    historical_period = models.ForeignKey(HistoricalPeriod, verbose_name='历史时期',
                                        on_delete=models.SET_NULL, null=True)
    geographic_regions = models.ManyToManyField(GeographicRegion, verbose_name='地理区域')
    map_type = models.ForeignKey(MapType, verbose_name='地图类型',
                                on_delete=models.SET_NULL, null=True)
    themes = models.ManyToManyField(MapTheme, verbose_name='主题', blank=True)
    cartographer = models.ForeignKey(Cartographer, verbose_name='制图者',
                                   on_delete=models.SET_NULL, null=True)
    language = models.ForeignKey(MapLanguage, verbose_name='语言',
                               on_delete=models.SET_NULL, null=True)
    projection = models.ForeignKey(ProjectionType, verbose_name='投影方式',
                                 on_delete=models.SET_NULL, null=True, blank=True)
    scale_level = models.ForeignKey(ScaleLevel, verbose_name='比例尺级别',
                                  on_delete=models.SET_NULL, null=True, blank=True)
    
    # 制图信息
    publisher = models.CharField('出版商', max_length=100, blank=True)  # 修改为可选
    publication_date = models.DateField('制图日期', null=True, blank=True)
    version = models.CharField('版本', max_length=50, blank=True)
    copyright_info = models.TextField('版权信息', blank=True)
    
    # 地理信息
    coverage_area = models.CharField('覆盖区域', max_length=200, blank=True)  # 修改为可选
    coordinates = models.CharField('经纬度范围', max_length=100, blank=True)
    scale = models.CharField('比例尺', max_length=50, blank=True)
    
    # 历史信息
    related_events = models.TextField('相关事件', blank=True)
    cultural_context = models.TextField('文化背景', blank=True)
    
    # 技术信息（这些字段将自动从文件中获取）
    file_format = models.CharField('文件格式', max_length=20, editable=False)
    resolution = models.CharField('分辨率', max_length=50, editable=False)
    file_size = models.CharField('文件大小', max_length=20, editable=False)
    color_mode = models.CharField('颜色模式', max_length=20, choices=[
        ('color', '彩色'),
        ('bw', '黑白')
    ], default='color')  # 设置默认值为彩色
    
    # 文件信息
    map_file = models.FileField('地图文件', upload_to=map_file_path, blank=True, null=True)
    thumbnail = models.ImageField('缩略图', upload_to=thumbnail_path, blank=True)
    file_hash = models.CharField('文件MD5哈希', max_length=32, blank=True, null=True,
        db_index=True, help_text='地图文件的MD5哈希值，用于重复检测')

    # 原始路径信息（用于寻本溯源）
    source_path = models.CharField('原始地图路径', max_length=500, blank=True, null=True,
        help_text='地图文件的原始存储路径，方便寻本溯源')
    source_folder = models.CharField('原始文件夹名', max_length=200, blank=True, null=True,
        help_text='地图来源的原始文件夹名称')

    # 处理状态（用于扫描处理）
    status = models.CharField('处理状态', max_length=20, default='COMPLETED',
        choices=[
            ('PENDING', '等待处理'),
            ('PROCESSING', '处理中'),
            ('COMPLETED', '处理完成'),
            ('FAILED', '处理失败'),
        ])
    error_message = models.TextField('错误信息', blank=True, null=True)
    preview_path = models.CharField('预览图路径', max_length=500, blank=True, null=True)
    additional_images = models.TextField('附加图片路径列表', blank=True, default='',
        help_text='多图记录的所有图片路径，分号分隔')

    # 使用统计
    view_count = models.IntegerField('浏览次数', default=0)
    download_count = models.IntegerField('下载次数', default=0)
    average_rating = models.FloatField('平均评分', default=0.0)
    
    # AI识别相关
    ai_last_check_at = models.DateTimeField('AI最后校验时间', null=True, blank=True,
        help_text='最后一次AI模型重新识别校验的时间')
    ai_model_version = models.CharField('AI模型版本', max_length=50, default='MiniMax-M3',
        help_text='最后一次识别使用的AI模型版本')
    ai_recognition_depth = models.CharField('AI识别深度', max_length=20, blank=True, default='',
        choices=[
            ('', '未识别'),
            ('cover_only', '仅封面'),
            ('sampled', '抽样识别'),
            ('full', '逐页识别'),
        ],
        help_text='最后一次AI识别的深度级别')

    # 切片拼合相关（M2 新增）
    source_type = models.CharField('来源类型', max_length=20, default='single',
        choices=[
            ('single', '单图'),
            ('tile_stitched', '切片拼合'),
            ('multi_independent', '多图独立'),
        ],
        help_text='地图来源类型：单图/切片拼合/多图独立')
    source_tiles_dir = models.CharField('原切片目录', max_length=500, blank=True, default='',
        help_text='切片拼合的原切片文件夹路径')
    tile_count = models.IntegerField('切片数', null=True, blank=True,
        help_text='拼合所用切片数量')
    stitch_method = models.CharField('拼合方法', max_length=20, blank=True, default='',
        help_text='grid/opencv/manual')
    original_file_hash = models.CharField('原始文件MD5', max_length=32, blank=True, default='',
        db_index=True, help_text='原始图片文件的MD5哈希（去重用，区别于 file_hash 转换后哈希）')

    # 时间戳
    created_at = models.DateTimeField('创建时间', auto_now_add=True)
    updated_at = models.DateTimeField('更新时间', auto_now=True)

    class Meta:
        verbose_name = '历史地图'
        verbose_name_plural = '历史地图'
        ordering = ['-created_at']

    def __str__(self):
        return self.title

    @property
    def is_multi_image(self):
        """是否为多图记录"""
        return self.images.count() > 1

    def save(self, *args, **kwargs):
        """重写保存方法，自动处理图片信息和生成缩略图"""
        # 先保存一次以获取主键，但避免在后续再次使用 force_insert
        force_insert = kwargs.pop('force_insert', False)
        force_update = kwargs.pop('force_update', False)

        if not self.id:
            super().save(force_insert=force_insert, force_update=False, *args, **kwargs)
        
        if self.map_file and self.map_file.storage.exists(self.map_file.name):
            # 获取文件大小
            file_size = self.map_file.size
            if file_size < 1024:
                self.file_size = f"{file_size}B"
            elif file_size < 1024 * 1024:
                self.file_size = f"{file_size/1024:.1f}KB"
            else:
                self.file_size = f"{file_size/(1024*1024):.1f}MB"

            # 检查文件是否为图片
            file_ext = os.path.splitext(self.map_file.name)[1].lower()
            is_image = file_ext in ['.jpg', '.jpeg', '.png', '.gif', '.bmp', '.tiff', '.tif', '.webp']
            
            if is_image:
                try:
                    # 打开图片获取信息
                    img = Image.open(self.map_file)
                    
                    # 获取文件格式
                    self.file_format = img.format
                    
                    # 获取分辨率
                    self.resolution = f"{img.width}x{img.height}"
                    
                    # 检测颜色模式
                    if img.mode == 'L' or img.mode == '1':
                        self.color_mode = 'bw'
                    else:
                        self.color_mode = 'color'
                    
                    # 生成缩略图
                    if not self.thumbnail:
                        # 计算缩略图尺寸，保持宽高比
                        width = 300
                        ratio = width / float(img.size[0])
                        height = int(float(img.size[1]) * ratio)
                        
                        # 生成缩略图
                        img.thumbnail((width, height), Image.Resampling.LANCZOS)
                        
                        # 保存缩略图
                        thumb_io = BytesIO()
                        img.save(thumb_io, format='JPEG', quality=85)
                        
                        # 创建缩略图文件名
                        thumb_filename = os.path.splitext(os.path.basename(self.map_file.name))[0] + '_thumb.jpg'
                        
                        # 保存缩略图
                        self.thumbnail.save(thumb_filename, ContentFile(thumb_io.getvalue()), save=False)
                except Exception as e:
                    # 如果处理图片失败，只记录文件类型
                    self.file_format = file_ext[1:].upper()
                    self.resolution = "未知"
                    self.color_mode = "未知"
            else:
                # 非图片文件，记录文件类型
                self.file_format = file_ext[1:].upper() if file_ext else "未知"
                self.resolution = "非图片文件"
                self.color_mode = "非图片文件"
        else:
            # 占位文件或文件不存在时，填充占位元数据，避免触发物理读写
            if not self.file_format:
                self.file_format = "未知"
            if not self.resolution:
                self.resolution = "待测量"
            if not self.file_size:
                self.file_size = "待上传"

        # 第二次保存应为普通更新，防止重复 force_insert 触发主键冲突
        super().save(force_insert=False, force_update=False, *args, **kwargs)


def map_image_path(instance, filename):
    """生成地图多图片文件的存储路径"""
    ext = filename.split('.')[-1] if '.' in filename else 'jpg'
    return os.path.join('map_images', str(instance.map_id), f'page_{instance.page_number}.{ext}')


def map_image_thumbnail_path(instance, filename):
    """生成地图多图片缩略图的存储路径"""
    ext = filename.split('.')[-1] if '.' in filename else 'jpg'
    return os.path.join('map_images', str(instance.map_id), f'page_{instance.page_number}_thumb.{ext}')


class MapImage(models.Model):
    """地图多图记录 — 每一页/每一张独立图片"""

    map = models.ForeignKey(
        HistoricalMap,
        on_delete=models.CASCADE,
        related_name='images',
        verbose_name='所属地图'
    )
    image = models.ImageField(
        '图片文件',
        upload_to=map_image_path,
        width_field='image_width',
        height_field='image_height',
    )
    thumbnail = models.ImageField(
        '缩略图',
        upload_to=map_image_thumbnail_path,
        blank=True,
    )
    page_number = models.PositiveIntegerField(
        '页码',
        help_text='1-based页序'
    )
    original_path = models.CharField(
        '原始路径', max_length=500, blank=True, default='',
        help_text='原始文件系统路径，用于寻本溯源'
    )
    file_hash = models.CharField(
        '文件MD5', max_length=32, blank=True, default='',
        db_index=True, help_text='用于去重'
    )
    image_width = models.PositiveIntegerField('宽度', null=True, blank=True)
    image_height = models.PositiveIntegerField('高度', null=True, blank=True)
    file_size = models.CharField('文件大小', max_length=20, blank=True, default='')
    # AI 识别逐页结果
    page_description = models.TextField('页面描述', blank=True, default='',
        help_text='AI识别的该页内容描述')
    page_keywords = models.CharField('页面关键词', max_length=200, blank=True, default='',
        help_text='该页的关键词，逗号分隔')
    page_type = models.CharField('页面类型', max_length=20, blank=True, default='',
        choices=[
            ('cover', '封面'),
            ('contents', '目录'),
            ('atlas_page', '舆图页'),
            ('text_page', '文字页'),
            ('back_cover', '封底'),
        ],
        help_text='AI识别的页面类型分类')
    rotation = models.IntegerField('旋转角度', default=0,
        help_text='图片旋转角度：0/90/180/270，正值为顺时针')
    created_at = models.DateTimeField('创建时间', auto_now_add=True)

    class Meta:
        verbose_name = '地图图片'
        verbose_name_plural = '地图图片'
        ordering = ['page_number']
        unique_together = [('map', 'page_number')]
        indexes = [
            models.Index(fields=['map', 'page_number']),
        ]

    def __str__(self):
        return f'{self.map.title} - 第{self.page_number}页'

    @property
    def resolution(self):
        if self.image_width and self.image_height:
            return f'{self.image_width}x{self.image_height}'
        return ''


class MapComment(models.Model):
    """地图评论模型"""
    map = models.ForeignKey(HistoricalMap, on_delete=models.CASCADE, related_name='comments')
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    content = models.TextField('评论内容')
    rating = models.IntegerField('评分', choices=[(i, i) for i in range(1, 6)])
    created_at = models.DateTimeField('创建时间', auto_now_add=True)
    
    class Meta:
        verbose_name = '地图评论'
        verbose_name_plural = '地图评论'
        ordering = ['-created_at']
    
    def __str__(self):
        return f'{self.user.username}对{self.map.title}的评论'

class MapCollection(models.Model):
    """用户收藏模型"""
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    map = models.ForeignKey(HistoricalMap, on_delete=models.CASCADE)
    collected_at = models.DateTimeField('收藏时间', auto_now_add=True)
    
    class Meta:
        verbose_name = '地图收藏'
        verbose_name_plural = '地图收藏'
        unique_together = ['user', 'map']  # 确保用户不能重复收藏同一张地图
    
    def __str__(self):
        return f'{self.user.username}收藏的{self.map.title}'

class MapViewHistory(models.Model):
    """浏览历史模型"""
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    map = models.ForeignKey(HistoricalMap, on_delete=models.CASCADE)
    viewed_at = models.DateTimeField('浏览时间', auto_now_add=True)

    class Meta:
        verbose_name = '浏览历史'
        verbose_name_plural = '浏览历史'
        ordering = ['-viewed_at']
        unique_together = ['user', 'map']  # 同一用户同一地图只保留一条记录

    def __str__(self):
        return f'{self.user.username}浏览{self.map.title}'


class AIRecognitionHistory(models.Model):
    """AI识别历史记录
    记录每次AI重新识别的结果，用于版本追溯和审核
    """
    STATUS_CHOICES = [
        ('pending', '待审核'),
        ('applied', '已应用'),
        ('rejected', '已拒绝'),
        ('manual', '人工修改'),
    ]

    # 关联地图
    map_record = models.ForeignKey(HistoricalMap, on_delete=models.CASCADE,
                                   related_name='ai_recognition_history')

    # 识别信息
    recognized_at = models.DateTimeField('识别时间', auto_now_add=True)
    ai_model = models.CharField('AI模型', max_length=50,
                                help_text='使用的AI模型版本，如MiniMax-M3')
    confidence = models.FloatField('置信度', default=0.0,
                                   help_text='AI识别的置信度，范围0-1')

    # 识别前后的数据
    old_data = models.JSONField('识别前数据', default=dict,
                                help_text='识别前的地图元数据')
    new_data = models.JSONField('识别后数据', default=dict,
                                help_text='AI识别的新元数据')
    diff_summary = models.JSONField('差异摘要', default=dict,
                                    help_text='字段级别的变更摘要')

    # 状态和审核
    status = models.CharField('状态', max_length=20, choices=STATUS_CHOICES,
                             default='pending')
    reviewed_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True,
                                   blank=True, related_name='reviewed_ai_records')
    reviewed_at = models.DateTimeField('审核时间', null=True, blank=True)
    review_notes = models.TextField('审核备注', blank=True)

    # 触发来源
    trigger_source = models.CharField('触发来源', max_length=50, default='manual',
        choices=[
            ('manual', '手动触发'),
            ('auto_chat', 'AI讲解员自动校验'),
            ('batch', '批量处理'),
            ('upload_rerecognize', '上传重新识别'),
        ])

    # 应用信息
    applied_at = models.DateTimeField('应用时间', null=True, blank=True)
    applied_fields = models.JSONField('应用的字段', null=True, blank=True,
        help_text='实际被应用的字段列表')

    class Meta:
        verbose_name = 'AI识别历史'
        verbose_name_plural = 'AI识别历史'
        ordering = ['-recognized_at']
        indexes = [
            models.Index(fields=['map_record', '-recognized_at']),
            models.Index(fields=['status', '-recognized_at']),
        ]

    def __str__(self):
        return f'{self.map_record.title} - {self.ai_model} - {self.recognized_at.strftime("%Y-%m-%d %H:%M")}'

    def mark_applied(self, applied_fields, user=None):
        """标记为已应用"""
        from django.utils import timezone
        self.status = 'applied'
        self.applied_fields = applied_fields
        self.applied_at = timezone.now()
        if user:
            self.reviewed_by = user
            self.reviewed_at = timezone.now()
        self.save(update_fields=['status', 'applied_fields', 'applied_at',
                                'reviewed_by', 'reviewed_at'])

        # 更新地图记录的AI校验时间
        self.map_record.ai_last_check_at = self.recognized_at
        self.map_record.ai_model_version = self.ai_model
        self.map_record.save(update_fields=['ai_last_check_at', 'ai_model_version'])

    def mark_rejected(self, user, notes=''):
        """标记为已拒绝"""
        from django.utils import timezone
        self.status = 'rejected'
        self.reviewed_by = user
        self.reviewed_at = timezone.now()
        self.review_notes = notes
        self.save(update_fields=['status', 'reviewed_by', 'reviewed_at', 'review_notes'])


class PuzzleSession(models.Model):
    """拼图会话模型 — 保存用户手动拼图的进度"""
    map = models.ForeignKey(HistoricalMap, on_delete=models.CASCADE,
                            related_name='puzzle_sessions', verbose_name='关联地图')
    user = models.ForeignKey(User, on_delete=models.CASCADE,
                            related_name='puzzle_sessions', verbose_name='用户')
    name = models.CharField('会话名称', max_length=200, blank=True, default='')
    state = models.JSONField('拼图状态', default=dict,
                             help_text='每张碎片的位置/旋转/层级状态')
    canvas_width = models.IntegerField('画布宽度', default=5000)
    canvas_height = models.IntegerField('画布高度', default=5000)
    is_completed = models.BooleanField('已完成', default=False)
    created_at = models.DateTimeField('创建时间', auto_now_add=True)
    updated_at = models.DateTimeField('更新时间', auto_now=True)

    class Meta:
        verbose_name = '拼图会话'
        verbose_name_plural = '拼图会话'
        ordering = ['-updated_at']
        indexes = [
            models.Index(fields=['map', 'user']),
        ]

    def __str__(self):
        return f'{self.map.title} - {self.user.username} - {self.name or self.created_at.strftime("%Y-%m-%d")}'


# 导入扫描任务模型
from map_api.models_scan import MapScanTask, MapScanItem
