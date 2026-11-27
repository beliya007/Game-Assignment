"""打包产物自检（放进 exe 内运行）。

在现场机器上验证打包环境是否正常，用 ``--selftest`` 触发::

    产品语音检索.exe --selftest

检查项：

1. 冻结环境的路径解析（exe 同级目录 / 解包资源目录）
2. 产品库读写与模糊匹配（用临时库，不碰现场真实数据）
3. 热词同音纠错
4. ASR 模型加载与真实音频识别

结果同时打印到控制台并写入 ``data/selftest.txt``，便于现场留档。
"""

from __future__ import annotations

import os
import sys
import traceback

from .console import ensure_output, print_line, show_dialog

LINES: list[str] = []
FAILED: list[str] = []


def _ensure_output() -> None:
    """打包成窗口程序后没有控制台，从 cmd 运行 --selftest 时要接上它。"""
    ensure_output()


def _show_fallback_dialog() -> None:
    """没有控制台时用消息框把自检结果给现场人员看。"""
    show_dialog("产品语音检索 - 自检", LINES[-16:], warn=bool(FAILED))


def _log(text: str) -> None:
    LINES.append(text)
    print_line(text)


def _check(label: str, ok: bool, detail: str = "") -> None:
    mark = "OK  " if ok else "FAIL"
    _log(f"[{mark}] {label}" + (f"  -> {detail}" if detail else ""))
    if not ok:
        FAILED.append(label)


