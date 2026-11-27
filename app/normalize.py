"""中文数字与阿拉伯数字归一化（只用于匹配，不改写识别结果）。

现场说话被转写时，数字经常变成中文写法：

    说「华为 Mate 60」 -> 识别成「华为 mate 六十」
    说「iPhone 15」    -> 识别成「iphone 十五」
    说「27寸显示器」   -> 识别成「二十七寸显示器」

而产品库里写的是阿拉伯数字，直接比字符就匹配不上。这里把中文数字串
统一成阿拉伯数字，让两种写法能对上。

**只在匹配时用**：界面上仍然显示识别原文，避免「我明明说的是十五，
怎么显示 15」这种困惑。

为了不误伤普通词语（如「一起」「一般」），只转换两类片段：

1. 含有单位（十/百/千/万）的数字串，如 十五、六十、一百零五；
2. 连续两个以上的数字字（如 二零二四）——「一起」只有一个数字字，不会动。
"""

from __future__ import annotations

import re
from typing import Optional

_CN_DIGITS = {
    "零": 0,
    "〇": 0,
    "一": 1,
    "二": 2,
    "两": 2,
    "三": 3,
    "四": 4,
    "五": 5,
    "六": 6,
    "七": 7,
    "八": 8,
    "九": 9,
}
_CN_UNITS = {"十": 10, "百": 100, "千": 1000, "万": 10000}
_DIGIT_CHARS = "".join(_CN_DIGITS) + "".join(_CN_UNITS)

#: 连续的中文数字串
_CN_RUN_RE = re.compile(f"[{_DIGIT_CHARS}]+")


def parse_chinese_number(text: str) -> Optional[int]:
    """把「十五」「六十」「一百零五」「两千零二十四」解析成整数。"""
    if not text:
        return None

    total = 0
    section = 0
    number = 0
    has_unit = False

    for char in text:
        if char in _CN_DIGITS:
            number = _CN_DIGITS[char]
        elif char in _CN_UNITS:
            has_unit = True
            unit = _CN_UNITS[char]
            if unit == 10000:
                section = (section + number) * unit
                total += section
                section = 0
                number = 0
            else:
                if number == 0:
                    number = 1  # 「十五」= 1*10+5
                section += number * unit
                number = 0
        else:
            return None

    if not has_unit:
        return None

    return total + section + number


def _convert_run(match: re.Match) -> str:
    run = match.group(0)

    value = parse_chinese_number(run)
    if value is not None:
        return str(value)

    # 没有单位：只有「两位以上的纯数字字」才逐字转换（二零二四 -> 2024）
    if len(run) >= 2 and all(char in _CN_DIGITS for char in run):
        return "".join(str(_CN_DIGITS[char]) for char in run)

    return run


def normalize_numbers(text: str) -> str:
    """把文本里的中文数字串统一成阿拉伯数字。"""
    if not text:
        return text
    return _CN_RUN_RE.sub(_convert_run, text)
