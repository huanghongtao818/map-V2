"""
AI讲解员API
为地图详情页提供AI问答功能（支持SSE流式输出）
"""
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework import status
from django.views.decorators.csrf import csrf_exempt
from django.http import StreamingHttpResponse, JsonResponse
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

【📖 多页地图册的特殊规则】
有些地图是多页地图册（如《湖北舆地图》共33页），用户可能询问某一页的内容。
- 你当前看到的图片就是用户正在询问的那一页，请直接基于这张图片讲解该页内容
- 不要说"我只能看到封面"——如果你看到了内页地图，那就是用户想让你讲解的页面
- 如果简介中标注了"正在展示第X页"，说明用户已经切换到该页，图片就是该页内容
- 如果用户问的是另一页的内容但你当前图片不是那一页，请告诉用户可以切换到对应页面后再提问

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

# API配置（MiniMax-M3，硬编码默认值避免重启后环境变量丢失导致 401）
API_BASE_URL = os.environ.get('AI_RECOGNITION_API_BASE_URL', 'https://api.minimaxi.com/anthropic')
API_KEY = os.environ.get('AI_RECOGNITION_API_KEY', 'sk-cp-2Ib_j83iMl8UeiDtI59mw_hxvIUUXJIuB8qjfOpPTotKS7JkLdrNJ4Jvt3eJ-m_wIVy9uNerMyQc6P626-piQcPGdTc4ZJfgfxQtEcruIgeT3klPJGGm6jc')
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


def _build_messages(description, user_question, conversation_history=None):
    """构建 Anthropic Messages API 的 messages 数组"""
    # 根据是否包含页面上下文，调整提示语
    is_page_context = '正在展示第' in description and '页' in description

    if is_page_context:
        context_intro = """这是当前展示页面的地图图片和相关信息。
你当前看到的图片就是用户正在询问的那个页面，请直接基于这张图片讲解该页内容。不要说"我只能看到封面"——图片就是用户选中的页面。"""
    else:
        context_intro = """这是一张历史地图的简介："""

    # 构建上下文信息
    context = f"""{context_intro}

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

    return messages, context


def call_ai_api(image_base64, description, user_question, conversation_history=None):
    """调用AI API进行对话（非流式，保留兼容）"""

    messages, context = _build_messages(description, user_question, conversation_history)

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


def stream_ai_api(image_base64, description, user_question, conversation_history=None):
    """
    流式调用AI API，逐token输出SSE事件。
    生成器，yield SSE格式的字符串，供 StreamingHttpResponse 使用。
    """
    messages, context = _build_messages(description, user_question, conversation_history)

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
        "system": SYSTEM_PROMPT,
        "stream": True
    }

    url = f"{API_BASE_URL}/v1/messages"

    try:
        response = requests.post(
            url,
            headers=headers,
            json=payload,
            stream=True,
            timeout=(30, 120)
        )
        response.raise_for_status()

        current_event = None
        for line in response.iter_lines(decode_unicode=True):
            if line is None:
                continue

            if line.startswith('event:'):
                current_event = line[6:].strip()
            elif line.startswith('data:'):
                data_str = line[5:].strip()
                if not data_str:
                    continue

                if current_event == 'content_block_delta':
                    try:
                        data = json.loads(data_str)
                        delta = data.get('delta', {})
                        if delta.get('type') == 'text_delta' and delta.get('text'):
                            text = delta['text']
                            yield f"event: delta\ndata: {json.dumps({'text': text}, ensure_ascii=False)}\n\n"
                    except json.JSONDecodeError:
                        pass

                elif current_event == 'message_stop':
                    yield f"event: done\ndata: {{}}\n\n"
                    return

                elif current_event == 'error':
                    try:
                        data = json.loads(data_str)
                        error_msg = data.get('error', {}).get('message', '未知错误')
                    except (json.JSONDecodeError, AttributeError):
                        error_msg = data_str
                    yield f"event: error\ndata: {json.dumps({'error': error_msg}, ensure_ascii=False)}\n\n"
                    return

        # 如果流正常结束但没有收到 message_stop，仍然发送 done
        yield f"event: done\ndata: {{}}\n\n"

    except requests.exceptions.RequestException as e:
        error_msg = f"AI服务请求失败: {str(e)}"
        print(f"AI流式对话请求失败: {error_msg}")
        yield f"event: error\ndata: {json.dumps({'error': error_msg}, ensure_ascii=False)}\n\n"
    except Exception as e:
        error_msg = f"AI服务内部错误: {str(e)}"
        print(f"AI流式对话异常: {error_msg}")
        yield f"event: error\ndata: {json.dumps({'error': error_msg}, ensure_ascii=False)}\n\n"


def _prepare_chat_context(request_body, map_id):
    """
    共享的上下文准备逻辑（ai_chat 和 ai_chat_stream 共用）
    返回 (image_base64, description, question, history, error_response) 元组。
    如果 error_response 不为 None，调用方应直接返回该错误响应。
    """
    from map_api.models import HistoricalMap, MapImage

    # 获取地图记录
    try:
        map_obj = HistoricalMap.objects.get(id=map_id)
    except HistoricalMap.DoesNotExist:
        return None, None, None, None, JsonResponse({"error": "地图不存在"}, status=404)

    # 获取用户问题
    question = request_body.get('question', '').strip()
    if not question:
        return None, None, None, None, JsonResponse({"error": "请输入问题"}, status=400)

    # 获取对话历史
    history = request_body.get('history', [])

    # 获取页码参数（多图记录支持）
    page_number = request_body.get('page_number')

    # 确定要展示的图片
    image_path = None
    page_context = ''

    if page_number and map_obj.is_multi_image:
        # 指定页面：从 MapImage 获取
        try:
            map_image = MapImage.objects.get(map=map_obj, page_number=page_number)
            if map_image.image:
                image_path = map_image.image.path
            # 构建页面上下文
            total_pages = map_obj.images.count()
            page_type_map = {
                'cover': '封面', 'contents': '目录', 'atlas_page': '舆图页',
                'text_page': '文字页', 'back_cover': '封底',
            }
            page_type_cn = page_type_map.get(map_image.page_type, '') if map_image.page_type else ''
            page_desc = map_image.page_description or ''
            page_kw = map_image.page_keywords or ''

            page_context = f"""
