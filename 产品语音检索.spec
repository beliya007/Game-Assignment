# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller 打包配置（onedir）。

用法::

    pyinstaller 产品语音检索.spec --noconfirm

产物：``dist/产品语音检索/产品语音检索.exe``。

打包要点
--------

* **onedir 而不是 onefile**：模型有几百 MB，onefile 每次启动都要把解包到
  临时目录，启动慢且占双份磁盘；onedir 直接读同级 ``models/``。
* **models/ 不进包**：由 ``tools/download_models.py`` 下载，分发时和
  exe 放在一起（便于现场单独替换模型）。
* **只带必要的 Qt 模块**：程序只用到 QtCore/QtGui/QtWidgets。
"""

from pathlib import Path

ROOT = Path(SPECPATH).resolve()  # noqa: F821 - PyInstaller 注入

APP_NAME = "产品语音检索"

# 随包分发的只读资源（示例音频用于 --selftest，图标用于窗口）
data_files = []
sample_wav = ROOT / "sample" / "示例音频.wav"
if sample_wav.exists():
    data_files.append((str(sample_wav), "sample"))
icon_file = ROOT / "assets" / "icon.ico"
if icon_file.exists():
    data_files.append((str(icon_file), "assets"))
version_file = ROOT / "assets" / "version_info.txt"

hidden_imports = [
    "funasr_onnx",
    "funasr_onnx.paraformer_bin",
    "funasr_onnx.vad_bin",
    "funasr_onnx.punc_bin",
    "funasr_onnx.utils",
    "funasr_onnx.utils.frontend",
    "funasr_onnx.utils.e2e_vad",
    "funasr_onnx.utils.postprocess_utils",
    "funasr_onnx.utils.timestamp_utils",
    "onnxruntime",
    "onnxruntime.capi",
    "onnxruntime.capi.onnxruntime_pybind11_state",
    "sounddevice",
    "soundfile",
    "rapidfuzz",
    "pypinyin",
]

excludes = [
    "tkinter",
    "matplotlib",
    "IPython",
    "notebook",
    "pytest",
    # librosa 只在「传音频文件路径」时被 funasr_onnx 用到，本程序永远传
    # numpy 波形（见 app/asr_engine.py 的 _install_librosa_stub）。
    # 排掉它可以省下 numba / llvmlite / scipy / scikit-learn 约 250 MB。
    "librosa",
    "numba",
    "llvmlite",
    "scipy",
    "sklearn",
    "scikit_learn",
    "joblib",
    "pooch",
    "soxr",
    "audioread",
    "msgpack",
    "cloudpickle",
    "threadpoolctl",
    "lazy_loader",
    "requests",
    "urllib3",
    "certifi",
    "charset_normalizer",
    "idna",
    "PySide6.QtWebEngineCore",
    "PySide6.QtWebEngineWidgets",
    "PySide6.QtMultimedia",
    "PySide6.QtQml",
    "PySide6.QtQuick",
    "PySide6.Qt3DCore",
    "PySide6.QtCharts",
    "PySide6.QtDataVisualization",
    "PySide6.QtPdf",
    "PySide6.QtDesigner",
    "PySide6.QtBluetooth",
    "PySide6.QtPositioning",
    "PySide6.QtSerialPort",
]

a = Analysis(  # noqa: F821
    [str(ROOT / "run.py")],
    pathex=[str(ROOT)],
    binaries=[],
    datas=data_files,
    hiddenimports=hidden_imports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
)

pyz = PYZ(a.pure)  # noqa: F821

exe = EXE(  # noqa: F821
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name=APP_NAME,
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(icon_file) if icon_file.exists() else None,
    version=str(version_file) if version_file.exists() else None,
)

coll = COLLECT(  # noqa: F821
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name=APP_NAME,
)
