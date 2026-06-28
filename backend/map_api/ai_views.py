"""
AI智能识别地图功能 - 视图层
使用MiniMax-M3模型进行地图图片识别（Anthropic兼容端点）
"""

import os
import uuid
import base64
import json
import re
import requests
import io
from datetime import datetime
from django.core.files.storage import default_storage
from django.http import JsonResponse
from django.conf import settings
from django.views.decorators.csrf import csrf_exempt
from django.utils.decorators import method_decorator
from rest_framework.decorators import api_view, permission_classes, authentication_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework import status

# 尝试导入Pillow用于图片压缩
try:
    from PIL import Image
    HAS_PILLOW = True
except ImportError:
    HAS_PILLOW = False

# 任务存储（生产环境应使用Redis或数据库）
# 说明：原硬编码的智谱API Key已移除，AI识别统一走 MapAIAnalyzer（Anthropic兼容端点 + MiniMax-M3）
recognition_tasks = {}


def compress_image_if_needed(image_data: str, max_size_mb: float = 3.0) -> tuple:
    """
    如果图片过大，压缩图片以适应API限制

    Args:
        image_data: base64编码的图片数据
        max_size_mb: 最大文件大小(MB)，默认3MB

    Returns:
        (image_data, was_compressed): 处理后的图片数据和是否压缩的标志
    """
    if not HAS_PILLOW:
        return image_data, False

    try:
        # 解码base64
        image_bytes = base64.b64decode(image_data)
        current_size_mb = len(image_bytes) / (1024 * 1024)

        # 如果图片足够小，直接返回
        if current_size_mb <= max_size_mb:
            return image_data, False

        # 压缩图片
        img = Image.open(io.BytesIO(image_bytes))

        # 如果是RGBA模式，转换为RGB
        if img.mode == 'RGBA':
            background = Image.new('RGB', img.size, (255, 255, 255))
            background.paste(img, mask=img.split()[3])
            img = background

        # 计算目标尺寸（保持宽高比）
        target_width = max(1024, int(img.width * 0.7))
        target_height = int(img.height * target_width / img.width)

        # 调整大小
        img_resized = img.resize((target_width, target_height), Image.Resampling.LANCZOS)

        # 保存为JPEG，控制质量
        output = io.BytesIO()
        img_resized.save(output, format='JPEG', quality=85, optimize=True)
        compressed_data = base64.b64encode(output.getvalue()).decode('utf-8')

        new_size_mb = len(base64.b64decode(compressed_data)) / (1024 * 1024)
        print(f"图片压缩: {current_size_mb:.2f}MB -> {new_size_mb:.2f}MB")

        return compressed_data, True

    except Exception as e:
        print(f"图片压缩失败: {str(e)}")
        return image_data, False


