"""游戏化的视觉/听觉小效果：彩带、音效。

都不依赖额外资源文件：彩带是自绘粒子，音效用 numpy 现场合成 PCM 后
交给 Windows 的 ``winsound`` 播放（离线、无第三方库）。
"""

from __future__ import annotations

import math
import random
from typing import List, Tuple

from PySide6.QtCore import QPointF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QWidget

CONFETTI_COLORS = ["#F2B33D", "#FFD069", "#E4572E", "#FF7750", "#6FD3A1", "#F7E8C9"]

_audio_cache: dict[str, bytes] = {}


def animations_enabled() -> bool:
    """Windows 关闭「显示动画」时不再撒彩带。其它平台按开启处理。"""
    try:
        import ctypes

        enabled = ctypes.c_int(1)
        # SPI_GETCLIENTAREAANIMATION = 0x1042
        ctypes.windll.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(enabled), 0)
        return bool(enabled.value)
    except Exception:  # noqa: BLE001 - 读不到设置就当允许动画
        return True


class ConfettiOverlay(QWidget):
    """铺满父控件的彩带层（不拦截鼠标）。"""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WA_NoSystemBackground, True)
        self.hide()
        self._particles: List[dict] = []
        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._tick)

    def burst(self, count: int = 140) -> None:
        parent = self.parentWidget()
        if parent is None or not animations_enabled():
            return
        self.setGeometry(parent.rect())
        width, height = max(1, self.width()), max(1, self.height())
        for _ in range(count):
            self._particles.append(
                {
                    "x": random.uniform(0, width),
                    "y": random.uniform(-height * 0.3, 0),
                    "vx": random.uniform(-90, 90),
                    "vy": random.uniform(180, 460),
                    "size": random.uniform(6, 13),
                    "angle": random.uniform(0, math.tau),
                    "spin": random.uniform(-8, 8),
                    "color": QColor(random.choice(CONFETTI_COLORS)),
                    "life": 0.0,
                }
            )
        self.show()
        self.raise_()
        self._timer.start()

    def clear(self) -> None:
        """立刻收起彩带，用于开始下一轮或清空。"""
        self._particles = []
        self._timer.stop()
        self.hide()

    def _tick(self) -> None:
        height = max(1, self.height())
        alive = []
        for particle in self._particles:
            particle["life"] += 0.016
            particle["vy"] += 420 * 0.016
            particle["x"] += particle["vx"] * 0.016
            particle["y"] += particle["vy"] * 0.016
            particle["angle"] += particle["spin"] * 0.016
            if particle["y"] < height + 40 and particle["life"] < 3.2:
                alive.append(particle)
        self._particles = alive
        if not self._particles:
            self._timer.stop()
            self.hide()
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt 命名
        if not self._particles:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        for particle in self._particles:
            painter.save()
            painter.translate(QPointF(particle["x"], particle["y"]))
            painter.rotate(math.degrees(particle["angle"]))
            painter.setPen(Qt.NoPen)
            color = QColor(particle["color"])
            fade = max(0.0, 1.0 - particle["life"] / 3.2)
            color.setAlphaF(min(1.0, fade))
            painter.setBrush(color)
            size = particle["size"]
            painter.drawRoundedRect(-size / 2, -size / 2, size, size * 0.6, 3, 3)
            painter.restore()
        painter.end()


# ---------------------------------------------------------------------------
# 音效
# ---------------------------------------------------------------------------

_SAMPLE_RATE = 22050


def _note(freq: float, duration: float, volume: float = 0.35) -> List[int]:
    """一个带衰减包络的正弦音。"""
    count = int(_SAMPLE_RATE * duration)
    samples: List[int] = []
    for index in range(count):
        t = index / _SAMPLE_RATE
        envelope = math.exp(-3.2 * t / max(duration, 0.01))
        value = math.sin(2 * math.pi * freq * t) * volume * envelope
        samples.append(int(max(-1.0, min(1.0, value)) * 32767))
    return samples


def _build_wav(samples: List[int]) -> bytes:
    import io
    import wave

    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(_SAMPLE_RATE)
        handle.writeframes(bytes(bytearray(
            b for sample in samples for b in int(sample).to_bytes(2, "little", signed=True)
        )))
    return buffer.getvalue()


def _buzz(duration: float = 0.34, frequency: float = 110.0, volume: float = 0.28) -> List[int]:
    """低音蜂鸣器：未猜中时的一记「嗡——」。"""
    count = int(_SAMPLE_RATE * duration)
    samples: List[int] = []
    for index in range(count):
        t = index / _SAMPLE_RATE
        attack = min(1.0, t * 60.0)
        envelope = attack * math.exp(-4.5 * t / max(duration, 0.01))
        wave = 1.0 if math.sin(2 * math.pi * frequency * t) >= 0 else -1.0
        wave += 0.35 * (1.0 if math.sin(2 * math.pi * frequency * 2.02 * t) >= 0 else -1.0)
        value = wave * volume * envelope * 0.55
        samples.append(int(max(-1.0, min(1.0, value)) * 32767))
    return samples


def _fanfare(kind: str) -> bytes:
    """猜中：上行琶音；差一点：两声轻响；没猜中：低音蜂鸣。"""
    if kind == "hit":
        notes = [(523.25, 0.11), (659.25, 0.11), (783.99, 0.11), (1046.50, 0.30)]
        samples: List[int] = []
        for freq, duration in notes:
            samples.extend(_note(freq, duration))
        return _build_wav(samples)
    if kind == "reveal":
        samples = []
        for freq, duration in [(880.0, 0.06), (1174.66, 0.12)]:
            samples.extend(_note(freq, duration, volume=0.24))
        return _build_wav(samples)
    if kind == "near":
        samples = []
        for freq, duration in [(440.0, 0.10), (554.37, 0.18)]:
            samples.extend(_note(freq, duration, volume=0.28))
        return _build_wav(samples)
    return _build_wav(_buzz())


def play_sound(kind: str) -> None:
    """播放提示音（Windows 用 winsound，其它平台静默跳过）。"""
    try:
        import winsound
    except ImportError:
        return
    try:
        data = _audio_cache.get(kind)
        if data is None:
            data = _fanfare(kind)
            _audio_cache[kind] = data
        winsound.PlaySound(data, winsound.SND_MEMORY | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
    except Exception:  # noqa: BLE001 - 没声卡也不影响主流程
        pass
