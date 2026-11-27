"""生成界面预览图（离屏渲染，不需要显示器）。

用法::

    python tools/ui_preview.py            # 输出到 docs/preview-*.png

会渲染猜奖品的待机、录音、猜中、差一点、没猜中，以及奖品池页。
Qt 的 offscreen 平台不会自动加载 Windows 字体，所以这里显式指向
系统字体目录，否则中文会变成方框。
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", str(Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"))

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from app.library import ProductLibrary  # noqa: E402
from app.ui.main_window import MainWindow  # noqa: E402

OUT = ROOT / "docs"
SAMPLE = ROOT / "sample" / "示例产品库.txt"


def save(window: MainWindow, name: str) -> Path:
    app = QApplication.instance()
    if app is not None:
        app.processEvents()
    path = OUT / f"preview-{name}.png"
    window.grab().save(str(path))
    print(f"已生成 {path}")
    return path


def clear_confetti(tab) -> None:
    overlay = getattr(tab, "_confetti", None)
    if overlay is not None:
        overlay._particles = []
        overlay._timer.stop()
        overlay.hide()


def main() -> int:
    import tempfile

    OUT.mkdir(parents=True, exist_ok=True)
    app = QApplication.instance() or QApplication([])

    library = ProductLibrary(Path(tempfile.mkdtemp()) / "library.json")
    names = []
    if SAMPLE.exists():
        names = [
            line.strip()
            for line in SAMPLE.read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.startswith("#")
        ]
    for name in names[:40]:
        alias_map = {
            "苹果 iPhone 15 Pro Max": ["苹果手机", "iphone15"],
            "苹果 iPhone 15": ["苹果手机"],
            "苹果 AirPods Pro 2": ["苹果耳机", "airpods"],
            "华为 Mate 60 Pro": ["华为手机"],
            "小米 14 Ultra": ["小米手机"],
            "戴尔 U2723QE 显示器": ["戴尔显示器"],
            "索尼 WH-1000XM5 耳机": ["索尼耳机"],
        }
        library.add(name, alias_map.get(name, []), source="import")

    window = MainWindow(library)
    window.resize(1240, 800)
    window.show()
    app.processEvents()

    tab = window.recognize_tab
    tab.set_model_status("语音模型就绪", None)
    app.processEvents()
    clear_confetti(tab)
    save(window, "idle")

    # 录音中
    tab.btn_record.set_state(tab.btn_record.STATE_RECORDING)
    tab.key_hint.setText("说完再按一下，或按空格键")
    tab.level_bar.setValue(64)
    tab.elapsed_label.setText("00:03")
    tab.status.setText("正在听你说… 00:03")
    tab.verdict.set_content("busy", "正在听…", "说出奖品名", "说完按空格，马上揭晓")
    tab._set_empty_candidates("正在听…", "说出奖品名，马上揭晓。")
    app.processEvents()
    save(window, "recording")

    # 猜中
    tab._set_recording_ui(False)
    tab.key_hint.setText("点一下，或按空格键")
    tab.level_bar.setValue(0)
    tab.elapsed_label.setText("00:00")
    tab.query_edit.setText("苹果十五pro max")
    tab.run_search()
    tab.confirm_selection()
    QTest.qWait(240)
    save(window, "hit")

    # 差一点
    clear_confetti(tab)
    tab.query_edit.setText("苹果 16")
    tab.run_search()
    app.processEvents()
    save(window, "near")

    # 没猜中
    clear_confetti(tab)
    tab.query_edit.setText("完全不存在的奖品")
    tab.run_search()
    app.processEvents()
    save(window, "miss")

    # 奖品池
    window.tabs.setCurrentIndex(1)
    window.library_tab.table.selectRow(0)
    app.processEvents()
    save(window, "library")

    window.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
