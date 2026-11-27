"""猜奖品页：舞台、抢答键、判定板和奖品票。

现场是员工猜奖品的游戏：按下珊瑚色抢答键，说出一个奖品名，判定板
当场揭晓「猜中啦 / 差一点点 / 没猜中」，下面三张候选奖品票按匹配度
排好。F11 全屏后顶栏和页签收起，只剩舞台。
"""

from __future__ import annotations

import math
import threading
import time
from typing import List, Optional

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ..library import ProductLibrary
from ..matcher import HIGH_THRESHOLD, LOW_THRESHOLD, MatchResult, match
from ..recorder import Recorder, RecorderError, find_device_key, list_input_devices
from ..settings import Settings
from .dialogs import alert
from .effects import ConfettiOverlay, play_sound
from .theme import (
    AMBER_DARK,
    INK_MUTED,
    MARIGOLD,
    MINT_DARK,
    PAPER,
    PAPER_BRIGHT,
    PAPER_DIM,
    PAPER_EDGE,
    SAGE,
)
from .widgets import (
    LevelMeter,
    MatchGauge,
    SelectCombo,
    StagePage,
    TalkKey,
    VerdictPlate,
)

MAX_CARDS = 3

METHOD_TEXT = {
    "exact": "完全匹配",
    "pinyin": "同音匹配",
    "pinyin_token": "同音词序",
    "token_set": "词集匹配",
    "wratio": "加权匹配",
    "partial": "局部匹配",
    "ratio": "字符相似",
    "number": "数字归一",
    "number_token": "数字词集",
    "token_class": "分词匹配",
    "token_class_w": "分词加权",
}


class ResultCard(QFrame):
    """一张候选奖品票：存根排名、奖品名、匹配方式、分数。"""

    def __init__(self, rank: int, result: MatchResult, is_hit: bool, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("candidateRow")
        self.setAttribute(Qt.WA_Hover, True)
        self.setFixedHeight(60)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self._hit = is_hit

        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 5, 14, 5)
        layout.setSpacing(18)

        badge = QLabel(str(rank))
        badge.setObjectName("rankBadge")
        badge.setFixedWidth(30)
        badge.setAlignment(Qt.AlignCenter)
        layout.addWidget(badge)

        center = QVBoxLayout()
        center.setSpacing(1)

        name = QLabel(result.item.name)
        name.setObjectName("candidateName")
        name.setWordWrap(False)
        name.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        name.setMinimumWidth(0)
        name.setToolTip(result.item.name)
        self.name_label = name
        center.addWidget(name)

        meta = QLabel(self._meta_text(result))
        meta.setObjectName("candidateMeta")
        meta.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        meta.setMinimumWidth(0)
        meta.setToolTip(meta.text())
        center.addWidget(meta)

        layout.addLayout(center, 1)

        score = QLabel(f"{result.score:.1f}")
        score.setObjectName("ticketScore")
        score.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        score.setMinimumWidth(62)
        if result.score >= HIGH_THRESHOLD:
            color = MINT_DARK
        elif result.score >= LOW_THRESHOLD:
            color = AMBER_DARK
        else:
            color = INK_MUTED
        score.setStyleSheet(f"color: {color};")
        self.score_label = score
        layout.addWidget(score)

    def mark_confirmed(self) -> None:
        """确认后把这张票盖成金色，视觉上立刻有变化。"""
        self._hit = True
        self.score_label.setStyleSheet(f"color: {MINT_DARK};")
        self.update()

    @staticmethod
    def _meta_text(result: MatchResult) -> str:
        parts: List[str] = []
        if result.matched_on != result.item.name:
            parts.append(f"用了别名「{result.matched_on}」")
        parts.append(METHOD_TEXT.get(result.method, result.method))
        return "，".join(parts)

    def enterEvent(self, event) -> None:  # noqa: N802 - Qt 命名
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802 - Qt 命名
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt 命名
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(1.5, 1.5, -1.5, -1.5)

        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(0, 0, 0, 55))
        painter.drawRoundedRect(rect.translated(0, 2), 4, 4)

        path = QPainterPath()
        path.addRoundedRect(rect, 4, 4)
        painter.fillPath(path, QColor(PAPER_BRIGHT if self.underMouse() else PAPER))

        # 存根
        painter.save()
        painter.setClipPath(path)
        painter.fillRect(
            QRectF(rect.left(), rect.top(), 50, rect.height()), QColor(PAPER_DIM)
        )
        painter.restore()

        # 撕线
        painter.setPen(QPen(QColor(PAPER_EDGE), 1.0, Qt.DashLine))
        painter.drawLine(
            QPointF(50, rect.top() + 9), QPointF(50, rect.bottom() - 9)
        )

        # 排名圆戳
        center = QPointF(25, self.height() / 2)
        if self._hit:
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(MARIGOLD))
        else:
            painter.setBrush(Qt.NoBrush)
            painter.setPen(QPen(QColor(INK_MUTED), 1.0))
        painter.drawEllipse(center, 13, 13)

        # 票边
        painter.setBrush(Qt.NoBrush)
        if self._hit:
            painter.setPen(QPen(QColor(MARIGOLD), 2.0))
            painter.drawRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), 4, 4)
        else:
            painter.setPen(QPen(QColor(PAPER_EDGE), 1.0))
            painter.drawRoundedRect(rect, 4, 4)
        painter.end()


