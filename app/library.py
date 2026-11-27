"""产品库数据模型与持久化。

库中每条记录包含：
    name    产品名（必填）
    aliases 别名列表（口语称呼、同音写法等，用于提升匹配命中率）

数据以 JSON 落盘在 ``data/library.json``，格式：

.. code-block:: json

    {
      "version": 1,
      "items": [
        {"name": "苹果 iPhone 15", "aliases": ["苹果手机"], "source": "import", "updated_at": "2026-11-25 10:00:00"}
      ]
    }
"""

from __future__ import annotations

import json
import re
import threading
from dataclasses import dataclass, field, asdict
from datetime import datetime
from pathlib import Path
from typing import Iterable, Iterator, List, Optional

from .paths import library_path


@dataclass
class LibraryItem:
    """一条产品记录。"""

    name: str
    aliases: List[str] = field(default_factory=list)
    source: str = "manual"  # manual | import
    updated_at: str = ""

    def __post_init__(self) -> None:
        self.name = (self.name or "").strip()
        self.aliases = normalize_aliases(self.aliases)
        if not self.updated_at:
            self.updated_at = now_str()

    @property
    def match_names(self) -> List[str]:
        """参与模糊匹配的所有名称：产品名 + 别名。"""
        return [self.name] + list(self.aliases)

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "LibraryItem":
        aliases = data.get("aliases") or []
        if isinstance(aliases, str):
            aliases = split_aliases(aliases)
        return cls(
            name=data.get("name", ""),
            aliases=list(aliases),
            source=data.get("source", "manual"),
            updated_at=data.get("updated_at", ""),
        )


def now_str() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def split_aliases(text: str) -> List[str]:
    """按中英文逗号、顿号、分号、换行切分别名。"""
    if not text:
        return []
    raw = text.replace("\r", "\n").replace("\n", ",")
    for ch in ("，", "、", ";", "；", "|", "/"):
        raw = raw.replace(ch, ",")
    return normalize_aliases(raw.split(","))


def normalize_aliases(aliases: Iterable[str]) -> List[str]:
    """去空白、去空值、去重（保序）。"""
    seen = set()
    out: List[str] = []
    for alias in aliases:
        a = (alias or "").strip()
        if not a or a in seen:
            continue
        seen.add(a)
        out.append(a)
    return out


# 常见连接词，用于从产品名中切出品牌/型号核心部分
_CONNECTORS = (
    "系列", "版", "代", "款", "型", "新品", "全新", "正品", "行货",
    "官方", "旗舰", "增强", "至尊", "豪华", "标准",
)

# 描述性后缀，通常不是现场会念的部分
_NOISE_SUFFIX = ("耳机", "显示器", "手机", "平板", "笔记本", "电脑", "音箱", "摄像头")


