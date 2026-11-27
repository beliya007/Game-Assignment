"""录音 + 识别 一键诊断（源码运行时用）。

和打包后 exe 的 ``--record-test`` 是同一套逻辑，方便开发者直接用 venv 跑。

用法::

    python tools/record_test.py                    # 录 4 秒，自动选设备
    python tools/record_test.py --seconds 6        # 录 6 秒
    python tools/record_test.py --device 4         # 指定设备序号
    python tools/record_test.py --list             # 只列设备
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.diagnostics import run_record_test  # noqa: E402
from app.recorder import list_input_devices  # noqa: E402


def main() -> int:
    argv = sys.argv[1:]

    if "--list" in argv:
        devices = list_input_devices()
        if not devices:
            print("未检测到任何输入设备")
            return 0
        print(f"检测到 {len(devices)} 个输入设备：")
        for device in devices:
            print(
                f"  [{device.index}] {device.name}（{device.hostapi}）"
                f" 默认 {device.default_samplerate:.0f} Hz / {device.channels} 通道"
            )
        return 0

    def value(flag: str) -> str | None:
        for index, item in enumerate(argv):
            if item == flag and index + 1 < len(argv):
                return argv[index + 1]
        return None

    seconds_text = value("--seconds")
    device_text = value("--device")
    seconds = float(seconds_text) if seconds_text else 4.0
    device = int(device_text) if device_text else None
    return run_record_test(seconds, device)


if __name__ == "__main__":
    sys.exit(main())
