from dataclasses import dataclass
from enum import Enum
from typing import Callable, List, Optional, Set, Tuple

import numpy as np
import sounddevice as sd


def _aggregate_device_names() -> Set[str]:
    """Return names of CoreAudio Aggregate Devices (macOS only; empty set on any error)."""
    import platform
    if platform.system() != "Darwin":
        return set()
    try:
        import ctypes
        import struct as _struct

        ca = ctypes.cdll.LoadLibrary(
            "/System/Library/Frameworks/CoreAudio.framework/CoreAudio"
        )
        cf = ctypes.cdll.LoadLibrary(
            "/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation"
        )

        class _Addr(ctypes.Structure):
            _fields_ = [
                ("sel",   ctypes.c_uint32),
                ("scope", ctypes.c_uint32),
                ("elem",  ctypes.c_uint32),
            ]

        ca.AudioObjectGetPropertyDataSize.restype = ctypes.c_int32
        ca.AudioObjectGetPropertyDataSize.argtypes = [
            ctypes.c_uint32, ctypes.POINTER(_Addr),
            ctypes.c_uint32, ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32),
        ]
        ca.AudioObjectGetPropertyData.restype = ctypes.c_int32
        ca.AudioObjectGetPropertyData.argtypes = [
            ctypes.c_uint32, ctypes.POINTER(_Addr),
            ctypes.c_uint32, ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32),
            ctypes.c_void_p,
        ]
        cf.CFStringGetCString.restype = ctypes.c_bool
        cf.CFRelease.argtypes = [ctypes.c_void_p]
        cf.CFRelease.restype = None

        _GLOB     = 0x676c6f62   # 'glob'
        addr_devs = _Addr(0x64657623, _GLOB, 0)   # 'dev#' — kAudioHardwarePropertyDevices
        addr_cls  = _Addr(0x636c6173, _GLOB, 0)   # 'clas' — kAudioObjectPropertyClass
        addr_name = _Addr(0x6c6e616d, _GLOB, 0)   # 'lnam' — kAudioObjectPropertyName
        CAGG      = 0x63616767                      # 'cagg' — kAudioAggregateDeviceClassID
        PTR_SIZE  = ctypes.sizeof(ctypes.c_void_p)  # 8 on 64-bit macOS

        # Enumerate all CoreAudio AudioObjectIDs
        sz = ctypes.c_uint32(0)
        if ca.AudioObjectGetPropertyDataSize(1, ctypes.byref(addr_devs), 0, None, ctypes.byref(sz)) != 0:
            return set()
        if sz.value == 0:
            return set()

        ids_buf = ctypes.create_string_buffer(sz.value)
        if ca.AudioObjectGetPropertyData(1, ctypes.byref(addr_devs), 0, None, ctypes.byref(sz), ids_buf) != 0:
            return set()

        n_ids = sz.value // 4
        ids   = _struct.unpack_from(f"<{n_ids}I", ids_buf.raw)

        names: Set[str] = set()
        for dev_id in ids:
            # Read the device's class identifier (4 bytes)
            cls_sz  = ctypes.c_uint32(4)
            cls_buf = ctypes.create_string_buffer(4)
            if ca.AudioObjectGetPropertyData(
                dev_id, ctypes.byref(addr_cls), 0, None, ctypes.byref(cls_sz), cls_buf,
            ) != 0:
                continue
            if _struct.unpack_from("<I", cls_buf.raw)[0] != CAGG:
                continue

            # Fetch the device name — AudioObjectGetPropertyData returns a CFStringRef
            cfstr_sz  = ctypes.c_uint32(PTR_SIZE)
            cfstr_buf = ctypes.create_string_buffer(PTR_SIZE)
            if ca.AudioObjectGetPropertyData(
                dev_id, ctypes.byref(addr_name), 0, None, ctypes.byref(cfstr_sz), cfstr_buf,
            ) != 0:
                continue

            cfstr_val = (
                _struct.unpack_from("<Q", cfstr_buf.raw)[0] if PTR_SIZE == 8
                else _struct.unpack_from("<I", cfstr_buf.raw)[0]
            )
            if not cfstr_val:
                continue

            cfstr   = ctypes.c_void_p(cfstr_val)
            str_buf = ctypes.create_string_buffer(512)
            if cf.CFStringGetCString(cfstr, str_buf, ctypes.c_long(512), ctypes.c_uint32(0x08000100)):
                names.add(str_buf.value.decode("utf-8", errors="replace"))
            cf.CFRelease(ctypes.c_void_p(cfstr_val))

        return names

    except Exception:
        return set()


class DeviceRole(Enum):
    AGGREGATE    = "aggregate"
    BLACKHOLE    = "blackhole"
    MULTI_OUTPUT = "multi_output"
    DEFAULT      = "default"


@dataclass
class AudioDeviceInfo:
    index: int
    name: str
    max_input_channels: int
    default_samplerate: float


