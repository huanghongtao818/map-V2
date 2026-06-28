"""
目录扫描服务
扫描指定目录，发现地图文件夹
"""
import os
from typing import List, Dict, Tuple
from django.utils import timezone
from map_api.models_scan import MapScanTask, MapScanItem


class MapDirectoryScanner:
    """地图目录扫描器"""

    # 支持的图片扩展名
    IMAGE_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.gif', '.bmp', '.tiff', '.tif', '.webp'}

    # 可能的地图文件名
    MAP_FILE_PATTERNS = [
        'map', '地图', 'image', 'img', 'photo', 'scan',
        'main', '主图', 'cover', '封面'
    ]

    def __init__(self, scan_task: MapScanTask):
        self.task = scan_task
        self.found_folders = []
        self.errors = []

    def scan(self) -> Tuple[int, List[Dict]]:
        """
        扫描目录，返回发现的地图文件夹数量和详情

        Returns:
            (文件夹数量, 文件夹详情列表)
        """
        source_dir = self.task.source_directory

        if not os.path.exists(source_dir):
            raise ValueError(f"目录不存在: {source_dir}")

        if not os.path.isdir(source_dir):
            raise ValueError(f"路径不是目录: {source_dir}")

        # 更新任务状态
        self.task.status = 'scanning'
        self.task.started_at = timezone.now()
        self.task.save(update_fields=['status', 'started_at'])

        # 扫描目录
        self._scan_directory(source_dir)

        # 更新任务统计
        self.task.total_folders = len(self.found_folders)
        self.task.save(update_fields=['total_folders'])

        return self.task.total_folders, self.found_folders

    def _scan_directory(self, directory: str):
        """
        递归扫描目录

        支持两种模式：
        1. 单图模式：指定目录本身就是包含图片的地图文件夹
        2. 目录模式：扫描指定目录下的子文件夹

        Args:
            directory: 要扫描的目录路径
        """
        try:
            entries = os.listdir(directory)
        except PermissionError as e:
            self.errors.append(f"无权限访问目录: {directory}")
            return
        except Exception as e:
            self.errors.append(f"扫描目录失败 {directory}: {str(e)}")
            return

        # 首先检查当前目录是否直接包含图片（单图模式）
        has_image_in_current = self._check_has_images(directory)
        subdirs = []

        # 收集子目录
        for entry in entries:
            full_path = os.path.join(directory, entry)
            if os.path.isdir(full_path):
                subdirs.append((full_path, entry))

        # 判断扫描模式
        if has_image_in_current and not subdirs:
            # 单图模式：当前目录直接包含图片，且没有子目录
            folder_name = os.path.basename(directory)
            map_info = self._check_map_folder(directory, folder_name)
            if map_info:
                self.found_folders.append(map_info)
        else:
            # 目录模式：先检查当前目录是否也包含地图图片（图册目录可能同时包含主图和子目录）
            if has_image_in_current:
                folder_name = os.path.basename(directory)
                map_info = self._check_map_folder(directory, folder_name)
                if map_info:
                    self.found_folders.append(map_info)

            # 然后扫描子目录
            for full_path, entry in subdirs:
                map_info = self._check_map_folder(full_path, entry)
                if map_info:
                    self.found_folders.append(map_info)
                else:
                    # 递归扫描子目录
                    self._scan_directory(full_path)

    def _check_has_images(self, directory: str) -> bool:
        """检查目录是否包含图片文件"""
        try:
            files = os.listdir(directory)
            for f in files:
                full_path = os.path.join(directory, f)
                if os.path.isfile(full_path):
                    ext = os.path.splitext(f)[1].lower()
                    if ext in self.IMAGE_EXTENSIONS:
                        return True
        except:
            pass
        return False

    def _check_map_folder(self, folder_path: str, folder_name: str) -> Dict:
        """
        检查文件夹是否包含地图图片

        Args:
            folder_path: 文件夹完整路径
            folder_name: 文件夹名称

        Returns:
            如果是地图文件夹，返回字典信息；否则返回 None
        """
        try:
            files = os.listdir(folder_path)
        except PermissionError:
            return None
        except Exception:
            return None

        # 查找图片文件
        image_files = []
        docx_file = None
        for f in files:
            if os.path.isfile(os.path.join(folder_path, f)):
                # 跳过 macOS 元数据文件和隐藏文件
                if f.startswith('._') or f.startswith('.'):
                    continue
                ext = os.path.splitext(f)[1].lower()
                if ext in self.IMAGE_EXTENSIONS:
                    image_files.append(f)
                elif ext == '.docx':
                    docx_file = f

        if not image_files:
            return None

        # ========== 新增：切割地图检测 ==========
        # 检测是否为疑似切割地图，如果是则跳过
        skip_reason = self._detect_potential_tiles(folder_path, image_files, folder_name)
        if skip_reason:
            # 记录到错误日志（作为跳过记录）
            self.errors.append(f"[跳过疑似切割] {folder_name}: {skip_reason}")
            print(f"[跳过疑似切割] {folder_name}: {skip_reason}")
            return None  # 跳过此文件夹

        # 选择主图
        main_image = self._select_main_image(image_files, folder_name)

        return {
            'folder_name': folder_name,
            'folder_path': folder_path,
            'image_file': main_image,
            'image_path': os.path.join(folder_path, main_image),
            'all_images': image_files,
            'docx_path': os.path.join(folder_path, docx_file) if docx_file else None,
        }

    def _select_main_image(self, image_files: List[str], folder_name: str) -> str:
        """
        从多个图片中选择主图

        优先级：
        1. 匹配 MAP_FILE_PATTERNS 的文件名
        2. 文件名与文件夹名相同
        3. 第一个图片
        """
        # 按优先级排序
        for pattern in self.MAP_FILE_PATTERNS:
            for img in image_files:
                name_lower = os.path.splitext(img)[0].lower()
                if pattern.lower() in name_lower:
                    return img

        # 检查是否与文件夹同名
        folder_base = os.path.splitext(folder_name)[0].lower()
        for img in image_files:
            img_base = os.path.splitext(img)[0].lower()
            if img_base == folder_base or img_base in folder_base or folder_base in img_base:
                return img

        # 返回第一个图片
        return image_files[0]

    def create_scan_items(self):
        """
        根据扫描结果创建扫描项，并在创建时进行文件哈希重复检测

        防重复策略：
        1. 将原图转换为高清JPG
        2. 计算JPG哈希
        3. 查询数据库是否存在相同哈希
        4. 如果存在，跳过；如果不存在，保存转换后的JPG路径供后续使用

        多图模式：
        为文件夹中的每张图片都创建独立的ScanItem
        """
        from map_api.models import HistoricalMap
        from map_api.services.map_image_processor import MapImageProcessor
        import hashlib
        import tempfile
        import shutil

        items_created = 0
        skipped_count = 0

        for folder_info in self.found_folders:
            folder_path = folder_info.get('folder_path', '')
            folder_name = folder_info.get('folder_name', '')
            all_images = folder_info.get('all_images', [])
            docx_path = folder_info.get('docx_path')

            if not all_images:
                continue

            print(f"[扫描] 处理文件夹: {folder_name} ({len(all_images)}张图片)" +
                  (f" [含Word文档]" if docx_path else ""))

            # 为每张图片创建独立的ScanItem
            for image_file in all_images:
                image_path = os.path.join(folder_path, image_file)

                if not os.path.exists(image_path):
                    print(f"[扫描] 警告: 图片不存在 {image_path}")
                    continue

                try:
                    # ========== 步骤1: 转换为高清JPG ==========
                    safe_filename = "".join(c for c in os.path.splitext(image_file)[0] if c.isalnum() or c in ('-', '_'))[:50]
                    process_result = MapImageProcessor.process_for_storage(
                        image_path,
                        f"{safe_filename}_temp.jpg"
                    )

                    if not process_result.get('success'):
                        print(f"[扫描] 图片处理失败 {image_file}: {process_result.get('error')}")
                        continue

                    jpg_path = process_result['output_path']
                    jpg_hash = process_result.get('file_hash', '')
                    was_converted = process_result.get('was_converted', False)

                    # ========== 步骤2: 保存JPG文件供后续使用（始终保存） ==========
                    temp_dir = tempfile.mkdtemp(prefix='map_scan_')
                    saved_jpg_path = os.path.join(temp_dir, f"{safe_filename}_processed.jpg")
                    shutil.copy2(jpg_path, saved_jpg_path)

                    # ========== 步骤3: 检查是否已有记录 ==========
                    existing_map_id = None
                    if jpg_hash:
                        existing_map = HistoricalMap.objects.filter(file_hash=jpg_hash).first()
                        if existing_map:
                            existing_map_id = existing_map.id
                            print(f"[扫描发现已有记录] {image_file}: {existing_map.title} (ID: {existing_map.id})")
                            skipped_count += 1

                    # ========== 步骤4: 创建待处理的扫描项（不跳过） ==========
                    MapScanItem.objects.create(
                        task=self.task,
                        folder_name=folder_name,
                        folder_path=folder_path,
                        image_file=image_file,
                        image_path=image_path,
                        original_file_hash=jpg_hash,
                        processed_jpg_path=saved_jpg_path,
                        docx_path=docx_path or '',
                        status='pending',
                        error_message=f'待更新覆盖 (现有记录ID: {existing_map_id})' if existing_map_id else ''
                    )
                    items_created += 1
                    if existing_map_id:
                        print(f"[扫描] 创建更新项: {image_file} → 覆盖 ID:{existing_map_id}")
                    else:
                        print(f"[扫描] 创建ScanItem: {image_file}")

                    # ========== 步骤5: 清理临时转换文件 ==========
                    if was_converted and os.path.exists(jpg_path):
                        try:
                            os.unlink(jpg_path)
                        except:
                            pass

                except Exception as e:
                    print(f"[扫描] 处理失败 {image_file}: {e}")
                    import traceback
                    traceback.print_exc()
                    continue

        print(f"[扫描] 创建扫描项: {items_created}个待处理 (含 {skipped_count}个更新覆盖)")
        return items_created

    @staticmethod
    def validate_directory(directory: str) -> Tuple[bool, str]:
        """
        验证目录是否可访问

        Returns:
            (是否有效, 错误信息)
        """
        if not directory:
            return False, "目录路径不能为空"

        if not os.path.exists(directory):
            return False, f"目录不存在: {directory}"

        if not os.path.isdir(directory):
            return False, f"路径不是目录: {directory}"

        if not os.access(directory, os.R_OK):
            return False, f"无读取权限: {directory}"

        return True, ""

    @classmethod
    def estimate_scan_time(cls, directory: str) -> Dict:
        """
        估算扫描时间

        Returns:
            包含估算信息的字典
        """
        folder_count = 0
        file_count = 0

        try:
            for root, dirs, files in os.walk(directory):
                folder_count += len(dirs)
                file_count += len(files)
                # 限制遍历深度，避免太慢
                if folder_count > 1000:
                    break
        except Exception:
            pass

        # 估算：每个文件夹约0.1秒处理时间
        estimated_seconds = max(1, folder_count * 0.1)

        return {
            'folder_count': folder_count,
            'file_count': file_count,
            'estimated_seconds': estimated_seconds,
            'estimated_display': cls._format_time(estimated_seconds)
        }

    @staticmethod
    def _format_time(seconds: float) -> str:
        """格式化时间显示"""
        if seconds < 60:
            return f"{int(seconds)}秒"
        elif seconds < 3600:
            return f"{int(seconds / 60)}分钟"
        else:
            return f"{int(seconds / 3600)}小时{int((seconds % 3600) / 60)}分钟"

    def _detect_potential_tiles(self, folder_path: str, image_files: list, folder_name: str) -> str:
        """
        检测文件夹是否包含疑似切割地图的切片

        Args:
            folder_path: 文件夹路径
            image_files: 图片文件列表
            folder_name: 文件夹名称

        Returns:
            跳过原因，如果不需要跳过则返回空字符串
        """
        if len(image_files) < 2:
            return ""  # 单张图片，不需要检测

        # ========== 1. 文件名模式检测 ==========
        filename_check = self._check_filename_pattern(image_files)

        # 高置信度检测：坐标格式或tile前缀 → 确认为切割地图
        if filename_check['is_suspicious'] and filename_check['confidence'] >= 0.9:
            return f"文件名模式匹配: {filename_check['reason']}"

        # ========== 2. 文件夹名检测 ==========
        folder_check = self._check_folder_name_pattern(folder_name)
        if folder_check['is_album']:
            # 明确是图册，不跳过
            return ""

        # ========== 3. 中等置信度：纯序号 + 尺寸一致 ==========
        # 只有当文件名是纯序号 AND 尺寸高度一致时，才考虑跳过
        if filename_check['is_suspicious'] and filename_check['confidence'] >= 0.7:
            # 检查尺寸相似度
            size_check = self._check_size_similarity(folder_path, image_files)
            if size_check['is_suspicious']:
                # 双重匹配，可能是切割地图
                return f"疑似切割地图（文件名+尺寸双重匹配）"

        return ""

    def _check_filename_pattern(self, image_files: list) -> dict:
        """
        检测文件名模式，判断是否为切割地图的命名

        Returns:
            {'is_suspicious': bool, 'confidence': float, 'reason': str}
        """
        import re

        # 提取文件名（不含扩展名）
        names = [os.path.splitext(f)[0] for f in image_files]

        # 模式1: 连续编号 (1), (2), (3)... 或 (1), (2), (3)...
        sequential_paren = []
        for name in names:
            # 匹配半角 (数字) 或全角（数字）或 (数字)=, (数字)- 格式
            # 改进模式：不要求在末尾，允许后有=、-等字符
            match = re.search(r'[\(（]\d+[\)）][=\-]?', name)
            if match:
                # 提取数字
                num_match = re.search(r'[\(（](\d+)[\)）]', name)
                if num_match:
                    sequential_paren.append(int(num_match.group(1)))

        if len(sequential_paren) >= 3:
            # 去重并排序
            unique_numbers = sorted(set(sequential_paren))
            # 检查是否有连续的编号序列（允许不连续，只要有3个以上编号）
            if len(unique_numbers) >= 3:
                # 检查编号范围是否合理（如1-9, 1-12等）
                min_num = min(unique_numbers)
                max_num = max(unique_numbers)
                if max_num - min_num <= 20:  # 编号范围不超过20
                    return {
                        'is_suspicious': True,
                        'confidence': 0.8,
                        'reason': f'检测到{len(unique_numbers)}个编号文件({min_num}-{max_num})'
                    }

        # 模式2: 坐标格式 file_0_0, file_0_1, file_1_0...
        coordinate_count = 0
        for name in names:
            # 匹配类似 file_0_0, file_1_2 的模式
            if re.search(r'_\d+_\d+$', name):
                coordinate_count += 1

        if coordinate_count >= 4:
            return {
                'is_suspicious': True,
                'confidence': 0.95,
                'reason': f'检测到{coordinate_count}个坐标格式文件'
            }

        # 模式3: tile前缀 + 编号
        tile_count = 0
        for name in names:
            name_lower = name.lower()
            if re.match(r'tile.*\d+', name_lower):
                tile_count += 1

        if tile_count >= 3:
            return {
                'is_suspicious': True,
                'confidence': 0.9,
                'reason': f'检测到{tile_count}个tile前缀文件'
            }

        return {'is_suspicious': False, 'confidence': 0, 'reason': ''}

    def _check_folder_name_pattern(self, folder_name: str) -> dict:
        """
        检查文件夹名是否暗示为图册

        Returns:
            {'is_album': bool, 'confidence': float, 'reason': str}
        """
        if not folder_name:
            return {'is_album': False, 'confidence': 0, 'reason': ''}

        folder_lower = folder_name.lower()

        # 图册关键词 → 确认为图册，不跳过
        album_keywords = ['图册', '图集', '地图集', '书', '图志', '图谱',
                          'album', 'atlas', 'collection', '研究所', '藏版']
        for kw in album_keywords:
            if kw in folder_lower:
                return {
                    'is_album': True,
                    'confidence': 0.9,
                    'reason': f'文件夹名含"{kw}"，判定为图册'
                }

        # 县志、地方志 → 图册
        if '县志' in folder_name or '府志' in folder_name or '志' in folder_name:
            return {
                'is_album': True,
                'confidence': 0.8,
                'reason': '文件夹名含"志"，判定为图册'
            }

        return {'is_album': False, 'confidence': 0, 'reason': ''}

    def _check_size_similarity(self, folder_path: str, image_files: list) -> dict:
        """
        检测图片尺寸相似度

        Returns:
            {'is_suspicious': bool, 'confidence': float, 'reason': str}
        """
        try:
            from PIL import Image

            dimensions = []
            for f in image_files[:15]:  # 检查前15张
                try:
                    full_path = os.path.join(folder_path, f)
                    with Image.open(full_path) as img:
                        dimensions.append({
                            'file': f,
                            'width': img.size[0],
                            'height': img.size[1]
                        })
                except:
                    continue

            if len(dimensions) < 3:
                return {'is_suspicious': False, 'confidence': 0, 'reason': ''}

            # 按高度分组，检查是否有3张以上高度相似的图片
            height_groups = {}
            for d in dimensions:
                h = d['height']
                found = False
                for group_height in height_groups:
                    if abs(h - group_height) / group_height < 0.05:  # 高度差异小于5%
                        height_groups[group_height].append(d)
                        found = True
                        break
                if not found:
                    height_groups[h] = [d]

            # 检查是否有高度相似的组
            for group_height, group_dims in height_groups.items():
                if len(group_dims) >= 3:
                    # 进一步检查宽高比
                    aspect_ratios = [d['width'] / d['height'] for d in group_dims]
                    avg_ratio = sum(aspect_ratios) / len(aspect_ratios)
                    ratio_variance = sum(abs(r - avg_ratio) / avg_ratio for r in aspect_ratios) / len(aspect_ratios)

                    if ratio_variance < 0.1:  # 宽高比差异小于10%
                        return {
                            'is_suspicious': True,
                            'confidence': 0.8,
                            'reason': f'发现{len(group_dims)}张高度相似且宽高比一致的图片(高度约{group_height})'
                        }

            return {'is_suspicious': False, 'confidence': 0, 'reason': ''}

        except Exception as e:
            print(f"[尺寸检测] 异常: {e}")
            return {'is_suspicious': False, 'confidence': 0, 'reason': ''}
