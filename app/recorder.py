"""麦克风录音。

用 ``sounddevice`` 采集，产出 WAV 字节流。这条链路不依赖 ffmpeg，
避免内网部署时多一个外部依赖。

设备选择的坑
------------
现场机器常有「系统默认录音设备无效」的情况：设备被拔出、被禁用、
被虚拟声卡（立体声混音 / 远程桌面音频）抢占，或默认设备号指向了
已经消失的设备。此时直接 ``RawInputStream()`` 会抛::

    Error opening RawInputStream: Invalid device [PaErrorCode -9996]

因此这里不迷信默认设备，而是按下面的顺序找到一个**真的能打开**的
设备，逐层降级：

    1. 用户在界面上下拉选择的设备（按名字记忆，设备序号变化也能找回）
    2. 系统默认输入设备
    3. 其它所有输入设备

每个设备再尝试多个采样率（16k 优先，其次设备原生采样率、48k、44.1k）。
录音采集的是设备实际接受的采样率，WAV 里如实写入，ASR 解码时会重采样
到 16 kHz，所以不需要在这里做重采样。

录音在后台线程（PortAudio 回调）进行，主线程通过回调获取音量电平。
"""

from __future__ import annotations

import io
import re
import threading
import time
import wave
from dataclasses import dataclass
from typing import Callable, List, Optional, Sequence, Tuple

import numpy as np

SAMPLE_RATE = 16000
CHANNELS = 1
BLOCK_SIZE = 1024

#: 依次尝试的采样率；16k 优先，尽量少一次重采样
RATE_CANDIDATES: Tuple[int, ...] = (16000, 48000, 44100, 32000, 22050, 8000)

#: 打开设备时优先考虑的 host API（越靠前越先试）
_HOSTAPI_PRIORITY = ("Windows WASAPI", "MME", "Windows DirectSound", "Windows WDM-KS")

# PortAudio 错误码 -> 现场能看懂的说法
_PORT_AUDIO_HINTS = {
    -9996: "录音设备无效（系统默认设备可能已被拔出或禁用）",
    -9985: "录音设备不可用（可能被其它程序独占）",
    -9997: "该设备不支持这个采样率",
    -9999: "打开录音设备时系统报错",
    -9993: "设备不支持该采样格式",
    -9984: "录音设备的输入输出组合不受支持",
}

_PA_CODE_RE = re.compile(r"PaErrorCode\s*(-?\d+)")


class RecorderError(Exception):
    """录音相关错误（麦克风缺失、被占用、权限不足等）。"""


@dataclass
class InputDevice:
    """一个可用的录音设备。"""

    index: int
    name: str
    hostapi: str
    channels: int
    default_samplerate: float

    @property
    def label(self) -> str:
        return f"{self.name}（{self.hostapi}）"

    @property
    def key(self) -> str:
        """用于持久化记忆的键：名字比序号稳定。"""
        return f"{self.name}|{self.hostapi}"


def list_input_devices() -> List[InputDevice]:
    """列出所有输入设备，按 host API 优先级和序号排序。"""
    try:
        import sounddevice as sd
    except Exception:  # noqa: BLE001 - 没装 sounddevice 时当作没有设备
        return []

    try:
        raw_devices = sd.query_devices()
        hostapis = sd.query_hostapis()
    except Exception:  # noqa: BLE001
        return []

    devices: List[InputDevice] = []
    for index, info in enumerate(raw_devices):
        channels = int(info.get("max_input_channels", 0) or 0)
        if channels <= 0:
            continue
        try:
            api_name = hostapis[int(info.get("hostapi", 0))]["name"]
        except (IndexError, KeyError, TypeError, ValueError):
            api_name = "?"
        devices.append(
            InputDevice(
                index=index,
                name=str(info.get("name", f"设备 {index}")).strip(),
                hostapi=str(api_name).strip(),
                channels=channels,
                default_samplerate=float(info.get("default_samplerate", 0) or 0),
            )
        )

    def sort_key(device: InputDevice) -> Tuple[int, int]:
        try:
            priority = _HOSTAPI_PRIORITY.index(device.hostapi)
        except ValueError:
            priority = len(_HOSTAPI_PRIORITY)
        return priority, device.index

    devices.sort(key=sort_key)
    return devices


def find_device_key(devices: Sequence[InputDevice], key: Optional[str]) -> Optional[int]:
    """按持久化的设备键找回设备序号。"""
    if not key:
        return None
    for device in devices:
        if device.key == key:
            return device.index
    return None


