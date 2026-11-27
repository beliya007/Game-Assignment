"""猜奖游戏的自绘控件。

Qt 样式表做不了彩灯和奖票：抢答键的跑马灯、音量灯泡、匹配度灯条、
判定板、以及带撕线的奖品票都需要直接画。这里集中放这些控件，
页面代码只负责摆位置、喂数据。

所有尺寸都相对控件大小，投影 / 全屏时不会糊成一团。
"""

from __future__ import annotations

import math
from typing import Optional

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import (
    QColor,
    QFontMetrics,
    QPainter,
    QPainterPath,
    QPalette,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PySide6.QtWidgets import (
    QAbstractButton,
    QComboBox,
    QFrame,
    QLabel,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .theme import (
    AMBER_DARK,
    CORAL,
    CORAL_BRIGHT,
    CORAL_DARK,
    INK,
    INK_FAINT,
    INK_MUTED,
    MARIGOLD,
    MARIGOLD_BRIGHT,
    MARIGOLD_DIM,
    MINT,
    MINT_DARK,
    PAPER,
    PAPER_DIM,
    PAPER_EDGE,
    SAGE,
    STAGE,
    STAGE_DEEP,
    display_font,
    font,
    readout_font,
)


def _q(color: str, alpha: int = 255) -> QColor:
    value = QColor(color)
    value.setAlpha(alpha)
    return value


# ---------------------------------------------------------------------------
# 舞台背景
# ---------------------------------------------------------------------------


class StagePage(QWidget):
    """深青舞台 + 顶部暖光 + 半调网点，缓存在 QPixmap 里。"""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._bg: Optional[QPixmap] = None
        self.setAttribute(Qt.WA_OpaquePaintEvent, True)

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt 命名
        self._bg = None
        super().resizeEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt 命名
        if self._bg is None:
            self._bg = self._render_background()
        painter = QPainter(self)
        painter.drawPixmap(0, 0, self._bg)
        painter.end()

    def _render_background(self) -> QPixmap:
        width = max(1, self.width())
        height = max(1, self.height())
        ratio = self.devicePixelRatioF()
        pixmap = QPixmap(int(width * ratio), int(height * ratio))
        pixmap.setDevicePixelRatio(ratio)

        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.Antialiasing, True)
        area = QRectF(0, 0, width, height)
        painter.fillRect(area, QColor(STAGE))

        # 顶部偏右的暖色舞台光
        glow = QRadialGradient(QPointF(width * 0.72, -height * 0.05), max(width, height) * 0.9)
        glow.setColorAt(0.0, _q(MARIGOLD, 34))
        glow.setColorAt(0.38, _q(MARIGOLD, 12))
        glow.setColorAt(1.0, _q(MARIGOLD, 0))
        painter.fillRect(area, glow)

        # 半调网点
        painter.setPen(Qt.NoPen)
        painter.setBrush(_q(PAPER, 12))
        step = 28.0
        row = 0
        y = 0.0
        while y < height + step:
            offset = step / 2 if row % 2 else 0.0
            x = offset
            while x < width + step:
                painter.drawEllipse(QPointF(x, y), 1.15, 1.15)
                x += step
            y += step
            row += 1

        # 暗角
        vignette = QRadialGradient(
            QPointF(width / 2, height * 0.42), max(width, height) * 0.86
        )
        vignette.setColorAt(0.0, _q(STAGE_DEEP, 0))
        vignette.setColorAt(0.68, _q(STAGE_DEEP, 0))
        vignette.setColorAt(1.0, _q(STAGE_DEEP, 145))
        painter.fillRect(area, vignette)

        painter.end()
        return pixmap


# ---------------------------------------------------------------------------
# 品牌标记 / 指示灯
# ---------------------------------------------------------------------------


class BrandMark(QWidget):
    """顶栏用的小星星，金色，带一点光。"""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setFixedSize(24, 24)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt 命名
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        center = QPointF(self.width() / 2, self.height() / 2)
        radius = min(self.width(), self.height()) * 0.44

        glow = QRadialGradient(center, radius * 1.5)
        glow.setColorAt(0.0, _q(MARIGOLD, 70))
        glow.setColorAt(1.0, _q(MARIGOLD, 0))
        painter.setPen(Qt.NoPen)
        painter.setBrush(glow)
        painter.drawEllipse(center, radius * 1.5, radius * 1.5)

        path = QPainterPath()
        for index in range(10):
            angle = -math.pi / 2 + index * math.pi / 5
            r = radius if index % 2 == 0 else radius * 0.44
            point = QPointF(
                center.x() + math.cos(angle) * r,
                center.y() + math.sin(angle) * r,
            )
            if index == 0:
                path.moveTo(point)
            else:
                path.lineTo(point)
        path.closeSubpath()
        painter.setBrush(QColor(MARIGOLD))
        painter.setPen(QPen(_q(PAPER, 180), 1.0))
        painter.drawPath(path)
        painter.end()


# ---------------------------------------------------------------------------
# 抢答键
# ---------------------------------------------------------------------------


class TalkKey(QAbstractButton):
    """现场用的珊瑚色抢答键，外圈是一排跑马灯。

    待机时珊瑚色圆顶、外圈暗灯；按下后亮起金色跑马灯并向外发光；
    识别中压暗、转小圈。键帽上的字直接说明当前状态。
    """

    STATE_IDLE = "idle"
    STATE_RECORDING = "recording"
    STATE_BUSY = "busy"

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMinimumSize(176, 176)
        self.setMaximumSize(330, 330)
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Preferred)
        self.setToolTip("开始 / 停止收音（快捷键：空格）")
        self.setAccessibleName("抢答键")
        self._state = self.STATE_IDLE
        self._phase = 0.0
        self._hover = False

    def sizeHint(self) -> QSize:  # noqa: N802 - Qt 命名
        return QSize(236, 236)

    def state(self) -> str:
        return self._state

    def set_state(self, state: str) -> None:
        if state not in (self.STATE_IDLE, self.STATE_RECORDING, self.STATE_BUSY):
            state = self.STATE_IDLE
        if state == self._state:
            return
        self._state = state
        if state == self.STATE_RECORDING:
            self.setAccessibleName("停止收音")
            self.setToolTip("停止收音，马上揭晓（快捷键：空格）")
        elif state == self.STATE_BUSY:
            self.setAccessibleName("正在识别")
            self.setToolTip("正在识别刚才说的话")
        else:
            self.setAccessibleName("开始收音")
            self.setToolTip("开始收音（快捷键：空格）")
        self.update()

    def set_phase(self, phase: float) -> None:
        self._phase = phase
        if self._state == self.STATE_RECORDING:
            self.update()

    def enterEvent(self, event) -> None:  # noqa: N802 - Qt 命名
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802 - Qt 命名
        self._hover = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt 命名
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)

        side = min(self.width(), self.height())
        cx = self.width() / 2
        cy = self.height() / 2
        outer = side / 2
        bezel = outer * 0.86

        enabled = self.isEnabled()
        recording = self._state == self.STATE_RECORDING and enabled
        busy = self._state == self.STATE_BUSY or not enabled

        # 录音时向外发光
        if recording:
            pulse = 0.5 + 0.5 * math.sin(self._phase)
            halo = QRadialGradient(QPointF(cx, cy), outer)
            halo.setColorAt(0.54, _q(MARIGOLD_BRIGHT, 0))
            halo.setColorAt(0.72, _q(MARIGOLD_BRIGHT, int(28 + pulse * 38)))
            halo.setColorAt(0.9, _q(MARIGOLD, int(36 + pulse * 42)))
            halo.setColorAt(1.0, _q(MARIGOLD, 0))
            painter.setPen(Qt.NoPen)
            painter.setBrush(halo)
            painter.drawEllipse(QPointF(cx, cy), outer, outer)

        # 键座
        painter.setPen(Qt.NoPen)
        painter.setBrush(_q("#000000", 90))
        painter.drawEllipse(
            QRectF(cx - bezel, cy - bezel + 5, bezel * 2, bezel * 2)
        )
        base = QRadialGradient(QPointF(cx, cy - bezel * 0.45), bezel * 1.4)
        base.setColorAt(0.0, QColor("#1B3B34"))
        base.setColorAt(0.62, QColor("#0E2A26"))
        base.setColorAt(1.0, QColor("#061715"))
        painter.setBrush(base)
        painter.setPen(QPen(QColor("#2A4A41"), 1.0))
        painter.drawEllipse(QPointF(cx, cy), bezel, bezel)

        # 跑马灯
        bulb_count = 16
        bulb_radius = max(2.8, side * 0.019)
        bulb_ring = bezel - max(5.0, side * 0.033)
        for index in range(bulb_count):
            angle = index * math.tau / bulb_count - math.pi / 2
            bx = cx + math.cos(angle) * bulb_ring
            by = cy + math.sin(angle) * bulb_ring
            painter.save()
            painter.translate(bx, by)
            if recording:
                wave = 0.5 + 0.5 * math.sin(self._phase * 2.0 + index * 0.9)
                glow = QRadialGradient(QPointF(0, 0), bulb_radius * 2.6)
                glow.setColorAt(0.0, _q(MARIGOLD_BRIGHT, int(80 + wave * 110)))
                glow.setColorAt(1.0, _q(MARIGOLD_BRIGHT, 0))
                painter.setPen(Qt.NoPen)
                painter.setBrush(glow)
                painter.drawEllipse(QPointF(0, 0), bulb_radius * 2.6, bulb_radius * 2.6)
                painter.setBrush(_q(MARIGOLD_BRIGHT, int(150 + wave * 105)))
            elif busy:
                painter.setBrush(QColor("#3A2A20"))
            else:
                painter.setBrush(QColor("#B07A2A") if index % 4 == 0 else QColor("#6B4226"))
            painter.setPen(QPen(_q("#2A120B", 180), 0.8))
            painter.drawEllipse(QPointF(0, 0), bulb_radius, bulb_radius)
            painter.setPen(Qt.NoPen)
            painter.setBrush(_q("#FFFFFF", 55 if not recording else 90))
            painter.drawEllipse(QPointF(-bulb_radius * 0.25, -bulb_radius * 0.3), bulb_radius * 0.28, bulb_radius * 0.28)
            painter.restore()

        # 圆顶
        face_radius = bulb_ring - bulb_radius - max(5.0, side * 0.024)
        if recording:
            top, middle, bottom = "#FF9164", "#F05A30", "#BE3920"
            rim = _q("#FFE7C6", 220)
            ink = _q(PAPER, 255)
        elif busy:
            top, middle, bottom = "#4B3128", "#35241D", "#241815"
            rim = _q("#6B4A3A", 190)
            ink = _q(PAPER_DIM, 210)
        else:
            top, middle, bottom = "#FF8058", "#E4572E", "#B3311B"
            rim = _q("#FFE7C6", 210)
            ink = _q(PAPER, 255)

        face_rect = QRectF(cx - face_radius, cy - face_radius, face_radius * 2, face_radius * 2)
        face = QRadialGradient(QPointF(cx, cy - face_radius * 0.48), face_radius * 1.55)
        face.setColorAt(0.0, QColor(top))
        face.setColorAt(0.6, QColor(middle))
        face.setColorAt(1.0, QColor(bottom))
        painter.setBrush(face)
        painter.setPen(QPen(rim, 1.6))
        painter.drawEllipse(face_rect)

        shade = QRadialGradient(QPointF(cx, cy + face_radius * 0.85), face_radius * 1.15)
        shade.setColorAt(0.0, _q("#3A1006", 55))
        shade.setColorAt(1.0, _q("#3A1006", 0))
        painter.setPen(Qt.NoPen)
        painter.setBrush(shade)
        painter.drawEllipse(face_rect)

        if self._hover and not busy and not self.isDown():
            painter.setBrush(_q("#FFFFFF", 18))
            painter.drawEllipse(face_rect)
        if self.isDown():
            painter.setBrush(_q("#240A05", 35))
            painter.drawEllipse(face_rect)

        if busy:
            self._paint_spinner(painter, cx, cy - face_radius * 0.22, face_radius, ink)
            label = "识别中" if enabled else "未就绪"
            label_color = ink
        else:
            self._paint_mic(painter, cx, cy - face_radius * 0.22, face_radius, ink, middle)
            label = "正在听" if recording else "开始猜"
            label_color = ink

        painter.setFont(font(None, max(14, int(face_radius * 0.21)), 800))
        painter.setPen(QColor(label_color))
        painter.drawText(
            QRectF(cx - face_radius, cy + face_radius * 0.36, face_radius * 2, face_radius * 0.30),
            Qt.AlignHCenter | Qt.AlignTop,
            label,
        )

        if self.hasFocus():
            painter.setBrush(Qt.NoBrush)
            painter.setPen(QPen(_q(PAPER, 210), 2.0))
            painter.drawEllipse(QPointF(cx, cy), outer - 3, outer - 3)

        painter.end()

    # -- 图标 --

    def _paint_mic(
        self,
        painter: QPainter,
        cx: float,
        cy: float,
        face: float,
        ink: QColor,
        face_mid: str,
    ) -> None:
        width = face * 0.30
        height = face * 0.46
        capsule = QRectF(cx - width / 2, cy - height / 2, width, height)

        pen = QPen(ink, max(1.6, face * 0.024), Qt.SolidLine, Qt.RoundCap)
        painter.setBrush(Qt.NoBrush)
        painter.setPen(pen)
        arc_rect = QRectF(cx - width * 0.95, cy - height * 0.12, width * 1.9, height * 1.0)
        path = QPainterPath()
        path.arcMoveTo(arc_rect, 190)
        path.arcTo(arc_rect, 190, 160)
        painter.drawPath(path)
        stem_y = arc_rect.center().y() + arc_rect.height() / 2
        painter.drawLine(QPointF(cx, stem_y), QPointF(cx, stem_y + face * 0.075))
        painter.drawLine(
            QPointF(cx - width * 0.55, stem_y + face * 0.075),
            QPointF(cx + width * 0.55, stem_y + face * 0.075),
        )

        painter.setPen(Qt.NoPen)
        painter.setBrush(ink)
        painter.drawRoundedRect(capsule, width / 2, width / 2)
        painter.setPen(QPen(_q(face_mid, 190), 1.2))
        for offset in (-0.18, 0.0, 0.18):
            y = capsule.center().y() + height * offset
            painter.drawLine(
                QPointF(capsule.left() + width * 0.24, y),
                QPointF(capsule.right() - width * 0.24, y),
            )

    def _paint_spinner(
        self, painter: QPainter, cx: float, cy: float, face: float, ink: QColor
    ) -> None:
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(ink, max(2.0, face * 0.028), Qt.SolidLine, Qt.RoundCap))
        radius = face * 0.19
        rect = QRectF(cx - radius, cy - radius, radius * 2, radius * 2)
        start = int((math.degrees(self._phase) * 16) % (360 * 16))
        painter.drawArc(rect, start, 110 * 16)


