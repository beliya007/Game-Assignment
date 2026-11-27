"""界面设置的轻量持久化（``data/settings.json``）。

只存少量现场偏好，例如上次选中的麦克风，避免每次启动都要重选。
文件不存在或损坏时静默回退为空设置，绝不影响启动。
"""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any, Optional

from .paths import data_dir


class Settings:
    """键值设置，写盘是原子替换。"""

    def __init__(self, path: Optional[Path] = None) -> None:
        self._path = Path(path) if path else data_dir() / "settings.json"
        self._lock = threading.RLock()
        self._data: dict[str, Any] = {}
        self.load()

    def load(self) -> None:
        with self._lock:
            self._data = {}
            try:
                raw = self._path.read_text(encoding="utf-8")
                data = json.loads(raw)
            except (OSError, json.JSONDecodeError, UnicodeDecodeError):
                return
            if isinstance(data, dict):
                self._data = data

    def save(self) -> None:
        with self._lock:
            try:
                self._path.parent.mkdir(parents=True, exist_ok=True)
                tmp = self._path.with_suffix(".json.tmp")
                tmp.write_text(
                    json.dumps(self._data, ensure_ascii=False, indent=2),
                    encoding="utf-8",
                )
                tmp.replace(self._path)
            except OSError:
                pass

    def get(self, key: str, default: Any = None) -> Any:
        with self._lock:
            return self._data.get(key, default)

    def set(self, key: str, value: Any) -> None:
        with self._lock:
            if self._data.get(key) == value:
                return
            if value is None:
                self._data.pop(key, None)
            else:
                self._data[key] = value
            self.save()