class RecognizeTab(StagePage):
    """奖品猜猜看现场页。"""

    _model_status_signal = Signal(str, object)
    _level_signal = Signal(int)
    _asr_done = Signal(str, object)

    def __init__(self, library: ProductLibrary, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("gameRoot")
        self.setFocusPolicy(Qt.StrongFocus)

        self._library = library
        self._settings = Settings()
        self._recorder = Recorder()
        self._recorder.set_level_callback(self._on_level)
        self._busy = False
        self._recording = False
        self._start_time = 0.0
        self._pulse_phase = 0.0
        self._stage_mode = False

        self._stats = {"hits": 0, "tries": 0, "combo": 0, "best": 0}
        self._results: List[MatchResult] = []
        self._cards: List[ResultCard] = []
        self._round_counted = False
        self._round_confirmed = False

        self._timer = QTimer(self)
        self._timer.setInterval(100)
        self._timer.timeout.connect(self._on_tick)

        self._pulse_timer = QTimer(self)
        self._pulse_timer.setInterval(60)
        self._pulse_timer.timeout.connect(self._on_pulse)

        self._build_ui()

        self._confetti = ConfettiOverlay(self)

        self._asr_done.connect(self._on_asr_done, Qt.QueuedConnection)
        self._level_signal.connect(self._on_level_update, Qt.QueuedConnection)
        self._model_status_signal.connect(self._apply_model_status, Qt.QueuedConnection)

        self._reload_devices()
        self._set_recording_ui(False)
        self._render_results([])
        self._show_idle()
        self._update_page_hint()
        self.btn_record.setFocus()

    # ---------- 界面 ----------

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(22, 14, 22, 12)
        root.setSpacing(12)

        header = QHBoxLayout()
        header.setSpacing(18)

        title_box = QVBoxLayout()
        title_box.setSpacing(1)
        title = QLabel("奖品猜猜看")
        title.setObjectName("pageTitle")
        title_box.addWidget(title)
        self.page_hint = QLabel("奖品池 0 件，说出一个奖品名")
        self.page_hint.setObjectName("pageHint")
        title_box.addWidget(self.page_hint)
        header.addLayout(title_box)
        header.addStretch(1)

        self.score_board = QFrame()
        self.score_board.setObjectName("scoreBoard")
        self.score_board.setFixedHeight(56)
        board = QHBoxLayout(self.score_board)
        board.setContentsMargins(14, 5, 14, 6)
        board.setSpacing(14)
        board.addLayout(self._score_block("猜中", "0 / 0", "chip_score"))
        board.addWidget(self._score_divider())
        board.addLayout(self._score_block("连击", "0", "chip_combo"))
        board.addWidget(self._score_divider())
        board.addLayout(self._score_block("最高", "0", "chip_best"))

        right_header = QVBoxLayout()
        right_header.setSpacing(1)
        right_header.addWidget(self.score_board, 0, Qt.AlignRight)
        self.model_status = QLabel("● 语音模型加载中")
        self.model_status.setObjectName("modelStatus")
        self.model_status.setProperty("state", "loading")
        self.model_status.setToolTip("模型在后台加载，就绪后即可开始猜")
        right_header.addWidget(self.model_status, 0, Qt.AlignRight)
        header.addLayout(right_header)

        root.addLayout(header)

        body = QHBoxLayout()
        body.setSpacing(24)

        left = QWidget()
        left.setMinimumWidth(320)
        left.setMaximumWidth(430)
        left.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Expanding)
        left_column = QVBoxLayout(left)
        left_column.setContentsMargins(0, 0, 0, 0)
        left_column.setSpacing(10)

        key_row = QHBoxLayout()
        key_row.addStretch(1)
        self.btn_record = TalkKey()
        self.btn_record.clicked.connect(self.toggle_record)
        key_row.addWidget(self.btn_record)
        key_row.addStretch(1)
        left_column.addStretch(1)
        left_column.addLayout(key_row)
        self.key_hint = QLabel("点一下，或按空格键")
        self.key_hint.setObjectName("pageHint")
        self.key_hint.setAlignment(Qt.AlignCenter)
        left_column.addWidget(self.key_hint)
        left_column.addStretch(1)

        meter_head = QHBoxLayout()
        meter_head.setSpacing(8)
        meter_label = QLabel("音量")
        meter_label.setObjectName("fieldLabel")
        meter_head.addWidget(meter_label)
        meter_head.addStretch(1)
        self.elapsed_label = QLabel("00:00")
        self.elapsed_label.setObjectName("readoutLabel")
        self.elapsed_label.setStyleSheet(
            'font-family: "Bahnschrift", "Segoe UI"; font-size: 12px; color: %s;' % SAGE
        )
        meter_head.addWidget(self.elapsed_label)
        left_column.addLayout(meter_head)

        self.level_bar = LevelMeter()
        left_column.addWidget(self.level_bar)

        mic_row = QHBoxLayout()
        mic_row.setSpacing(8)
        mic_label = QLabel("麦克风")
        mic_label.setObjectName("fieldLabel")
        mic_row.addWidget(mic_label)
        self.device_combo = SelectCombo()
        self.device_combo.setSizeAdjustPolicy(
            SelectCombo.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.device_combo.setMinimumContentsLength(12)
        self.device_combo.setMinimumWidth(150)
        self.device_combo.currentIndexChanged.connect(self._on_device_changed)
        mic_row.addWidget(self.device_combo, 1)
        self.btn_refresh_devices = QPushButton("刷新")
        self.btn_refresh_devices.setObjectName("ghost")
        self.btn_refresh_devices.setToolTip("重新扫描输入设备")
        self.btn_refresh_devices.clicked.connect(self._reload_devices)
        mic_row.addWidget(self.btn_refresh_devices)
        left_column.addLayout(mic_row)

        body.addWidget(left, 4)
        body.addWidget(self._make_divider("vDivider", 1, 0, expanding=True), 0)

        right = QVBoxLayout()
        right.setSpacing(6)

        self.verdict = VerdictPlate()
        right.addWidget(self.verdict)

        self.dial = MatchGauge()
        right.addWidget(self.dial)

        caption_head = QHBoxLayout()
        caption_head.setSpacing(8)
        caption_label = QLabel("听到的话")
        caption_label.setObjectName("fieldLabel")
        caption_head.addWidget(caption_label)
        caption_head.addStretch(1)
        caption_hint = QLabel("说错了可以改")
        caption_hint.setObjectName("fieldLabel")
        caption_head.addWidget(caption_hint)
        right.addLayout(caption_head)

        self.query_edit = QLineEdit()
        self.query_edit.setObjectName("queryEdit")
        self.query_edit.setPlaceholderText("说出一个奖品名，或直接打字")
        self.query_edit.setMinimumHeight(48)
        self.query_edit.textChanged.connect(self.on_query_changed)
        right.addWidget(self.query_edit)

        candidates_head = QHBoxLayout()
        candidates_head.setSpacing(8)
        candidates_label = QLabel("候选票")
        candidates_label.setObjectName("sectionLabel")
        candidates_head.addWidget(candidates_label)
        self.count_label = QLabel("0 个")
        self.count_label.setObjectName("fieldLabel")
        candidates_head.addWidget(self.count_label)
        candidates_head.addStretch(1)
        order_hint = QLabel("按匹配度排序")
        order_hint.setObjectName("fieldLabel")
        candidates_head.addWidget(order_hint)
        right.addLayout(candidates_head)

        self.candidate_empty = QFrame()
        self.candidate_empty.setObjectName("mysteryTicket")
        empty_layout = QVBoxLayout(self.candidate_empty)
        empty_layout.setContentsMargins(26, 18, 26, 18)
        empty_layout.setSpacing(2)
        empty_layout.addStretch(1)
        mystery = QLabel("?")
        mystery.setObjectName("mysteryMark")
        mystery.setAlignment(Qt.AlignCenter)
        empty_layout.addWidget(mystery)
        self.candidate_empty_title = QLabel("还没有候选")
        self.candidate_empty_title.setObjectName("mysteryTitle")
        self.candidate_empty_title.setAlignment(Qt.AlignCenter)
        empty_layout.addWidget(self.candidate_empty_title)
        self.candidate_empty_detail = QLabel(
            "说出或输入一个奖品名，这里会列出最接近的 3 张候选票。"
        )
        self.candidate_empty_detail.setObjectName("mysteryDetail")
        self.candidate_empty_detail.setAlignment(Qt.AlignCenter)
        self.candidate_empty_detail.setWordWrap(True)
        empty_layout.addWidget(self.candidate_empty_detail)
        empty_layout.addStretch(1)
        right.addWidget(self.candidate_empty, 1)

        self.cards_host = QWidget()
        self.cards_layout = QVBoxLayout(self.cards_host)
        self.cards_layout.setContentsMargins(0, 0, 0, 0)
        self.cards_layout.setSpacing(6)
        self.cards_layout.addStretch(1)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setWidget(self.cards_host)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        right.addWidget(self.scroll, 1)

        body.addLayout(right, 7)
        root.addLayout(body, 1)

        footer = QHBoxLayout()
        footer.setSpacing(8)
        self.status = QLabel("准备好就开始吧")
        self.status.setObjectName("statusText")
        self.status.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        footer.addWidget(self.status, 1)

        self.btn_clear = QPushButton("下一轮")
        self.btn_clear.setObjectName("ghost")
        self.btn_clear.clicked.connect(self.on_clear)
        footer.addWidget(self.btn_clear)

        self.btn_confirm = QPushButton("确认猜中")
        self.btn_confirm.setObjectName("primary")
        self.btn_confirm.setToolTip("把当前第一候选记入使用日志")
        self.btn_confirm.setEnabled(False)
        self.btn_confirm.clicked.connect(self.confirm_selection)
        footer.addWidget(self.btn_confirm)

        root.addLayout(footer)

    def _score_block(self, label_text: str, value_text: str, attr: str) -> QVBoxLayout:
        box = QVBoxLayout()
        box.setSpacing(0)
        label = QLabel(label_text)
        label.setObjectName("scoreLabel")
        box.addWidget(label)
        value = QLabel(value_text)
        value.setObjectName("scoreValue")
        setattr(self, attr, value)
        box.addWidget(value)
        return box

    def _score_divider(self) -> QFrame:
        line = QFrame()
        line.setObjectName("scoreDivider")
        line.setFixedHeight(30)
        return line

    @staticmethod
    def _make_divider(
        object_name: str, width: int, height: int, expanding: bool = False
    ) -> QFrame:
        line = QFrame()
        line.setObjectName(object_name)
        if width:
            line.setFixedWidth(width)
        if height:
            line.setFixedHeight(height)
        if expanding:
            line.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Expanding)
        return line

    # ---------- 窗口交互 ----------

    def toggle_fullscreen(self) -> None:
        window = self.window()
        toggle = getattr(window, "toggle_fullscreen", None)
        if callable(toggle):
            toggle()
            return
        if window.isFullScreen():
            window.showNormal()
        else:
            window.showFullScreen()

    def set_stage_mode(self, enabled: bool) -> None:
        """全屏投影时收起操作提示，只留一句怎么退出。"""
        self._stage_mode = enabled
        self._update_page_hint()
        if not self._recording and not self._busy:
            self.key_hint.setText("点一下，或按空格键")

    def _update_page_hint(self) -> None:
        if self._stage_mode:
            self.page_hint.setText("正在投影；按 Esc 退出全屏")
        else:
            count = len(self._library)
            self.page_hint.setText(f"奖品池 {count} 件，说出一个奖品名")

    def keyPressEvent(self, event) -> None:  # noqa: N802 - Qt 命名
        if event.key() == Qt.Key_Space:
            focus = QApplication.focusWidget()
            if not isinstance(focus, QLineEdit):
                self.toggle_record()
                return
        super().keyPressEvent(event)

    # ---------- 模型状态 ----------

    def _apply_model_status(self, status: str, error: Optional[str]) -> None:
        if error:
            self.model_status.setText("● 语音模型不可用")
            self.model_status.setProperty("state", "bad")
            self.model_status.setToolTip(error)
            self.btn_record.setEnabled(False)
            self._restyle(self.model_status)
            alert(
                self,
                "语音模型不可用",
                f"语音模型加载失败，猜奖品功能不可用。\n\n{error}\n\n"
                "奖品池仍可正常维护。",
            )
        else:
            self.model_status.setText("● " + status)
            self.model_status.setProperty("state", "ok")
            self.model_status.setToolTip("")
            self._restyle(self.model_status)
            self.btn_record.setEnabled(not self._busy)

    def set_model_status(self, status: str, error: Optional[str] = None) -> None:
        self._model_status_signal.emit(status, error)

    @staticmethod
    def _restyle(widget: QWidget) -> None:
        widget.style().unpolish(widget)
        widget.style().polish(widget)

    # ---------- 麦克风设备 ----------

    def _current_device_key(self) -> Optional[str]:
        try:
            return self.device_combo.currentData()
        except Exception:  # noqa: BLE001
            return None

    def _reload_devices(self) -> None:
        current = self._current_device_key()
        devices = list_input_devices()

        self.device_combo.blockSignals(True)
        self.device_combo.clear()
        self.device_combo.addItem("自动选择（推荐）", None)
        for device in devices:
            self.device_combo.addItem(f"{device.name}（{device.hostapi}）", device.key)
        self.device_combo.blockSignals(False)

        saved = current or self._settings.get("audio_device")
        target = 0
        if saved:
            for position in range(1, self.device_combo.count()):
                if self.device_combo.itemData(position) == saved:
                    target = position
                    break
        self.device_combo.setCurrentIndex(target)
        self._apply_device(target)

        if not devices:
            self.status.setText("没有检测到麦克风，请检查设备是否插好或被禁用")

    def _on_device_changed(self, index: int) -> None:
        self._apply_device(index)

    def _apply_device(self, index: int) -> None:
        key = self.device_combo.itemData(index)
        device_index = None
        if key:
            device_index = find_device_key(list_input_devices(), key)
        self._recorder.set_device(device_index)
        self._settings.set("audio_device", key)

    # ---------- 录音 ----------

    def toggle_record(self) -> None:
        if self._busy:
            return
        if self._recorder.is_recording:
            self.stop_recording()
        else:
            self.start_recording()

    def start_recording(self) -> None:
        try:
            self._recorder.start()
        except RecorderError as exc:
            self.status.setText("录音失败")
            alert(
                self,
                "无法开始录音",
                f"{exc}\n\n提示：可以在「麦克风」下拉框里换一个设备后重试。",
            )
            self._reload_devices()
            return
        except Exception as exc:  # noqa: BLE001
            self.status.setText("录音失败")
            alert(self, "录音失败", f"无法启动录音：{exc}")
            return

        self._start_time = time.time()
        self._recording = True
        self._timer.start()
        self._pulse_timer.start()

        self.query_edit.blockSignals(True)
        self.query_edit.clear()
        self.query_edit.blockSignals(False)
        self._round_counted = False
        self._round_confirmed = False
        self._render_results([])
        self._confetti.clear()
        self._set_empty_candidates("正在听…", "说出奖品名，马上揭晓。")

        self._set_recording_ui(True)
        self.status.setText("正在听你说…")
        self.elapsed_label.setText("00:00")
        self.key_hint.setText("说完再按一下，或按空格键")
        self.verdict.set_content(
            "busy", "正在听…", "说出奖品名", "说完按空格，马上揭晓"
        )
        self.dial.setScore(None)

    def stop_recording(self) -> None:
        self._timer.stop()
        self._pulse_timer.stop()
        self._recording = False
        wav_bytes = self._recorder.stop()
        self._set_recording_ui(False)
        self.level_bar.setValue(0)
        self.key_hint.setText("点一下，或按空格键")

        if not wav_bytes:
            self.status.setText("没录到声音，再来一次？")
            self._show_idle()
            return

        self._save_debug_audio(wav_bytes)
        peak = self._recorder.last_peak
        if peak < 0.008:
            self.status.setText("没有检测到声音：看看是不是选错麦克风，或麦克风被静音了")
            self._render_results([])
            self._set_empty_candidates("没听到", "检查麦克风后再说一次。")
            self.verdict.set_content(
                "miss", "没听到", "靠近麦克风，再说一次", "也可以换一个输入设备"
            )
            return
        if peak < 0.02:
            self.status.setText("音量偏低，可能会听错")

        self._run_asr(wav_bytes)

    def _set_recording_ui(self, recording: bool) -> None:
        self.btn_record.set_state(
            TalkKey.STATE_RECORDING if recording else TalkKey.STATE_IDLE
        )
        self.btn_record.setEnabled(not self._busy)
        self.device_combo.setEnabled(not recording and not self._busy)
        self.btn_refresh_devices.setEnabled(not recording and not self._busy)

    def _on_pulse(self) -> None:
        self._pulse_phase = (self._pulse_phase + 0.18) % (2 * math.pi)
        self.btn_record.set_phase(self._pulse_phase)

    def _on_level(self, level: float) -> None:
        self._level_signal.emit(int(level * 100))

    def _on_level_update(self, value: int) -> None:
        self.level_bar.setValue(max(0, min(100, value)))

    def _on_tick(self) -> None:
        elapsed = int(time.time() - self._start_time)
        stamp = f"{elapsed // 60:02d}:{elapsed % 60:02d}"
        self.elapsed_label.setText(stamp)
        self.status.setText(f"正在听你说… {stamp}")

    # ---------- 识别 ----------

    def _run_asr(self, wav_bytes: bytes) -> None:
        from ..asr_engine import get_engine

        engine = get_engine()
        self._busy = True
        self._set_recording_ui(False)
        self.btn_record.set_state(TalkKey.STATE_BUSY)
        self.btn_record.setEnabled(False)
        self.status.setText("识别中…")
        self.key_hint.setText("正在识别，稍等一下")
        self.verdict.set_content("busy", "正在识别", "听完了，正在转写", "马上揭晓")
        self.dial.setScore(None)

        def worker():
            try:
                text = engine.transcribe(wav_bytes)
                error = None
            except Exception as exc:  # noqa: BLE001
                text = ""
                error = str(exc)
            self._asr_done.emit(text, error)

        threading.Thread(target=worker, name="asr-run", daemon=True).start()

    def _on_asr_done(self, text: str, error: Optional[str]) -> None:
        self._busy = False
        self.btn_record.setEnabled(True)
        self._set_recording_ui(False)
        self.key_hint.setText("点一下，或按空格键")
        self._save_debug_meta(text, error)

        if error:
            self.status.setText("识别出错")
            short = error if len(error) <= 90 else error[:88] + "…"
            self.verdict.set_content("error", "出了点问题", "这次没能转成文字", short)
            self._set_empty_candidates("识别出错", "再试一次，或检查一下麦克风。")
            self.dial.setScore(None)
            return

        text = (text or "").strip()
        if not text:
            self.status.setText("没听清，再说一次？")
            self.query_edit.blockSignals(True)
            self.query_edit.clear()
            self.query_edit.blockSignals(False)
            self._render_results([])
            self._set_empty_candidates("没听清", "再说一次，马上揭晓。")
            self.verdict.set_content(
                "miss", "没听清", "再说一次，或靠近麦克风一点", "这次没有识别到文字"
            )
            return

        self.query_edit.blockSignals(True)
        self.query_edit.setText(text)
        self.query_edit.blockSignals(False)
        self.run_search()

    # ---------- 检索 / 判定 ----------

    def on_query_changed(self, text: str) -> None:
        if text.strip():
            self.run_search(count_stats=False)
        else:
            self._render_results([])
            self._show_idle()
            self.status.setText("准备好就开始吧")

    def run_search(self, count_stats: bool = True) -> None:
        query = self.query_edit.text().strip()
        if not query:
            return
        self._round_counted = False
        self._round_confirmed = False
        self.btn_confirm.setText("确认猜中")
        if len(self._library) == 0:
            self._render_results([])
            self._set_empty_candidates("奖品池是空的", "到奖品池导入清单后，候选会出现在这里。")
            self.verdict.set_content(
                "miss", "奖品池是空的", "先去奖品池导入奖品清单", "导入 txt，一行一个奖品名"
            )
            self.status.setText("奖品池为空")
            return

        results = match(query, self._library.items(), limit=MAX_CARDS)
        self._results = results
        self._render_results(results)
        self._judge(query, results, count_stats=count_stats)

    def _judge(self, query: str, results: List[MatchResult], count_stats: bool = True) -> None:
        if count_stats:
            self._stats["tries"] += 1
            self._round_counted = True

        if results and results[0].score >= HIGH_THRESHOLD:
            top = results[0]
            if count_stats:
                play_sound("reveal")
            self.status.setText("猜中啦！点「确认猜中」记下这个奖品")
            self.verdict.set_content(
                "hit", "猜中啦", top.item.name, "点「确认猜中」记下这个奖品"
            )
        elif results and results[0].score >= LOW_THRESHOLD:
            top = results[0]
            if count_stats:
                play_sound("near")
                self.status.setText("差一点，看看下面的候选票")
            else:
                self.status.setText("差一点")
            self.verdict.set_content(
                "near", "差一点点", top.item.name, f"置信度 {top.score:.1f}，是它吗？"
            )
        else:
            if count_stats:
                self._stats["combo"] = 0
                play_sound("miss")
            self.status.setText("没猜中，要不要把它加进奖品池？")
            self._set_empty_candidates(
                "没有相近的奖品", "换个奖品再猜，或到奖品池加一条。"
            )
            self.verdict.set_content(
                "miss", "没猜中", f"奖品池里没有「{query}」", "换个奖品再猜"
            )

        self._update_stats()

    def _update_stats(self) -> None:
        self.chip_score.setText(f"{self._stats['hits']} / {self._stats['tries']}")
        self.chip_score.setToolTip(
            f"猜中 {self._stats['hits']} 次，共猜 {self._stats['tries']} 次"
        )
        combo = self._stats["combo"]
        self.chip_combo.setText(str(combo))
        self.chip_combo.setProperty("accent", "true" if combo >= 2 else "false")
        self._restyle(self.chip_combo)
        self.chip_best.setText(str(self._stats["best"]))
        self.chip_combo.setToolTip(f"当前连击 {combo}，本场最高 {self._stats['best']}")

    def _show_idle(self) -> None:
        count = len(self._library)
        if count:
            detail = f"奖品池 {count} 件，按空格开始"
        else:
            detail = "奖品池还是空的，先去奖品池导入清单"
        self.verdict.set_content("idle", "准备好了吗", "说出一个奖品名", detail)
        self._set_empty_candidates(
            "还没有候选票", "说出或输入一个奖品名，这里会列出最接近的 3 张候选票。"
        )
        self.dial.setScore(None)

    def refresh_library_state(self) -> None:
        self._update_page_hint()
        if self._recording or self._busy:
            return
        if not self.query_edit.text().strip():
            self._show_idle()

    def _set_empty_candidates(self, title: str, detail: str) -> None:
        self.candidate_empty_title.setText(title)
        self.candidate_empty_detail.setText(detail)

    def _celebrate(self) -> None:
        self._confetti.setGeometry(self.rect())
        self._confetti.burst(180)

    def _render_results(self, results: List[MatchResult]) -> None:
        for card in self._cards:
            card.setParent(None)
            card.deleteLater()
        self._cards = []

        self.count_label.setText(f"{len(results)} 张")
        self.candidate_empty.setVisible(not results)
        self.scroll.setVisible(bool(results))
        self.dial.setScore(results[0].score if results else None)
        self.btn_confirm.setEnabled(
            bool(results)
            and results[0].score >= LOW_THRESHOLD
            and not self._round_confirmed
        )

        if not results:
            self.btn_confirm.setText("确认猜中")
            return

        top_is_hit = results[0].score >= HIGH_THRESHOLD
        for index, result in enumerate(results, start=1):
            card = ResultCard(index, result, top_is_hit and index == 1, self.cards_host)
            self.cards_layout.insertWidget(self.cards_layout.count() - 1, card)
            self._cards.append(card)

    # ---------- 确认 ----------

    def confirm_selection(self) -> None:
        if not self._results or self._round_confirmed:
            return
        top = self._results[0]
        if top.score < LOW_THRESHOLD:
            return

        if not self._round_counted:
            self._stats["tries"] += 1
            self._round_counted = True
        self._stats["hits"] += 1
        self._stats["combo"] += 1
        self._stats["best"] = max(self._stats["best"], self._stats["combo"])
        self._round_confirmed = True
        self._update_stats()

        detail = f"已确认，本场第 {self._stats['hits']} 个猜中的奖品"
        if self._stats["combo"] >= 2:
            detail += f"，连击 {self._stats['combo']}"
        self.verdict.set_content("hit", "猜中啦", top.item.name, detail)
        if self._cards:
            self._cards[0].mark_confirmed()

        self.btn_confirm.setText("已记录")
        self.btn_confirm.setEnabled(False)
        play_sound("hit")
        self._celebrate()

        query = self.query_edit.text().strip()
        from ..logger import log_hit

        log_hit(query=query, product=top.item.name, score=f"{top.score:.1f}")
        self.status.setText(f"已记录：{top.item.name}（猜的是「{query}」）")
        self.btn_record.setFocus()

    def on_clear(self) -> None:
        self.query_edit.clear()
        self._render_results([])
        self._show_idle()
        self._confetti.clear()
        self.status.setText("下一轮，准备好了吗")
        self.elapsed_label.setText("00:00")
        self.key_hint.setText("点一下，或按空格键")
        self.btn_record.setFocus()

    # ---------- 调试留档 ----------

    def _save_debug_audio(self, wav_bytes: bytes) -> None:
        try:
            from ..paths import data_dir

            (data_dir() / "last.wav").write_bytes(wav_bytes)
        except OSError:
            pass

    def _save_debug_meta(self, text: str, error: Optional[str]) -> None:
        try:
            import json

            from ..paths import data_dir

            device = self._recorder.active_device
            meta = {
                "time": time.strftime("%Y-%m-%d %H:%M:%S"),
                "device": device.label if device else None,
                "rate": self._recorder.active_rate,
                "peak": round(self._recorder.last_peak, 4),
                "text": text,
                "error": error,
            }
            (data_dir() / "last.json").write_text(
                json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
            )
        except OSError:
            pass

    # ---------- 其它 ----------

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt 命名
        super().resizeEvent(event)
        overlay = getattr(self, "_confetti", None)
        if overlay is not None:
            overlay.setGeometry(self.rect())
        side = max(176, min(300, int(self.height() * 0.38)))
        if self.btn_record.width() != side:
            self.btn_record.setFixedSize(side, side)

    def set_font_scale(self, scale: float) -> None:
        font = QFont(self.font())
        font.setPointSizeF(max(9.0, 9.0 * scale))
        self.setFont(font)