def get_map_recognition_prompt():
    """获取地图识别提示词"""
    return """你是一位专业的古旧地图分析专家，具有丰富的历史地理学和地图学知识。请仔细分析这张历史地图图片，提取尽可能多的信息。

## 识别任务

### 1. 基本信息
- **标题**：地图的主要标题，通常位于地图顶部、中央或边框处
  - 注意识别繁体字、古体字、异体字
  - 标题可能包含"图"、"地图"、"舆图"、"全图"等词

- **副标题**：补充说明或副标题（如有）

- **描述**：详细描述地图内容，包括：
  - 地理范围和主要地理要素
  - 特殊标注和符号说明
  - 地图的整体风格和特征
  - 任何重要的文字信息

### 2. 分类信息

#### 历史时期判断依据
- **明代 (1368-1644)**：使用明代年号、明代地名、明代行政区划
- **清代 (1644-1912)**：使用清代年号、清代地名、清代行政区划
- **民国 (1912-1949)**：使用民国纪年、民国地名、民国行政区划
- **现代 (1949-)**：现代地名和行政区划
- **宋元及以前**：古代地图、石刻地图等

判断技巧：
- 查看地图上的年号标注（如：乾隆、嘉庆、光绪等）
- 注意地名变化（如：北平 vs 北京）
- 观察行政区划名称（省、府、州、县等）

#### 地理区域识别
识别地图标注的主要地名，包括：
- 省份、城市、县城
- 河流、湖泊、山脉
- 重要地标和建筑
- 注意古地名和今地名的对应

#### 地图类型分类
- **行政区划图**：显示行政边界、省会、府县等
- **地形图**：显示地势、高程、地貌
- **水系图**：显示河流、湖泊、水利工程
- **交通图**：显示道路、铁路、航线
- **城市图**：显示城市布局、街道、建筑
- **军事地图**：显示军事设施、防御工事
- **历史地图**：标注历史事件、古迹
- **舆图**：古代综合性地图
- **建筑图**：建筑平面图、会馆图等
- **其他**：上述类型之外的地图

### 3. 制图信息
- **制图者**：查找地图边框、角落的制图者、绘制者、编绘者信息
- **出版年份**：识别年号、干支纪年、公元纪年
- **出版者/机构**：查找出版商、印刷机构、发行机构信息
- **比例尺**：识别比例尺标注，如"五万分一"、"1:50000"

### 4. 其他特征
- **语言**：主要使用中文、英文、日文、法文、德文等
- **装帧风格**：手绘、雕版印刷、石印、现代印刷
- **特殊标注**：图例、指北针、经纬度网格

## 输出格式要求

请严格按以下JSON格式返回结果，不要添加任何其他文字说明：

{
  "title": "地图标题（必填，如无法识别请标注'未识别标题'）",
  "subtitle": "副标题（可选）",
  "description": "对地图内容的详细描述，200字以内",
  "historical_period": "历史时期（明代/清代/民国/现代/宋元及以前/其他）",
  "geographic_regions": ["区域1", "区域2", "区域3"],
  "map_type": "地图类型",
  "cartographer": "制图者（如无法识别请填'未识别'）",
  "publication_year": "年份（如1896，如无法识别请填null）",
  "language": "语言（中文/英文/日文/法文/德文/其他）",
  "scale": "比例尺（如1:50000，如无法识别请填'未识别'）",
  "keywords": "关键词，用逗号分隔",
  "confidence": 0.85,
  "notes": "识别说明和不确定项"
}

## 重要提示
1. 如果某些信息无法从地图中识别，请在notes中说明
2. 对于不确定的识别结果，请标注在notes中
3. confidence（置信度）表示整体识别准确度，范围0-1
4. 尽可能提供详细和准确的识别结果"""


def recognize_map_with_ai(image_data: str, filename: str) -> dict:
    """
    调用 MiniMax-M3 视觉模型识别地图（委托给 MapAIAnalyzer）

    保留原签名以兼容现有调用方 ai_recognize_maps / ai_single_retry。
    image_data 仍为 base64 编码的图片，函数内部落盘后交给 analyzer 处理。

    Args:
        image_data: base64编码的图片数据
        filename: 文件名

    Returns:
        识别结果字典
    """
    import tempfile
    from .services.ai_analyzer import MapAIAnalyzer

    analyzer = MapAIAnalyzer()
    if not analyzer.is_configured():
        return {
            'filename': filename,
            'title': '识别失败',
            'description': 'AI服务未配置：缺少 ANTHROPIC_AUTH_TOKEN 环境变量',
            'confidence': 0,
            'error': 'AI服务未配置',
            'recognized_at': datetime.now().isoformat()
        }

    try:
        image_bytes = base64.b64decode(image_data)

        # 根据文件名推断后缀
        ext = '.jpg'
        lower_name = filename.lower()
        if lower_name.endswith('.png'):
            ext = '.png'
        elif lower_name.endswith(('.tif', '.tiff')):
            ext = '.tif'
        elif lower_name.endswith('.webp'):
            ext = '.webp'

        with tempfile.NamedTemporaryFile(suffix=ext, delete=False) as tmp:
            tmp.write(image_bytes)
            tmp_path = tmp.name

        try:
            data, confidence, error = analyzer.analyze_map_image(
                tmp_path, folder_name=os.path.splitext(filename)[0]
            )
        finally:
            try:
                os.unlink(tmp_path)
            except Exception:
                pass

        if error or not data:
            return {
                'filename': filename,
                'title': '识别失败',
                'description': f'AI识别失败: {error or "AI返回空结果"}',
                'confidence': 0,
                'error': error or 'AI返回空结果',
                'recognized_at': datetime.now().isoformat()
            }

        data['filename'] = filename
        data['recognized_at'] = datetime.now().isoformat()
        data['confidence'] = confidence or 0
        return data

    except Exception as e:
        return {
            'filename': filename,
            'title': '识别失败',
            'description': f'AI识别过程中发生错误: {str(e)}',
            'confidence': 0,
            'error': str(e),
            'recognized_at': datetime.now().isoformat()
        }


