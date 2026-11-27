"""统一的中文对话框。

Qt 自带的 Yes / No 按钮在没有加载翻译时是英文，和界面语言不一致；而且
「确定 / 取消」也没有说清楚要发生什么。这里用按钮文字直接说明动作，
并去掉系统自带的蓝色问号图标 —— 深色机身上它太跳了。
"""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QMessageBox, QWidget


def _box(parent: Optional[QWidget], title: str, text: str) -> QMessageBox:
    box = QMessageBox(parent)
    box.setWindowTitle(title)
    box.setText(text)
    box.setTextFormat(Qt.PlainText)
    box.setIcon(QMessageBox.NoIcon)
    return box


def ask(
    parent: Optional[QWidget],
    title: str,
    text: str,
    confirm: str,
    cancel: str = "取消",
    *,
    destructive: bool = False,
    default_confirm: bool = False,
) -> bool:
    """问一个具体问题，按钮直接写动作。返回是否点了确认。"""
    box = _box(parent, title, text)
    confirm_button = box.addButton(confirm, QMessageBox.AcceptRole)
    cancel_button = box.addButton(cancel, QMessageBox.RejectRole)
    confirm_button.setObjectName("danger" if destructive else "primary")
    for button in (confirm_button, cancel_button):
        button.style().unpolish(button)
        button.style().polish(button)
    box.setEscapeButton(cancel_button)
    box.setDefaultButton(confirm_button if default_confirm else cancel_button)
    box.exec()
    return box.clickedButton() is confirm_button


def alert(parent: Optional[QWidget], title: str, text: str, button: str = "知道了") -> None:
    """报告一件事，只需要一个按钮。"""
    box = _box(parent, title, text)
    box.addButton(button, QMessageBox.AcceptRole)
    box.exec()


def notify(parent: Optional[QWidget], title: str, text: str, button: str = "知道了") -> None:
    """告知结果，措辞比 alert 轻。"""
    alert(parent, title, text, button)