def short_tokens(name: str) -> List[str]:
    """从产品名中提取适合做热词的短词。

    关键点：**品牌词与型号词要成组保留**。现场口语说的是
    "iPhone 15"、"Mate 60"，若拆成 "iPhone" + "15" 就失去了意义。

    做法：把名称拆成若干「词元」，然后生成**逐级增长的前缀组合**：

        "苹果 iPhone 15 Pro Max"
          -> 词元: 苹果 | iPhone 15 | Pro Max
          -> 组合: 苹果 / iPhone 15 / Pro Max / iPhone 15 Pro Max

    这样无论现场念到哪个长度，都有一个长度相近的热词可以匹配上，
    而 FunASR 的文本级纠错恰恰要求热词长度与说出的内容接近。

    长度限制 2~12 个字符：太短（如"苹果"）容易误纠错，
    太长的则失去了热词的意义。
    """
    name = (name or "").strip()
    if not name:
        return []

    out: List[str] = []
    seen = set()

    def _add(token: str) -> None:
        token = token.strip(" \t·,，、-_")
        if not token:
            return
        if not (2 <= len(token) <= 12):
            return
        if token in seen:
            return
        seen.add(token)
        out.append(token)

    # 去掉描述性后缀（"iPhone 15 手机" -> "iPhone 15"）
    cleaned = name
    for noise in _NOISE_SUFFIX:
        if cleaned.endswith(noise) and len(cleaned) > len(noise):
            cleaned = cleaned[: -len(noise)]
            break
    # 去掉连接词后缀（"华为Mate60系列" -> "华为Mate60"）
    for conn in _CONNECTORS:
        if cleaned.endswith(conn) and len(cleaned) > len(conn):
            cleaned = cleaned[: -len(conn)]
            break

    # 按分隔符切分（保留词内的连字符，如 "WH-1000XM5"）
    parts = [p for p in re.split(r"[\s_/·,，、]+", cleaned) if p]

    # 合并连续的拉丁/数字片段："iPhone" + "15" -> "iPhone 15"
    merged: List[str] = []
    buffer: List[str] = []
    for part in parts:
        if _is_latin_or_num(part):
            buffer.append(part)
            continue
        if buffer:
            merged.append(" ".join(buffer))
            buffer = []
        merged.append(part)
    if buffer:
        merged.append(" ".join(buffer))

    # 拉丁片段可能很长（"iPhone 15 Pro Max"），拆成词元后按长度递增
    # 逐段展开，保证 "iPhone 15"、"Pro Max" 这类口语长度都能作为热词。
    tokens: List[str] = []
    for part in merged:
        if _is_latin_or_num(part) and " " in part:
            words = part.split(" ")
            # 头部累加：iPhone / iPhone 15 / iPhone 15 Pro / iPhone 15 Pro Max
            acc: List[str] = []
            for w in words:
                acc.append(w)
                tokens.append(" ".join(acc))
            # 尾部累加：Pro / Pro Max（不与头部累加重复）
            for k in range(len(words) - 1, 0, -1):
                tokens.append(" ".join(words[k:]))
        else:
            tokens.append(part)

    # 逐个词元
    for token in tokens:
        _add(token)

    # 相邻词元的前缀组合（由短到长），覆盖不同口语长度。
    # 只组合**不同来源**的词元，避免 "Mate Mate 60" 这类重复词。
    for i in range(len(tokens)):
        for j in range(i + 2, len(tokens) + 1):
            combo = " ".join(tokens[i:j])
            if len(combo) > 12:
                continue
            words = combo.split(" ")
            if len(words) != len(set(words)):
                continue  # 含重复词，跳过
            _add(combo)

    # 中文品牌词（"苹果 iPhone 15" 里的"苹果"）
    for match in re.finditer(r"[\u4e00-\u9fff]{2,6}", name):
        token = match.group()
        for conn in _CONNECTORS:
            if token.endswith(conn) and len(token) > len(conn):
                token = token[: -len(conn)]
                break
        _add(token)

    return out


def _is_latin_or_num(text: str) -> bool:
    """判断片段是否由拉丁字母/数字组成（可能含空格与连字符）。"""
    stripped = text.replace(" ", "").replace("-", "")
    if not stripped:
        return False
    return all(ch.isascii() and (ch.isalnum() or ch in ".-_") for ch in stripped)


