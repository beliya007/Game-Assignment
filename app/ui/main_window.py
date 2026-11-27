"""主窗口：顶栏、页签与全屏投影。

现场是投影用的，所以窗口只有一条很薄的顶栏；按 F11 进入全屏后顶栏、
页签都会收起，画面上只剩监听台本身，Esc 退出。
"""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ..library import ProductLibrary
from ..logger import log_event
from .library_tab import LibraryTab
from .recognize_tab import RecognizeTab
from .theme import install_appearance
from .widgets import BrandMark


class MainWindow(QMainWindow):
    """应用主窗口。"""

    def __init__(self, library: ProductLibrary, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._library = library
        self._stage_mode = False

        install_appearance()
        self.setWindowTitle("产品语音检索 · 奖品猜猜看")
        self.resize(1240, 800)
        self.setMinimumSize(900, 680)
        self._apply_icon()

        self._build_ui()
        self._install_shortcuts()
        log_event("程序启动", f"库内 {len(self._library)} 条产品")

    def _apply_icon(self) -> None:
        """设置窗口图标（打包后从 ``_internal/assets`` 读取，缺失时忽略）。"""
        try:
            from PySide6.QtGui import QIcon

            from ..paths import resource_path

            icon_path = resource_path("assets", "icon.ico")
            if icon_path.exists():
                self.setWindowIcon(QIcon(str(icon_path)))
        except Exception:  # noqa: BLE001 - 图标不是必需品
            pass

    def _build_ui(self) -> None:
        central = QWidget()
        layout = QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # 顶栏：一个音浪标记 + 名字 + 全屏提示
        self.top_rail = QFrame()
        self.top_rail.setObjectName("topRail")
        self.top_rail.setFixedHeight(54)
        rail = QHBoxLayout(self.top_rail)
        rail.setContentsMargins(22, 0, 22, 0)
        rail.setSpacing(10)

        rail.addWidget(BrandMark())
        brand = QLabel("产品语音检索")
        brand.setObjectName("brandTitle")
        rail.addWidget(brand)
        rail.addStretch(1)
        top_hint = QLabel("F11 全屏")
        top_hint.setObjectName("topHint")
        rail.addWidget(top_hint)
        layout.addWidget(self.top_rail)

        # 页签
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        self.tabs.setTabBarAutoHide(False)
        self.tabs.tabBar().setExpanding(False)
        self.tabs.setFocusPolicy(Qt.NoFocus)

        self.recognize_tab = RecognizeTab(self._library)
        self.library_tab = LibraryTab(self._library)

        self.tabs.addTab(self.recognize_tab, "猜奖品")
        self.tabs.addTab(self.library_tab, "奖品池")
        layout.addWidget(self.tabs, 1)

        self.setCentralWidget(central)

    def _install_shortcuts(self) -> None:
        self._fullscreen_shortcut = QShortcut(QKeySequence(Qt.Key_F11), self)
        self._fullscreen_shortcut.setContext(Qt.WindowShortcut)
        self._fullscreen_shortcut.activated.connect(self.toggle_fullscreen)

        self._escape_shortcut = QShortcut(QKeySequence(Qt.Key_Escape), self)
        self._escape_shortcut.setContext(Qt.WindowShortcut)
        self._escape_shortcut.activated.connect(self.exit_fullscreen)

    # ---------- 全屏 / 投影 ----------

    def toggle_fullscreen(self) -> None:
        if self.isFullScreen():
            self.exit_fullscreen()
        else:
            self.showFullScreen()

    def exit_fullscreen(self) -> None:
        if self.isFullScreen():
            self.showNormal()

    def _sync_stage_mode(self) -> None:
        enabled = self.isFullScreen()
        if enabled == self._stage_mode:
            return
        self._stage_mode = enabled
        self.top_rail.setVisible(not enabled)
        self.tabs.tabBar().setVisible(not enabled)
        self.recognize_tab.set_stage_mode(enabled)

    def changeEvent(self, event) -> None:  # noqa: N802 - Qt 命名
        super().changeEvent(event)
        if event.type() == QEvent.WindowStateChange:
            self._sync_stage_mode()

    def showEvent(self, event) -> None:  # noqa: N802 - Qt 命名
        super().showEvent(event)
        if not getattr(self, "_dark_titlebar", False):
            self._dark_titlebar = True
            self._apply_dark_title_bar()

    def _apply_dark_title_bar(self) -> None:
        """Windows 10/11：把系统标题栏切成深色，免得顶部留一条白边。"""
        try:
            import ctypes

            hwnd = int(self.winId())
            enabled = ctypes.c_int(1)
            for attribute in (20, 19):  # DWMWA_USE_IMMERSIVE_DARK_MODE
                result = ctypes.windll.dwmapi.DwmSetWindowAttribute(
                    hwnd, attribute, ctypes.byref(enabled), ctypes.sizeof(enabled)
                )
                if result == 0:
                    break
        except Exception:  # noqa: BLE001 - 非 Windows / 旧系统忽略
            pass

    # ---------- 库变化联动 ----------

    def on_library_changed(self) -> None:
        """库内容变化后，把最新名称注入 ASR 热词。"""
        words = self._library.hotwords()
        try:
            from ..asr_engine import get_engine
            get_engine().set_hotwords(words)
        except Exception:
            pass
        self.recognize_tab.refresh_library_state()
        log_event("库更新", f"共 {len(self._library)} 条")

    def closeEvent(self, event) -> None:
        try:
            self._library.save()
        except Exception:
            pass
        log_event("程序退出", f"库内 {len(self._library)} 条产品")
        super().closeEvent(event)