class MicrophoneCapture:
    def __init__(
        self,
        device_index: Optional[int] = None,
        sample_rate: int = 16000,
        chunk_samples: int = 4000,
    ):
        self.device_index = device_index
        self.sample_rate = sample_rate
        self.chunk_samples = chunk_samples
        self._stream: Optional[sd.InputStream] = None

    def start(self, on_chunk: Callable[[np.ndarray], None]) -> None:
        # Use every channel the device exposes so Aggregate Devices (which combine
        # e.g. BlackHole 2ch on channels 1-2 and MacBook Pro Mic on channel 3)
        # are fully captured, then mix down to mono for Whisper.
        try:
            n_ch = max(1, sd.query_devices(self.device_index)["max_input_channels"])
        except Exception:
            n_ch = 1

        def _callback(indata, frames, time_info, status):
            mono = indata.mean(axis=1, keepdims=True) if n_ch > 1 else indata
            on_chunk(mono.copy())

        self._stream = sd.InputStream(
            samplerate=self.sample_rate,
            channels=n_ch,
            device=self.device_index,
            callback=_callback,
            blocksize=self.chunk_samples,
            dtype=np.float32,
        )
        self._stream.start()

    def stop(self) -> None:
        if self._stream:
            self._stream.stop()
            self._stream.close()
            self._stream = None

    @staticmethod
    def list_devices() -> List[AudioDeviceInfo]:
        return [
            AudioDeviceInfo(
                index=idx,
                name=dev["name"],
                max_input_channels=dev["max_input_channels"],
                default_samplerate=dev["default_samplerate"],
            )
            for idx, dev in enumerate(sd.query_devices())
            if dev.get("max_input_channels", 0) > 0
        ]

    @staticmethod
    def get_default_input_device_index() -> Optional[int]:
        try:
            return sd.query_devices(kind="input")["index"]
        except Exception:
            return None

    @staticmethod
    def query_aggregate_device_names() -> Set[str]:
        """Return CoreAudio-confirmed names of all Aggregate Devices on this machine."""
        return _aggregate_device_names()

    @staticmethod
    def classify_device(
        name: str,
        aggregate_names: Optional[Set[str]] = None,
    ) -> DeviceRole:
        """Classify a device by role.

        aggregate_names, when provided, is the set from query_aggregate_device_names().
        This correctly classifies custom-named Aggregate Devices such as "Meeting copilot".
        """
        if aggregate_names is not None and name in aggregate_names:
            return DeviceRole.AGGREGATE
        n = name.lower()
        if "aggregate" in n:
            return DeviceRole.AGGREGATE
        if "blackhole" in n:
            return DeviceRole.BLACKHOLE
        if "multi-output" in n or "multi output" in n:
            return DeviceRole.MULTI_OUTPUT
        return DeviceRole.DEFAULT

    @staticmethod
    def find_best_input_device(prefer_name: Optional[str] = None) -> Tuple[Optional[int], str]:
        """Auto-select the best device for full meeting transcription.

        prefer_name, if given, is a case-insensitive substring matched first.

        Priority (without prefer_name):
          1. CoreAudio-confirmed Aggregate Device (any custom name)
          2. Name contains 'aggregate'
          3. BlackHole virtual loopback
          4. Built-in / MacBook microphone
          5. First available input device
        """
        devices = MicrophoneCapture.list_devices()
        if not devices:
            return None, "no input devices found"

        # P0: explicit name preference (--prefer-device flag)
        if prefer_name:
            pat = prefer_name.lower()
            for dev in devices:
                if pat in dev.name.lower():
                    return dev.index, f"name match '{prefer_name}' — {dev.name}"
            # no match: fall through to normal priority

        # P0.5: hardcoded fallback — always prefer "Meeting copilot" if present
        for dev in devices:
            if dev.name.lower() == "meeting copilot":
                return dev.index, f"name match 'meeting copilot' — {dev.name}"

        aggregate_names = _aggregate_device_names()

        # P1: CoreAudio-confirmed Aggregate Device (catches custom names like "Meeting copilot")
        for dev in devices:
            if dev.name in aggregate_names:
                return dev.index, f"Aggregate Device — {dev.name}"

        # P2: Name contains 'aggregate'
        for dev in devices:
            if "aggregate" in dev.name.lower():
                return dev.index, f"Aggregate Device — {dev.name}"

        # P3: BlackHole (remote audio only, not both sides)
        for dev in devices:
            if "blackhole" in dev.name.lower():
                return dev.index, f"BlackHole virtual device — {dev.name}"

        # P4: Built-in microphone (local audio only)
        for dev in devices:
            n = dev.name.lower()
            if "macbook" in n or "built-in" in n or "microphone" in n:
                return dev.index, f"built-in microphone — {dev.name}"

        # P5: First available input
        dev = devices[0]
        return dev.index, f"first available input — {dev.name}"
