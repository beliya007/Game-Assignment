"""匹配算法自测脚本。

用法：``.venv/bin/python tools/test_matcher.py``
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.library import LibraryItem
from app.matcher import match, score_query

SAMPLE = [
    LibraryItem(name="苹果 iPhone 15 Pro Max", aliases=["苹果手机", "iphone15"]),
    LibraryItem(name="苹果 iPad Air 5", aliases=["苹果平板"]),
    LibraryItem(name="华为 Mate 60 Pro", aliases=["华为手机", "mate60"]),
    LibraryItem(name="小米 14 Ultra", aliases=["小米手机"]),
    LibraryItem(name="三星 Galaxy S24", aliases=["三星手机"]),
    LibraryItem(name="索尼 WH-1000XM5 耳机", aliases=["索尼耳机", "xm5"]),
    LibraryItem(name="戴尔 U2723QE 显示器", aliases=["戴尔显示器"]),
    LibraryItem(name="联想 ThinkPad X1 Carbon", aliases=["thinkpad", "联想笔记本"]),
]

CASES = [
    ("苹果", "苹果 iPhone 15 Pro Max"),
    ("苹裹", "苹果 iPhone 15 Pro Max"),
    ("苹果手几", "苹果 iPhone 15 Pro Max"),
    ("iPhone", "苹果 iPhone 15 Pro Max"),
    ("苹果手机", "苹果 iPhone 15 Pro Max"),
    ("华为", "华为 Mate 60 Pro"),
    ("马特60", "华为 Mate 60 Pro"),
    ("mate 60 pro", "华为 Mate 60 Pro"),
    ("小米", "小米 14 Ultra"),
    ("三星", "三星 Galaxy S24"),
    ("索尼耳机", "索尼 WH-1000XM5 耳机"),
    ("thinkpad", "联想 ThinkPad X1 Carbon"),
    ("显示器", "戴尔 U2723QE 显示器"),
    ("不存在的商品xyz", None),
]

# 这些查询会同时命中多个同品牌产品，属合理并列，
# 只要求 top 属于期望的候选集合内。
TIE_OK = {
    "苹果": {"苹果 iPhone 15 Pro Max", "苹果 iPad Air 5"},
    "苹裹": {"苹果 iPhone 15 Pro Max", "苹果 iPad Air 5"},
}


def main() -> int:
    print("=" * 72)
    print("单对打分")
    print("=" * 72)
    for query, name in [("苹果", "苹果 iPhone 15 Pro Max"), ("苹裹", "苹果 iPhone 15 Pro Max")]:
        score, method = score_query(query, name)
        print(f"  {query!r:22} vs {name!r:28} -> {score:5.1f}  ({method})")

    print()
    print("=" * 72)
    print("库内检索")
    print("=" * 72)
    failures = 0
    for query, expected in CASES:
        results = match(query, SAMPLE, limit=3)
        top = results[0] if results else None
        got = top.item.name if top else None
        ok = (got == expected)
        if query in TIE_OK:
            ok = got in TIE_OK[query]
        if expected is None:
            ok = top is None or top.score < 60
        if not ok:
            failures += 1
        mark = "OK " if ok else "FAIL"
        if top:
            detail = f"top={got!r} score={top.score:.1f} method={top.method}"
            if len(results) > 1:
                detail += f" | 次选={results[1].item.name!r} {results[1].score:.1f}"
        else:
            detail = "无候选"
        print(f"  [{mark}] {query!r:20} 期望={expected!r}")
        print(f"         {detail}")

    print()
    print("=" * 72)
    print(f"合计 {len(CASES)} 项，失败 {failures} 项")
    print("=" * 72)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
