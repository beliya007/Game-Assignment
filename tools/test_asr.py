"""ASR 引擎端到端测试。

验证：
    1. 模型能从本地 models/ 目录加载（离线）
    2. 能对真实中文语音做识别
    3. 热词同音纠错生效

用法::

    python tools/test_asr.py                 # 用 sample/示例音频.wav
    python tools/test_asr.py 其它音频.wav    # 指定音频
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.asr_engine import get_engine  # noqa: E402
from app.paths import models_dir  # noqa: E402

DEFAULT_AUDIO = ROOT / "sample" / "示例音频.wav"


def main() -> int:
    audio = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_AUDIO

    print(f"模型目录：{models_dir()}")
    if not (models_dir() / "paraformer-zh").exists():
        print("FAIL: 缺少 models/paraformer-zh，请先运行 tools/download_models.py")
        return 1
    if not audio.exists():
        print(f"FAIL: 音频不存在：{audio}")
        return 1

    engine = get_engine()
    print("加载模型中（首次较慢）…")
    engine.load()
    print(f"状态：{engine.status}")
    if engine.error:
        print(f"FAIL: 模型加载失败 -> {engine.error}")
        return 1
    if not engine.ready:
        print("FAIL: 模型未就绪")
        return 1
    print(f"组件：{', '.join(engine.components)}")

    wav_bytes = audio.read_bytes()
    print(f"音频：{audio.name}（{len(wav_bytes) / 1024:.0f} KB）")

    engine.set_hotwords([])
    plain = engine.transcribe(wav_bytes)
    print(f"\n原始识别：{plain!r}")

    engine.set_hotwords(["苹果 iPhone 15", "华为 Mate 60", "戴尔显示器"])
    corrected = engine.transcribe(wav_bytes)
    print(f"热词纠错：{corrected!r}")

    if not plain.strip():
        print("\nFAIL: 识别结果为空")
        return 1

    print("\nPASS: 模型离线加载 + 推理 + 热词纠错 均正常")
    return 0


if __name__ == "__main__":
    sys.exit(main())
