"""操作日志。

记录每次检索命中，便于事后追溯现场用了哪些产品。
日志写入 ``data/usage.log``（文本）与 ``data/usage.jsonl``（结构化）。
"""

from __future__ import annotations

import json
import threading
from datetime import datetime
from typing import Optional

from .paths import log_path, data_dir

_lock = threading.Lock()


def _append_line(text: str) -> None:
    try:
        with _lock:
            path = log_path()
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as fh:
                fh.write(text + "\n")
    except OSError:
        pass


def log_hit(query: str, product: str, score: str = "-",
            alias: Optional[str] = None) -> None:
    """记录一次成功的匹配确认。"""
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    _append_line(f"{stamp}\t识别文本={query}\t产品={product}\t置信度={score}")
    record = {
        "time": stamp,
        "query": query,
        "product": product,
        "score": score,
        "alias": alias,
    }
    try:
        with _lock:
            path = data_dir() / "usage.jsonl"
            with path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(record, ensure_ascii=False) + "\n")
    except OSError:
        pass


def log_event(event: str, detail: str = "") -> None:
    """记录一般事件（导入、删除、启动等）。"""
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    _append_line(f"{stamp}\t{event}" + (f"\t{detail}" if detail else ""))


def log_error(context: str, error: str) -> None:
    """记录异常。"""
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    _append_line(f"{stamp}\t错误\t{context}\t{error}")
