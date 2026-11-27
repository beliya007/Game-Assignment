"""下载离线语音模型到 ``models/`` 目录。

**必须在有外网的机器上执行一次**，然后把整个 ``models/`` 目录拷贝到
内网现场机器。程序运行时只读本地模型，绝不联网。

下载的是 **ONNX 量化版**模型（配合 ``funasr-onnx`` 推理，不需要 PyTorch）：

===============  ============================================================  ==========
目录             用途                                                          体积
===============  ============================================================  ==========
paraformer-zh    中文语音识别（Paraformer-large，int8 量化）                   约 227 MB
vad              语音端点检测（FSMN-VAD），切出有效语音段                      约 0.5 MB
ct-punct         标点恢复（CT-Transformer），可选                              约 270 MB
===============  ============================================================  ==========

用法::

    python tools/download_models.py              # 下载全部
    python tools/download_models.py --only asr   # 只下 ASR 模型
    python tools/download_models.py --check      # 只检查本地模型是否完整

下载走 ModelScope 的公开文件接口，不依赖 modelscope 包。
"""

from __future__ import annotations

import argparse
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MODELS = ROOT / "models"

DEFAULT_HOST = "https://modelscope.cn"
REVISION = "master"

#: 每个模型需要的文件（缺一不可）
MODELS_TO_FETCH = [
    {
        "key": "asr",
        "dir": "paraformer-zh",
        "repo": "iic/speech_paraformer-large_asr_nat-zh-cn-16k-common-vocab8404-onnx",
        "files": ["model_quant.onnx", "config.yaml", "tokens.json", "am.mvn"],
        "required": True,
        "min_mb": 100,
    },
    {
        "key": "vad",
        "dir": "vad",
        "repo": "iic/speech_fsmn_vad_zh-cn-16k-common-onnx",
        "files": ["model_quant.onnx", "config.yaml", "am.mvn"],
        "required": False,
        "min_mb": 0.2,
    },
    {
        "key": "punc",
        "dir": "ct-punct",
        "repo": "iic/punc_ct-transformer_zh-cn-common-vocab272727-onnx",
        "files": ["model_quant.onnx", "config.yaml", "tokens.json"],
        "required": False,
        "min_mb": 100,
    },
]


def file_url(host: str, repo: str, name: str) -> str:
    return f"{host}/api/v1/models/{repo}/repo?Revision={REVISION}&FilePath={name}"


def human(size: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.1f} {unit}" if unit != "B" else f"{int(size)} B"
        size /= 1024
    return f"{size:.1f} GB"


def remote_size(url: str) -> int:
    """取远端文件大小，失败返回 -1。"""
    request = urllib.request.Request(url, method="HEAD")
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return int(response.headers.get("Content-Length") or -1)
    except (urllib.error.URLError, OSError, ValueError):
        return -1


def download(url: str, dest: Path) -> None:
    """下载到 ``dest``；先写 .part，完成后再改名，中断不会留下半个文件。"""
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_suffix(dest.suffix + ".part")
    expected = remote_size(url)
    if dest.exists() and expected > 0 and dest.stat().st_size == expected:
        print(f"      已存在，跳过（{human(expected)}）")
        return

    start = time.time()
    with urllib.request.urlopen(url, timeout=60) as response, open(part, "wb") as handle:
        total = int(response.headers.get("Content-Length") or 0)
        done = 0
        last_report = -10.0
        while True:
            chunk = response.read(1024 * 256)
            if not chunk:
                break
            handle.write(chunk)
            done += len(chunk)
            if total:
                percent = done * 100 / total
                if percent - last_report >= 10:
                    last_report = percent
                    print(
                        f"      {percent:5.1f}%  {human(done)} / {human(total)}",
                        flush=True,
                    )
    part.replace(dest)
    cost = time.time() - start
    speed = human(done / cost) + "/s" if cost > 0 else "-"
    print(f"      完成：{human(done)}，用时 {cost:.1f}s（{speed}）")


def check(only: str | None = None) -> bool:
    """检查本地模型完整性，返回是否满足最低要求。"""
    ok = True
    print(f"模型目录：{MODELS}\n")
    for spec in MODELS_TO_FETCH:
        if only and spec["key"] != only:
            continue
        directory = MODELS / spec["dir"]
        missing = [f for f in spec["files"] if not (directory / f).exists()]
        size = sum(p.stat().st_size for p in directory.glob("*") if p.is_file()) if directory.exists() else 0
        label = "必需" if spec["required"] else "可选"
        if missing:
            print(f"[缺失] {spec['dir']:16}（{label}）缺文件：{', '.join(missing)}")
            ok = ok and not spec["required"]
        elif size < spec["min_mb"] * 1024 * 1024:
            print(f"[异常] {spec['dir']:16}（{label}）体积仅 {human(size)}，可能下载不完整")
            ok = ok and not spec["required"]
        else:
            print(f"[OK  ] {spec['dir']:16}（{label}）{human(size)}")
    return ok


def main() -> int:
    parser = argparse.ArgumentParser(description="下载离线语音模型（ONNX 量化版）")
    parser.add_argument("--only", choices=["asr", "vad", "punc"], help="只处理指定模型")
    parser.add_argument("--check", action="store_true", help="只检查本地模型，不下载")
    parser.add_argument("--host", default=DEFAULT_HOST, help="ModelScope 站点地址")
    args = parser.parse_args()

    if args.check:
        return 0 if check(args.only) else 1

    MODELS.mkdir(parents=True, exist_ok=True)
    print(f"模型目录：{MODELS}\n")

    failures = []
    for spec in MODELS_TO_FETCH:
        if args.only and spec["key"] != args.only:
            continue
        directory = MODELS / spec["dir"]
        print(f"[{spec['dir']}] {spec['repo']}")
        for name in spec["files"]:
            dest = directory / name
            if dest.exists() and dest.stat().st_size > 0:
                print(f"      {name} 已存在（{human(dest.stat().st_size)}）")
                continue
            print(f"   下载 {name}")
            try:
                download(file_url(args.host, spec["repo"], name), dest)
            except Exception as exc:  # noqa: BLE001 - 逐个文件报告，便于重试
                print(f"      失败：{exc}")
                failures.append(f"{spec['dir']}/{name}")
        print()

    if not check(args.only):
        failures.append("完整性检查未通过")

    print("-" * 64)
    if failures:
        print("以下内容未就绪，请检查网络后重试：")
        for item in failures:
            print(f"  - {item}")
        return 1
    total = sum(p.stat().st_size for p in MODELS.rglob("*") if p.is_file())
    print(f"全部完成，models/ 共 {human(total)}")
    print("请把整个 models/ 目录拷贝到内网现场机器，与 exe 放在一起。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
