"""打包产物验证脚本。

在**打包之后**运行，验证产物真的能用：

    1. 目录结构完整（exe / models / 说明）
    2. exe 的 --selftest 自检通过
    3. 库读写与模糊匹配正常
    4. ASR 模型能离线加载并识别真实音频
    5. GUI 能以离屏方式构建

用法：``python tools/verify_build.py``
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parent.parent
APP_NAME = "产品语音检索"
DIST = ROOT / "dist" / APP_NAME
EXE = DIST / f"{APP_NAME}.exe"

sys.path.insert(0, str(ROOT))

failures: list[str] = []


def check(label: str, ok: bool, detail: str = "") -> None:
    print(f"[{'OK  ' if ok else 'FAIL'}] {label}" + (f"  -> {detail}" if detail else ""))
    if not ok:
        failures.append(label)


def main() -> int:
    if not DIST.exists():
        print(f"FAIL: 未找到打包产物 {DIST}，请先运行 python build/build_exe.py")
        return 1

    print("=" * 64)
    print("1. 产物结构")
    print("=" * 64)
    check("主程序存在", EXE.exists(), str(EXE))
    check("使用说明存在", (DIST / "使用说明.txt").exists())
    for sub in ("paraformer-zh", "vad", "ct-punct"):
        directory = DIST / "models" / sub
        has_onnx = directory.exists() and any(directory.glob("*.onnx"))
        check(f"models/{sub}", has_onnx, str(directory))
    if EXE.exists():
        size = EXE.stat().st_size / 1024 / 1024
        total = sum(p.stat().st_size for p in DIST.rglob("*") if p.is_file()) / 1024 / 1024
        print(f"       exe {size:.1f} MB，整个目录 {total:.0f} MB")

    print()
    print("=" * 64)
    print("2. exe --selftest")
    print("=" * 64)
    if EXE.exists():
        report = DIST / "data" / "selftest.txt"
        report.unlink(missing_ok=True)
        env = dict(os.environ, PRODUCT_SELFTEST_NO_DIALOG="1")
        result = subprocess.run([str(EXE), "--selftest"], capture_output=True, env=env)
        # exe 的控制台输出编码取决于代码页，直接读 UTF-8 的自检报告更可靠
        if report.exists():
            lines = report.read_text(encoding="utf-8", errors="replace").splitlines()
            for line in lines[-8:]:
                print(f"       {line}")
        else:
            print("       未生成 data/selftest.txt")
        check("selftest 退出码", result.returncode == 0, f"exit={result.returncode}")
    else:
        check("selftest", False, "exe 不存在")

    print()
    print("=" * 64)
    print("3. 库与匹配（源码环境）")
    print("=" * 64)
    from app.library import ProductLibrary
    from app.matcher import match

    with tempfile.TemporaryDirectory() as tmp:
        library = ProductLibrary(Path(tmp) / "library.json")
        library.add("苹果 iPhone 15 Pro Max", ["苹果手机"])
        library.add("华为 Mate 60 Pro")
        results = match("苹裹", library.items())
        check(
            "同音字匹配",
            bool(results) and results[0].item.name == "苹果 iPhone 15 Pro Max",
            f"top={results[0].item.name if results else None} "
            f"score={results[0].score if results else 0}",
        )

    print()
    print("=" * 64)
    print("4. ASR 模型加载与识别")
    print("=" * 64)
    from app.asr_engine import get_engine

    engine = get_engine()
    engine.load()
    check("模型加载", engine.ready, engine.status)
    if engine.error:
        print(f"       错误：{engine.error}")
    if engine.ready:
        audio = ROOT / "sample" / "示例音频.wav"
        if audio.exists():
            try:
                text = engine.transcribe(audio.read_bytes())
                check("真实音频识别", bool(text.strip()), repr(text))
            except Exception as exc:  # noqa: BLE001
                check("真实音频识别", False, str(exc))
        else:
            check("示例音频存在", False, str(audio))

    print()
    print("=" * 64)
    print("5. GUI 构建")
    print("=" * 64)
    try:
        from PySide6.QtWidgets import QApplication

        from app.ui.main_window import MainWindow

        qapp = QApplication.instance() or QApplication([])
        window = MainWindow(ProductLibrary(Path(tempfile.mkdtemp()) / "library.json"))
        check("主窗口构建", window.tabs.count() == 2, f"tabs={window.tabs.count()}")
        check("猜奖品页存在", window.tabs.tabText(0) == "猜奖品", window.tabs.tabText(0))
        check("奖品池页存在", window.tabs.tabText(1) == "奖品池", window.tabs.tabText(1))
        window.close()
        qapp.processEvents()
    except Exception as exc:  # noqa: BLE001
        check("主窗口构建", False, str(exc))

    print()
    print("=" * 64)
    if failures:
        print(f"验证失败 {len(failures)} 项：")
        for item in failures:
            print("  -", item)
        print("=" * 64)
        return 1
    print("全部通过")
    print("=" * 64)
    return 0


if __name__ == "__main__":
    sys.exit(main())
