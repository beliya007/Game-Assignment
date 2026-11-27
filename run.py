#!/usr/bin/env python3
"""程序启动脚本。

源码运行时：``python run.py``
打包后：``产品语音检索.exe``

诊断模式（打包后排查现场问题用）：

* ``产品语音检索.exe --selftest``  路径 / 库 / 匹配 / 模型 / 识别全套自检
* ``产品语音检索.exe --guitest``    离屏构建主窗口，验证 Qt 是否正常
"""

from __future__ import annotations

import multiprocessing
import sys


def main() -> int:
    # Windows 下打包成 exe 后必须走 Freeze 支持，否则子进程会重复启动程序
    multiprocessing.freeze_support()

    # 诊断模式不需要完整 GUI 环境，必须在导入 app.main 之前分流
    if "--selftest" in sys.argv:
        from app.selftest import run_selftest

        return run_selftest()

    if "--guitest" in sys.argv:
        from app.selftest import run_gui_smoke

        return run_gui_smoke()

    if "--record-test" in sys.argv:
        from app.diagnostics import run_record_test

        return run_record_test(
            _arg_float(sys.argv, "--seconds", 4.0),
            _arg_int(sys.argv, "--device", None),
        )

    from app.main import main as app_main

    return app_main()


def _arg_value(argv: list[str], flag: str) -> str | None:
    for index, item in enumerate(argv):
        if item == flag and index + 1 < len(argv):
            return argv[index + 1]
    return None


def _arg_float(argv: list[str], flag: str, default: float) -> float:
    value = _arg_value(argv, flag)
    try:
        return float(value) if value is not None else default
    except ValueError:
        return default


def _arg_int(argv: list[str], flag: str, default: int | None) -> int | None:
    value = _arg_value(argv, flag)
    try:
        return int(value) if value is not None else default
    except ValueError:
        return default


if __name__ == "__main__":
    sys.exit(main())
