"""录音链路测试。

验证：
    1. 能枚举出输入设备
    2. 能打开麦克风并录到一小段音频（WAV 头正确）
    3. **系统默认设备失效时能自动降级**到其它设备（现场最常见的故障）
    4. 一个设备都没有时给出可操作的错误提示

用法::

    python tools/test_audio.py           # 需要真实麦克风
    python tools/test_audio.py --no-mic  # 只跑不依赖硬件的用例
"""

from __future__ import annotations

import io
import sys
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.recorder import Recorder, RecorderError, list_input_devices  # noqa: E402

failures: list[str] = []


def check(label: str, ok: bool, detail: str = "") -> None:
    print(f"[{'OK  ' if ok else 'FAIL'}] {label}" + (f"  -> {detail}" if detail else ""))
    if not ok:
        failures.append(label)


def main() -> int:
    only_static = "--no-mic" in sys.argv

    print("=" * 64)
    print("1. 设备枚举")
    print("=" * 64)
    devices = list_input_devices()
    check("至少检测到一个输入设备", bool(devices), f"{len(devices)} 个")
    for device in devices[:10]:
        print(f"       [{device.index}] {device.name}（{device.hostapi}）"
              f" 默认 {device.default_samplerate:.0f} Hz")

    print()
    print("=" * 64)
    print("2. 一个设备都没有时的提示")
    print("=" * 64)
    import app.recorder as recorder_module

    original = recorder_module.list_input_devices
    try:
        recorder_module.list_input_devices = lambda: []
        recorder = Recorder()
        try:
            recorder.start()
            check("无设备时报错", False, "居然没报错")
        except RecorderError as exc:
            message = str(exc)
            check("无设备时报错", "未检测到" in message, message.splitlines()[0])
    finally:
        recorder_module.list_input_devices = original

    if only_static or not devices:
        print("\n跳过需要真实麦克风的用例")
        return 1 if failures else 0

    print()
    print("=" * 64)
    print("3. 打开默认麦克风试录")
    print("=" * 64)
    recorder = Recorder()
    try:
        recorder.start()
        import time

        time.sleep(0.6)
        wav = recorder.stop()
        with wave.open(io.BytesIO(wav), "rb") as handle:
            frames = handle.getnframes()
            rate = handle.getframerate()
            channels = handle.getnchannels()
        seconds = frames / rate if rate else 0
        check("录到音频", len(wav) > 1000, f"{len(wav)} 字节")
        check("采样率有效", rate >= 8000, f"{rate} Hz")
        check("单声道", channels == 1, f"{channels}")
        check("录音时长合理", 0.3 <= seconds <= 1.5, f"{seconds:.2f}s")
        used = recorder.active_device
        check("记录实际设备", used is not None, used.label if used else "无")
    except RecorderError as exc:
        check("打开麦克风", False, str(exc).replace("\n", " / "))
    finally:
        try:
            recorder.stop()
        except Exception:  # noqa: BLE001
            pass

    print()
    print("=" * 64)
    print("4. 系统默认设备失效时的自动降级")
    print("=" * 64)
    try:
        import sounddevice as sd

        saved = sd.default.device
        try:
            sd.default.device = (-1, -1)  # 模拟"默认录音设备无效"
            fallback = Recorder()
            fallback.start()
            import time

            time.sleep(0.4)
            wav = fallback.stop()
            check("默认设备无效仍能录音", len(wav) > 1000, f"{len(wav)} 字节")
            used = fallback.active_device
            check("自动选到可用设备", used is not None, used.label if used else "无")
        finally:
            sd.default.device = saved
    except RecorderError as exc:
        check("默认设备无效仍能录音", False, str(exc).replace("\n", " / "))
    except Exception as exc:  # noqa: BLE001
        check("默认设备无效仍能录音", False, f"{type(exc).__name__}: {exc}")

    print()
    print("=" * 64)
    if failures:
        for item in failures:
            print("FAIL:", item)
        print(f"共 {len(failures)} 项失败")
    else:
        print("全部通过")
    print("=" * 64)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
