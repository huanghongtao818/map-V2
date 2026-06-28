#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
批量地图导入工具
用于处理1-110个地图的Word文档，自动解析并生成JSON数据和码表
"""

import json
import sys
import os
from pathlib import Path

# 添加项目路径
sys.path.append(str(Path(__file__).parent / 'backend'))

from map_api.batch_processor import BatchMapProcessor


def main():
    """主函数"""
    processor = BatchMapProcessor()

    print("=" * 60)
    print("历史地图批量导入工具")
    print("=" * 60)
    print()

    # 获取用户输入
    print("请选择输入方式:")
    print("1. 直接粘贴Word文档内容")
    print("2. 从文件读取")
    print("3. 使用示例数据测试")

    choice = input("请输入选择 (1/2/3): ").strip()

    if choice == '1':
        # 直接粘贴内容
        print("\n请粘贴Word文档内容 (输入完成后按两次回车):")
        lines = []
        while True:
            try:
                line = input()
                if line == '' and len(lines) > 0 and lines[-1] == '':
                    break
                lines.append(line)
            except EOFError:
                break

        word_content = '\n'.join(lines[:-1])  # 移除最后的空行

    elif choice == '2':
        # 从文件读取
        filename = input("请输入文件路径: ").strip()
        try:
            with open(filename, 'r', encoding='utf-8') as f:
                word_content = f.read()
            print(f"成功读取文件: {filename}")
        except Exception as e:
            print(f"读取文件失败: {e}")
            return

    elif choice == '3':
        # 使用示例数据
        print("使用示例数据进行测试...")
        word_content = get_sample_data()

    else:
        print("无效选择")
        return

    if not word_content.strip():
        print("错误: 没有输入内容")
        return

    print(f"\n开始处理文档内容 (共{len(word_content)}字符)...")

    # 处理文档
    try:
        maps_data = processor.process_word_document(word_content)
        print(f"成功处理 {len(maps_data)} 个地图")

        # 打印处理摘要
        processor.print_summary()

        # 生成码表
        code_tables = processor.generate_code_tables()
        print(f"\n生成了 {len(code_tables)} 个码表")

        # 保存结果
        timestamp = __import__('datetime').datetime.now().strftime('%Y%m%d_%H%M%S')

        # 保存地图数据
        maps_filename = f'processed_maps_{timestamp}.json'
        processor.export_to_json(maps_filename)
        print(f"地图数据已保存到: {maps_filename}")

        # 保存码表
        code_tables_filename = f'generated_code_tables_{timestamp}.json'
        with open(code_tables_filename, 'w', encoding='utf-8') as f:
            json.dump(code_tables, f, ensure_ascii=False, indent=2)
        print(f"码表数据已保存到: {code_tables_filename}")

        # 保存简化的地图数据（用于导入）
        simplified_maps_filename = f'maps_for_import_{timestamp}.json'
        simplified_maps = []
        for map_data in maps_data:
            # 移除不需要导入的字段
            simplified_map = {k: v for k, v in map_data.items()
                            if k not in ['raw_text', 'source_number']}
            simplified_maps.append(simplified_map)

        with open(simplified_maps_filename, 'w', encoding='utf-8') as f:
            json.dump(simplified_maps, f, ensure_ascii=False, indent=2)
        print(f"导入用地图数据已保存到: {simplified_maps_filename}")

        print("\n" + "=" * 60)
        print("处理完成!")
        print("=" * 60)
        print(f"生成的文件:")
        print(f"1. {maps_filename} - 完整的地图数据")
        print(f"2. {code_tables_filename} - 生成的码表")
        print(f"3. {simplified_maps_filename} - 用于导入的简化数据")
        print()
        print("下一步:")
        print("1. 检查生成的JSON文件是否正确")
        print("2. 如需修改，可编辑JSON文件")
        print("3. 使用Django命令导入数据:")
        print(f"   python manage.py import_maps --json_file {simplified_maps_filename}")

    except Exception as e:
        print(f"处理过程中出错: {e}")
        import traceback
        traceback.print_exc()


def get_sample_data():
    """获取示例数据"""
    return """1. 大清万年一统地理全图
清代康熙年间绘制的全国地图，展现了清朝鼎盛时期的疆域版图。
年代：1708年
制图者：黄宗羲
类型：行政区划图
区域：全国、京城、各省
比例尺：1:3000000
相关事件：康熙帝统一台湾，平定准噶尔

2. 北京城图
详细描绘明清时期北京城的城市布局，包括皇宫、街道、重要建筑等。
年代：1630年
制图者：徐霞客
类型：城市图
区域：北京、京城
比例尺：1:50000
相关事件：明代北京城市建设和完善

3. 长江水系图
描绘长江流域的水系分布，包括干流、支流、湖泊等。
年代：1820年
制图者：郦道元
类型：水系图
区域：长江流域
比例尺：1:1000000

4. 西北舆图
新疆甘肃地区地理图，展现清代西北地区的地理状况。
年代：1845年
制图者：林则徐
类型：舆图
区域：新疆、甘肃、西北
比例尺：1:800000

5. 江南水利图
江南地区水利工程分布图，包括运河、堤坝、水闸等设施。
年代：1590年
制图者：潘季驯
类型：专题地图
区域：江南、江苏、浙江
比例尺：1:200000"""


if __name__ == "__main__":
    main()