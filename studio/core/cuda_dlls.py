"""Windows에서 pip로 설치한 nvidia-* 휠의 DLL 폴더를 프로세스에 등록한다 (스펙 §4-3)."""
from __future__ import annotations

import os
import sys
from pathlib import Path


def enable_nvidia_dlls() -> list[str]:
    if sys.platform != "win32":
        return []
    base = Path(sys.prefix) / "Lib" / "site-packages" / "nvidia"
    if not base.is_dir():
        return []
    added: list[str] = []
    for sub in ("cuda_runtime", "cublas", "cudnn"):
        for bin_dir in (base / sub / "bin", base / sub / "lib" / "x86_64"):
            if not bin_dir.is_dir():
                continue
            try:
                os.add_dll_directory(str(bin_dir))
            except (AttributeError, OSError):
                pass
            os.environ["PATH"] = str(bin_dir) + os.pathsep + os.environ.get("PATH", "")
            added.append(str(bin_dir))
    return added
