"""热词短词提取 + 同音纠错测试。

用法：``python tools/test_hotword.py``
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.hotwords import correct_with_hotwords  # noqa: E402
from app.library import ProductLibrary, short_tokens  # noqa: E402

# 短词提取：产品名 -> 期望包含的热词
TOKEN_CASES = [
    ("苹果 iPhone 15 Pro Max", ["苹果", "iPhone 15", "Pro Max"]),
    ("华为 Mate 60 Pro", ["华为", "Mate 60"]),
    ("戴尔 U2723QE 显示器", ["戴尔", "U2723QE"]),
    ("小米 14 Ultra", ["小米", "14 Ultra"]),
    ("机械键盘 87键", ["机械键盘", "87键"]),
    ("27寸 2K 显示器", ["27寸", "2K"]),
    ("索尼 WH-1000XM5 耳机", ["索尼", "WH-1000XM5"]),
    ("联想 ThinkPad X1 Carbon", ["联想", "ThinkPad X1"]),
]

HOTWORDS = ["苹果", "苹果手机", "华为 Mate 60", "戴尔显示器", "小米 14"]

# 同音纠错：(输入文本, 期望包含, 说明)
CORRECTION_CASES = [
    ("苹裹", "苹果", "同音错字"),
    ("苹裹手机", "苹果手机", "同音 + 多字"),
    ("华威 Mate 60", "华为", "近音品牌"),
    ("戴尔显示器怎么样", "戴尔显示器", "已经正确，不应改动"),
    ("今天天气不错", None, "无关文本不应被纠错"),
    ("把苹裹15拿来", "苹果", "句中纠错"),
]


def main() -> int:
    failures: list[str] = []

    print("=" * 64)
    print("1. 短词提取")
    print("=" * 64)
    for name, expect in TOKEN_CASES:
        got = short_tokens(name)
        print(f"  {name!r}\n    -> {got}")
        for item in expect:
            if item not in got:
                failures.append(f"短词：{name} 缺少 {item!r}（实际 {got}）")

    print()
    print("=" * 64)
    print("2. 库热词集合")
    print("=" * 64)
    import tempfile

    library = ProductLibrary(Path(tempfile.mkdtemp()) / "library.json")
    library.add("苹果 iPhone 15 Pro Max", ["苹果手机"])
    library.add("华为 Mate 60 Pro", ["华为手机"])
    words = library.hotwords()
    print(f"  共 {len(words)} 个：{words}")
    for word in ("苹果", "iPhone 15", "华为", "Mate 60"):
        if word not in words:
            failures.append(f"热词集合缺少 {word!r}")

    print()
    print("=" * 64)
    print("3. 同音纠错")
    print("=" * 64)
    for text, expect, note in CORRECTION_CASES:
        got = correct_with_hotwords(text, HOTWORDS)
        if expect is None:
            ok = got == text
        else:
            ok = expect in got
        mark = "OK  " if ok else "FAIL"
        print(f"  [{mark}] {text!r} -> {got!r}   （{note}）")
        if not ok:
            failures.append(f"纠错：{text!r} 期望含 {expect!r}，实际 {got!r}")

    print()
    print("=" * 64)
    if failures:
        for item in failures:
            print("FAIL:", item)
        print(f"共 {len(failures)} 项失败")
    else:
        print("全部通过")
    print("=" * 64)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
