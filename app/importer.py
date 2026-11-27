"""txt 导入 / 导出。

导入格式约定：**一行一个产品名**（零歧义）。

导入时做以下清理：
    - 去掉 UTF-8 BOM
    - 去掉行首尾空白
    - 跳过空行
    - 跳过以 ``#`` 开头的注释行
    - 去掉行内残留的制表符等分隔符残留（整行作为一个产品名）

编码方面，内网现场的 txt 常由 Excel 导出，可能是 GBK/GB18030，
因此按 utf-8 -> utf-8-sig -> gb18030 -> latin-1 的顺序依次尝试。
"""

from __future__ import annotations

from pathlib import Path
from typing import List, Optional, Tuple

ENCODINGS = ("utf-8-sig", "utf-8", "gb18030", "gbk", "big5", "latin-1")


def read_text_auto(path: Path) -> str:
    """按候选编码依次尝试解码，全部失败则用 utf-8 忽略错误解码。"""
    data = Path(path).read_bytes()
    for enc in ENCODINGS:
        try:
            return data.decode(enc)
        except (UnicodeDecodeError, LookupError):
            continue
    return data.decode("utf-8", errors="ignore")


def parse_lines(text: str) -> List[str]:
    """从文本中提取产品名列表（一行一个）。"""
    names: List[str] = []
    for raw_line in text.splitlines():
        line = raw_line.strip().lstrip("\ufeff").strip()
        if not line:
            continue
        if line.startswith("#"):
            continue
        # 一行一个产品名，不做分列拆分；仅清理首尾空白与常见噪声字符
        line = line.strip(" \t\r\n")
        if not line:
            continue
        names.append(line)
    return names


def read_names(path: Path) -> List[str]:
    """读取 txt 文件并返回产品名列表（保留文件内顺序与重复）。"""
    return parse_lines(read_text_auto(Path(path)))


def write_names(path: Path, names: List[str]) -> None:
    """导出为 txt，一行一个产品名，UTF-8 编码。"""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    body = "\n".join(n.strip() for n in names if n and n.strip())
    p.write_text(body + ("\n" if body else ""), encoding="utf-8")


def preview_import(names: List[str], existing: Optional[set] = None) -> Tuple[List[str], List[str]]:
    """预演导入结果，返回 (待新增列表, 重复列表)。

    重复判定兼顾库中已有的产品名和文件内部的重复行。
    """
    existing = existing or set()
    seen = set(existing)
    fresh: List[str] = []
    duplicated: List[str] = []
    for name in names:
        key = name.strip()
        if not key:
            continue
        if key in seen:
            duplicated.append(key)
            continue
        seen.add(key)
        fresh.append(key)
    return fresh, duplicated
