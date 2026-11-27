"""一键打包成可分发目录 / zip。

用法::

    python build/build_exe.py             # 打包并带模型
    python build/build_exe.py --zip       # 额外生成 dist/产品语音检索.zip
    python build/build_exe.py --no-models # 只打包程序，不复制 models/
    python build/build_exe.py --keep-build # 复用上一次的 build/ 中间产物

流程：

1. 检查 PyInstaller 与模型目录
2. 调 ``pyinstaller 产品语音检索.spec`` 生成 ``dist/产品语音检索/``
3. 把 ``models/`` 复制到产物目录（与 exe 同级）
4. 写入 ``使用说明.txt`` 与示例产品库
5. 可选：压缩成 zip 供分发
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP_NAME = "产品语音检索"
DIST = ROOT / "dist" / APP_NAME
BUILD = ROOT / "build"
MODELS = ROOT / "models"

USAGE_TXT = """产品语音检索 —— 使用说明
================================

一、这是什么
    员工对着麦克风说一个奖品名，程序把它转成文字，在本地奖品池里模糊匹配，
    当场揭晓「猜中啦 / 差一点点 / 没猜中」，并列出最接近的 3 张候选票。
    全程离线运行，不联网。

二、运行环境
    Windows 10 / 11 64 位。不需要安装 Python，也不需要联网。

三、目录结构（缺一不可）
    产品语音检索.exe
    _internal\\           程序运行时，必须和 exe 放在一起
    models\\              语音模型，约 500 MB，必须和 exe 放在一起
    data\\                首次运行后自动生成，存奖品池和日志
    使用说明.txt

四、第一次使用
    1. 双击「产品语音检索.exe」启动，进入「奖品猜猜看」。
    2. 切到「奖品池」页，点「导入 txt」导入奖品清单
       （txt 一行一个奖品名，UTF-8 或 GBK 都可以）。
       也可以手工在输入框里逐个添加，支持填写别名（如：苹果手机,iphone）。
    3. 回到「猜奖品」页，等右上角变成「语音模型就绪」。
    4. 点珊瑚色抢答键开始说话，再点一次停止（按空格键同样可以）。
    5. 结果：猜中啦（撒彩带 + 上行音效）/ 差一点点 / 没猜中；
       点「确认猜中」记下这一轮，右上角记分牌才会加一，按钮会变成「已记录」。
    6. 按 F11 全屏（投影用），Esc 退出全屏；全屏后顶栏和页签会自动收起。

五、现场自检
    在命令行（cmd）里执行：
        产品语音检索.exe --selftest     路径 / 库 / 匹配 / 热词 / 麦克风 / 模型 / 真实识别
        产品语音检索.exe --guitest      离屏建一次主窗口，验证界面是否正常
        产品语音检索.exe --record-test  录 4 秒并完整跑一遍识别
    自检结果同时写到 data\\selftest.txt，便于留档。

    识别不准时：先跑 --record-test，它会打印麦克风、采样率、录音峰值、
    原始识别文本与匹配结果；界面每次录音还会覆盖保存 data\\last.wav
    （设备与文本在 data\\last.json），把这两个文件回传即可复现。

六、常见问题
    * 提示「无法开始录音 / 麦克风设备无效」
      在「猜奖品」页的「麦克风」下拉框里换一个设备再试；
      程序默认会自动跳过无效设备，若列表为空说明系统没有可用输入设备。
      也请在「设置 → 隐私和安全性 → 麦克风」里允许桌面应用访问麦克风。
    * 提示「语音模型加载失败」
      检查 models\\ 是否与 exe 同级，且包含 paraformer-zh\\model_quant.onnx。
    * 识别不准
      把常说的口语说法加进该奖品的「别名」，并在奖品池里重新保存一次；
      池内名称会作为热词参与同音纠错。
    * 换电脑迁移
      整个文件夹拷走即可，data\\ 会在新机器上继续沿用。

七、日志
    data\\usage.log      每次确认猜中的记录
    data\\selftest.txt   自检报告
