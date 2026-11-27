"""窗口程序的控制台/弹窗辅助。

PyInstaller 用 ``console=False`` 打包后 ``sys.stdout`` 是 None，
``print`` 会直接抛 AttributeError。诊断模式（``--selftest`` /
``--record-test`` / ``--guitest``）既要能在 cmd 里看输出，也要能在
双击运行时把结论告诉现场人员，所以集中在这里处理。
"""

from __future__ import annotations

import os
import sys
from typing import Iterable


def ensure_output() -> None:
    """让 stdout 可用：优先附着父进程控制台，否则留待弹窗兜底。"""
    if sys.stdout is not None:
        return
    try:
        import ctypes

        if ctypes.windll.kernel32.AttachConsole(-1):
            # 控制台是什么代码页就用什么编码，否则中文会变乱码
            codepage = ctypes.windll.kernel32.GetConsoleOutputCP()
            encoding = f"cp{codepage}" if codepage else "utf-8"
            sys.stdout = open(  # noqa: SIM115 - 需要长期持有
                "CONOUT$", "w", encoding=encoding, errors="replace", buffering=1
            )
            sys.stderr = sys.stdout
    except Exception:  # noqa: BLE001 - 没有控制台就算了
        pass


def print_line(text: str) -> None:
    """打印一行；stdout 不可用时静默忽略。"""
    try:
        print(text, flush=True)
    except Exception:  # noqa: BLE001
        pass


def show_dialog(title: str, lines: Iterable[str], warn: bool = False) -> None:
    """没有控制台时用消息框把结论给现场人员看。

    自动化调用方（CI / 打包校验）通常也没有控制台，为了不把它们卡死，
    设置 ``PRODUCT_SELFTEST_NO_DIALOG=1`` 可跳过弹窗；否则弹窗 60 秒自动关闭。
    """
    if sys.stdout is not None:
        return
    if os.environ.get("PRODUCT_SELFTEST_NO_DIALOG") == "1":
        return
    body = "\n".join(lines)[-1800:]
    try:
        import ctypes

        flag = 0x30 if warn else 0x40  # MB_ICONWARNING / MB_ICONINFORMATION
        try:
            # MessageBoxTimeoutW 未文档化但各版本 Windows 都稳定可用
            ctypes.windll.user32.MessageBoxTimeoutW(0, body, title, flag, 0, 60000)
        except Exception:  # noqa: BLE001
            ctypes.windll.user32.MessageBoxW(0, body, title, flag)
    except Exception:  # noqa: BLE001
        pass
