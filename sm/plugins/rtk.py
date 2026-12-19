"""plugins/rtk — 명령 출력 압축기(rtk) 연결. 없으면 원본 명령 그대로 실행(토큰 절약용, 기능 영향 없음)."""
from __future__ import annotations

import shutil
import subprocess
from typing import Sequence


def available() -> bool:
    return shutil.which("rtk") is not None


def wrap(cmd: Sequence[str], bypass: bool = False) -> list[str]:
    """rtk 가 있으면 ['rtk', *cmd]; bypass=True 면 ['rtk','bypass',*cmd]; 없으면 cmd 그대로."""
    if not available():
        return list(cmd)
    return ["rtk", "bypass", *cmd] if bypass else ["rtk", *cmd]


def run(cmd: Sequence[str], bypass: bool = False, **kw) -> subprocess.CompletedProcess:
    kw.setdefault("capture_output", True)
    kw.setdefault("text", True)
    kw.setdefault("encoding", "utf-8")
    kw.setdefault("errors", "replace")
    return subprocess.run(wrap(cmd, bypass), **kw)