# ---------------------------------------------------------------------------
# 音量灯泡
# ---------------------------------------------------------------------------


class LevelMeter(QWidget):
    """一排圆灯泡：说话时从左到右亮起。"""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setMinimumHeight(30)
        self.setMaximumHeight(34)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setToolTip("音量：说话时亮到中间偏右，灯全红说明太大声")
        self.setAccessibleName("麦克风音量")
        self._value = 0
        self._peak = 0

    def setValue(self, value: int) -> None:  # noqa: N802 - 与 QProgressBar 同名，便于替换
        value = max(0, min(100, int(value)))
        if value == 0:
            self._peak = 0
        else:
            self._peak = max(value, int(round(self._peak * 0.965)) - 2)
        self._value = value
        self.update()

    def value(self) -> int:
        return self._value

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt 命名
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        width = self.width()
        height = self.height()
        count = 18
        diameter = min(10.0, max(6.0, width / (count * 1.9)))
        left = diameter / 2
        right = max(left, width - diameter / 2)
        step = (right - left) / max(1, count - 1)
        cy = height / 2

        painter.setPen(Qt.NoPen)
        for index in range(count):
            ratio = (index + 1) / count * 100
            lit = ratio <= self._value
            x = left + step * index
            if lit:
                color = CORAL if ratio > 84 else MARIGOLD
                glow = QRadialGradient(QPointF(x, cy), diameter * 1.9)
                glow.setColorAt(0.0, _q(color, 110))
                glow.setColorAt(1.0, _q(color, 0))
                painter.setBrush(glow)
                painter.drawEllipse(QPointF(x, cy), diameter * 1.9, diameter * 1.9)
                painter.setBrush(QColor(color))
            else:
                painter.setBrush(QColor("#2D5750"))
            painter.setPen(QPen(_q("#071A19", 200), 1.0))
            painter.drawEllipse(QPointF(x, cy), diameter / 2, diameter / 2)
            painter.setPen(Qt.NoPen)
            painter.setBrush(_q("#FFFFFF", 75 if lit else 28))
            painter.drawEllipse(
                QPointF(x - diameter * 0.12, cy - diameter * 0.14),
                diameter * 0.13,
                diameter * 0.13,
            )
        painter.end()


