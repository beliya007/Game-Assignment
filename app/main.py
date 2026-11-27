"""程序入口。

启动流程：
    1. 强制各依赖库进入离线模式
    2. 加载产品库
    3. 立即显示主窗口（不让模型加载阻塞界面）
    4. 后台线程加载语音模型，就绪后回调更新状态
"""

from __future__ import annotations

import sys
import traceback

from .paths import configure_offline_env

configure_offline_env()


def main() -> int:
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication, QMessageBox

    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    app = QApplication(sys.argv)
    app.setApplicationName("产品语音检索")

    # 全局异常兜底，避免现场因一个未捕获异常直接退出
    def excepthook(exc_type, exc_value, exc_tb):
        text = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
        try:
            from .logger import log_error
            log_error("未捕获异常", text)
        except Exception:
            pass
        try:
            if sys.stderr is not None:  # 打包成窗口程序后 stderr 为 None
                sys.stderr.write(text)
        except Exception:
            pass
        QMessageBox.critical(None, "程序异常", f"发生未处理的错误：\n\n{exc_value}")

    sys.excepthook = excepthook

    from .library import ProductLibrary
    from .ui.main_window import MainWindow

    library = ProductLibrary()
    window = MainWindow(library)
    window.library_tab.library_changed.connect(window.on_library_changed)
    window.show()

    # 后台加载 ASR 模型
    from .asr_engine import get_engine, load_engine_async

    engine = get_engine()

    def on_status(status: str, error):
        window.recognize_tab.set_model_status(status, error)
        try:
            from .logger import log_event
            if error:
                log_event("模型加载失败", error)
            else:
                log_event("模型就绪")
                # 把库内名称注入热词
                engine.set_hotwords(library.hotwords())
        except Exception:
            pass

    load_engine_async(on_status)

    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
