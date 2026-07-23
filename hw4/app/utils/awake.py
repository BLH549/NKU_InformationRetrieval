from __future__ import annotations

import ctypes
import os
from dataclasses import dataclass

ES_AWAYMODE_REQUIRED = 0x00000040
ES_CONTINUOUS = 0x80000000
ES_DISPLAY_REQUIRED = 0x00000002
ES_SYSTEM_REQUIRED = 0x00000001


@dataclass
class KeepAwake:
    enabled: bool = False
    display: bool = False

    def __enter__(self) -> "KeepAwake":
        if self.enabled and os.name == "nt":
            flags = ES_CONTINUOUS | ES_SYSTEM_REQUIRED | ES_AWAYMODE_REQUIRED
            if self.display:
                flags |= ES_DISPLAY_REQUIRED
            ctypes.windll.kernel32.SetThreadExecutionState(flags)
        return self

    def __exit__(self, exc_type, exc, traceback) -> None:
        if self.enabled and os.name == "nt":
            ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS)
