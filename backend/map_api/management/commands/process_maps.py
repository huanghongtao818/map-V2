from django.core.management.base import BaseCommand
from map_api.models import HistoricalMap
import subprocess
import os
import time
from pathlib import Path

class Command(BaseCommand):
    help = '使用ImageMagick处理TIF、JP2等格式的地图文件'

    def add_arguments(self, parser):
        parser.add_argument(
            '--map-id',
            type=int,
            help='处理特定ID的地图',
        )
        parser.add_argument(
            '--all',
            action='store_true',
            help='处理所有等待处理的地图',
        )

    def check_imagemagick(self):
        """检查ImageMagick是否已安装"""
        try:
            result = subprocess.run(['convert', '-version'], 
                                  capture_output=True, text=True, timeout=10)
            return result.returncode == 0
        except (subprocess.TimeoutExpired, subprocess.CalledProcessError, FileNotFoundError):
            return False

    def create_directories(self):
        """创建必要的目录"""
        dirs = [
            'media/generated/large_previews',
            'media/generated/thumbnails',
        ]
        
        for dir_path in dirs:
            full_path = Path(dir_path)
            full_path.mkdir(parents=True, exist_ok=True)
            self.stdout.write(f"📁 创建目录: {full_path}")

    def process_map_with_imagemagick(self, hmap):
        """使用ImageMagick处理单个地图文件"""
        try:
            self.stdout.write(f"\n🔄 开始处理地图: {hmap.title} (ID: {hmap.id})")
            
            # 获取原始文件路径
            if not hmap.map_file:
                self.stdout.write(f"❌ 地图文件不存在: {hmap.title}")
                hmap.status = 'FAILED'
                hmap.error_message = '地图文件不存在'
                hmap.save()
                return False
                
            # 构建完整文件路径
            original_file_path = hmap.map_file.path
            
            if not os.path.exists(original_file_path):
                self.stdout.write(f"❌ 原始文件不存在: {original_file_path}")
                hmap.status = 'FAILED'
                hmap.error_message = f'原始文件不存在: {original_file_path}'
                hmap.save()
                return False
            
            self.stdout.write(f"📄 原始文件: {original_file_path}")
            
            # 检查文件格式
            file_ext = os.path.splitext(original_file_path)[1].lower()
            supported_formats = ['.tif', '.tiff', '.jp2', '.jpg', '.jpeg', '.png', '.bmp']
            
            if file_ext not in supported_formats:
                self.stdout.write(f"❌ 不支持的文件格式: {file_ext}")
                hmap.status = 'FAILED'
                hmap.error_message = f'不支持的文件格式: {file_ext}'
                hmap.save()
                return False
            
            # 设置状态为处理中
            hmap.status = 'PROCESSING'
            hmap.error_message = ''
            hmap.save()
            
            # 生成预览图
            preview_filename = f"{hmap.title}_{hmap.id}_preview.png"
            preview_path = f"generated/large_previews/{preview_filename}"
            full_preview_path = os.path.join('media', preview_path)
            
            # 确保目录存在
            os.makedirs(os.path.dirname(full_preview_path), exist_ok=True)
            
            # ImageMagick命令 - 生成预览图 (最大宽度1200px，高质量)
            preview_cmd = [
                'convert', original_file_path,
                '-resize', '1200x1200>',  # 限制最大尺寸，保持宽高比
                '-quality', '95',         # 高质量
                '-strip',                 # 移除元数据
                full_preview_path
            ]
            
            self.stdout.write(f"🔧 执行预览图生成命令: {' '.join(preview_cmd)}")
            start_time = time.time()
            
            result = subprocess.run(preview_cmd, capture_output=True, text=True, timeout=120)
            
            if result.returncode != 0:
                self.stdout.write(f"❌ 预览图生成失败: {result.stderr}")
                hmap.status = 'FAILED'
                hmap.error_message = f'预览图生成失败: {result.stderr}'
                hmap.save()
                return False
            
            preview_time = time.time() - start_time
            self.stdout.write(f"✅ 预览图生成成功，耗时: {preview_time:.2f}秒")
            
            # 生成缩略图 (用于列表显示)
            thumb_filename = f"{hmap.title}_{hmap.id}_thumb.jpg"
            thumb_path = f"generated/thumbnails/{thumb_filename}"
            full_thumb_path = os.path.join('media', thumb_path)
            
            os.makedirs(os.path.dirname(full_thumb_path), exist_ok=True)
            
            # ImageMagick命令 - 生成缩略图 (300px宽)
            thumb_cmd = [
                'convert', original_file_path,
                '-resize', '300x300>',   # 缩略图尺寸
                '-quality', '85',        # 中等质量
                '-strip',                # 移除元数据
                full_thumb_path
            ]
            
            self.stdout.write(f"🔧 执行缩略图生成命令: {' '.join(thumb_cmd)}")
            start_time = time.time()
            
            result = subprocess.run(thumb_cmd, capture_output=True, text=True, timeout=60)
            
            if result.returncode != 0:
                self.stdout.write(f"❌ 缩略图生成失败: {result.stderr}")
                # 缩略图失败不影响整体状态，使用预览图作为缩略图
                thumb_cmd_fallback = [
                    'convert', full_preview_path,
                    '-resize', '300x300>',
                    '-quality', '85',
                    full_thumb_path
                ]
                subprocess.run(thumb_cmd_fallback, capture_output=True, text=True, timeout=30)
            
            thumb_time = time.time() - start_time
            self.stdout.write(f"✅ 缩略图生成成功，耗时: {thumb_time:.2f}秒")
            
            # 更新数据库记录
            hmap.preview_path = preview_path
            # 如果Django的ImageField需要更新，可以在这里处理
            if os.path.exists(full_thumb_path):
                from django.core.files import File
                with open(full_thumb_path, 'rb') as f:
                    hmap.thumbnail.save(thumb_filename, File(f), save=False)
            
            hmap.status = 'COMPLETED'
            hmap.error_message = ''
            hmap.save()
            
            self.stdout.write(f"🎉 地图处理完成: {hmap.title}")
            return True
            
        except subprocess.TimeoutExpired:
            self.stdout.write(f"❌ 处理超时: {hmap.title}")
            hmap.status = 'FAILED'
            hmap.error_message = '处理超时'
            hmap.save()
            return False
        except Exception as e:
            self.stdout.write(f"❌ 处理失败: {hmap.title}, 错误: {str(e)}")
            hmap.status = 'FAILED'
            hmap.error_message = f'处理失败: {str(e)}'
            hmap.save()
            return False

    def handle(self, *args, **options):
        """主处理函数"""
        self.stdout.write("🚀 ImageMagick地图处理器启动")
        self.stdout.write("=" * 50)
        
        # 检查ImageMagick
        if not self.check_imagemagick():
            self.stdout.write(self.style.ERROR("❌ ImageMagick未安装"))
            self.stdout.write("请运行以下命令安装:")
            self.stdout.write("sudo apt update && sudo apt install imagemagick")
            return
        
        self.stdout.write("✅ ImageMagick已安装")
        
        # 创建必要目录
        self.create_directories()
        
        if options['map_id']:
            # 处理单个地图
            map_id = options['map_id']
            self.stdout.write(f"🎯 处理单个地图: ID={map_id}")
            
            try:
                hmap = HistoricalMap.objects.get(id=map_id)
                self.process_map_with_imagemagick(hmap)
            except HistoricalMap.DoesNotExist:
                self.stdout.write(self.style.ERROR(f"❌ 地图不存在: ID={map_id}"))
        
        elif options['all']:
            # 处理所有等待处理的地图
            self.stdout.write("🔍 查找等待处理的地图...")
            
            # 查找状态为PENDING或FAILED的地图
            pending_maps = HistoricalMap.objects.filter(
                status__in=['PENDING', 'FAILED']
            ).exclude(map_file__isnull=True).exclude(map_file='')
            
            if not pending_maps.exists():
                self.stdout.write("📭 没有找到需要处理的地图")
                return
            
            self.stdout.write(f"📋 找到 {pending_maps.count()} 个需要处理的地图")
            
            success_count = 0
            fail_count = 0
            
            for hmap in pending_maps:
                if self.process_map_with_imagemagick(hmap):
                    success_count += 1
                else:
                    fail_count += 1
                
                # 短暂休息，避免系统过载
                time.sleep(1)
            
            self.stdout.write(f"\n📊 处理完成:")
            self.stdout.write(f"✅ 成功: {success_count}")
            self.stdout.write(f"❌ 失败: {fail_count}")
            self.stdout.write(f"📊 总计: {success_count + fail_count}")
        
        else:
            self.stdout.write("请指定操作:")
            self.stdout.write("  python manage.py process_maps --map-id 123  # 处理ID为123的地图")
            self.stdout.write("  python manage.py process_maps --all         # 处理所有等待处理的地图")