【当前展示页面信息】
正在展示第{page_number}页（共{total_pages}页）
页面类型：{page_type_cn or '未知'}
页面描述：{page_desc or '暂无AI描述'}
页面关键词：{page_kw or '暂无'}
"""
        except MapImage.DoesNotExist:
            pass

    # 未指定页面或页面获取失败，回退到封面
    if not image_path:
        # 使用与 revalidate 相同的取图逻辑
        from map_api.models_scan import MapScanItem
        scan_item = MapScanItem.objects.filter(map_record=map_obj).first()
        if scan_item and scan_item.image_path:
            image_path = scan_item.image_path
        elif map_obj.map_file:
            try:
                image_path = map_obj.map_file.path
            except:
                pass
        else:
            # 多图记录取第1页
            first_image = map_obj.images.order_by('page_number').first()
            if first_image and first_image.image:
                try:
                    image_path = first_image.image.path
                except:
                    pass

    if not image_path or not os.path.exists(image_path):
        return None, None, None, None, JsonResponse({"error": "地图图片不存在"}, status=400)

    # 压缩图片
    image_base64 = compress_image_for_ai(image_path)
    if not image_base64:
        return None, None, None, None, JsonResponse({"error": "图片处理失败"}, status=500)

    # 构建简介信息
    description = f"""地图名称：{map_obj.title}
{map_obj.description or ''}

