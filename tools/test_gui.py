"""GUI 冒烟测试。

以离屏方式创建主窗口，验证两个功能区能正常构建、库读写正常、
检索流程正常，不依赖真实麦克风与模型。

用法：``.venv/bin/python tools/test_gui.py``
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtWidgets import QApplication

from app.library import ProductLibrary
from app.matcher import match


def main() -> int:
    app = QApplication.instance() or QApplication([])

    import tempfile
    tmp = Path(tempfile.mkdtemp()) / "library.json"

    failures = []

    # 1. 库读写
    lib = ProductLibrary(tmp)
    if len(lib) != 0:
        failures.append("初始库应为空")
    lib.add("苹果 iPhone 15", ["苹果手机"])
    lib.add("华为 Mate 60", [])
    if len(lib) != 2:
        failures.append(f"添加后应为 2 条，实际 {len(lib)}")
    if lib.add("苹果 iPhone 15"):
        failures.append("重复添加应被拒绝")
    lib.save()

    lib2 = ProductLibrary(tmp)
    if len(lib2) != 2:
        failures.append(f"重载后应为 2 条，实际 {len(lib2)}")

    # 后续测试统一使用 lib2（MainWindow 持有同一个实例）
    lib = lib2

    # 2. 检索
    results = match("苹果", lib2.items())
    if not results or results[0].item.name != "苹果 iPhone 15":
        failures.append("检索 '苹果' 应命中 iPhone")

    # 3. 主窗口构建
    from app.ui.main_window import MainWindow
    win = MainWindow(lib2)
    if win.tabs.count() != 2:
        failures.append(f"应有 2 个功能区，实际 {win.tabs.count()}")
    if win.tabs.tabText(0) != "猜奖品":
        failures.append(f"第一个标签应为「猜奖品」，实际 {win.tabs.tabText(0)}")
    if win.tabs.tabText(1) != "奖品池":
        failures.append(f"第二个标签应为「奖品池」，实际 {win.tabs.tabText(1)}")

    # 4. 奖品池页渲染
    lib_tab = win.library_tab
    lib_tab.refresh_table()
    if lib_tab.table.rowCount() != 2:
        failures.append(f"奖品池表格应有 2 行，实际 {lib_tab.table.rowCount()}")

    # 5. 识别页：检索并渲染候选卡片
    rec_tab = win.recognize_tab
    rec_tab.query_edit.setText("苹果")
    rec_tab.run_search()
    if len(rec_tab._cards) < 1:
        failures.append("识别页未渲染候选卡片")
    elif "苹果 iPhone 15" not in rec_tab._cards[0].name_label.text():
        failures.append(f"首张卡片应为 iPhone，实际 {rec_tab._cards[0].name_label.text()!r}")
    if rec_tab.verdict.isHidden():
        failures.append("识别页应显示判定铭牌")

    # 5b. 确认猜中必须计分：记分牌 + 按钮 + 票面都要有变化
    import app.logger as app_logger

    original_log_hit = app_logger.log_hit
    app_logger.log_hit = lambda **kwargs: None  # 测试不写真实日志
    try:
        rec_tab.confirm_selection()
    finally:
        app_logger.log_hit = original_log_hit
    if rec_tab.chip_score.text() != "1 / 1":
        failures.append(f"确认后记分牌应为 1 / 1，实际 {rec_tab.chip_score.text()!r}")
    if rec_tab.btn_confirm.text() != "已记录":
        failures.append(f"确认后按钮应显示「已记录」，实际 {rec_tab.btn_confirm.text()!r}")
    if not rec_tab._cards or not rec_tab._cards[0]._hit:
        failures.append("确认后首张候选票应变成猜中样式")

    # 6. 库变更信号联动
    received = []
    win.library_tab.library_changed.connect(lambda: received.append(1))
    lib_tab.on_add.__self__  # noqa - 仅确认方法存在
    lib_tab.edit_name.setText("小米 14")
    lib_tab.edit_alias.setText("小米手机")
    lib_tab.on_add()
    if not received:
        failures.append("添加后应发出 library_changed 信号")
    if len(lib) != 3:
        failures.append(f"添加后应为 3 条，实际 {len(lib)}")

    # 7. 空格快捷键（曾因 QGuiApplication.focusWidget 不存在而崩溃）
    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtGui import QKeyEvent

    calls = []

    def fake_toggle() -> None:
        calls.append(1)

    original_toggle = rec_tab.toggle_record
    rec_tab.toggle_record = fake_toggle  # type: ignore[method-assign]
    try:
        rec_tab.keyPressEvent(QKeyEvent(QEvent.KeyPress, Qt.Key_Space, Qt.NoModifier))
        if len(calls) != 1:
            failures.append(f"空格应触发一次录音切换，实际 {len(calls)} 次")

        # 光标在输入框里时空格应该只是输入空格，不触发录音
        win.show()
        app.processEvents()
        rec_tab.query_edit.setFocus()
        app.processEvents()
        rec_tab.keyPressEvent(QKeyEvent(QEvent.KeyPress, Qt.Key_Space, Qt.NoModifier))
        if len(calls) != 1:
            failures.append("输入框聚焦时空格不应触发录音")
    except Exception as exc:  # noqa: BLE001
        failures.append(f"空格快捷键异常：{type(exc).__name__}: {exc}")
    finally:
        rec_tab.toggle_record = original_toggle  # type: ignore[method-assign]

    win.close()
    app.processEvents()

    print("=" * 60)
    if failures:
        for f in failures:
            print("FAIL:", f)
    else:
        print("全部通过：库读写 / 检索 / 主窗口 / 奖品池页 / 猜奖品页 / 确认计分 / 信号联动 / 空格快捷键")
    print("=" * 60)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