def default_input_device() -> Optional[int]:
    """系统默认输入设备序号；无效时返回 None。"""
    try:
        import sounddevice as sd

        index = int(sd.default.device[0])
    except Exception:  # noqa: BLE001
        return None
    return index if index >= 0 else None


class Recorder:
    """单段录音器（带设备自动降级）。

    典型用法::

        rec = Recorder()
        rec.start()
        ...
        wav_bytes = rec.stop()
    """

    def __init__(self, sample_rate: int = SAMPLE_RATE) -> None:
        self.sample_rate = sample_rate
        self._stream = None
        self._frames: List[np.ndarray] = []
        self._lock = threading.Lock()
        self._recording = False
        self._level = 0.0
        self._level_callback: Optional[Callable[[float], None]] = None
        self._device: Optional[int] = None
        self._device_key: Optional[str] = None
        self._active_device: Optional[InputDevice] = None
        self._active_rate: int = sample_rate
        self._last_errors: List[Tuple[Optional[str], int, str]] = []
        self._peak = 0.0

    # ---------- 状态 ----------

    @property
    def is_recording(self) -> bool:
        return self._recording

    @property
    def level(self) -> float:
        """当前音量电平（0.0 ~ 1.0）。"""
        return self._level

    @property
    def active_device(self) -> Optional[InputDevice]:
        """最近一次成功录音使用的设备。"""
        return self._active_device

    @property
    def active_rate(self) -> int:
        return self._active_rate

    @property
    def last_peak(self) -> float:
        """最近一次录音的峰值（0.0 ~ 1.0），用于判断声音是否太小。"""
        return self._peak

    def set_level_callback(self, cb: Optional[Callable[[float], None]]) -> None:
        self._level_callback = cb

    def set_device(self, index: Optional[int]) -> None:
        """指定录音设备；``None`` 表示自动选择。"""
        self._device = None if index is None else int(index)
        devices = list_input_devices()
        for device in devices:
            if device.index == self._device:
                self._device_key = device.key
                return
        if self._device is None:
            self._device_key = None

    # ---------- 控制 ----------

    def start(self) -> None:
        """开始录音。找不到可用设备时抛 RecorderError。"""
        import sounddevice as sd  # 延迟导入，未装时不影响其它功能

        with self._lock:
            if self._recording:
                return
            self._frames = []
            self._level = 0.0

        devices = list_input_devices()
        if not devices:
            raise RecorderError(
                "未检测到任何麦克风设备。\n"
                "请确认已插好麦克风，并在「设置 → 隐私和安全性 → 麦克风」中"
                "允许桌面应用访问麦克风。"
            )

        self._last_errors = []
        for device, rate in self._candidate_configs(sd, devices):
            try:
                stream = sd.RawInputStream(
                    samplerate=rate,
                    channels=CHANNELS,
                    dtype="int16",
                    blocksize=BLOCK_SIZE,
                    device=device,
                    callback=self._callback,
                )
                stream.start()
            except Exception as exc:  # noqa: BLE001 - PortAudio 异常类型不统一
                try:
                    stream.close()
                except Exception:  # noqa: BLE001
                    pass
                self._last_errors.append((self._name_of(devices, device), rate, str(exc)))
                continue

            with self._lock:
                self._stream = stream
                self._recording = True
                self._active_rate = rate
                self._active_device = self._describe(devices, device)
                self._peak = 0.0
            return

        raise RecorderError(self._friendly_error(devices))

    def stop(self) -> bytes:
        """停止录音并返回 WAV 字节流。"""
        with self._lock:
            stream = self._stream
            self._stream = None
            self._recording = False

        if stream is not None:
            try:
                stream.stop()
                stream.close()
            except Exception:  # noqa: BLE001
                pass

        with self._lock:
            frames = self._frames
            self._frames = []

        if not frames:
            return b""
        data = np.concatenate(frames).astype(np.int16)
        return self._to_wav(data, self._active_rate or self.sample_rate)

    def probe(self, seconds: float = 0.25) -> str:
        """试录一小段，成功返回设备说明，失败抛 RecorderError。"""
        self.start()
        try:
            time.sleep(seconds)
        finally:
            self.stop()
        device = self._active_device
        rate = self._active_rate
        return f"{device.label} @ {rate} Hz" if device else f"设备 @ {rate} Hz"

    # ---------- 候选设备 ----------

    def _candidate_configs(self, sd, devices: List[InputDevice]) -> List[Tuple[int, int]]:
        """生成 (设备序号, 采样率) 尝试序列。"""
        configs: List[Tuple[int, int]] = []
        seen = set()

        def add(device_index: int, rate: int) -> None:
            if rate <= 0:
                return
            key = (int(device_index), int(rate))
            if key in seen:
                return
            seen.add(key)
            configs.append(key)

        def rates_of(device: InputDevice) -> List[int]:
            rates: List[int] = []
            if abs(device.default_samplerate - SAMPLE_RATE) < 1:
                rates.append(SAMPLE_RATE)
            for rate in RATE_CANDIDATES:
                if rate not in rates:
                    rates.append(rate)
            native = int(round(device.default_samplerate or 0))
            if native and native not in rates:
                rates.insert(1, native)
            return rates

        by_index = {device.index: device for device in devices}

        # 1) 用户明确指定的设备
        if self._device is not None and self._device in by_index:
            for rate in rates_of(by_index[self._device]):
                add(self._device, rate)

        # 2) 系统默认输入设备
        default_index = None
        try:
            default_index = int(sd.default.device[0])
        except Exception:  # noqa: BLE001
            default_index = None
        if default_index is not None and default_index in by_index:
            for rate in rates_of(by_index[default_index]):
                add(default_index, rate)

        # 3) 其它所有输入设备
        for device in devices:
            for rate in rates_of(device):
                add(device.index, rate)

        return configs

    @staticmethod
    def _describe(devices: Sequence[InputDevice], index: Optional[int]) -> Optional[InputDevice]:
        for device in devices:
            if device.index == index:
                return device
        return None

    def _name_of(self, devices: Sequence[InputDevice], index: Optional[int]) -> Optional[str]:
        device = self._describe(devices, index)
        return device.label if device else (f"设备 {index}" if index is not None else "默认设备")

    # ---------- 错误信息 ----------

    def _friendly_error(self, devices: Sequence[InputDevice]) -> str:
        errors = self._last_errors
        names = "、".join(device.label for device in devices[:4])
        if len(devices) > 4:
            names += f" 等 {len(devices)} 个"

        if not errors:
            return "无法打开麦克风：没有可用的录音设备。"

        codes = set()
        for _name, _rate, text in errors:
            match = _PA_CODE_RE.search(text)
            if match:
                codes.add(int(match.group(1)))

        first_text = errors[0][2]

        # 权限问题优先提示（最常见且用户自己能解决）
        lowered = " ".join(text.lower() for _n, _r, text in errors)
        if "access is denied" in lowered or "0x80070005" in lowered or "permission" in lowered:
            return (
                "麦克风权限被拒绝。\n"
                "请在「设置 → 隐私和安全性 → 麦克风」中打开"
                "「允许桌面应用访问麦克风」，然后重试。"
            )

        if codes and codes <= {-9996}:
            return (
                "系统默认录音设备无效，已尝试全部 "
                f"{len(devices)} 个设备仍然打不开。\n"
                f"检测到的设备：{names}\n"
                "请在「麦克风」下拉框里手动选择一个设备；"
                "若列表为空，请检查麦克风是否被禁用或未插好。"
            )

        if -9997 in codes:
            return (
                "录音设备不支持任何常用采样率（16k/44.1k/48k）。\n"
                f"检测到的设备：{names}\n"
                "请在「麦克风」下拉框里换一个设备，或换 USB 麦克风后重试。"
            )

        hint = next((_PORT_AUDIO_HINTS[c] for c in sorted(codes) if c in _PORT_AUDIO_HINTS), "")
        return (
            f"无法打开麦克风：{hint or first_text}\n"
            f"检测到的设备：{names}\n"
            "可在「麦克风」下拉框里换一个设备后重试。\n"
            f"底层错误：{first_text}"
        )

    # ---------- 采集 ----------

    def _callback(self, indata, frames, time_info, status) -> None:
        """sounddevice 音频回调：缓存数据并计算电平。"""
        arr = np.frombuffer(indata, dtype=np.int16).copy()
        with self._lock:
            self._frames.append(arr)
        # 峰值归一化到 0~1，并做开方提升感知曲线
        peak = float(np.max(np.abs(arr))) / 32768.0 if arr.size else 0.0
        if peak > self._peak:
            self._peak = peak
        self._level = min(1.0, (peak**0.5) * 1.6)
        if self._level_callback:
            try:
                self._level_callback(self._level)
            except Exception:  # noqa: BLE001
                pass

    def _to_wav(self, data: np.ndarray, rate: int) -> bytes:
        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as wf:
            wf.setnchannels(CHANNELS)
            wf.setsampwidth(2)
            wf.setframerate(rate)
            wf.writeframes(data.tobytes())
        return buffer.getvalue()
