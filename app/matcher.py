"""模糊匹配算法。

现场说话存在大量同音错字（如「苹裹」实为「苹果」）、口语简称
（如「苹果手机」指 iPhone）、语序颠倒等问题，因此对每个候选名称
同时计算多种相似度并取最大值。

综合分数::

    score = max(
        token_set_ratio(query, name),      # 适合含空格/型号的长名
        WRatio(query, name),               # 加权比，处理词序颠倒
        ratio(pinyin(query), pinyin(name)),# 拼音比，解决同音错字
        partial_ratio(query, name),        # 局部比，"苹果" 命中 "苹果15Pro"
    )

同音容错只在纯中文片段上启用：对含英文/数字的名称，拼音串与原文
形态差异大，反而会引入噪声，故按字符类型分段处理。
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple

from rapidfuzz import fuzz
from pypinyin import lazy_pinyin, Style

from .library import LibraryItem
from .normalize import normalize_numbers

# 中文连续片段（含中文标点）
_CJK_RE = re.compile(r"[\u4e00-\u9fff]+")

#: 按「中文段 / 字母段 / 数字段」切词，用于 token 级比较。
#: 这样「苹果15pro」会切成 苹果 + 15 + pro，能和「苹果 iPhone 15 Pro」的
#: 苹果、15、pro 对上，而不是把整串当成一个词去比。
_TOKEN_RE = re.compile(r"[\u4e00-\u9fff]+|[a-z]+|[0-9]+")


def _tokenize(text: str) -> str:
    return " ".join(_TOKEN_RE.findall(text.lower()))

# 置信度分级阈值
HIGH_THRESHOLD = 88.0
LOW_THRESHOLD = 60.0
# 低于此分视为未找到
MIN_THRESHOLD = LOW_THRESHOLD

# 参与匹配的最少字符数，避免单字"是/的"之类误命中
MIN_QUERY_LEN = 2


@dataclass
class MatchResult:
    """一条匹配结果。"""

    item: LibraryItem
    score: float
    matched_on: str  # 命中的是产品名还是哪个别名
    method: str      # 命中的相似度算法名
    specificity: float = 0.0  # 匹配具体度，用于同分时的排序

    @property
    def is_hit(self) -> bool:
        return self.score >= HIGH_THRESHOLD

    @property
    def matched_label(self) -> str:
        if self.matched_on == self.item.name:
            return self.item.name
        return f"{self.item.name}（别名：{self.matched_on}）"


def pinyin_of(text: str) -> str:
    """生成拼音串。仅保留中文片段的拼音，英文数字原样保留。"""
    parts: List[str] = []
    last_end = 0
    for match in _CJK_RE.finditer(text):
        segment = text[last_end:match.start()]
        if segment.strip():
            parts.append(segment.strip().lower())
        cjk = match.group()
        parts.append("".join(lazy_pinyin(cjk, style=Style.NORMAL)))
        last_end = match.end()
    tail = text[last_end:].strip()
    if tail:
        parts.append(tail.lower())
    return " ".join(p for p in parts if p)


def _score_pair(query: str, name: str) -> Tuple[float, str]:
    """计算 query 与 name 的最佳相似度，返回 (分数, 算法名)。"""
    if not query or not name:
        return 0.0, "none"

    q_low, n_low = query.lower(), name.lower()
    if q_low == n_low:
        return 100.0, "exact"

    candidates: List[Tuple[float, str]] = [
        (float(fuzz.token_set_ratio(q_low, n_low)), "token_set"),
        (float(fuzz.WRatio(q_low, n_low)), "wratio"),
        (float(fuzz.partial_ratio(q_low, n_low)), "partial"),
        (float(fuzz.ratio(q_low, n_low)), "ratio"),
    ]

    # 数字归一化：ASR 常把 "60" 写成 "六十"、"15" 写成 "十五"，
    # 库里却是阿拉伯数字，统一后再比一次。
    q_num, n_num = normalize_numbers(q_low), normalize_numbers(n_low)
    if q_num != q_low or n_num != n_low:
        candidates.append((float(fuzz.ratio(q_num, n_num)), "number"))
        candidates.append((float(fuzz.token_set_ratio(q_num, n_num)), "number_token"))

    # 中英混排切词："苹果15" vs "苹果 iPhone 15" 这类，切词后才能对上
    q_tok, n_tok = _tokenize(q_num), _tokenize(n_num)
    if q_tok and n_tok and (q_tok != q_low or n_tok != n_low):
        candidates.append((float(fuzz.token_set_ratio(q_tok, n_tok)), "token_class"))
        candidates.append((float(fuzz.WRatio(q_tok, n_tok)), "token_class_w"))

    # 拼音比：同音错字的主力手段
    q_py, n_py = pinyin_of(query), pinyin_of(name)
    if q_py and n_py and q_py != n_low and n_py != q_low:
        candidates.append((float(fuzz.ratio(q_py, n_py)), "pinyin"))

    # 拼音 token 比：处理 "苹果15" vs "15苹果" 这类中英混排语序
    if q_py and n_py:
        candidates.append(
            (float(fuzz.token_set_ratio(q_py, n_py)), "pinyin_token")
        )

    return max(candidates, key=lambda x: x[0])


def _specificity(query: str, name: str) -> float:
    """匹配具体度：查询内容占名称的比例。

    当多个产品得分相同（如"苹果"同时命中"苹果 iPhone"和"苹果 iPad"）时，
    用它区分——名称越贴合查询内容，越可能是用户所指。
    """
    q = query.strip()
    n = name.strip()
    if not q or not n:
        return 0.0
    # 查询被名称完整包含时，具体度 = 查询长度 / 名称长度
    if q in n:
        return len(q) / len(n)
    # 否则用长度接近度近似
    return min(len(q), len(n)) / max(len(q), len(n))


def score_query(query: str, name: str) -> Tuple[float, str]:
    """对外暴露的单对打分接口。"""
    return _score_pair(query.strip(), name.strip())


def match(query: str, items: Sequence[LibraryItem], limit: int = 20,
          low_threshold: float = LOW_THRESHOLD,
          high_threshold: float = HIGH_THRESHOLD) -> List[MatchResult]:
    """在库中检索与 query 最匹配的产品。

    对每条记录的产品名和全部别名分别打分，取该记录的最高分。
    返回按分数降序排列的结果，只保留达到 low_threshold 的项。
    """
    query = (query or "").strip()
    if not query:
        return []
    if len(query) < MIN_QUERY_LEN:
        return []

    results: List[MatchResult] = []
    for item in items:
        best_score, best_method = 0.0, "none"
        best_on = item.name
        best_spec = 0.0
        for candidate in item.match_names:
            score, method = _score_pair(query, candidate)
            if score > best_score:
                best_score, best_method, best_on = score, method, candidate
                best_spec = _specificity(query, candidate)
        if best_score >= low_threshold:
            results.append(
                MatchResult(
                    item=item,
                    score=round(best_score, 1),
                    matched_on=best_on,
                    method=best_method,
                    specificity=round(best_spec, 4),
                )
            )

    # 排序：分数降序 -> 具体度降序（同名产品靠后者区分）-> 名称短者优先
    results.sort(key=lambda r: (-r.score, -r.specificity, len(r.item.name)))
    return results[:limit]


def best_match(query: str, items: Sequence[LibraryItem],
               high_threshold: float = HIGH_THRESHOLD) -> Optional[MatchResult]:
    """取最佳候选；分数达到 high_threshold 时视为确定命中。"""
    results = match(query, items, limit=1, high_threshold=high_threshold)
    return results[0] if results else None
