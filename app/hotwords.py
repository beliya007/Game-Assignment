"""文本级热词同音纠错。

为什么需要它
------------
ONNX 版 Paraformer 没有热词编码器，无法在声学层面把库内产品名注入模型
（PyTorch 版才支持 ``hotwords`` / ``SeacoParaformer``）。现场说话仍会
把「苹果」识别成「苹裹」这类同音错字。

于是在**识别文本**上补一次纠错：找出与库内热词拼音几乎一致、但写法
不同的片段，替换成库里的正确写法。效果上等价于「热词让识别偏向库里
的词」，代价只有几毫秒，且完全离线。

::

    识别文本： 苹裹15出了吗
    库内热词： 苹果 iPhone 15
    纠错结果： 苹果15出了吗
"""

from __future__ import annotations

import re
from typing import Dict, List, Sequence, Tuple

from rapidfuzz import fuzz

from .matcher import pinyin_of

#: 参与纠错的热词长度范围（太短容易误纠，太长基本说不出口）
MIN_HOTWORD_LEN = 2
MAX_HOTWORD_LEN = 12

#: 拼音相似度阈值。同音字拼音完全相同（1.0），近音约 0.85~0.95，
#: 0.86 足以覆盖平翘舌、前后鼻音这类现场常见混淆而不误伤其它产品。
DEFAULT_THRESHOLD = 0.86

#: 热词太多时只取前若干个，保证单次纠错耗时可控
MAX_HOTWORDS = 4000

_CJK_RE = re.compile(r"[\u4e00-\u9fff]")


class HotwordIndex:
    """按「词长 + 拼音」索引的热词表。"""

    def __init__(self, hotwords: Sequence[str]) -> None:
        self._by_length: Dict[int, List[Tuple[str, str]]] = {}
        seen = set()
        for raw in hotwords:
            word = (raw or "").strip()
            if not (MIN_HOTWORD_LEN <= len(word) <= MAX_HOTWORD_LEN):
                continue
            if word in seen:
                continue
            # 只对含中文的热词做同音纠错：英文/型号靠字符相似度匹配，
            # 拼音化没有意义。
            if not _CJK_RE.search(word):
                continue
            py = pinyin_of(word)
            if not py:
                continue
            seen.add(word)
            self._by_length.setdefault(len(word), []).append((word, py))
            if len(seen) >= MAX_HOTWORDS:
                break
        self._lengths = sorted(self._by_length)

    def __bool__(self) -> bool:
        return bool(self._lengths)

    @property
    def lengths(self) -> List[int]:
        return list(self._lengths)

    def candidates(self, length: int) -> List[Tuple[str, str]]:
        return self._by_length.get(length, [])


def correct_with_hotwords(
    text: str,
    hotwords: Sequence[str],
    threshold: float = DEFAULT_THRESHOLD,
) -> str:
    """把 ``text`` 中与热词同音但写法不同的片段替换成热词写法。

    只做**等长替换**：窗口长度与热词长度一致，替换后文本长度不变，
    因此不会破坏其它位置的下标，也不会把一句短话改成长句。
    """
    if not text or not hotwords:
        return text

    index = HotwordIndex(hotwords)
    if not index:
        return text

    found: List[Tuple[float, int, int, str]] = []
    size = len(text)
    for length in index.lengths:
        table = index.candidates(length)
        if not table:
            continue
        for start in range(0, size - length + 1):
            window = text[start : start + length]
            if window.isspace() or not _CJK_RE.search(window):
                continue
            py = pinyin_of(window)
            if not py:
                continue
            best_word, best_score = "", 0.0
            for word, word_py in table:
                if word == window:
                    best_word, best_score = "", 0.0
                    break  # 已经是正确写法，跳过整个窗口
                score = fuzz.ratio(py, word_py) / 100.0
                if score > best_score:
                    best_word, best_score = word, score
            if best_word and best_score >= threshold:
                found.append((best_score, start, start + length, best_word))

    if not found:
        return text

    # 先替换相似度最高、长度最长的片段，冲突（重叠）的片段直接跳过。
    found.sort(key=lambda item: (-item[0], -(item[2] - item[1])))
    chars = list(text)
    occupied = [False] * size
    for _score, start, end, word in found:
        if any(occupied[i] for i in range(start, end)):
            continue
        for i in range(start, end):
            occupied[i] = True
        chars[start:end] = list(word)
    return "".join(chars)
