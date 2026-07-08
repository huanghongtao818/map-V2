"""拼图会话 API 视图"""
import json
from io import BytesIO
from django.http import JsonResponse, FileResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework import status

from .models import HistoricalMap, PuzzleSession, MapImage
from .serializers import (
    PuzzleSessionListSerializer,
    PuzzleSessionDetailSerializer,
    PuzzleSessionUpdateSerializer,
)


@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated])
def puzzle_session_list_create(request, map_id):
    """GET: 列出当前用户该地图的拼图会话
    POST: 创建新拼图会话（从 MapImage 初始化碎片列表）
    """
    map_obj = get_object_or_404(HistoricalMap, pk=map_id)

    if request.method == 'GET':
        sessions = PuzzleSession.objects.filter(
            map=map_obj, user=request.user
        )
        serializer = PuzzleSessionListSerializer(sessions, many=True)
        return Response({'data': serializer.data})

    # POST — 创建新会话
    name = request.data.get('name', '')

    # 从 MapImage 初始化碎片状态
    pieces = {}
    for img in map_obj.images.all().order_by('page_number'):
        pieces[str(img.id)] = {
            'x': 0,
            'y': 0,
            'rotation': img.rotation or 0,
            'placed': False,
            'z_index': img.page_number,
        }

    session = PuzzleSession.objects.create(
        map=map_obj,
        user=request.user,
        name=name,
        state={
            'pieces': pieces,
            'viewport': {'zoom': 1.0, 'panX': 0, 'panY': 0},
        },
    )

    serializer = PuzzleSessionDetailSerializer(session)
    return Response({'data': serializer.data}, status=status.HTTP_201_CREATED)


@api_view(['GET', 'PATCH', 'DELETE'])
@permission_classes([IsAuthenticated])
def puzzle_session_detail(request, session_id):
    """GET: 加载会话 / PATCH: 更新状态（自动保存） / DELETE: 删除会话"""
    session = get_object_or_404(
        PuzzleSession, pk=session_id, user=request.user
    )

    if request.method == 'GET':
        serializer = PuzzleSessionDetailSerializer(session)
        return Response({'data': serializer.data})

    if request.method == 'PATCH':
        serializer = PuzzleSessionUpdateSerializer(
            session, data=request.data, partial=True
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response({'data': PuzzleSessionDetailSerializer(session).data})

    # DELETE
    session.delete()
    return Response({'message': '已删除'}, status=status.HTTP_204_NO_CONTENT)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def puzzle_session_export(request, session_id):
    """服务端合成导出（大图兜底方案）
    使用 Pillow 将所有已放置碎片合成一张图片
    """
    try:
        from PIL import Image
    except ImportError:
        return Response(
            {'error': '服务端导出需要安装 Pillow'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )

    session = get_object_or_404(
        PuzzleSession, pk=session_id, user=request.user
    )

    pieces = session.state.get('pieces', {})
    placed_pieces = {
        k: v for k, v in pieces.items() if v.get('placed')
    }

    if not placed_pieces:
        return Response(
            {'error': '没有已放置的碎片可导出'},
            status=status.HTTP_400_BAD_REQUEST
        )

    # 计算包围盒
    min_x = min_y = float('inf')
    max_x = max_y = float('-inf')

    # 预加载图片并获取尺寸
    image_cache = {}
    for image_id_str, piece_state in placed_pieces.items():
        image_id = int(image_id_str)
        try:
            map_image = MapImage.objects.get(pk=image_id)
            img = Image.open(map_image.image.path)
            # 应用旋转
            rotation = piece_state.get('rotation', 0)
            if rotation:
                img = img.rotate(-rotation, expand=True)  # PIL rotate 是逆时针，取反
            image_cache[image_id_str] = img

            w, h = img.size
            x, y = piece_state['x'], piece_state['y']
            min_x = min(min_x, x)
            min_y = min(min_y, y)
            max_x = max(max_x, x + w)
            max_y = max(max_y, y + h)
        except (MapImage.DoesNotExist, Exception):
            continue

    if not image_cache:
        return Response(
            {'error': '无法加载任何碎片图片'},
            status=status.HTTP_400_BAD_REQUEST
        )

    # 创建合成画布
    canvas_w = int(max_x - min_x) + 20  # 加 10px 边距
    canvas_h = int(max_y - min_y) + 20
    offset_x = -min_x + 10
    offset_y = -min_y + 10

    fmt = request.data.get('format', 'png')
    bg_color = (255, 255, 255) if fmt == 'jpeg' else None
    mode = 'RGB' if fmt == 'jpeg' else 'RGBA'

    canvas = Image.new(mode, (canvas_w, canvas_h), bg_color)

    # 按 z_index 排序粘贴
    sorted_pieces = sorted(
        placed_pieces.items(), key=lambda x: x[1].get('z_index', 0)
    )
    for image_id_str, piece_state in sorted_pieces:
        img = image_cache.get(image_id_str)
        if img is None:
            continue
        x = int(piece_state['x']) + offset_x
        y = int(piece_state['y']) + offset_y
        if fmt == 'jpeg' and img.mode == 'RGBA':
            img = img.convert('RGB')
        canvas.paste(img, (x, y))

    # 输出到 BytesIO
    buf = BytesIO()
    save_kwargs = {'format': 'PNG' if fmt == 'png' else 'JPEG'}
    if fmt == 'jpeg':
        save_kwargs['quality'] = 90
    canvas.save(buf, **save_kwargs)
    buf.seek(0)

    filename = f'puzzle_{session.map.id}_session_{session.id}.{fmt if fmt != "jpeg" else "jpg"}'
    return FileResponse(buf, as_attachment=True, filename=filename)