历史时期：{map_obj.historical_period.name if map_obj.historical_period else '未知'}
地图类型：{map_obj.map_type.name if map_obj.map_type else '未知'}
地理区域：{map_obj.coverage_area or '未知'}
制图者：{map_obj.cartographer.name if map_obj.cartographer else '未知'}
比例尺：{map_obj.scale or '未知'}
关键词：{map_obj.keywords or '未知'}"""

    # 多图记录补充信息
    if map_obj.is_multi_image:
        total_pages = map_obj.images.count()
        description += f"\n\n这是一本多页地图册，共{total_pages}页。"
        # 如果有逐页描述，补充页面列表摘要
        pages_with_desc = map_obj.images.exclude(page_description='').order_by('page_number')
        if pages_with_desc.exists():
            page_summaries = []
            for img in pages_with_desc[:10]:  # 最多10页摘要
                page_summaries.append(f"  第{img.page_number}页：{img.page_description[:60]}")
            description += "\n\n各页内容概览：\n" + '\n'.join(page_summaries)
            if pages_with_desc.count() > 10:
                description += f"\n  ... 还有{pages_with_desc.count() - 10}页有描述"

    # 拼接页面上下文
    if page_context:
        description = page_context + '\n' + description

    return image_base64, description, question, history, None


@api_view(['POST'])
@permission_classes([AllowAny])
@csrf_exempt
def ai_chat(request, map_id):
    """
    AI讲解员对话接口（非流式，保留兼容）

    POST /api/maps/{map_id}/ai-chat/

    Body:
    {
        "question": "这张地图是什么时期的？",
        "page_number": 3,        // 可选，指定讲解第几页（多图记录）
        "history": [...]         // 可选，对话历史
    }
    """
    image_base64, description, question, history, error = _prepare_chat_context(
        request.data, map_id
    )
    if error:
        return error

    # 调用AI API
    answer, err = call_ai_api(image_base64, description, question, history)

    if err:
        return Response(
            {"error": err},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )

    return Response({
        "answer": answer,
        "question": question
    })


@csrf_exempt
def ai_chat_stream(request, map_id):
    """
    AI讲解员对话接口（SSE流式输出，打字机效果）

    POST /api/maps/{map_id}/ai-chat/stream/

    Body: 同 ai_chat
    Response: text/event-stream，逐token推送
    """
    if request.method != 'POST':
        return JsonResponse({'error': 'Method not allowed'}, status=405)

    try:
        body = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({'error': 'Invalid JSON'}, status=400)

    image_base64, description, question, history, error = _prepare_chat_context(body, map_id)
    if error:
        return error

    def event_stream():
        try:
            for chunk in stream_ai_api(image_base64, description, question, history):
                yield chunk
        except Exception as e:
            yield f"event: error\ndata: {json.dumps({'error': str(e)}, ensure_ascii=False)}\n\n"

    response = StreamingHttpResponse(event_stream(), content_type='text/event-stream')
    response['Cache-Control'] = 'no-cache'
    response['X-Accel-Buffering'] = 'no'
    return response


@api_view(['GET'])
@permission_classes([AllowAny])
@csrf_exempt
def ai_chat_intro(request, map_id):
    """
    获取AI讲解员的欢迎介绍

    GET /api/maps/{map_id}/ai-chat/intro/
    """
    from map_api.models import HistoricalMap, MapImage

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

    # 多图记录额外信息
    multi_image_section = ''
    quick_pages = []
    if map_obj.is_multi_image:
        total_pages = map_obj.images.count()
        multi_image_section = f"\n\n📖 这是一本多页地图册，共**{total_pages}页**。你可以选择任意一页让我为你详细讲解！"

        # 找出有描述的舆图页作为快捷入口
        atlas_pages = map_obj.images.filter(
            page_type='atlas_page'
        ).exclude(page_description='')[:5]
        for img in atlas_pages:
            desc_preview = img.page_description[:20] + ('...' if len(img.page_description) > 20 else '')
            quick_pages.append({
                'page_number': img.page_number,
                'label': f'🗺️ 第{img.page_number}页：{desc_preview}',
            })

    intro = f"""👋 你好！我是"舆图先生"，这张地图的专属讲解员。

**{map_obj.title}**{f'（{map_obj.subtitle}）' if map_obj.subtitle else ''}

这是一张{period_str}{type_str}{cartographer_str}。{multi_image_section}

一张地图就是一扇穿越时空的窗口。我可以带你从不同角度认识它：

📜 **历史背景** — 它诞生的年代发生了什么？
🎯 **绘制用途** — 为什么要画这张地图？
🔍 **地图细节** — 图上藏着哪些有趣的信息？
🌉 **古今对比** — 和今天相比有什么变化？
💎 **历史价值** — 它为什么值得研究？

你可以直接点击下方的问题，也可以问我任何你想了解的。"""

    return Response({
        "intro": intro,
        "is_multi_image": map_obj.is_multi_image,
        "total_pages": map_obj.images.count() if map_obj.is_multi_image else 1,
        "quick_pages": quick_pages,
    })
