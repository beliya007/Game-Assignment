"""录音诊断：录一段话 → 识别 → 打印设备/音量/文本。

现场反馈「识别不准」时，让用户跑::

    产品语音检索.exe --record-test
    产品语音检索.exe --record-test --seconds 6

输出会直接告诉我们是麦克风选错、声音太小，还是模型识别的问题；
录音同时存到 ``data/last.wav``，可以让用户回传。
"""

from __future__ import annotations

import json
import time
from typing import List, Optional

from .console import ensure_output, print_line, show_dialog


def _run(seconds: float, device: Optional[int]) -> List[str]:
    from .asr_engine import get_engine
    from .paths import data_dir
    from .recorder import Recorder, RecorderError, list_input_devices

    lines: List[str] = []

    def log(text: str) -> None:
        lines.append(text)
        print_line(text)

    log("=" * 60)
    log("产品语音检索 - 录音诊断")
    log("=" * 60)

    devices = list_input_devices()
    log(f"输入设备：{len(devices)} 个")
    for item in devices:
        log(f"  [{item.index}] {item.name}（{item.hostapi}）")

    recorder = Recorder()
    if device is not None:
        recorder.set_device(device)

    log("")
    log(f"请用平时的音量说话，录音 {seconds:.0f} 秒……")
    try:
        recorder.start()
    except RecorderError as exc:
        log(f"[FAIL] 打开麦克风失败：{exc}")
        return lines

    used = recorder.active_device
    log(f"使用设备：{used.label if used else '默认设备'} @ {recorder.active_rate} Hz")
    time.sleep(seconds)
    wav = recorder.stop()
    peak = recorder.last_peak
    log(f"录音长度：{len(wav)} 字节，峰值 {peak:.4f}")

    if not wav:
        log("[FAIL] 没录到任何音频")
        return lines

    try:
        path = data_dir() / "last.wav"
        path.write_bytes(wav)
        log(f"录音已保存：{path}")
    except OSError:
        path = None

    if peak < 0.02:
        log("[WARN] 音量偏低：可能选错麦克风、麦克风静音，或离麦克风太远")

    engine = get_engine()
    log("")
    log("加载语音模型……")
    engine.load()
    if not engine.ready:
        log(f"[FAIL] 模型不可用：{engine.error}")
        return lines
    log(f"模型组件：{', '.join(engine.components)}")

    engine.set_hotwords([])
    text = engine.transcribe(wav)
    log("")
    log(f"识别结果：{text!r}")

    try:
        from .library import ProductLibrary
        from .matcher import match

        library = ProductLibrary()
        if len(library):
            engine.set_hotwords(library.hotwords())
            corrected = engine.transcribe(wav)
            if corrected != text:
                log(f"热词纠错：{corrected!r}")
            results = match(corrected, library.items())
            for item in results[:5]:
                log(f"  {item.score:5.1f}  {item.item.name}")
            if not results:
                log("  产品库中没有匹配到")
        else:
            log("（产品库为空，跳过热词与匹配）")
    except Exception as exc:  # noqa: BLE001
        log(f"[WARN] 匹配阶段出错：{exc}")

    try:
        meta = {
            "time": time.strftime("%Y-%m-%d %H:%M:%S"),
            "device": used.label if used else None,
            "rate": recorder.active_rate,
            "peak": round(peak, 4),
            "text": text,
        }
        (data_dir() / "last.json").write_text(
            json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    except OSError:
        pass

    return lines


def run_record_test(seconds: float = 4.0, device: Optional[int] = None) -> int:
    """执行录音诊断，返回退出码。"""
    ensure_output()
    lines = _run(max(1.0, seconds), device)
    failed = any("[FAIL]" in line for line in lines)
    print_line("")
    show_dialog(
        "产品语音检索 - 录音诊断",
        [line for line in lines if line][-20:],
        warn=failed,
    )
    return 1 if failed else 0
