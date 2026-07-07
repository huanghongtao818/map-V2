"""
按中国历史朝代顺序修正 HistoricalPeriod 的 order 字段。

用法：
  python manage.py fix_period_ordering          # 预览，不写入
  python manage.py fix_period_ordering --apply   # 实际写入数据库
"""

import re
from django.core.management.base import BaseCommand
from map_api.models import HistoricalPeriod


# 中国历史朝代排序表：关键字 → 排序权重
# 注意顺序：先匹配精确词，再匹配单字，避免"汉口"误匹配"汉"朝等
DYNASTY_ORDER = [
    (re.compile(r'先秦|春秋|戰國|战国'), 10),
    (re.compile(r'秦汉|秦朝|秦'), 20),
    (re.compile(r'前漢|西漢|後漢|東漢|西汉|东汉|汉朝'), 30),
    (re.compile(r'三国'), 40),
    (re.compile(r'兩晉|魏晋|西晋|东晋|南北朝'), 50),
    (re.compile(r'隋唐'), 60),
    (re.compile(r'隋'), 70),
    (re.compile(r'唐|盛唐|晚唐'), 80),
    (re.compile(r'五代|十国'), 90),
    (re.compile(r'宋元|北宋|南宋|宋代'), 100),
    (re.compile(r'辽'), 110),
    (re.compile(r'金'), 120),
    (re.compile(r'元朝|元代'), 130),
    (re.compile(r'明末|明清|明代|明朝|明'), 140),
    (re.compile(r'清末|晚清|清代|清朝|顺治|康熙|雍正|乾隆|嘉庆|道光|咸丰|同治|光绪|宣统|光緒|宣統'), 150),
    (re.compile(r'民國|民国|中华民国|辛亥'), 160),
    (re.compile(r'共和国|新中国|现代|当代'), 170),
    (re.compile(r'近代|汉口|租界'), 180),
]

# 清代皇帝年号子排序
EMPEROR_ORDER = [
    (re.compile(r'顺治'), 1),
    (re.compile(r'康熙'), 2),
    (re.compile(r'雍正'), 3),
    (re.compile(r'乾隆'), 4),
    (re.compile(r'嘉庆'), 5),
    (re.compile(r'道光'), 6),
    (re.compile(r'咸丰'), 7),
    (re.compile(r'同治'), 8),
    (re.compile(r'光绪|光緒'), 9),
    (re.compile(r'宣统|宣統'), 10),
]


def get_sort_key(name: str) -> int:
    """主排序键：朝代权重"""
    for regex, order in DYNASTY_ORDER:
        if regex.search(name):
            return order
    # 尝试提取年份
    m = re.search(r'(\d{2,4})', name)
    if m:
        year = int(m.group(1))
        if 100 <= year <= 2100:
            return 1000 + year
    return 9000  # 无法识别的排最后


def get_sub_key(name: str) -> int:
    """子排序键：朝代内的细排（皇帝年号/年份）"""
    for regex, order in EMPEROR_ORDER:
        if regex.search(name):
            return order
    m = re.search(r'(\d{2,4})', name)
    return int(m.group(1)) if m else 0


class Command(BaseCommand):
    help = '按中国历史朝代顺序修正 HistoricalPeriod 的 order 字段'

    def add_arguments(self, parser):
        parser.add_argument(
            '--apply',
            action='store_true',
            default=False,
            help='实际写入数据库（默认只预览）',
        )

    def handle(self, *args, **options):
        periods = list(HistoricalPeriod.objects.all())
        # 排序
        periods.sort(key=lambda p: (get_sort_key(p.name), get_sub_key(p.name), p.id))

        apply = options['apply']

        # 按朝代分组显示
        current_dynasty = None
        updated = 0

        for idx, period in enumerate(periods):
            sort_key = get_sort_key(period.name)
            dynasty_label = self._dynasty_label(sort_key)

            if dynasty_label != current_dynasty:
                self.stdout.write(f'\n── {dynasty_label} ──')
                current_dynasty = dynasty_label

            new_order = idx + 1
            changed = '  ← 更新' if period.order != new_order else ''

            if period.order != new_order:
                updated += 1
                if apply:
                    period.order = new_order
                    period.save(update_fields=['order'])

            self.stdout.write(f'  [{new_order:3d}] {period.name}{changed}')

        msg = f'\n共 {len(periods)} 条，需更新 {updated} 条'
        if apply:
            msg += ' ✓ 已写入'
        else:
            msg += '（预览模式，加 --apply 写入）'
        self.stdout.write(self.style.SUCCESS(msg))

    def _dynasty_label(self, sort_key: int) -> str:
        if sort_key <= 10:
            return '先秦'
        elif sort_key <= 20:
            return '秦'
        elif sort_key <= 30:
            return '汉'
        elif sort_key <= 40:
            return '三国'
        elif sort_key <= 50:
            return '晋/南北朝'
        elif sort_key <= 60:
            return '隋唐'
        elif sort_key <= 70:
            return '隋'
        elif sort_key <= 80:
            return '唐'
        elif sort_key <= 90:
            return '五代'
        elif sort_key <= 100:
            return '宋'
        elif sort_key <= 110:
            return '辽'
        elif sort_key <= 120:
            return '金'
        elif sort_key <= 130:
            return '元'
        elif sort_key <= 140:
            return '明'
        elif sort_key <= 150:
            return '清'
        elif sort_key <= 160:
            return '民国'
        elif sort_key <= 170:
            return '现代'
        elif sort_key <= 180:
            return '近代'
        elif sort_key <= 2000:
            return '按年份'
        else:
            return '未识别'