# ---------------------------------------------------------------------------
# 匹配度灯条
# ---------------------------------------------------------------------------


class MatchGauge(QWidget):
    """一条分三段的灯条：没中 / 差一点 / 猜中。

    比细刻度盘更像游戏计分器；60 / 88 两条阈值直接由灯色分区表达。
    """

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setFixedHeight(84)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setToolTip("匹配度：60 分以上列为候选，88 分以上判定猜中")
        self.setAccessibleName("匹配度灯条")
        self._score: Optional[float] = None

    def setScore(self, score: Optional[float]) -> None:  # noqa: N802 - 仪表命名
        self._score = None if score is None else max(0.0, min(100.0, float(score)))
        self.update()

    def score(self) -> Optional[float]:
        return self._score

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt 命名
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        width = self.width()
        left = 18.0
        right = width - 18.0
        span = max(1.0, right - left)

        def x_of(value: float) -> float:
            return left + span * (value / 100.0)

        painter.setFont(font(None, 11, 500))
        painter.setPen(QColor(SAGE))
        painter.drawText(QPointF(left, 14), "匹配度")

        if self._score is None:
            value_text = "—"
            value_color = QColor(SAGE)
        else:
            value_text = f"{self._score:.1f}"
            if self._score >= 88:
                value_color = QColor(MINT)
            elif self._score >= 60:
                value_color = QColor(MARIGOLD)
            else:
                value_color = QColor(CORAL_BRIGHT)
        painter.setFont(readout_font(34, 700))
        painter.setPen(value_color)
        metrics = QFontMetrics(painter.font())
        text_width = metrics.horizontalAdvance(value_text)
        painter.drawText(QPointF(right - text_width, 30), value_text)

        count = 24
        bulb_y = 48.0
        step = span / (count - 1)
        radius = 4.6
        if self._score is None:
            fill = None
        elif self._score >= 88:
            fill = MINT
        elif self._score >= 60:
            fill = MARIGOLD
        else:
            fill = CORAL
        for index in range(count):
            ratio = index / (count - 1) * 100
            lit = self._score is not None and ratio <= self._score + 0.6
            x = left + step * index
            if lit:
                color = MARIGOLD if ratio < 88 and self._score >= 88 else fill
                glow = QRadialGradient(QPointF(x, bulb_y), radius * 2.3)
                glow.setColorAt(0.0, _q(color, 105))
                glow.setColorAt(1.0, _q(color, 0))
                painter.setBrush(glow)
                painter.setPen(Qt.NoPen)
                painter.drawEllipse(QPointF(x, bulb_y), radius * 2.3, radius * 2.3)
                painter.setBrush(QColor(color))
            else:
                painter.setBrush(QColor("#2D5750"))
            painter.setPen(QPen(_q("#071A19", 200), 1.0))
            painter.drawEllipse(QPointF(x, bulb_y), radius, radius)
            painter.setPen(Qt.NoPen)
            painter.setBrush(_q("#FFFFFF", 70 if lit else 40))
            painter.drawEllipse(
                QPointF(x - 1.0, bulb_y - 1.2), radius * 0.24, radius * 0.24
            )

        # 当前分数指针
        if self._score is not None:
            x = x_of(self._score)
            painter.setPen(QPen(_q(PAPER, 170), 1.4))
            painter.drawLine(QPointF(x, 37), QPointF(x, bulb_y - radius - 3))
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(PAPER))
            pointer = QPainterPath()
            pointer.moveTo(x, 32)
            pointer.lineTo(x - 4.0, 39)
            pointer.lineTo(x + 4.0, 39)
            pointer.closeSubpath()
            painter.drawPath(pointer)

        # 三段标签
        painter.setFont(font(None, 9, 600))
        painter.setPen(_q(SAGE, 220))
        painter.drawText(
            QRectF(x_of(0), 62, x_of(60) - x_of(0), 16),
            Qt.AlignHCenter | Qt.AlignTop,
            "没中",
        )
        painter.setPen(_q(MARIGOLD, 235))
        painter.drawText(
            QRectF(x_of(60), 62, x_of(88) - x_of(60), 16),
            Qt.AlignHCenter | Qt.AlignTop,
            "差一点",
        )
        painter.setPen(_q(MINT, 235))
        painter.drawText(
            QRectF(x_of(88), 62, x_of(100) - x_of(88), 16),
            Qt.AlignHCenter | Qt.AlignTop,
            "猜中",
        )
        painter.end()