"""


def step(text: str) -> None:
    print(f"\n== {text} " + "=" * max(0, 56 - len(text)), flush=True)


def check_environment() -> None:
    step("检查环境")
    try:
        import PyInstaller  # noqa: F401
    except ImportError:
        sys.exit("缺少 PyInstaller：python -m pip install pyinstaller")
    print(f"Python      : {sys.version.split()[0]}  ({sys.executable})")

    for module in ("PySide6", "onnxruntime", "funasr_onnx", "rapidfuzz", "pypinyin"):
        try:
            __import__(module)
        except ImportError:
            sys.exit(f"缺少依赖 {module}：python -m pip install -r requirements.txt")
    print("依赖检查    : 通过")

    if not (MODELS / "paraformer-zh" / "model_quant.onnx").exists():
        sys.exit(
            "缺少语音模型：请先运行 python tools/download_models.py 下载到 models/ 目录"
        )
    total = sum(p.stat().st_size for p in MODELS.rglob("*") if p.is_file())
    print(f"模型体积    : {total / 1024 / 1024:.0f} MB")


def run_pyinstaller(clean: bool) -> None:
    step("PyInstaller 打包")
    if clean:
        # 只删产物与本次的中间目录；千万不要删整个 build/，
        # 因为本脚本就住在 build/ 里。
        for path in (BUILD / APP_NAME, DIST):
            shutil.rmtree(path, ignore_errors=True)

    started = time.time()
    command = [
        sys.executable,
        "-m",
        "PyInstaller",
        str(ROOT / f"{APP_NAME}.spec"),
        "--noconfirm",
        "--distpath",
        str(ROOT / "dist"),
        "--workpath",
        str(BUILD),
    ]
    if clean:
        command.append("--clean")
    print(" ".join(command), flush=True)
    result = subprocess.run(command, cwd=str(ROOT))
    if result.returncode != 0:
        sys.exit(f"PyInstaller 失败，退出码 {result.returncode}")
    print(f"打包完成，用时 {time.time() - started:.0f}s")


def copy_models() -> None:
    step("复制模型到产物目录")
    target = DIST / "models"
    if MODELS.resolve() == target.resolve():
        print("模型已在产物目录，跳过")
        return
    target.mkdir(parents=True, exist_ok=True)
    for source in MODELS.iterdir():
        dest = target / source.name
        if source.is_dir():
            shutil.copytree(source, dest, dirs_exist_ok=True)
        else:
            shutil.copy2(source, dest)
        print(f"  {source.name}")
    total = sum(p.stat().st_size for p in target.rglob("*") if p.is_file())
    print(f"模型体积    : {total / 1024 / 1024:.0f} MB")


def write_extras() -> None:
    step("写入说明与示例库")
    # utf-8-sig：Windows 记事本 / 写字板打开不乱码
    (DIST / "使用说明.txt").write_text(USAGE_TXT, encoding="utf-8-sig")
    sample = ROOT / "sample" / "示例产品库.txt"
    if sample.exists():
        (DIST / "示例产品库.txt").write_text(
            sample.read_text(encoding="utf-8"), encoding="utf-8-sig"
        )
    print(" 使用说明.txt / 示例产品库.txt")


def make_zip() -> Path:
    step("压缩分发包")
    archive = shutil.make_archive(
        str(ROOT / "dist" / APP_NAME),
        "zip",
        root_dir=str(ROOT / "dist"),
        base_dir=APP_NAME,
    )
    size = Path(archive).stat().st_size / 1024 / 1024
    print(f"{archive}  ({size:.0f} MB)")
    return Path(archive)


def main() -> int:
    parser = argparse.ArgumentParser(description="打包产品语音检索")
    parser.add_argument("--zip", action="store_true", help="额外生成 zip 分发包")
    parser.add_argument("--no-models", action="store_true", help="不复制 models/ 目录")
    parser.add_argument("--keep-build", action="store_true", help="复用 build/ 中间产物")
    args = parser.parse_args()

    check_environment()
    run_pyinstaller(clean=not args.keep_build)
    if not args.no_models:
        copy_models()
    write_extras()

    exe = DIST / f"{APP_NAME}.exe"
    if not exe.exists():
        sys.exit(f"打包失败：未生成 {exe}")
    print(f"\n产物：{exe}")

    if args.zip:
        make_zip()
    return 0


if __name__ == "__main__":
    sys.exit(main())
