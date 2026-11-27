"""热词纠错效果对照实验。

用 sample/示例音频.wav 做两次识别：

    A. 不带热词（原始识别）
    B. 带库内热词（文本级同音纠错）

打印差异，直观看出「库里的名字让识别更准」。

用法::

    python tools/debug_hw.py            # 默认示例音频
    python tools/debug_hw.py 我的.wav
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.asr_engine import get_engine  # noqa: E402

DEFAULT_AUDIO = ROOT / "sample" / "示例音频.wav"

# 现场库里的产品名（可自行替换成真实库）
HOTWORDS = [
    "苹果 iPhone 15",
    "苹果手机",
    "华为 Mate 60",
    "戴尔显示器",
    "小米 14",
    "达摩院",
    "语音识别",
]


def main() -> int:
    audio = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_AUDIO
    if not audio.exists():
        print(f"音频不存在：{audio}")
        return 1

    engine = get_engine()
    engine.load()
    print(f"模型状态：{engine.status}")
    if not engine.ready:
        print(f"模型不可用：{engine.error}")
        return 1
    print(f"组件：{', '.join(engine.components)}")

    wav = audio.read_bytes()

    print("\n=== A. 无热词（原始识别）===", flush=True)
    engine.set_hotwords([])
    raw = engine.transcribe(wav)
    print(f"结果：{raw!r}", flush=True)

    print("\n=== B. 带热词（同音纠错后）===", flush=True)
    engine.set_hotwords(HOTWORDS)
    fixed = engine.transcribe(wav)
    print(f"结果：{fixed!r}", flush=True)

    print("\n=== 差异 ===", flush=True)
    if raw == fixed:
        print("两次结果相同（说明原识别已经正确，或热词与音频内容无关）")
    else:
        print(f"原始：{raw}")
        print(f"纠正：{fixed}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
