"""离线 ASR 引擎（funasr-onnx）。

为什么用 funasr-onnx 而不是 funasr
----------------------------------
FunASR 的官方 Python 包依赖 PyTorch（数百 MB 到数 GB），打成 exe 后体积
巨大、启动慢。``funasr-onnx`` 是同一套模型导出的 ONNX 版本，只需要
``onnxruntime`` 即可推理，打包产物小一个数量级，完全能满足本工具
「一句短话 -> 文本」的需求。

设计要点
--------

1. **纯离线**：模型从本地 ``models/`` 目录加载，绝不触发网络下载。
2. **三段式流水线**：VAD（切分有效语音）-> ASR（识别）-> 标点，
   整段音频先由 VAD 切出语音段，逐段识别再拼接，静音与噪声不会
   拖慢识别、也不会污染结果。
3. **热词增强**：ONNX 版 Paraformer 不支持把热词注入声学模型，
   因此改为**文本级同音纠错**（见 ``app/hotwords.py``）：识别文本里
   与库内产品名拼音高度相似的片段会被纠正成库里的写法。
4. **延迟初始化**：模型加载耗时，界面先起来，模型在后台线程加载。
5. **降级容错**：VAD 或标点模型缺失时自动跳过对应环节，只保留 ASR；
   整条流水线任何一环失败都不影响产品库管理与模糊匹配。

模型目录结构（由 ``tools/download_models.py`` 生成）::

    models/
    ├── paraformer-zh/   中文语音识别（model_quant.onnx）
    ├── vad/             语音活动检测
    └── ct-punct/        标点恢复
"""

from __future__ import annotations

import io
import sys
import threading
import types
import wave
from pathlib import Path
from typing import List, Optional, Sequence, Tuple

import numpy as np

from .hotwords import correct_with_hotwords
from .paths import configure_offline_env, models_dir

configure_offline_env()

#: 模型与录音统一的采样率
SAMPLE_RATE = 16000

#: onnxruntime 单模型线程数（短句识别，线程再多也没有收益）
INTRA_OP_THREADS = 4

#: 低于这个峰值就当成没说话：模型对着噪声会"幻听"出
#: 「对对对」「没有没有」这类文本，宁可返回空让界面提示重说。
SILENCE_PEAK = 0.002


class ASRError(Exception):
    """ASR 初始化或推理失败。"""


def _install_librosa_stub() -> None:
    """给 ``funasr_onnx`` 一个最小的 librosa 替身。

    funasr-onnx 里只有一处用到 librosa：``frontend.load_audio`` 在**传入
    音频文件路径**时用它解码。本程序永远传 numpy 波形（录音自己解码、
    外部文件走 ``wave`` / ``soundfile``），所以 librosa 那条路径根本不会
    走到。

    但 librosa 会连带拖进 numba、llvmlite、scipy、scikit-learn 等约
    250 MB 的依赖，打包后全都要进 exe。因此打包时把它们排除，并在这里
    放一个只会报错的替身，保证 ``import funasr_onnx`` 正常。
    """
    if "librosa" in sys.modules:
        return
    stub = types.ModuleType("librosa")

    def _load(*args, **kwargs):  # noqa: ANN002, ANN003
        raise ASRError(
            "本项目不打包 librosa：请直接把音频解码成 16kHz 单声道 numpy 波形传入。"
        )

    stub.load = _load  # type: ignore[attr-defined]
    sys.modules["librosa"] = stub


# ---------------------------------------------------------------------------
# WAV 解码
# ---------------------------------------------------------------------------


