"""奖品猜猜看：舞台配色、字体与全局样式表。

现场是员工猜奖品的游戏，所以整体走「老式电视猜奖节目」的方向：
深青色舞台幕布、奶油色奖品票、珊瑚色抢答按钮、金色跑马灯。
所有判定信息都由颜色和形状承担，不靠 emoji。

风格约束（有意为之）：

* 深青舞台 + 奶油纸 + 金 / 珊瑚，不用紫色渐变、白色 SaaS 卡片；
* 大标题与奖品名用 Noto Serif SC Black（宋体重宋），读数用 Bahnschrift；
* 圆角只用于纸片（4–8px），抢答按钮是圆形；
* 跑马灯只出现在判定板和抢答键上，不铺满全屏。
"""

from __future__ import annotations

from string import Template
from typing import Optional

from PySide6.QtCore import QLibraryInfo, QLocale, QTranslator
from PySide6.QtGui import QColor, QFont, QPalette
from PySide6.QtWidgets import QApplication

# ---------------------------------------------------------------------------
# 舞台与纸片
# ---------------------------------------------------------------------------

STAGE = "#0B2422"          # 舞台底色（深青）
STAGE_DEEP = "#071A19"     # 暗角 / 深层次
RAIL = "#081D1B"           # 顶栏
PANEL = "#12312C"          # 深色面板
PANEL_SOFT = "#173A33"
INSET = "#0E2A26"

PAPER = "#F7E8C9"          # 奖品票 / 判定板
PAPER_BRIGHT = "#FFF4DC"
PAPER_DIM = "#EAD6B0"      # 票据存根、表头
PAPER_EDGE = "#C9B183"

INK = "#17322C"            # 纸上的字
INK_MUTED = "#6F624D"      # 纸上的注释
INK_FAINT = "#98886E"      # 纸上的占位符

# ---------------------------------------------------------------------------
# 强调色
# ---------------------------------------------------------------------------

MARIGOLD = "#F2B33D"       # 跑马灯 / 主按钮
MARIGOLD_BRIGHT = "#FFD069"
MARIGOLD_DIM = "#7E5B22"

CORAL = "#E4572E"          # 抢答键 / 未猜中
CORAL_BRIGHT = "#FF7750"
CORAL_DARK = "#8E2E1B"

MINT = "#6FD3A1"           # 猜中
MINT_DARK = "#1E6B4E"
AMBER_DARK = "#9A6A0E"     # 纸上表示「差一点」
SAGE = "#A9BBAE"           # 深色背景上的次级文字

# 兼容旧名称（外部脚本可能引用）
GOLD = MARIGOLD
PURPLE = MARIGOLD
PINK = CORAL
CYAN = MINT
MUTED = SAGE
IVORY = PAPER
IVORY_DIM = PAPER_DIM
BRASS = MARIGOLD
BRASS_BRIGHT = MARIGOLD_BRIGHT
BRASS_DIM = MARIGOLD_DIM
JADE = MINT
JADE_BG = "#10382B"
JADE_LINE = "#2A5E48"
STEEL = MARIGOLD
STEEL_BG = "#3A2A12"
STEEL_LINE = "#6B5220"
CLAY = CORAL
CLAY_BG = "#3A1B14"
CLAY_LINE = "#6B2C1F"
HAIRLINE = "#1E4038"
HAIRLINE_STRONG = "#2A4A41"

# ---------------------------------------------------------------------------
# 字体
# ---------------------------------------------------------------------------

FONT_STACK = [
    "HarmonyOS Sans SC",
    "Microsoft YaHei UI",
    "Microsoft YaHei",
    "Noto Sans SC",
    "PingFang SC",
    "Segoe UI",
]

DISPLAY_STACK = [
    "Noto Serif SC",
    "Source Han Serif SC",
    "Songti SC",
    "SimSun",
    "Microsoft YaHei UI",
]

READOUT_STACK = ["Bahnschrift", "DIN Alternate", "Segoe UI"]


def font(family: Optional[str] = None, pixel_size: int = 13, weight: int = 400) -> QFont:
    """构造字体；``family=None`` 时用中文 UI 字体栈。"""
    result = QFont()
    if family:
        result.setFamilies([family] + FONT_STACK)
    else:
        result.setFamilies(FONT_STACK)
    result.setPixelSize(pixel_size)
    result.setWeight(QFont.Weight(weight))
    return result


