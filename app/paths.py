"""运行期路径解析。

打包成 exe 后，资源目录是 ``sys._MEIPASS``（PyInstaller 单文件解包目录）；
源码运行时是项目根目录。所有路径都通过这里取，避免写死相对路径。
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

APP_NAME = "产品语音检索"


def is_frozen() -> bool:
    """是否运行在 PyInstaller 打包环境中。"""
    return getattr(sys, "frozen", False)


def resource_root() -> Path:
    """只读资源根目录（models/ 等随包分发的文件）。"""
    if is_frozen():
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    return Path(__file__).resolve().parent.parent


def base_dir() -> Path:
    """可写数据根目录。

    打包后数据写在 exe 同级目录，这样用户替换整个文件夹即可迁移，
    库数据也不会因为 PyInstaller 解包到临时目录而丢失。
    """
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def data_dir() -> Path:
    d = base_dir() / "data"
    d.mkdir(parents=True, exist_ok=True)
    return d


def models_dir() -> Path:
    return base_dir() / "models"


def library_path() -> Path:
    return data_dir() / "library.json"


def log_path() -> Path:
    return data_dir() / "usage.log"


def resource_path(*parts: str) -> Path:
    """拼接只读资源路径。"""
    return resource_root().joinpath(*parts)


def configure_offline_env() -> None:
    """强制各依赖库进入离线模式。

    内网环境无外网，任何组件尝试联网都会卡住或报错。这里提前把
    ModelScope / HuggingFace 等的环境变量设为离线，确保只读本地模型。

    同时限制 BLAS/OpenMP 线程数：打包后的 macOS 上 torch 的多线程
    GEMM 会因 OpenMP 运行时初始化异常导致 SIGSEGV
    （崩溃点：``gemm_thread_n``）。限制为单线程可规避，
    现场是短句识别，CPU 性能影响可忽略。
    """
    os.environ.setdefault("MODELSCOPE_CACHE", str(base_dir() / ".cache" / "modelscope"))
    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
    os.environ.setdefault("HF_DATASETS_OFFLINE", "1")
    os.environ.setdefault("FUNASR_DISABLE_UPDATE", "1")

    # 规避 PyInstaller 打包后 torch 多线程 GEMM 崩溃
    for var in (
        "OMP_NUM_THREADS",
        "MKL_NUM_THREADS",
        "OPENBLAS_NUM_THREADS",
        "NUMEXPR_NUM_THREADS",
        "VECLIB_MAXIMUM_THREADS",
    ):
        os.environ.setdefault(var, "1")