class ProductLibrary:
    """线程安全的内存库 + JSON 持久化。

    识别线程与界面线程都会访问，故加锁保护。
    """

    def __init__(self, path: Optional[Path] = None) -> None:
        self._path = Path(path) if path else library_path()
        self._lock = threading.RLock()
        self._items: List[LibraryItem] = []
        self._name_index: dict = {}
        self.load()

    # ---------- 持久化 ----------

    def load(self) -> None:
        """从磁盘加载库文件；文件不存在或损坏时回退为空库。"""
        with self._lock:
            self._items = []
            self._name_index = {}
            if not self._path.exists():
                return
            try:
                raw = json.loads(self._path.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError, UnicodeDecodeError):
                # 库文件损坏时不让程序崩溃，重命名为 .bad 便于排查
                try:
                    self._path.rename(self._path.with_suffix(".json.bad"))
                except OSError:
                    pass
                return
            for entry in raw.get("items", []) or []:
                item = LibraryItem.from_dict(entry)
                if item.name:
                    self._append(item)

    def save(self) -> None:
        """写回磁盘（原子替换，避免中断导致文件损坏）。"""
        with self._lock:
            payload = {
                "version": 1,
                "items": [item.to_dict() for item in self._items],
            }
            tmp = self._path.with_suffix(".json.tmp")
            self._path.parent.mkdir(parents=True, exist_ok=True)
            tmp.write_text(
                json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            tmp.replace(self._path)

    # ---------- 内部 ----------

    def _append(self, item: LibraryItem) -> None:
        self._items.append(item)
        self._name_index.setdefault(item.name, []).append(item)

    def _reindex(self) -> None:
        self._name_index = {}
        for item in self._items:
            self._name_index.setdefault(item.name, []).append(item)

    # ---------- 查询 ----------

    def __len__(self) -> int:
        with self._lock:
            return len(self._items)

    def __iter__(self) -> Iterator[LibraryItem]:
        with self._lock:
            return iter(list(self._items))

    def items(self) -> List[LibraryItem]:
        with self._lock:
            return list(self._items)

    def names(self) -> List[str]:
        with self._lock:
            return [item.name for item in self._items]

    def has_name(self, name: str) -> bool:
        with self._lock:
            return name.strip() in self._name_index

    # ---------- 修改 ----------

    def add(self, name: str, aliases: Optional[Iterable[str]] = None,
            source: str = "manual", allow_duplicate: bool = False) -> bool:
        """新增一条记录，返回是否真正写入。

        同名默认视为重复直接跳过，避免 txt 重复导入产生冗余条目。
        """
        name = (name or "").strip()
        if not name:
            return False
        with self._lock:
            if not allow_duplicate and name in self._name_index:
                return False
            item = LibraryItem(name=name, aliases=list(aliases or []), source=source)
            self._append(item)
            self.save()
            return True

    def add_many(self, names: Iterable[str], source: str = "import") -> tuple:
        """批量新增，跳过重名。返回 (新增数, 跳过重复数)。"""
        added = 0
        skipped = 0
        with self._lock:
            for name in names:
                name = (name or "").strip()
                if not name:
                    continue
                if name in self._name_index:
                    skipped += 1
                    continue
                self._append(LibraryItem(name=name, aliases=[], source=source))
                added += 1
            if added:
                self.save()
        return added, skipped

    def update(self, old_name: str, name: str,
               aliases: Optional[Iterable[str]] = None) -> bool:
        """修改某条记录的产品名与别名。"""
        name = (name or "").strip()
        if not name:
            return False
        with self._lock:
            items = self._name_index.get(old_name)
            if not items:
                return False
            target = items[0]
            target.name = name
            target.aliases = normalize_aliases(aliases or [])
            target.updated_at = now_str()
            if name != old_name:
                self._items = [
                    target if item is target else item for item in self._items
                ]
                self._reindex()
            self.save()
            return True

    def remove(self, name: str) -> bool:
        """按产品名删除（同名多条时全部删除）。"""
        with self._lock:
            before = len(self._items)
            self._items = [item for item in self._items if item.name != name]
            removed = len(self._items) != before
            if removed:
                self._reindex()
                self.save()
            return removed

    def clear(self) -> None:
        with self._lock:
            self._items = []
            self._name_index = {}
            self.save()

    def hotwords(self) -> List[str]:
        """导出用于 ASR 热词增强的名称集合。

        除完整名称外，额外产出**短词**（品牌名、型号核心词）。
        原因：FunASR 的文本级热词纠错是把「识别文本中的一个窗口」
        与「热词整体」比相似度，热词太长就永远匹配不上。
        现场口语通常只说品牌或短型号，短词才是纠错真正能生效的部分。
        """
        with self._lock:
            words: List[str] = []
            seen = set()
            for item in self._items:
                for name in item.match_names:
                    if name not in seen:
                        seen.add(name)
                        words.append(name)
                    for short in short_tokens(name):
                        if short not in seen:
                            seen.add(short)
                            words.append(short)
            return words