def display_font(pixel_size: int, weight: int = 900) -> QFont:
    """海报 / 奖品票用的重宋体。"""
    result = QFont()
    result.setFamilies(DISPLAY_STACK)
    result.setPixelSize(pixel_size)
    result.setWeight(QFont.Weight(weight))
    return result


def readout_font(pixel_size: int, weight: int = 600) -> QFont:
    """仪表读数用的 DIN 风格字体。"""
    result = QFont()
    result.setFamilies(READOUT_STACK)
    result.setPixelSize(pixel_size)
    result.setWeight(QFont.Weight(weight))
    return result


def install_appearance(app: Optional[QApplication] = None) -> None:
    """统一应用字体、调色板与全局样式表（可重复调用）。"""
    app = app or QApplication.instance()
    if app is None:
        return

    # Fusion 的控件绘制没有平台特有的浅色渐变，配自定义主题最干净
    app.setStyle("Fusion")

    # 界面全中文：把 Qt 自带控件（右键菜单、标准按钮）也切到中文
    QLocale.setDefault(QLocale(QLocale.Chinese, QLocale.China))
    if getattr(app, "_zh_translator", None) is None:
        translator = QTranslator(app)
        translations = QLibraryInfo.path(QLibraryInfo.TranslationsPath)
        if translator.load("qtbase_zh_CN", translations):
            app.installTranslator(translator)
            app._zh_translator = translator  # 保持引用，避免被回收

    base = QFont()
    base.setFamilies(FONT_STACK)
    base.setPointSize(10)
    base.setStyleStrategy(QFont.PreferAntialias)
    app.setFont(base)

    palette = QPalette()
    palette.setColor(QPalette.Window, QColor(STAGE))
    palette.setColor(QPalette.WindowText, QColor(PAPER))
    palette.setColor(QPalette.Base, QColor(PAPER))
    palette.setColor(QPalette.AlternateBase, QColor(PAPER_DIM))
    palette.setColor(QPalette.Text, QColor(INK))
    palette.setColor(QPalette.PlaceholderText, QColor(INK_FAINT))
    palette.setColor(QPalette.Button, QColor(PAPER))
    palette.setColor(QPalette.ButtonText, QColor(INK))
    palette.setColor(QPalette.BrightText, QColor(CORAL_BRIGHT))
    palette.setColor(QPalette.Highlight, QColor(MARIGOLD))
    palette.setColor(QPalette.HighlightedText, QColor(INK))
    palette.setColor(QPalette.ToolTipBase, QColor(RAIL))
    palette.setColor(QPalette.ToolTipText, QColor(PAPER))
    palette.setColor(QPalette.Link, QColor(MARIGOLD_BRIGHT))
    app.setPalette(palette)

    app.setStyleSheet(APP_QSS)


# ---------------------------------------------------------------------------
# 全局样式表
# ---------------------------------------------------------------------------

