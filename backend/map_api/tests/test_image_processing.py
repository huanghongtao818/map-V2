"""
图片预处理和AI识别测试脚本
用于验证大文件、多格式、切片地图的处理能力
"""
import os
import sys
import django

# 设置Django环境
sys.path.insert(0, 'E:/map-V2/backend')
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'historical_map.settings')
django.setup()

from map_api.services.image_processor import ImagePreprocessor, TiffConverter
from map_api.services.ai_analyzer_v2 import MapAIAnalyzerV2


def test_image_analysis():
    """测试图片分析"""
    print("=" * 60)
    print("图片预处理测试")
    print("=" * 60)

    # 测试图片路径（使用实际存在的图片）
    test_images = [
        r"E:\map-V2\backend\media\maps\磨山图\map.jpg",  # 常规图片
        # r"E:\map-V2\1—78胡存璐\某文件夹\large_map.tif",  # 大图TIFF
        # r"E:\map-V2\1—78胡存璐\某文件夹\tile_01.jpg",  # 切片地图
    ]

    preprocessor = ImagePreprocessor(test_images[0])
    result = preprocessor.analyze()

    print(f"\n分析结果:")
    if 'error' in result:
        print(f"  错误: {result['error']}")
    else:
        print(f"  文件大小: {result.get('file_size_mb')} MB")
        print(f"  图片尺寸: {result.get('dimensions')}")
        print(f"  格式: {result.get('format')}")
        print(f"  是否切片: {result.get('is_tiled')}")
        print(f"  处理策略: {result.get('strategy')}")
        print(f"  地图类型: {result.get('image_type')}")


def test_preprocess_for_ai():
    """测试AI预处理"""
    print("\n" + "=" * 60)
    print("AI预处理测试")
    print("=" * 60)

    test_image = r"E:\map-V2\backend\media\maps\磨山图\map.jpg"

    preprocessor = ImagePreprocessor(test_image)
    result = preprocessor.prepare_for_ai()

    print(f"\n预处理结果:")
    if 'error' in result:
        print(f"  错误: {result['error']}")
    else:
        print(f"  处理后路径: {result.get('processed_path')}")
        print(f"  切片数量: {len(result.get('tiles', [])) if result.get('tiles') else 0}")
        print(f"  元数据: {result.get('metadata')}")


def test_ai_recognition():
    """测试AI识别"""
    print("\n" + "=" * 60)
    print("AI识别测试")
    print("=" * 60)

    test_image = r"E:\map-V2\backend\media\maps\磨山图\map.jpg"

    analyzer = MapAIAnalyzerV2()

    print(f"\n识别图片: {test_image}")
    print("正在调用AI API...")

    result, confidence, error = analyzer.analyze_map_image(test_image)

    if error:
        print(f"  错误: {error}")
    else:
        print(f"\n识别结果 (置信度: {confidence:.2%}):")
        print(f"  标题: {result.get('title')}")
        print(f"  时期: {result.get('historical_period')}")
        print(f"  区域: {result.get('geographic_regions')}")
        print(f"  类型: {result.get('map_type')}")
        print(f"  制图者: {result.get('cartographer')}")
        print(f"  比例尺: {result.get('scale')}")
        print(f"  简介: {result.get('description', '')[:100]}...")
        print(f"  关键词: {result.get('keywords')}")

        if '_preprocessing' in result:
            print(f"  预处理信息: {result['_preprocessing']}")


def test_tiff_conversion():
    """测试TIFF转换"""
    print("\n" + "=" * 60)
    print("TIFF转换测试")
    print("=" * 60)

    # 如果有TIFF文件，取消注释测试
    # tiff_path = r"E:\map-V2\test.tif"
    # result = TiffConverter.convert_to_jpeg(tiff_path)
    # print(f"转换结果: {result}")

    print("  (跳过 - 需要提供TIFF测试文件)")


def test_batch_processing():
    """测试批量处理"""
    print("\n" + "=" * 60)
    print("批量处理测试")
    print("=" * 60)

    analyzer = MapAIAnalyzerV2()

    # 获取测试图片列表
    test_dir = r"E:\map-V2\backend\media\maps"
    images = []
    for root, dirs, files in os.walk(test_dir):
        for f in files:
            if f.lower().endswith(('.jpg', '.jpeg', '.png')):
                images.append(os.path.join(root, f))
                if len(images) >= 3:  # 限制测试数量
                    break
        if len(images) >= 3:
            break

    if not images:
        print("  没有找到测试图片")
        return

    print(f"  找到 {len(images)} 张图片")

    def progress_callback(current, total, result):
        status = "✓" if result['success'] else "✗"
        print(f"  [{current}/{total}] {status} {result['path']}")
        if result.get('confidence'):
            print(f"      置信度: {result['confidence']:.2%}")

    results = analyzer.batch_analyze(images, callback=progress_callback)

    success_count = sum(1 for r in results if r['success'])
    print(f"\n  批量处理完成: {success_count}/{len(results)} 成功")


def main():
    """主测试函数"""
    print("\n")
    print("╔══════════════════════════════════════════════════════════╗")
    print("║       地图AI识别系统 - 图片处理测试套件                  ║")
    print("╚══════════════════════════════════════════════════════════╝")

    try:
        # 1. 图片分析测试
        test_image_analysis()

        # 2. AI预处理测试
        test_preprocess_for_ai()

        # 3. AI识别测试
        test_ai_recognition()

        # 4. TIFF转换测试
        test_tiff_conversion()

        # 5. 批量处理测试
        test_batch_processing()

    except Exception as e:
        print(f"\n测试出错: {e}")
        import traceback
        traceback.print_exc()

    print("\n" + "=" * 60)
    print("测试完成")
    print("=" * 60 + "\n")


if __name__ == '__main__':
    main()