def decode_wav_bytes(data: bytes) -> np.ndarray:
    """把音频字节流解码成 16kHz 单声道 float32 波形（-1.0 ~ 1.0）。

    优先用标准库 ``wave``（录音链路固定是 16k/单声道/16bit，最快）；
    遇到 ``wave`` 不支持的情况（float32 WAV、其它容器格式）再退回
    ``soundfile``，保证用户拖进来的音频也能识别。
    """
    if not data:
        return np.zeros(0, dtype=np.float32)
    try:
        with wave.open(io.BytesIO(data), "rb") as wf:
            channels = wf.getnchannels()
            width = wf.getsampwidth()
            rate = wf.getframerate()
            frames = wf.readframes(wf.getnframes())
    except (wave.Error, EOFError):
        return _decode_with_soundfile(data)

    if not frames:
        return np.zeros(0, dtype=np.float32)

    if width == 1:
        arr = (np.frombuffer(frames, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
    elif width == 2:
        arr = np.frombuffer(frames, dtype="<i2").astype(np.float32) / 32768.0
    elif width == 3:
        raw = np.frombuffer(frames, dtype=np.uint8).reshape(-1, 3).astype(np.int32)
        value = raw[:, 0] | (raw[:, 1] << 8) | (raw[:, 2] << 16)
        value = np.where(value & 0x800000, value - 0x1000000, value)
        arr = value.astype(np.float32) / 8388608.0
    elif width == 4:
        arr = np.frombuffer(frames, dtype="<i4").astype(np.float32) / 2147483648.0
    else:
        raise ASRError(f"不支持的采样位宽：{width * 8} bit")

    if channels > 1:
        arr = arr.reshape(-1, channels).mean(axis=1)

    if rate != SAMPLE_RATE:
        arr = _resample(arr, rate, SAMPLE_RATE)

    return np.ascontiguousarray(arr, dtype=np.float32)


def _resample(waveform: np.ndarray, src_rate: int, dst_rate: int) -> np.ndarray:
    """线性插值重采样（录音固定 16k，这里只兜底外部音频文件）。"""
    if src_rate == dst_rate or waveform.size == 0:
        return waveform
    count = int(round(waveform.size * dst_rate / src_rate))
    if count <= 0:
        return np.zeros(0, dtype=np.float32)
    src_x = np.arange(waveform.size, dtype=np.float64)
    dst_x = np.linspace(0, waveform.size - 1, count, dtype=np.float64)
    return np.interp(dst_x, src_x, waveform).astype(np.float32)


def _decode_with_soundfile(data: bytes) -> np.ndarray:
    """wave 解不了时的兜底解码（float32 WAV / FLAC / OGG 等）。"""
    try:
        import soundfile as sf

        audio, rate = sf.read(io.BytesIO(data), dtype="float32", always_2d=True)
    except Exception as exc:  # noqa: BLE001 - 统一转成 ASRError
        raise ASRError(f"音频格式无法解析：{exc}") from exc

    waveform = audio.mean(axis=1) if audio.shape[1] > 1 else audio[:, 0]
    if rate != SAMPLE_RATE:
        waveform = _resample(waveform, rate, SAMPLE_RATE)
    return np.ascontiguousarray(waveform, dtype=np.float32)


# ---------------------------------------------------------------------------
# 引擎
# ---------------------------------------------------------------------------


class ASREngine:
    """线程安全的 funasr-onnx 封装。"""

    def __init__(self, model_dir: Optional[str] = None) -> None:
        self._model_dir = model_dir
        self._asr = None
        self._vad = None
        self._punc = None
        self._lock = threading.RLock()
        self._hotwords: List[str] = []
        self._status = "未初始化"
        self._error: Optional[str] = None
        self._components: List[str] = []

    # ---------- 状态 ----------

    @property
    def status(self) -> str:
        return self._status

    @property
    def error(self) -> Optional[str]:
        return self._error

    @property
    def ready(self) -> bool:
        return self._asr is not None

    @property
    def components(self) -> List[str]:
        """已加载的模型组件名。"""
        return list(self._components)

    # ---------- 路径 ----------

    def _base_dir(self) -> Path:
        return Path(self._model_dir) if self._model_dir else models_dir()

    @staticmethod
    def _has_model(directory: Path) -> bool:
        """目录里至少有一个 .onnx 模型文件才算可用。"""
        if not directory.is_dir():
            return False
        return any(p.suffix == ".onnx" for p in directory.iterdir())

    # ---------- 初始化 ----------

    def load(self) -> None:
        """加载模型。失败时记录错误信息而不抛出，界面据此提示。"""
        with self._lock:
            if self._asr is not None:
                return
            self._status = "正在加载语音模型..."
            self._error = None
            try:
                self._build()
                self._status = "语音模型就绪"
            except Exception as exc:  # noqa: BLE001 - 现场需要看到任何原因
                self._asr = self._vad = self._punc = None
                self._components = []
                self._error = str(exc)
                self._status = f"语音模型加载失败：{exc}"

    def _build(self) -> None:
        _install_librosa_stub()

        from funasr_onnx import CT_Transformer, Fsmn_vad, Paraformer

        base = self._base_dir()
        asr_dir = base / "paraformer-zh"
        vad_dir = base / "vad"
        punc_dir = base / "ct-punct"

        if not self._has_model(asr_dir):
            raise ASRError(
                f"未找到语音识别模型：{asr_dir}\n"
                "请先在有网机器上运行 tools/download_models.py，"
                "再把整个 models/ 目录拷贝到本程序所在目录。"
            )

        components: List[str] = []

        # 标点、VAD 都是可选组件：缺了只降级，不影响出结果。
        vad = None
        if self._has_model(vad_dir):
            try:
                vad = Fsmn_vad(
                    str(vad_dir),
                    batch_size=1,
                    device_id=-1,
                    quantize=True,
                    intra_op_num_threads=INTRA_OP_THREADS,
                )
                components.append("VAD")
            except Exception:  # noqa: BLE001 - 降级，不让 VAD 拖垮整体
                vad = None

        punc = None
        if self._has_model(punc_dir):
            try:
                punc = CT_Transformer(
                    str(punc_dir),
                    batch_size=1,
                    device_id=-1,
                    quantize=True,
                    intra_op_num_threads=INTRA_OP_THREADS,
                )
                components.append("标点")
            except Exception:  # noqa: BLE001
                punc = None

        try:
            asr = Paraformer(
                str(asr_dir),
                batch_size=1,
                device_id=-1,
                quantize=True,
                intra_op_num_threads=INTRA_OP_THREADS,
            )
        except Exception as exc:  # noqa: BLE001
            raise ASRError(f"加载语音识别模型失败：{exc}") from exc
        components.insert(0, "ASR")

        self._vad = vad
        self._punc = punc
        self._asr = asr
        self._components = components

    # ---------- 热词 ----------

    def set_hotwords(self, words: Sequence[str]) -> None:
        """更新热词。库变化时调用，识别后做文本级同音纠错。"""
        with self._lock:
            self._hotwords = [w.strip() for w in (words or []) if w and w.strip()]

    @property
    def hotwords(self) -> List[str]:
        with self._lock:
            return list(self._hotwords)

    # ---------- 推理 ----------

    def transcribe(self, wav_bytes: bytes) -> str:
        """对 WAV 字节做离线识别，返回文本。"""
        waveform = decode_wav_bytes(wav_bytes)
        if waveform.size == 0:
            return ""

        # 静音/近乎静音时不要硬识别，否则模型会输出凭空猜的句子
        if float(np.max(np.abs(waveform))) < SILENCE_PEAK:
            return ""

        with self._lock:
            if self._asr is None:
                raise ASRError("语音模型尚未就绪")
            asr, vad, punc = self._asr, self._vad, self._punc
            hotwords = list(self._hotwords)

        segments = self._split_by_vad(vad, waveform)
        text = self._transcribe_segments(asr, waveform, segments)

        # VAD 兜底：如果只切出一小段（现场噪声让 VAD 误判很常见），
        # 再整段识别一次，取字数更多的结果，避免把话截断。
        if vad is not None and segments != [(0, int(waveform.size))]:
            covered = sum(end - begin for begin, end in segments)
            if covered < waveform.size * 0.3:
                whole_text = self._transcribe_segments(
                    asr, waveform, [(0, int(waveform.size))]
                )
                if len(whole_text) > len(text):
                    text = whole_text

        text = correct_with_hotwords(text, hotwords) if text else ""

        if text and punc is not None:
            text = self._punctuate(punc, text)
        return text

    # ---------- 流水线细节 ----------

    def _transcribe_segments(
        self, asr, waveform: np.ndarray, segments: Sequence[Tuple[int, int]]
    ) -> str:
        pieces: List[str] = []
        for begin, end in segments:
            piece = self._recognize(asr, waveform[begin:end])
            if piece:
                pieces.append(piece)
        return _join_pieces(pieces)

    def _split_by_vad(self, vad, waveform: np.ndarray) -> List[Tuple[int, int]]:
        """用 VAD 切出语音段（样本下标）；VAD 不可用或没切出时用整段。"""
        whole = [(0, int(waveform.size))]
        if vad is None or waveform.size < SAMPLE_RATE * 0.1:
            return whole
        try:
            result = vad(waveform)
        except Exception:  # noqa: BLE001 - VAD 出错就退化为整段识别
            return whole

        spans: List[Tuple[int, int]] = []
        try:
            if result:
                for item in result[0]:
                    begin_ms, end_ms = int(item[0]), int(item[1])
                    begin = max(0, int(begin_ms * SAMPLE_RATE / 1000))
                    end = min(int(waveform.size), int(end_ms * SAMPLE_RATE / 1000))
                    # 太短的片段模型也识别不出东西，直接丢掉
                    if end - begin >= SAMPLE_RATE * 0.08:
                        spans.append((begin, end))
        except (IndexError, TypeError, ValueError):
            return whole
        return spans or whole

    @staticmethod
    def _recognize(asr, audio: np.ndarray) -> str:
        try:
            result = asr(audio)
        except Exception as exc:  # noqa: BLE001
            raise ASRError(f"语音识别失败：{exc}") from exc
        if not result:
            return ""
        pieces: List[str] = []
        for item in result:
            if not isinstance(item, dict):
                continue
            text = _preds_to_text(item.get("preds"))
            if text:
                pieces.append(text)
        return " ".join(pieces).strip()

    @staticmethod
    def _punctuate(punc, text: str) -> str:
        """加标点。失败时原样返回，绝不因为标点丢掉识别结果。"""
        try:
            result = punc(text)
        except Exception:  # noqa: BLE001
            return text
        if isinstance(result, tuple) and result:
            result = result[0]
        if isinstance(result, str) and result.strip():
            return result.strip()
        return text


def _preds_to_text(preds) -> str:
    """把 funasr-onnx 的 ``preds`` 统一成文本。

    不同版本/分支的返回值不一致：

    * ``str``                              —— 旧版本直接给句子
    * ``(sentence, [字, 字, ...])``        —— 0.4.x 的 ``sentence_postprocess``
    * ``[字, 字, ...]``                    —— 只给字列表

    这里逐种兼容，避免把整个元组 ``str()`` 成 ``"('句子', [...])"``。
    """
    if isinstance(preds, str):
        return preds.strip()
    if isinstance(preds, (list, tuple)):
        if (
            len(preds) == 2
            and isinstance(preds[0], str)
            and isinstance(preds[1], (list, tuple))
        ):
            return preds[0].strip()  # (sentence, word_lists)
        if preds and all(isinstance(item, str) for item in preds):
            return "".join(preds).strip()  # [字, 字, ...]
        for item in preds:
            if isinstance(item, str) and item.strip():
                return item.strip()
        return ""
    return str(preds).strip() if preds else ""


def _join_pieces(pieces: Sequence[str]) -> str:
    """拼接多段识别结果。

    中文之间不插空格；两侧都是英文字母/数字时补一个空格，避免
    ``iPhone`` + ``15`` 粘成 ``iPhone15``。
    """
    out = ""
    for piece in pieces:
        piece = piece.strip()
        if not piece:
            continue
        if out and out[-1].isascii() and out[-1].isalnum() and piece[0].isascii() and piece[0].isalnum():
            out += " "
        out += piece
    return out.strip()


# ---------- 模块级单例 ----------

_engine: Optional[ASREngine] = None
_engine_lock = threading.Lock()


def get_engine() -> ASREngine:
    """获取全局 ASR 引擎单例。"""
    global _engine
    with _engine_lock:
        if _engine is None:
            _engine = ASREngine()
        return _engine


def load_engine_async(on_status=None) -> threading.Thread:
    """在后台线程加载模型，避免阻塞界面。

    ``on_status(status_text, error)`` 在状态变化时被调用。
    """
    engine = get_engine()

    def worker():
        engine.load()
        if on_status:
            try:
                on_status(engine.status, engine.error)
            except Exception:
                pass

    thread = threading.Thread(target=worker, name="asr-loader", daemon=True)
    thread.start()
    return thread
