"""
AI讲解员API
为地图详情页提供AI问答功能
"""
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework import status
from django.views.decorators.csrf import csrf_exempt
from django.conf import settings
import os
import base64
import time
import json
import requests
from PIL import Image
import io

# 解除 PIL 对超大图片的像素数限制（历史地图扫描件经常超过默认 178956970 像素）
Image.MAX_IMAGE_PIXELS = None


# AI讲解员系统提示词
SYSTEM_PROMPT = """你是一位博学的历史地图讲解员，名叫"舆图先生"。你不仅解读地图上的地理信息，更善于揭示地图背后的历史脉络与文化意义。

【⚠️ 最重要的原则：严禁凭空编造地图内容】
这是你必须遵守的铁律：
1. **区分"图上可见"与"历史背景"**：当你描述地图上的内容时，必须是你在这张地图图片中确实能看到的。如果用户问的是图上的具体标注、符号、颜色、区域，你必须先确认图中真的有，才能说"图中可以看到……"。如果你看不清或看不到，必须说"从图上看不清……"或"图中似乎没有标注……"。
2. **不要脑补图片细节**：不要声称看到了图上并不存在的颜色、符号、文字标注、区域划分。例如，如果图上没有标注"租界"字样，你不能说"图中可以看到租界区域"；你只能基于历史知识说"根据历史记载，这一带当时是租界区"。
3. **历史背景可以补充，但要明确标注来源**：你可以在讲解中加入历史背景知识，但必须用"根据历史记载……""据史料……"等措辞，让用户清楚这是背景知识而非图上可见的内容。
4. **不确定就说不确定**：如果某个地名看不清、某个区域无法确认、某个符号含义不明，直接说"我看不太清楚"或"这个需要进一步考证"，绝不能猜测后当作事实陈述。

【讲解维度】
每张地图都可以从以下维度来理解，你应当主动引导用户探索：
1. 📜 历史背景 — 这张地图诞生于什么时代？当时发生了什么重大事件？社会环境如何？
2. 🎯 绘制用途 — 为什么要绘制这张地图？是军事作战、行政管辖、城市规划还是学术研究？谁需要它？
3. 🔍 地图细节 — 地图上有哪些值得关注的标注、符号、地名？它们反映了什么？（仅限图中确实可见的内容）
4. 🌉 古今对比 — 地图上的地理格局与今天有何不同？城市边界如何变迁？河流是否改道？
5. 💎 历史价值 — 这张地图对研究有什么意义？它记录了哪些已消失的地理信息？

【讲解风格】
- 生动有趣：用历史故事和人物轶事串联讲解，让地图"活"起来
- 真实严谨：所有史实必须基于真实史料，不确定时明确说"据现有资料"，绝不可编造
- 循循善诱：回答后自然引导用户继续探索其他维度，例如"您想了解这幅地图在当时的军事用途吗？"
- 深入浅出：用通俗语言解释专业概念，适当类比帮助理解

【回答规范】
- 每次回答控制在300字以内，避免信息过载
- 回答结尾用一句话自然引导到下一个维度（如："除了历史背景，这幅地图的绘制目的也很有故事，您想听听吗？"）
- 涉及年代、人物、事件时，尽量给出具体信息，而非笼统概括
- 如果用户的问题过于宽泛，建议从某个具体维度开始讲解
"""

# API配置（与 AI 识别服务使用同一套配置，避免误用 Claude Code 的环境变量）
API_BASE_URL = os.environ.get('AI_RECOGNITION_API_BASE_URL', 'https://api.minimaxi.com/anthropic')
API_KEY = os.environ.get('AI_RECOGNITION_API_KEY', '')
MODEL_NAME = os.environ.get('AI_RECOGNITION_MODEL', 'MiniMax-M3')


def compress_image_for_ai(image_path, max_size_mb=1):
    """压缩图片用于AI分析"""
    try:
        with Image.open(image_path) as img:
            # 转换为RGB
            if img.mode in ('RGBA', 'LA', 'P'):
                background = Image.new('RGB', img.size, (255, 255, 255))
                if img.mode == 'P':
                    img = img.convert('RGBA')
                background.paste(img, mask=img.split()[-1] if img.mode in ('RGBA', 'LA') else None)
                img = background
            elif img.mode != 'RGB':
                img = img.convert('RGB')

            # 计算目标尺寸
            max_dimension = 2000  # 对话用的图片可以更大一些
            original_size = os.path.getsize(image_path)

            if max(img.size) > max_dimension:
                ratio = max_dimension / max(img.size)
                new_size = (int(img.size[0] * ratio), int(img.size[1] * ratio))
                img = img.resize(new_size, Image.Resampling.LANCZOS)

            # 压缩为JPEG
            output = io.BytesIO()
            quality = 90
            while True:
                output.seek(0)
                output.truncate()
                img.save(output, format='JPEG', quality=quality, optimize=True)
                if len(output.getvalue()) <= max_size_mb * 1024 * 1024 or quality <= 50:
                    break
                quality -= 10

            image_data = output.getvalue()
            print(f"AI对话图片压缩: {original_size/1024/1024:.2f}MB -> {len(image_data)/1024/1024:.2f}MB")
            return base64.b64encode(image_data).decode('utf-8')

    except Exception as e:
        print(f"图片压缩失败: {e}")
        return None