_QSS = Template(
    """
QMainWindow, QWidget#gameRoot, QWidget#libraryRoot {
    background: $STAGE;
}

/* ---- 顶栏 ---- */
QFrame#topRail {
    background: $RAIL;
    border: none;
    border-bottom: 1px solid #1D3C35;
}
QLabel#brandTitle {
    color: $PAPER;
    font-size: 17px;
    font-weight: 700;
}
QLabel#topHint {
    color: $SAGE;
    font-size: 11px;
}

/* ---- 页签 ---- */
QTabWidget::pane {
    border: none;
    background: transparent;
}
QTabWidget::tab-bar {
    left: 18px;
}
QTabBar {
    background: transparent;
}
QTabBar::tab {
    background: transparent;
    color: $SAGE;
    padding: 9px 2px 8px 2px;
    margin-right: 26px;
    border: none;
    border-bottom: 2px solid transparent;
    font-size: 13px;
    font-weight: 600;
}
QTabBar::tab:selected {
    color: $PAPER;
    border-bottom: 2px solid $MARIGOLD;
}
QTabBar::tab:hover:!selected {
    color: $PAPER_DIM;
}

/* ---- 页面标题 ---- */
QLabel#pageTitle {
    color: $PAPER;
    font-family: "Noto Serif SC", "Source Han Serif SC", "Songti SC", "SimSun";
    font-size: 36px;
    font-weight: 900;
}
QLabel#pageHint {
    color: $SAGE;
    font-size: 12px;
}
QLabel#sectionLabel {
    color: $PAPER;
    font-size: 12px;
    font-weight: 700;
}
QLabel#fieldLabel {
    color: $SAGE;
    font-size: 11px;
}
QLabel#readoutLabel {
    color: $SAGE;
    font-size: 10px;
}
QLabel#statusText {
    color: $SAGE;
    font-size: 11px;
}
QLabel#modelStatus {
    color: $SAGE;
    font-size: 11px;
}
QLabel#modelStatus[state="ok"] {
    color: $MINT;
}
QLabel#modelStatus[state="bad"] {
    color: $CORAL_BRIGHT;
}
QLabel#modelStatus[state="loading"] {
    color: $MARIGOLD;
}
QFrame#vDivider {
    background: #1E4038;
    min-width: 1px;
    max-width: 1px;
    border: none;
}

/* ---- 记分牌 ---- */
QFrame#scoreBoard {
    background: $PAPER;
    border: 1px solid $PAPER_EDGE;
    border-top: 3px solid $MARIGOLD;
    border-radius: 6px;
}
QLabel#scoreLabel {
    color: $INK_MUTED;
    font-size: 10px;
    font-weight: 700;
}
QLabel#scoreValue {
    color: $INK;
    font-family: "Bahnschrift", "DIN Alternate", "Segoe UI";
    font-size: 28px;
    font-weight: 700;
}
QLabel#scoreValue[accent="true"] {
    color: #B33E22;
}
QFrame#scoreDivider {
    background: $PAPER_EDGE;
    min-width: 1px;
    max-width: 1px;
    border: none;
}

/* ---- 按钮 ---- */
QPushButton {
    background: $PAPER;
    color: $INK;
    border: 1px solid $PAPER_EDGE;
    border-radius: 4px;
    padding: 8px 14px;
    font-size: 13px;
    font-weight: 700;
}
QPushButton:hover {
    background: $PAPER_BRIGHT;
    border-color: #D8BE91;
}
QPushButton:pressed {
    background: $PAPER_DIM;
}
QPushButton:focus {
    border: 2px solid $MARIGOLD;
    padding: 7px 13px;
}
QPushButton:disabled {
    background: #D9C8A6;
    color: #9A8B72;
    border-color: #C9B183;
}
QPushButton#primary {
    background: $MARIGOLD;
    color: $INK;
    border: 2px solid $MARIGOLD;
}
QPushButton#primary:hover {
    background: $MARIGOLD_BRIGHT;
    border-color: $MARIGOLD_BRIGHT;
}
QPushButton#primary:pressed {
    background: #D99B2E;
    border-color: #D99B2E;
}
QPushButton#primary:focus {
    border: 2px solid $PAPER;
}
QPushButton#primary:disabled {
    background: #6B5A3A;
    color: #C9B183;
    border-color: #6B5A3A;
}
QPushButton#danger {
    background: $CORAL_DARK;
    color: $PAPER;
    border: 1px solid $CORAL_DARK;
}
QPushButton#danger:hover {
    background: $CORAL;
    border-color: $CORAL;
}
QPushButton#danger:focus {
    border: 2px solid $CORAL_BRIGHT;
    padding: 7px 13px;
}
QPushButton#danger:disabled {
    background: #4A2A22;
    color: #B58C7E;
    border-color: #4A2A22;
}
QPushButton#ghost {
    background: transparent;
    color: $SAGE;
    border: 1px solid transparent;
}
QPushButton#ghost:hover {
    background: rgba(247, 232, 201, 20);
    color: $PAPER;
    border-color: #2A4A41;
}
QPushButton#ghost:disabled {
    background: transparent;
    color: #6D7F74;
    border-color: transparent;
}

/* ---- 输入 ---- */
QLineEdit {
    background: $PAPER;
    color: $INK;
    border: 1px solid $PAPER_EDGE;
    border-radius: 4px;
    padding: 8px 12px;
    font-size: 13px;
    selection-background-color: $MARIGOLD;
    selection-color: $INK;
}
QLineEdit:hover {
    border-color: #D8BE91;
}
QLineEdit:focus {
    border: 2px solid $MARIGOLD;
    padding: 7px 11px;
    background: $PAPER_BRIGHT;
}
QLineEdit:disabled {
    background: $PAPER_DIM;
    color: $INK_FAINT;
}
QLineEdit#queryEdit {
    font-size: 23px;
    font-weight: 700;
    padding: 11px 16px;
}
QLineEdit#queryEdit:focus {
    border: 2px solid $MARIGOLD;
    padding: 10px 15px;
    background: $PAPER_BRIGHT;
}
QLineEdit#searchEdit {
    padding: 7px 12px;
}
QLineEdit#searchEdit:focus {
    border: 2px solid $MARIGOLD;
    padding: 6px 11px;
}
QLineEdit QToolButton {
    background: transparent;
    border: none;
}

/* ---- 下拉框 ---- */
QComboBox {
    background: $PAPER;
    color: $INK;
    border: 1px solid $PAPER_EDGE;
    border-radius: 4px;
    padding: 7px 30px 7px 12px;
    font-size: 12px;
}
QComboBox:hover {
    border-color: #D8BE91;
}
QComboBox:focus {
    border: 2px solid $MARIGOLD;
    padding: 6px 29px 6px 11px;
}
QComboBox:disabled {
    background: $PAPER_DIM;
    color: $INK_FAINT;
}
QComboBox::drop-down {
    width: 28px;
    border: none;
}
QComboBox::down-arrow {
    image: none;
    width: 0;
    height: 0;
}
QComboBox QAbstractItemView {
    background: $PAPER;
    color: $INK;
    border: 1px solid $PAPER_EDGE;
    outline: none;
    padding: 4px;
    selection-background-color: $MARIGOLD;
    selection-color: $INK;
}
QComboBox QAbstractItemView::item {
    min-height: 26px;
    padding: 2px 8px;
}

/* ---- 判定板 ---- */
QLabel#verdictState {
    font-family: "Noto Serif SC", "Source Han Serif SC", "Songti SC", "SimSun";
    font-size: 40px;
    font-weight: 900;
}
QLabel#verdictName {
    color: $INK;
    font-family: "Noto Serif SC", "Source Han Serif SC", "Songti SC", "SimSun";
    font-size: 27px;
    font-weight: 900;
}
QLabel#verdictDetail {
    color: $INK_MUTED;
    font-size: 12px;
}

/* ---- 奖品票 ---- */
QLabel#candidateName {
    color: $INK;
    font-family: "Noto Serif SC", "Source Han Serif SC", "Songti SC", "SimSun";
    font-size: 20px;
    font-weight: 900;
}
QLabel#candidateMeta {
    color: $INK_MUTED;
    font-size: 11px;
}
QLabel#rankBadge {
    color: $INK;
    font-family: "Bahnschrift", "DIN Alternate", "Segoe UI";
    font-size: 15px;
    font-weight: 700;
}
QLabel#ticketScore {
    color: $INK_MUTED;
    font-family: "Bahnschrift", "DIN Alternate", "Segoe UI";
    font-size: 24px;
    font-weight: 700;
}

/* ---- 空的奖票 ---- */
QFrame#mysteryTicket {
    background: $PAPER;
    border: 2px dashed $PAPER_EDGE;
    border-radius: 8px;
}
QLabel#mysteryMark {
    color: $CORAL;
    font-family: "Noto Serif SC", "Source Han Serif SC", "Songti SC", "SimSun";
    font-size: 54px;
    font-weight: 900;
}
QLabel#mysteryTitle {
    color: $INK;
    font-family: "Noto Serif SC", "Source Han Serif SC", "Songti SC", "SimSun";
    font-size: 24px;
    font-weight: 900;
}
QLabel#mysteryDetail {
    color: $INK_MUTED;
    font-size: 12px;
}

/* ---- 库 / 奖品池 ---- */
QFrame#editorPanel {
    background: $PANEL;
    border: 1px solid #1E4038;
    border-radius: 6px;
}
QLabel#countBadge {
    background: $PAPER;
    color: $INK;
    border: 1px solid $PAPER_EDGE;
    border-radius: 3px;
    padding: 2px 8px;
    font-size: 11px;
    font-weight: 700;
}
QTableWidget#libraryTable {
    background: $PAPER;
    alternate-background-color: $PAPER;
    border: 1px solid $PAPER_EDGE;
    border-radius: 4px;
    color: $INK;
    font-size: 13px;
    gridline-color: transparent;
    outline: none;
    selection-background-color: #F3D49A;
    selection-color: $INK;
}
QTableWidget#libraryTable::item {
    padding: 8px 10px;
    border-bottom: 1px solid #E4D0AB;
}
QTableWidget#libraryTable::item:selected {
    background: #F3D49A;
    color: $INK;
}
QTableWidget#libraryTable:focus {
    border-color: $MARIGOLD;
}
QTableWidget QScrollBar:vertical {
    background: $PAPER_DIM;
    width: 10px;
    margin: 0;
}
QTableWidget QScrollBar::handle:vertical {
    background: #B49A6F;
    border-radius: 5px;
    min-height: 30px;
}
QTableWidget QScrollBar::handle:vertical:hover {
    background: #9E8256;
}
QTableWidget QScrollBar::add-line:vertical, QTableWidget QScrollBar::sub-line:vertical {
    height: 0;
}
QTableWidget QScrollBar::add-page:vertical, QTableWidget QScrollBar::sub-page:vertical {
    background: transparent;
}
QHeaderView {
    background: $PAPER_DIM;
}
QHeaderView::section {
    background: $PAPER_DIM;
    color: $INK_MUTED;
    border: none;
    border-bottom: 1px solid $PAPER_EDGE;
    padding: 8px 10px;
    font-size: 11px;
    font-weight: 700;
}
QTableCornerButton::section {
    background: $PAPER_DIM;
    border: none;
}
QFrame#emptyState {
    background: $PAPER;
    border: 2px dashed $PAPER_EDGE;
    border-radius: 8px;
}
QLabel#emptyTitle {
    color: $INK;
    font-family: "Noto Serif SC", "Source Han Serif SC", "Songti SC", "SimSun";
    font-size: 24px;
    font-weight: 900;
}
QLabel#emptyDetail {
    color: $INK_MUTED;
    font-size: 12px;
}

/* ---- 滚动条 ---- */
QScrollArea {
    background: transparent;
    border: none;
}
QScrollArea > QWidget > QWidget {
    background: transparent;
}
QScrollBar:vertical {
    background: transparent;
    width: 8px;
    margin: 0;
}
QScrollBar::handle:vertical {
    background: #2A4A41;
    border-radius: 4px;
    min-height: 28px;
}
QScrollBar::handle:vertical:hover {
    background: #3A5A50;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0;
}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
    background: transparent;
}
QScrollBar:horizontal {
    background: transparent;
    height: 8px;
    margin: 0;
}
QScrollBar::handle:horizontal {
    background: #2A4A41;
    border-radius: 4px;
    min-width: 28px;
}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
    width: 0;
}

/* ---- 提示与对话框 ---- */
QToolTip {
    background: $RAIL;
    color: $PAPER;
    border: 1px solid #2A4A41;
    padding: 6px 8px;
    font-size: 11px;
}
QMessageBox {
    background: $PAPER;
}
QMessageBox QLabel {
    color: $INK;
    font-size: 13px;
}
QMessageBox QPushButton {
    min-width: 78px;
    background: $PAPER_DIM;
    color: $INK;
    border: 1px solid $PAPER_EDGE;
}
QMessageBox QPushButton:hover {
    background: #F2DFBB;
}
QMessageBox QPushButton#primary {
    background: $MARIGOLD;
    color: $INK;
    border-color: $MARIGOLD;
}
QMessageBox QPushButton#danger {
    background: $CORAL_DARK;
    color: $PAPER;
    border-color: $CORAL_DARK;
}
"""
)

APP_QSS = _QSS.substitute(
    STAGE=STAGE,
    RAIL=RAIL,
    PANEL=PANEL,
    PAPER=PAPER,
    PAPER_BRIGHT=PAPER_BRIGHT,
    PAPER_DIM=PAPER_DIM,
    PAPER_EDGE=PAPER_EDGE,
    INK=INK,
    INK_MUTED=INK_MUTED,
    INK_FAINT=INK_FAINT,
    MARIGOLD=MARIGOLD,
    MARIGOLD_BRIGHT=MARIGOLD_BRIGHT,
    CORAL=CORAL,
    CORAL_BRIGHT=CORAL_BRIGHT,
    CORAL_DARK=CORAL_DARK,
    MINT=MINT,
    SAGE=SAGE,
)
