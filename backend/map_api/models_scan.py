"""
地图扫描任务相关模型
支持批量AI识别地图的管理
"""
from django.db import models
from django.contrib.auth.models import User
from django.utils import timezone
import uuid
import json
import os


class MapScanTask(models.Model):
    """地图扫描任务"""
    STATUS_CHOICES = [
        ('pending', '待处理'),
        ('scanning', '扫描中'),
        ('processing', '识别中'),
        ('completed', '已完成'),
        ('failed', '失败'),
        ('paused', '已暂停'),
    ]

    task_id = models.CharField('任务ID', max_length=100, unique=True)
    source_directory = models.CharField('源目录路径', max_length=500)
    status = models.CharField('状态', max_length=20, choices=STATUS_CHOICES, default='pending')

    # 扫描配置
    skip_existing = models.BooleanField('跳过已存在', default=True)
    auto_confirm_high_confidence = models.BooleanField('自动确认高置信度', default=False)
    confidence_threshold = models.FloatField('置信度阈值', default=0.9)
    max_retries = models.IntegerField('最大重试次数', default=3)

    # 统计信息
    total_folders = models.IntegerField('总文件夹数', default=0)
    processed_count = models.IntegerField('已处理数', default=0)
    success_count = models.IntegerField('成功数', default=0)
    failed_count = models.IntegerField('失败数', default=0)
    skipped_count = models.IntegerField('跳过数', default=0)

    # 用户关联
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name='created_scan_tasks')

    # 时间戳
    created_at = models.DateTimeField('创建时间', auto_now_add=True)
    started_at = models.DateTimeField('开始时间', null=True, blank=True)
    completed_at = models.DateTimeField('完成时间', null=True, blank=True)

    # 日志和进度
    error_log = models.TextField('错误日志', blank=True)
    progress_info = models.JSONField('进度信息', default=dict)

    class Meta:
        verbose_name = '地图扫描任务'
        verbose_name_plural = '地图扫描任务'
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.task_id} - {self.get_status_display()}'

    def save(self, *args, **kwargs):
        if not self.task_id:
            self.task_id = f'SCAN-{uuid.uuid4().hex[:12].upper()}'
        super().save(*args, **kwargs)

    @property
    def progress_percentage(self):
        if self.total_folders == 0:
            return 0
        return int((self.processed_count / self.total_folders) * 100)

    def update_progress(self):
        """更新进度信息"""
        self.progress_info = {
            'total': self.total_folders,
            'processed': self.processed_count,
            'success': self.success_count,
            'failed': self.failed_count,
            'skipped': self.skipped_count,
            'percentage': self.progress_percentage,
        }
        self.save(update_fields=['progress_info'])


class MapScanItem(models.Model):
    """扫描单项（每个文件夹）"""
    STATUS_CHOICES = [
        ('pending', '待识别'),
        ('processing', '识别中'),
        ('completed', '已完成'),
        ('failed', '失败'),
        ('skipped', '已跳过'),
    ]

    task = models.ForeignKey(MapScanTask, on_delete=models.CASCADE, related_name='items')
    folder_name = models.CharField('文件夹名称', max_length=200)
    folder_path = models.CharField('文件夹路径', max_length=500)

    # 识别的图片文件
    image_file = models.CharField('图片文件名', max_length=200, blank=True)
    image_path = models.CharField('完整图片路径', max_length=500, blank=True)
    original_file_hash = models.CharField('原始文件哈希', max_length=32, blank=True, null=True,
        db_index=True, help_text='原始图片文件的MD5哈希，用于防重复检测')
    processed_jpg_path = models.CharField('预处理JPG路径', max_length=500, blank=True, null=True,
        help_text='已转换为J格式的图片路径，供后续处理使用，避免重复转换')

    docx_path = models.CharField('Word文档路径', max_length=500, blank=True, default='',
        help_text='文件夹中的.docx文件路径，存在时以Word标题/描述为准')

    status = models.CharField('状态', max_length=20, choices=STATUS_CHOICES, default='pending')

    # AI识别结果
    ai_result = models.JSONField('AI识别结果', null=True, blank=True)
    ai_confidence = models.FloatField('AI置信度', null=True, blank=True)
    ai_processed_at = models.DateTimeField('AI处理时间', null=True, blank=True)

    # 关联的地图记录
    map_record = models.ForeignKey(
        'HistoricalMap',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='scan_item'
    )

    # 重试相关
    retry_count = models.IntegerField('重试次数', default=0)
    error_message = models.TextField('错误信息', blank=True)

    # 人工修订
    manually_edited = models.BooleanField('已人工修订', default=False)
    edited_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
    edited_at = models.DateTimeField('修订时间', null=True, blank=True)

    # M2 新增：分类与拼合相关
    category = models.CharField('分类', max_length=1, default='B',
        choices=[
            ('A', '切片'),
            ('B', '单图'),
            ('C', '多图独立'),
            ('D', '重复'),
        ],
        help_text='文件夹分类：A切片/B单图/C多图独立/D重复')
    stitch_status = models.CharField('拼合状态', max_length=20, blank=True, default='',
        help_text='pending/success/failed/suspicious')
    stitched_image_path = models.CharField('拼合图路径', max_length=500, blank=True, default='',
        help_text='拼合后产出的 JPG 路径')
    duplicate_of = models.ForeignKey('self', null=True, blank=True, on_delete=models.SET_NULL,
        related_name='duplicates', help_text='若为D类重复，指向 canonical 的 ScanItem')

    # 时间戳
    processed_at = models.DateTimeField('处理时间', null=True, blank=True)
    created_at = models.DateTimeField('创建时间', auto_now_add=True)

    class Meta:
        verbose_name = '扫描单项'
        verbose_name_plural = '扫描单项'
        ordering = ['task', 'folder_name']

    def __str__(self):
        return f'{self.folder_name} - {self.get_status_display()}'

    def mark_processing(self):
        """标记为处理中"""
        self.status = 'processing'
        self.save(update_fields=['status'])

    def mark_completed(self, ai_result, confidence, map_record=None):
        """标记为已完成"""
        from map_api.models import HistoricalMap

        self.status = 'completed'
        self.ai_result = ai_result
        self.ai_confidence = confidence
        self.ai_processed_at = timezone.now()
        self.processed_at = timezone.now()

        if map_record:
            self.map_record = map_record

        self.save()

        # 更新任务统计
        task = self.task
        task.success_count += 1
        task.processed_count += 1
        task.save(update_fields=['success_count', 'processed_count'])
        task.update_progress()

        # 检查是否所有项都完成
        pending_count = task.items.filter(status__in=['pending', 'processing']).count()
        if pending_count == 0 and task.status != 'completed':
            task.status = 'completed'
            task.completed_at = timezone.now()
            task.save(update_fields=['status', 'completed_at'])

    def mark_failed(self, error_message):
        """标记为失败"""
        self.status = 'failed'
        self.error_message = error_message
        self.retry_count += 1
        self.processed_at = timezone.now()
        self.save()

        # 更新任务统计
        task = self.task
        task.failed_count += 1
        task.processed_count += 1
        task.save(update_fields=['failed_count', 'processed_count'])
        task.update_progress()

    def mark_skipped(self, reason=''):
        """标记为跳过"""
        self.status = 'skipped'
        self.error_message = reason
        self.processed_at = timezone.now()
        self.save()

        # 更新任务统计
        task = self.task
        task.skipped_count += 1
        task.processed_count += 1
        task.save(update_fields=['skipped_count', 'processed_count'])
        task.update_progress()