def run_gui_smoke() -> int:
    """离屏构建主窗口，验证打包后的 Qt 能起来（``--guitest`` 触发）。

    打包成窗口程序后，Qt 缺 DLL / 缺平台插件都只会「闪退」，看不到任何
    提示。这个模式把窗口建出来再关掉，把结论打印/落盘，便于定位问题。
    """
    _ensure_output()
    import os

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

    _log("=" * 60)
    _log("产品语音检索 - GUI 冒烟测试")
    _log("=" * 60)
    try:
        from PySide6.QtWidgets import QApplication

        _log("[OK  ] import PySide6.QtWidgets")

        from app.library import ProductLibrary
        from app.paths import data_dir
        from app.ui.main_window import MainWindow

        _log("[OK  ] import MainWindow")

        application = QApplication.instance() or QApplication([])
        _log("[OK  ] QApplication 构建")

        window = MainWindow(ProductLibrary(data_dir() / "guitest-library.json"))
        tabs = [window.tabs.tabText(i) for i in range(window.tabs.count())]
        _log(f"[OK  ] 主窗口构建，页签：{tabs}")
        window.close()
        application.processEvents()
        _log("GUI 冒烟测试通过")
        ok = True
    except Exception as exc:  # noqa: BLE001
        _log(f"[FAIL] {type(exc).__name__}: {exc}")
        _log(traceback.format_exc())
        ok = False

    try:
        from app.paths import data_dir as _data_dir

        (_data_dir() / "guitest.txt").write_text("\n".join(LINES), encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass

    _show_fallback_dialog()
    return 0 if ok else 1


def run_selftest() -> int:
    _ensure_output()

    _log("=" * 60)
    _log("产品语音检索 - 打包环境自检")
    _log("=" * 60)

    # 1. 路径
    try:
        from app.paths import base_dir, data_dir, is_frozen, models_dir, resource_path

        _log(f"冻结状态     : {is_frozen()}")
        _log(f"可写根目录   : {base_dir()}")
        _log(f"数据目录     : {data_dir()}")
        _log(f"模型目录     : {models_dir()}")
        _check("模型目录存在", models_dir().exists(), str(models_dir()))
        for sub, required in (("paraformer-zh", True), ("vad", False), ("ct-punct", False)):
            path = models_dir() / sub
            found = path.exists() and any(path.glob("*.onnx"))
            _check(f"模型 {sub}", found or not required, "缺失（可选）" if not required and not found else str(path))
        sample = resource_path("sample", "示例音频.wav")
        _log(f"示例音频     : {sample}")
    except Exception as exc:  # noqa: BLE001
        _check("路径检查", False, str(exc))
        traceback.print_exc()

    # 2. 库与匹配（用 data/ 下的临时库，绝不写入现场真实数据）
    try:
        from app.library import ProductLibrary
        from app.matcher import match
        from app.paths import data_dir

        probe = data_dir() / "selftest-library.json"
        try:
            library = ProductLibrary(probe)
            library.clear()
            library.add("苹果 iPhone 15 Pro Max", ["苹果手机"])
            library.add("华为 Mate 60 Pro")
            library.save()
            reloaded = ProductLibrary(probe)
            _check("库读写", len(reloaded) == 2, f"{len(reloaded)} 条")

            results = match("苹裹", reloaded.items())
            top = results[0].item.name if results else "(无)"
            _check("同音字匹配", top == "苹果 iPhone 15 Pro Max", top)
        finally:
            for leftover in (probe, probe.with_suffix(".json.tmp")):
                try:
                    leftover.unlink(missing_ok=True)
                except OSError:
                    pass
    except Exception as exc:  # noqa: BLE001
        _check("库/匹配", False, str(exc))
        traceback.print_exc()

    # 3. 热词纠错
    try:
        from app.hotwords import correct_with_hotwords

        corrected = correct_with_hotwords("苹裹手机怎么样", ["苹果", "苹果手机", "华为手机"])
        _check("热词同音纠错", "苹果手机" in corrected, corrected)
    except Exception as exc:  # noqa: BLE001
        _check("热词同音纠错", False, str(exc))

    # 4. 麦克风（现场最常见的故障点：默认设备无效/权限被拒）
    try:
        from app.recorder import Recorder, RecorderError, list_input_devices

        devices = list_input_devices()
        _check("检测到输入设备", bool(devices), f"{len(devices)} 个")
        for device in devices[:8]:
            _log(f"       - [{device.index}] {device.name}（{device.hostapi}）")
        if devices:
            recorder = Recorder()
            try:
                used = recorder.probe(0.25)
                _check("打开麦克风试录", True, used)
            except RecorderError as exc:
                _check("打开麦克风试录", False, str(exc).replace("\n", " / "))
    except Exception as exc:  # noqa: BLE001
        _check("麦克风检查", False, str(exc))
        traceback.print_exc()

    # 5. ASR
    try:
        from app.asr_engine import get_engine
        from app.paths import models_dir, resource_path

        engine = get_engine()
        engine.load()
        _check("ASR 模型加载", engine.ready, engine.status)
        if engine.error:
            _log(f"       错误：{engine.error}")
        if engine.ready:
            _log(f"       组件：{', '.join(engine.components)}")
            audio = resource_path("sample", "示例音频.wav")
            if audio.exists():
                text = engine.transcribe(audio.read_bytes())
                _check("真实音频识别", bool(text.strip()), repr(text))
            else:
                _log(f"       示例音频不存在，改用静音验证链路：{audio}")
                import io
                import wave

                import numpy as np

                buffer = io.BytesIO()
                with wave.open(buffer, "wb") as handle:
                    handle.setnchannels(1)
                    handle.setsampwidth(2)
                    handle.setframerate(16000)
                    handle.writeframes(np.zeros(16000, dtype=np.int16).tobytes())
                try:
                    engine.transcribe(buffer.getvalue())
                    _check("推理链路", True, "静音输入未报错")
                except Exception as exc:  # noqa: BLE001
                    _check("推理链路", False, str(exc))
    except Exception as exc:  # noqa: BLE001
        _check("ASR", False, str(exc))
        traceback.print_exc()

    _log("=" * 60)
    if FAILED:
        _log(f"自检未通过，共 {len(FAILED)} 项：{', '.join(FAILED)}")
    else:
        _log("自检全部通过")

    try:
        from app.paths import data_dir

        out = data_dir() / "selftest.txt"
        out.write_text("\n".join(LINES), encoding="utf-8")
        _log(f"\n自检结果已写入：{out}")
    except Exception:  # noqa: BLE001
        pass

    _show_fallback_dialog()
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(run_selftest())