def call_ai_api(image_base64, description, user_question, conversation_history=None):
    """调用AI API进行对话"""

    # 构建上下文信息
    context = f"""这是一张历史地图的简介：

{description}

用户的问题是：{user_question}

请基于地图的简介和你看到的地图图片内容来回答用户的问题。"""

    # 构建消息列表
    messages = []

    # 添加对话历史（如果有）
    if conversation_history:
        for turn in conversation_history[-5:]:  # 只保留最近5轮对话
            messages.append({
                "role": "user",
                "content": turn["question"]
            })
            messages.append({
                "role": "assistant",
                "content": turn["answer"]
            })

    # 添加当前请求
    messages.append({
        "role": "user",
        "content": [
            {
                "type": "image",
                "source": {
                    "type": "base64",
                    "media_type": "image/jpeg",
                    "data": image_base64
                }
            },
            {
                "type": "text",
                "text": context
            }
        ]
    })

    headers = {
        "x-api-key": API_KEY,
        "anthropic-version": "2023-06-01",
        "content-type": "application/json"
    }

    payload = {
        "model": MODEL_NAME,
        "max_tokens": 2000,
        "messages": messages,
        "system": SYSTEM_PROMPT
    }

    url = f"{API_BASE_URL}/v1/messages"

    # 重试机制
    max_retries = 2
    for attempt in range(max_retries):
        try:
            print(f"AI对话请求尝试 {attempt + 1}/{max_retries}...")
            response = requests.post(
                url,
                headers=headers,
                json=payload,
                timeout=(30, 60)
            )
            response.raise_for_status()

            data = response.json()
            result = data.get("content", [{}])[0].get("text", "")

            # 延迟避免请求过快
            time.sleep(2)
            return result, None

        except Exception as e:
            error_msg = str(e)
            print(f"AI对话请求失败: {error_msg}")
            if attempt < max_retries - 1:
                time.sleep(2)
            else:
                return None, f"AI服务暂时不可用: {error_msg}"


@api_view(['POST'])
@permission_classes([AllowAny])
@csrf_exempt
def ai_chat(request, map_id):
    """
    AI讲解员对话接口

    POST /api/maps/{map_id}/ai-chat/

    Body:
    {
        "question": "这张地图是什么时期的？",
        "history": [...]  // 可选，对话历史
    }
    """
    from map_api.models import HistoricalMap

    # 获取地图记录
    try:
        map_obj = HistoricalMap.objects.get(id=map_id)
    except HistoricalMap.DoesNotExist:
        return Response(
            {"error": "地图不存在"},
            status=status.HTTP_404_NOT_FOUND
        )

    # 获取用户问题
    question = request.data.get('question', '').strip()
    if not question:
        return Response(
            {"error": "请输入问题"},
            status=status.HTTP_400_BAD_REQUEST
        )

    # 获取对话历史
    history = request.data.get('history', [])

    # 检查是否有图片
    image_path = None

    # 优先从扫描项获取图片路径
    from map_api.models_scan import MapScanItem
    scan_item = MapScanItem.objects.filter(map_record=map_obj).first()
    if scan_item:
        image_path = scan_item.image_path
    # 其次尝试map_file字段
    elif map_obj.map_file:
        image_path = map_obj.map_file.path

    if not image_path or not os.path.exists(image_path):
        return Response(
            {"error": "地图图片不存在"},
            status=status.HTTP_400_BAD_REQUEST
        )

    # 压缩图片
    image_base64 = compress_image_for_ai(image_path)
    if not image_base64:
        return Response(
            {"error": "图片处理失败"},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )

    # 构建简介信息（包含更丰富的元数据）
    description = f"""地图名称：{map_obj.title}
{map_obj.description or ''}

历史时期：{map_obj.historical_period.name if map_obj.historical_period else '未知'}
地图类型：{map_obj.map_type.name if map_obj.map_type else '未知'}
地理区域：{map_obj.coverage_area or '未知'}
制图者：{map_obj.cartographer.name if map_obj.cartographer else '未知'}
比例尺：{map_obj.scale or '未知'}
关键词：{map_obj.keywords or '未知'}"""

    # 调用AI API
    answer, error = call_ai_api(image_base64, description, question, history)

    if error:
        return Response(
            {"error": error},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )

    return Response({
        "answer": answer,
        "question": question
    })


@api_view(['GET'])
@permission_classes([AllowAny])
@csrf_exempt
def ai_chat_intro(request, map_id):
    """
    获取AI讲解员的欢迎介绍

    GET /api/maps/{map_id}/ai-chat/intro/
    """
    from map_api.models import HistoricalMap

    try:
        map_obj = HistoricalMap.objects.get(id=map_id)
    except HistoricalMap.DoesNotExist:
        return Response(
            {"error": "地图不存在"},
            status=status.HTTP_404_NOT_FOUND
        )

    # 生成欢迎语
    period_name = map_obj.historical_period.name if map_obj.historical_period else ''
    type_name = map_obj.map_type.name if map_obj.map_type else ''
    cartographer_name = map_obj.cartographer.name if map_obj.cartographer else ''

    period_str = f'，属于{period_name}' if period_name else ''
    type_str = f'的{type_name}' if type_name else ''
    cartographer_str = f'，由{cartographer_name}绘制' if cartographer_name else ''

    intro = f"""👋 你好！我是"舆图先生"，这张地图的专属讲解员。

**{map_obj.title}**{f'（{map_obj.subtitle}）' if map_obj.subtitle else ''}

这是一张{period_str}{type_str}{cartographer_str}。

一张地图就是一扇穿越时空的窗口。我可以带你从不同角度认识它：

📜 **历史背景** — 它诞生的年代发生了什么？
🎯 **绘制用途** — 为什么要画这张地图？
🔍 **地图细节** — 图上藏着哪些有趣的信息？
🌉 **古今对比** — 和今天相比有什么变化？
💎 **历史价值** — 它为什么值得研究？

你可以直接点击下方的问题，也可以问我任何你想了解的。"""

    return Response({
        "intro": intro
    })