@api_view(['POST'])
@permission_classes([AllowAny])
def ai_upload_images(request):
    """
    上传图片文件
    支持单文件和多文件上传
    """
    try:
        files = request.FILES.getlist('files')

        if not files:
            return Response(
                {'error': '请上传图片文件'},
                status=status.HTTP_400_BAD_REQUEST
            )

        # 创建临时存储目录
        task_id = str(uuid.uuid4())
        upload_dir = os.path.join(settings.MEDIA_ROOT, 'temp', task_id)
        os.makedirs(upload_dir, exist_ok=True)

        uploaded_files = []
        for file in files:
            # 验证文件类型
            if not file.content_type or not file.content_type.startswith('image/'):
                continue

            # 保存文件
            file_path = os.path.join(upload_dir, file.name)
            with open(file_path, 'wb+') as destination:
                for chunk in file.chunks():
                    destination.write(chunk)

            # 生成预览URL
            preview_url = f'/media/temp/{task_id}/{file.name}'

            uploaded_files.append({
                'filename': file.name,
                'path': file_path,
                'size': file.size,
                'preview_url': preview_url
            })

        if not uploaded_files:
            return Response(
                {'error': '没有有效的图片文件'},
                status=status.HTTP_400_BAD_REQUEST
            )

        return Response({
            'success': True,
            'task_id': task_id,
            'files': uploaded_files,
            'count': len(uploaded_files)
        })

    except Exception as e:
        return Response(
            {'error': f'上传失败: {str(e)}'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )


@api_view(['POST'])
@permission_classes([AllowAny])
def ai_recognize_maps(request):
    """
    启动AI识别任务
    """
    try:
        task_id = request.data.get('task_id')
        files = request.data.get('files', [])

        if not task_id or not files:
            return Response(
                {'error': '缺少必要参数'},
                status=status.HTTP_400_BAD_REQUEST
            )

        # 创建任务记录
        recognition_tasks[task_id] = {
            'status': 'processing',
            'total': len(files),
            'processed': 0,
            'results': [],
            'errors': [],
            'started_at': datetime.now().isoformat()
        }

        # 处理识别任务（同步处理，大批量建议用Celery）
        results = []
        for file_info in files:
            try:
                file_path = file_info.get('path')
                filename = file_info.get('filename')

                if not os.path.exists(file_path):
                    raise FileNotFoundError(f"文件不存在: {file_path}")

                # 读取图片并转换为base64
                with open(file_path, 'rb') as f:
                    image_data = base64.b64encode(f.read()).decode('utf-8')

                # 调用AI识别服务
                recognition_result = recognize_map_with_ai(image_data, filename)

                # 添加图片预览URL
                recognition_result['image_preview'] = file_info.get('preview_url', '')
                recognition_result['image_path'] = file_path

                results.append(recognition_result)

                # 更新任务进度
                recognition_tasks[task_id]['processed'] += 1
                recognition_tasks[task_id]['results'] = results

            except Exception as e:
                error_info = {
                    'file': file_info.get('filename'),
                    'error': str(e)
                }
                recognition_tasks[task_id]['errors'].append(error_info)
                results.append({
                    'filename': file_info.get('filename'),
                    'title': '识别失败',
                    'description': f'识别出错: {str(e)}',
                    'confidence': 0,
                    'error': str(e)
                })

        # 标记任务完成
        recognition_tasks[task_id]['status'] = 'completed'
        recognition_tasks[task_id]['completed_at'] = datetime.now().isoformat()

        return Response({
            'success': True,
            'task_id': task_id,
            'results': results,
            'total': len(results),
            'errors': recognition_tasks[task_id]['errors']
        })

    except Exception as e:
        return Response(
            {'error': f'识别失败: {str(e)}'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )


@api_view(['GET'])
@permission_classes([AllowAny])
def ai_recognition_status(request, task_id):
    """
    查询识别任务状态
    """
    task = recognition_tasks.get(task_id)

    if not task:
        return Response(
            {'error': '任务不存在'},
            status=status.HTTP_404_NOT_FOUND
        )

    progress = (task['processed'] / task['total'] * 100) if task['total'] > 0 else 0

    return Response({
        'success': True,
        'task_id': task_id,
        'status': task['status'],
        'total': task['total'],
        'processed': task['processed'],
        'progress': round(progress, 1),
        'errors': task['errors'],
        'started_at': task.get('started_at'),
        'completed_at': task.get('completed_at')
    })


@api_view(['GET'])
@permission_classes([AllowAny])
def ai_recognition_results(request, task_id):
    """
    获取识别结果
    """
    task = recognition_tasks.get(task_id)

    if not task:
        return Response(
            {'error': '任务不存在'},
            status=status.HTTP_404_NOT_FOUND
        )

    return Response({
        'success': True,
        'task_id': task_id,
        'results': task['results'],
        'total': len(task['results'])
    })


@api_view(['POST'])
@permission_classes([AllowAny])
def ai_single_retry(request):
    """
    单个文件重新识别
    """
    try:
        task_id = request.data.get('task_id')
        filename = request.data.get('filename')

        if not task_id or not filename:
            return Response(
                {'error': '缺少必要参数'},
                status=status.HTTP_400_BAD_REQUEST
            )

        # 查找文件路径
        file_path = os.path.join(settings.MEDIA_ROOT, 'temp', task_id, filename)

        if not os.path.exists(file_path):
            return Response(
                {'error': '文件不存在'},
                status=status.HTTP_404_NOT_FOUND
            )

        # 重新调用AI识别
        with open(file_path, 'rb') as f:
            image_data = base64.b64encode(f.read()).decode('utf-8')

        result = recognize_map_with_ai(image_data, filename)
        result['image_preview'] = f'/media/temp/{task_id}/{filename}'
        result['image_path'] = file_path

        return Response({
            'success': True,
            'result': result
        })

    except Exception as e:
        return Response(
            {'error': f'重新识别失败: {str(e)}'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )


@api_view(['POST'])
@permission_classes([AllowAny])
def ai_batch_confirm(request):
    """
    批量确认并入库识别结果

    支持的参数:
    - results: 识别结果列表
    - duplicate_action: 重复处理方式
        - 'skip': 跳过重复项 (默认)
        - 'create_all': 忽略重复检测，全部入库
        - 'mark_duplicate': 入库但标记为重复
    """
    try:
        results = request.data.get('results', [])
        duplicate_action = request.data.get('duplicate_action', 'skip')

        if not results:
            return Response(
                {'error': '没有待入库的数据'},
                status=status.HTTP_400_BAD_REQUEST
            )

        # 如果不是强制创建，先进行重复检测
        duplicate_check_results = {}
        if duplicate_action != 'create_all':
            from .services.duplicate_detector import MapDuplicateDetector
            detector = MapDuplicateDetector(similarity_threshold=0.85)

            for result in results:
                map_data = {
                    'title': result.get('title', ''),
                    'cartographer': result.get('cartographer', ''),
                    'publication_year': result.get('publication_year'),
                    'map_type': result.get('map_type', ''),
                    'source_path': result.get('image_path', ''),
                    'source_folder': ''  # 可以从文件夹名获取
                }
                dup_result = detector.check_duplicates(map_data, result.get('image_path'))
                duplicate_check_results[result.get('filename', 'unknown')] = dup_result

        from .models import (
            HistoricalMap, HistoricalPeriod, GeographicRegion,
            MapType, MapTheme, Cartographer, MapLanguage
        )
        from .ai_matching import AIMatchingEngine

        matching_engine = AIMatchingEngine()
        created_maps = []
        errors = []
        skipped_duplicates = []
        duplicate_warnings = []

        for result in results:
            try:
                filename = result.get('filename', 'unknown')

                # 跳过识别失败的结果
                if result.get('confidence', 0) == 0 and result.get('error'):
                    continue

                # 检查重复
                if duplicate_action == 'skip' and filename in duplicate_check_results:
                    dup_result = duplicate_check_results[filename]
                    if dup_result['is_duplicate']:
                        skipped_duplicates.append({
                            'filename': filename,
                            'title': result.get('title', ''),
                            'duplicate_type': dup_result['duplicate_type'],
                            'confidence': dup_result['confidence'],
                            'existing_maps': dup_result['existing_maps'],
                            'reason': dup_result['reason']
                        })
                        continue  # 跳过此记录
                elif duplicate_action != 'create_all' and filename in duplicate_check_results:
                    dup_result = duplicate_check_results[filename]
                    if dup_result['is_duplicate']:
                        duplicate_warnings.append({
                            'filename': filename,
                            'title': result.get('title', ''),
                            'duplicate_type': dup_result['duplicate_type'],
                            'confidence': dup_result['confidence'],
                            'existing_maps': dup_result['existing_maps']
                        })

                # 获取或创建历史时期
                period = None
                period_name = result.get('historical_period')
                if period_name:
                    period, _ = HistoricalPeriod.objects.get_or_create(
                        name=period_name,
                        defaults={'description': f'AI识别: {period_name}'}
                    )

                # 获取或创建地图类型
                map_type = None
                type_name = result.get('map_type')
                if type_name:
                    map_type, _ = MapType.objects.get_or_create(
                        name=type_name,
                        defaults={'description': f'AI识别: {type_name}'}
                    )

                # 获取或创建语言
                language = None
                lang_name = result.get('language', '中文')
                if lang_name:
                    language, _ = MapLanguage.objects.get_or_create(
                        name=lang_name,
                        defaults={'code': lang_name[:2].upper()}
                    )

                # 获取或创建制图者
                cartographer = None
                cartographer_name = result.get('cartographer')
                if cartographer_name and cartographer_name != '未识别':
                    cartographer, _ = Cartographer.objects.get_or_create(
                        name=cartographer_name,
                        defaults={'type': 'unknown'}
                    )

                # 处理年份
                publication_date = None
                year = result.get('publication_year')
                if year:
                    try:
                        year_int = int(year)
                        publication_date = f"{year_int}-01-01"
                    except:
                        pass

                # 处理图片文件
                map_file = None
                file_hash = None
                image_path = result.get('image_path', '')
                if image_path and os.path.exists(image_path):
                    try:
                        from .services.map_image_processor import MapImageProcessor
                        from django.core.files import File

                        # 使用统一的图片处理服务
                        safe_title = "".join(c for c in result.get('title', 'map') if c.isalnum() or c in ('-', '_', '，', '。', '·'))[:50]
                        output_filename = f"{safe_title}_{uuid.uuid4().hex[:8]}.jpg"

                        # 处理图片：转换为高清JPG
                        process_result = MapImageProcessor.process_for_storage(image_path, output_filename)

                        if not process_result.get('success'):
                            print(f"图片处理失败: {process_result.get('error')}")
                            # 处理失败，跳过此文件
                            continue

                        # 保存文件哈希
                        file_hash = process_result.get('file_hash', '')

                        # 获取处理后的图片路径
                        final_image_path = process_result['output_path']

                        # 复制文件到正式目录
                        dest_dir = os.path.join(settings.MEDIA_ROOT, 'maps')
                        os.makedirs(dest_dir, exist_ok=True)
                        dest_path = os.path.join(dest_dir, output_filename)

                        import shutil
                        shutil.copy2(final_image_path, dest_path)
                        map_file = f"maps/{output_filename}"

                        if process_result.get('was_converted'):
                            print(f"图片已转换: {output_filename} ({process_result.get('format')} → JPG)")

                        # 清理临时文件
                        if process_result.get('was_converted') and os.path.exists(final_image_path):
                            try:
                                os.unlink(final_image_path)
                            except:
                                pass

                    except Exception as e:
                        print(f"图片处理失败: {e}")
                        import traceback
                        traceback.print_exc()
                        # 图片处理失败，跳过此文件
                        continue

                # 创建地图记录
                map_instance = HistoricalMap.objects.create(
                    title=result.get('title', '未命名地图'),
                    subtitle=result.get('subtitle', ''),
                    description=result.get('description', ''),
                    keywords=result.get('keywords', ''),
                    historical_period=period,
                    map_type=map_type,
                    language=language,
                    cartographer=cartographer,
                    publication_date=publication_date,
                    scale=result.get('scale', ''),
                    map_file=map_file,
                    file_hash=file_hash,
                    status='COMPLETED',
                    source_path=result.get('image_path', ''),
                    source_folder=''  # AI上传流程无文件夹信息
                )

                # 添加地理区域
                regions = result.get('geographic_regions', [])
                for region_name in regions:
                    region, _ = GeographicRegion.objects.get_or_create(
                        name=region_name,
                        defaults={'description': f'AI识别: {region_name}'}
                    )
                    map_instance.geographic_regions.add(region)

                created_maps.append({
                    'id': map_instance.id,
                    'title': map_instance.title
                })

            except Exception as e:
                errors.append({
                    'filename': result.get('filename'),
                    'error': str(e)
                })

        return Response({
            'success': True,
            'message': f'成功入库 {len(created_maps)} 个地图' +
                     (f'，跳过 {len(skipped_duplicates)} 个重复项' if skipped_duplicates else ''),
            'count': len(created_maps),
            'created_maps': created_maps,
            'errors': errors,
            'duplicates': {
                'skipped': skipped_duplicates,
                'warnings': duplicate_warnings,
                'total_skipped': len(skipped_duplicates),
                'total_warnings': len(duplicate_warnings)
            }
        })

    except Exception as e:
        return Response(
            {'error': f'入库失败: {str(e)}'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )


@api_view(['POST'])
@permission_classes([AllowAny])
def ai_check_duplicates(request):
    """
    检查地图重复

    在入库前检查是否有重复的地图记录，返回可能的重复项和建议操作
    """
    try:
        results = request.data.get('results', [])

        if not results:
            return Response(
                {'error': '没有数据'},
                status=status.HTTP_400_BAD_REQUEST
            )

        from .services.duplicate_detector import MapDuplicateDetector
        from .services.duplicate_detector import get_duplicate_action_suggestions

        detector = MapDuplicateDetector(similarity_threshold=0.85)

        duplicate_results = {}
        has_duplicates = False

        for result in results:
            filename = result.get('filename', 'unknown')
            map_data = {
                'title': result.get('title', ''),
                'cartographer': result.get('cartographer', ''),
                'publication_year': result.get('publication_year'),
                'map_type': result.get('map_type', ''),
                'source_path': result.get('image_path', ''),
                'source_folder': ''
            }

            dup_result = detector.check_duplicates(map_data, result.get('image_path'))
            suggestions = get_duplicate_action_suggestions(dup_result)

            duplicate_results[filename] = {
                **dup_result,
                'suggestions': suggestions
            }

            if dup_result['is_duplicate']:
                has_duplicates = True

        return Response({
            'success': True,
            'has_duplicates': has_duplicates,
            'total_items': len(results),
            'duplicate_count': sum(1 for r in duplicate_results.values() if r['is_duplicate']),
            'results': duplicate_results
        })

    except Exception as e:
        return Response(
            {'error': f'重复检测失败: {str(e)}'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )


@api_view(['GET'])
@permission_classes([AllowAny])
def ai_get_categories(request):
    """
    获取所有分类选项，用于前端下拉框
    """
    from .models import (
        HistoricalPeriod, GeographicRegion, MapType,
        MapTheme, Cartographer, MapLanguage
    )
    from .serializers import (
        HistoricalPeriodSerializer, GeographicRegionSerializer,
        MapTypeSerializer, MapThemeSerializer, CartographerSerializer,
        MapLanguageSerializer
    )

    return Response({
        'success': True,
        'data': {
            'historical_periods': HistoricalPeriodSerializer(
                HistoricalPeriod.objects.all(), many=True
            ).data,
            'geographic_regions': GeographicRegionSerializer(
                GeographicRegion.objects.all(), many=True
            ).data,
            'map_types': MapTypeSerializer(
                MapType.objects.all(), many=True
            ).data,
            'themes': MapThemeSerializer(
                MapTheme.objects.all(), many=True
            ).data,
            'cartographers': CartographerSerializer(
                Cartographer.objects.all(), many=True
            ).data,
            'languages': MapLanguageSerializer(
                MapLanguage.objects.all(), many=True
            ).data,
        }
    })


# ==================== 上传识别一步入库 ====================

def _get_or_create_period_local(name):
    from .models import HistoricalPeriod
    if not name:
        name = '其他'
    obj, _ = HistoricalPeriod.objects.get_or_create(name=name)
    return obj


def _get_or_create_map_type_local(name):
    from .models import MapType
    if not name:
        name = '专题地图'
    obj, _ = MapType.objects.get_or_create(name=name)
    return obj


def _get_or_create_cartographer_local(name):
    from .models import Cartographer
    if not name:
        return None
    obj, _ = Cartographer.objects.get_or_create(name=name)
    return obj


def _get_or_create_language_local(name):
    from .models import MapLanguage
    if not name:
        name = '中文'
    obj, _ = MapLanguage.objects.get_or_create(name=name)
    return obj


def _get_or_create_regions_local(names):
    from .models import GeographicRegion
    regions = []
    for n in names:
        if n:
            obj, _ = GeographicRegion.objects.get_or_create(name=n)
            regions.append(obj)
    return regions


@api_view(['POST'])
@permission_classes([AllowAny])
@csrf_exempt
def ai_upload_and_recognize(request):
    """
    上传地图图片 → AI识别 → 直接入库

    支持单文件和多文件上传。每张图片走完整流水线：
    落盘 → AI识别（MapAIAnalyzer） → 防重(file_hash) → 创建HistoricalMap
    → 复制图片到 media/maps/ → 多对多关联地理区域

    POST /api/ai/upload-recognize/
    Body: multipart/form-data, field name='files'（一个或多个）

    Returns:
        {
            "success": true,
            "total": 3,
            "created": 2,
            "skipped_duplicates": 1,
            "failed": 0,
            "results": [
                {
                    "filename": "xxx.jpg",
                    "map_id": 123,
                    "title": "...",
                    "confidence": 0.85,
                    "status": "created" | "skipped_duplicate" | "failed",
                    "error": null
                }, ...
            ]
        }
    """
    from django.utils import timezone
    from django.core.files.base import File
    from .services.ai_analyzer import MapAIAnalyzer
    from .services.map_image_processor import MapImageProcessor
    from .models import (
        HistoricalMap, HistoricalPeriod, GeographicRegion,
        MapType, Cartographer, MapLanguage,
    )

    files = request.FILES.getlist('files')
    if not files:
        return Response(
            {'error': '请上传图片文件（字段名 files）'},
            status=status.HTTP_400_BAD_REQUEST,
        )

    analyzer = MapAIAnalyzer()
    if not analyzer.is_configured():
        return Response(
            {'error': 'AI服务未配置：缺少 ANTHROPIC_AUTH_TOKEN 环境变量'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )

    results = []
    created_count = 0
    updated_count = 0
    kept_original_count = 0
    needs_review_count = 0
    skipped_count = 0
    failed_count = 0

    for f in files:
        filename = f.name
        tmp_dir = None
        tmp_path = None

        try:
            # 1. 落盘到临时目录
            tmp_dir = os.path.join(settings.MEDIA_ROOT, 'temp', str(uuid.uuid4()))
            os.makedirs(tmp_dir, exist_ok=True)
            tmp_path = os.path.join(tmp_dir, filename)
            with open(tmp_path, 'wb+') as dst:
                for chunk in f.chunks():
                    dst.write(chunk)

            # 2. AI 识别（analyzer 内部会做预处理/压缩）
            data, confidence, error = analyzer.analyze_map_image(
                tmp_path, folder_name=os.path.splitext(filename)[0]
            )

            if error or not data:
                failed_count += 1
                results.append({
                    'filename': filename,
                    'status': 'failed',
                    'error': error or 'AI返回空结果',
                    'confidence': 0,
                })
                continue

            confidence = confidence or 0

            # 3. 防重复检测 + 返回新旧数据供用户对比选择
            file_hash = MapImageProcessor._calculate_file_hash(tmp_path)
            existing_map = None
            if file_hash:
                existing_map = HistoricalMap.objects.filter(file_hash=file_hash).first()

            if existing_map:
                # 返回新旧数据供前端对比，让用户决定是否更新
                from .services.smart_comparator import extract_map_data, SmartMapComparator
                old_data = extract_map_data(existing_map)
                comparator = SmartMapComparator()
                merge_plan = comparator.compare_and_merge(
                    existing_map, data, confidence, analyzer.MODEL_NAME
                )

                needs_review_count += 1
                results.append({
                    'filename': filename,
                    'status': 'needs_review',
                    'map_id': existing_map.id,
                    'title': existing_map.title,
                    'confidence': confidence,
                    'old_data': old_data,
                    'new_data': data,
                    'field_details': merge_plan['field_details'],
                    'suggested_updates': merge_plan['fields_updated'],
                })
                continue

            # 4. 获取或创建分类对象
            title = data.get('title') or os.path.splitext(filename)[0]
            safe_title = "".join(
                c for c in title
                if c.isalnum() or c in ('-', '_', '，', '。', '·')
            )[:50] or 'map'
            period = _get_or_create_period_local(data.get('historical_period', '其他'))
            map_type = _get_or_create_map_type_local(data.get('map_type', '专题地图'))
            cartographer = _get_or_create_cartographer_local(data.get('cartographer'))
            language = _get_or_create_language_local('中文')

            # 5. 创建 HistoricalMap 记录
            map_record = HistoricalMap(
                title=title,
                subtitle='',
                description=data.get('description', ''),
                keywords=data.get('keywords', ''),
                historical_period=period,
                map_type=map_type,
                cartographer=cartographer,
                language=language,
                publisher=data.get('cartographer', ''),
                scale=data.get('scale', ''),
                coverage_area=', '.join(data.get('geographic_regions', []) or []),
                file_format='JPG',
                resolution='待测量',
                file_size='待上传',
                color_mode='color',
                file_hash=file_hash or '',
                source_path=tmp_path,
                source_folder=os.path.splitext(filename)[0],
                status='COMPLETED',
                ai_model_version=analyzer.MODEL_NAME,
                ai_last_check_at=timezone.now(),
            )
            map_record.save()  # 拿到 ID

            # 6. 处理图片：转 JPG + 复制到 media/maps/
            final_filename = f"{safe_title}_{map_record.id}.jpg"
            process_result = MapImageProcessor.process_for_storage(tmp_path, final_filename)
            if process_result.get('success'):
                final_image_path = process_result['output_path']
                with open(final_image_path, 'rb') as img_f:
                    map_record.map_file.save(final_filename, File(img_f), save=False)
                map_record.save()
                try:
                    os.unlink(final_image_path)
                except Exception:
                    pass
            else:
                # 转换失败兜底：直接用原始临时文件
                with open(tmp_path, 'rb') as img_f:
                    map_record.map_file.save(final_filename, File(img_f), save=False)
                map_record.save()

            # 7. 多对多：地理区域
            regions = _get_or_create_regions_local(data.get('geographic_regions', []) or [])
            if regions:
                map_record.geographic_regions.set(regions)

            created_count += 1
            results.append({
                'filename': filename,
                'map_id': map_record.id,
                'title': map_record.title,
                'confidence': confidence,
                'status': 'created',
                'error': None,
            })

        except Exception as e:
            failed_count += 1
            results.append({
                'filename': filename,
                'status': 'failed',
                'error': str(e),
                'confidence': 0,
            })

        finally:
            # 清理临时文件
            if tmp_path and os.path.exists(tmp_path):
                try:
                    os.unlink(tmp_path)
                except Exception:
                    pass
            if tmp_dir and os.path.exists(tmp_dir):
                try:
                    os.rmdir(tmp_dir)
                except Exception:
                    pass

    return Response({
        'success': True,
        'total': len(files),
        'created': created_count,
        'updated': updated_count,
        'kept_original': kept_original_count,
        'needs_review': needs_review_count,
        'skipped_duplicates': skipped_count + kept_original_count,
        'failed': failed_count,
        'results': results,
    })


@api_view(['POST'])
@permission_classes([AllowAny])
def ai_confirm_update(request):
    """
    用户确认更新：将选定的新值字段应用到已有记录

    POST /api/ai/confirm-update/
    Body: {
        "map_id": 123,
        "fields": {"title": "新标题", "description": "新描述", ...},
        "ai_model": "MiniMax-M3",
        "confidence": 0.85
    }
    """
    from .services.smart_comparator import extract_map_data, SmartMapComparator
    from .models import HistoricalMap

    map_id = request.data.get('map_id')
    fields = request.data.get('fields', {})
    ai_model = request.data.get('ai_model', '')
    confidence = request.data.get('confidence', 0)

    if not map_id:
        return Response({'error': '缺少 map_id'}, status=status.HTTP_400_BAD_REQUEST)
    if not fields:
        return Response({'error': '没有需要更新的字段'}, status=status.HTTP_400_BAD_REQUEST)

    try:
        existing_map = HistoricalMap.objects.get(id=map_id)
    except HistoricalMap.DoesNotExist:
        return Response({'error': f'地图记录不存在: {map_id}'}, status=status.HTTP_404_NOT_FOUND)

    # 保存旧数据快照
    old_data = extract_map_data(existing_map)

    # 应用用户选择的字段
    from .models import HistoricalPeriod, MapType, Cartographer, MapLanguage, GeographicRegion
    from django.utils import timezone

    updated_fields = []
    for field_name, new_value in fields.items():
        if field_name == 'geographic_regions':
            # 区域字段特殊处理
            regions = []
            for r_name in (new_value if isinstance(new_value, list) else [new_value]):
                if r_name:
                    region, _ = GeographicRegion.objects.get_or_create(name=r_name)
                    regions.append(region)
            existing_map.geographic_regions.set(regions)
            updated_fields.append(field_name)
        elif field_name == 'historical_period':
            if new_value:
                period, _ = HistoricalPeriod.objects.get_or_create(name=new_value)
                existing_map.historical_period = period
                updated_fields.append(field_name)
        elif field_name == 'map_type':
            if new_value:
                map_type, _ = MapType.objects.get_or_create(name=new_value)
                existing_map.map_type = map_type
                updated_fields.append(field_name)
        elif field_name == 'cartographer':
            if new_value:
                cartographer, _ = Cartographer.objects.get_or_create(name=new_value)
                existing_map.cartographer = cartographer
                updated_fields.append(field_name)
        else:
            # 简单文本字段
            setattr(existing_map, field_name, new_value)
            updated_fields.append(field_name)

    # 更新 AI 元数据
    existing_map.ai_model_version = ai_model
    existing_map.ai_last_check_at = timezone.now()
    existing_map.save()

    # 创建历史记录
    from .models import AIRecognitionHistory
    AIRecognitionHistory.objects.create(
        map_record=existing_map,
        ai_model=ai_model,
        confidence=confidence,
        old_data=old_data,
        new_data=fields,
        diff_summary={'updated_fields': updated_fields},
        trigger_source='upload_rerecognize',
        status='applied',
        applied_fields=updated_fields,
        applied_at=timezone.now(),
    )

    return Response({
        'success': True,
        'map_id': existing_map.id,
        'title': existing_map.title,
        'updated_fields': updated_fields,
    })