# ---------------------------------------------------------------------------
# 判定板
# ---------------------------------------------------------------------------


class ElidedLabel(QLabel):
    """按可用宽度省略，绝不把判定板撑破。"""

    def __init__(self, text: str = "", parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._full = text
        super().setText(text)
        self.setToolTip(text)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.setMinimumWidth(0)

    def setText(self, text: str) -> None:  # noqa: N802 - Qt 命名
        self._full = text or ""
        self.setToolTip(self._full)
        self._refresh()

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt 命名
        super().resizeEvent(event)
        self._refresh()

    def _refresh(self) -> None:
        width = self.contentsRect().width()
        if width <= 8:
            super().setText(self._full)
            return
        elided = self.fontMetrics().elidedText(self._full, Qt.ElideRight, width)
        super().setText(elided)


STATE_ACCENT = {
    "idle": (INK, False),
    "hit": (MINT_DARK, True),
    "near": (AMBER_DARK, True),
    "miss": (CORAL_DARK, True),
    "error": (CORAL_DARK, True),
    "busy": (INK_MUTED, True),
}

STATE_BULB = {
    "idle": MARIGOLD_DIM,
    "hit": MINT,
    "near": MARIGOLD,
    "miss": CORAL,
    "error": CORAL,
    "busy": MARIGOLD_DIM,
}

STAMP_TEXT = {
    "idle": "待猜",
    "hit": "猜中",
    "near": "差一点",
    "miss": "没中",
    "error": "重试",
    "busy": "请说",
}

STAMP_COLOR = {
    "idle": INK_MUTED,
    "hit": MINT_DARK,
    "near": AMBER_DARK,
    "miss": CORAL_DARK,
    "error": CORAL_DARK,
    "busy": INK_MUTED,
}


class VerdictPlate(QFrame):
    """奶油色判定板，外圈一圈跑马灯。"""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("verdictPlate")
        self.setMinimumHeight(150)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self.setAccessibleName("判定结果")
        self._state = "idle"

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 30, 24, 22)
        layout.setSpacing(2)
        self._layout = layout

        self.state_label = QLabel("准备好了吗")
        self.state_label.setObjectName("verdictState")
        layout.addWidget(self.state_label)

        self.name_label = ElidedLabel("说出一个奖品名")
        self.name_label.setObjectName("verdictName")
        layout.addWidget(self.name_label)

        self.detail_label = ElidedLabel("奖品池 0 件，按空格开始")
        self.detail_label.setObjectName("verdictDetail")
        layout.addWidget(self.detail_label)

        self.set_content("idle", "准备好了吗", "说出一个奖品名", "奖品池 0 件，按空格开始")

    def set_content(self, state: str, title: str, name: str, detail: str) -> None:
        state = state if state in STATE_ACCENT else "idle"
        self._state = state
        accent, _ = STATE_ACCENT[state]

        self.state_label.setText(title)
        self.name_label.setText(name)
        self.detail_label.setText(detail)
        self.detail_label.setToolTip(detail)

        palette = self.state_label.palette()
        palette.setColor(QPalette.WindowText, QColor(accent))
        self.state_label.setPalette(palette)
        self.update()

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt 命名
        right = 140 if self.width() >= 640 else 24
        margins = self._layout.contentsMargins()
        if margins.right() != right:
            self._layout.setContentsMargins(24, 30, right, 22)
        super().resizeEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt 命名
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        width = self.width()
        height = self.height()
        outer = QRectF(1, 1, width - 2, height - 2)
        inner = QRectF(10, 20, width - 20, height - 40)

        # 阴影
        painter.setPen(Qt.NoPen)
        painter.setBrush(_q("#000000", 70))
        painter.drawRoundedRect(outer.translated(0, 3), 10, 10)

        # 深色灯框
        painter.setBrush(QColor("#061715"))
        painter.setPen(QPen(QColor("#2A4A41"), 1.0))
        painter.drawRoundedRect(outer, 10, 10)

        # 跑马灯
        bulb_color = STATE_BULB.get(self._state, MARIGOLD_DIM)
        count = max(10, int((width - 40) / 32))
        step = (width - 40) / max(1, count - 1)
        radius = 3.4
        for row_y in (10.0, height - 10.0):
            for index in range(count):
                x = 20 + step * index
                painter.save()
                painter.translate(x, row_y)
                if self._state != "idle":
                    glow = QRadialGradient(QPointF(0, 0), radius * 2.4)
                    glow.setColorAt(0.0, _q(bulb_color, 120))
                    glow.setColorAt(1.0, _q(bulb_color, 0))
                    painter.setPen(Qt.NoPen)
                    painter.setBrush(glow)
                    painter.drawEllipse(QPointF(0, 0), radius * 2.4, radius * 2.4)
                    painter.setBrush(QColor(bulb_color))
                else:
                    painter.setBrush(QColor("#7E5B22") if index % 3 == 0 else QColor("#3A2A12"))
                painter.setPen(QPen(_q("#2A120B", 140), 0.7))
                painter.drawEllipse(QPointF(0, 0), radius, radius)
                painter.setPen(Qt.NoPen)
                painter.setBrush(_q("#FFFFFF", 75 if self._state != "idle" else 30))
                painter.drawEllipse(QPointF(-0.8, -1.0), radius * 0.26, radius * 0.26)
                painter.restore()

        # 奶油纸面
        painter.setBrush(QColor(PAPER))
        painter.setPen(QPen(QColor(PAPER_EDGE), 1.0))
        painter.drawRoundedRect(inner, 5, 5)

        # 右侧的橡皮图章：远看也能一眼知道结果
        if width >= 640:
            stamp_color = QColor(STAMP_COLOR.get(self._state, INK_MUTED))
            stamp_color.setAlpha(215)
            center = QPointF(inner.right() - 66, inner.center().y() + 2)
            radius = 44
            painter.save()
            painter.translate(center)
            painter.rotate(-10)
            painter.setBrush(Qt.NoBrush)
            painter.setPen(QPen(stamp_color, 2.4))
            painter.drawEllipse(QPointF(0, 0), radius, radius)
            painter.setPen(QPen(stamp_color, 1.2))
            painter.drawEllipse(QPointF(0, 0), radius - 6, radius - 6)
            painter.setFont(display_font(22, 900))
            painter.setPen(stamp_color)
            painter.drawText(
                QRectF(-radius + 6, -radius + 6, (radius - 6) * 2, (radius - 6) * 2),
                Qt.AlignCenter,
                STAMP_TEXT.get(self._state, "待猜"),
            )
            painter.restore()
        painter.end()


# ---------------------------------------------------------------------------
# 下拉框
# ---------------------------------------------------------------------------


class SelectCombo(QComboBox):
    """去掉系统箭头、自己画一个细雪佛龙的下拉框。"""

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt 命名
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        color = QColor(INK_MUTED if self.isEnabled() else INK_FAINT)
        pen = QPen(color, 1.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        painter.setPen(pen)
        x = self.width() - 16
        y = self.height() / 2
        painter.drawLine(QPointF(x - 4, y - 2), QPointF(x, y + 2))
        painter.drawLine(QPointF(x, y + 2), QPointF(x + 4, y - 2))
        painter.end()
