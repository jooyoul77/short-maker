"""TTS 해시 캐시: (정규화 대본·보이스·속도)의 sha256 → wav 경로. 같은 입력은 TTS 를 다시 돌리지 않는다."""
from __future__ import annotations

import hashlib
import shutil
from pathlib import Path
from typing import Callable

from .atomic import read_json, write_json


def tts_key(text: str, voice: str = "", speed: float = 1.0) -> str:
    norm = " ".join(text.split())
    return hashlib.sha256(f"{voice}|{speed:.3f}|{norm}".encode("utf-8")).hexdigest()


class TtsCache:
    def __init__(self, root: Path):
        self.root = Path(root)
        self.index = self.root / "index.json"

    def _path(self, key: str) -> Path:
        return self.root / f"{key[:2]}" / f"{key}.wav"

    def get(self, text: str, voice: str = "", speed: float = 1.0) -> Path | None:
        p = self._path(tts_key(text, voice, speed))
        return p if p.is_file() and p.stat().st_size > 0 else None

    def put(self, text: str, wav: Path, voice: str = "", speed: float = 1.0) -> Path:
        key = tts_key(text, voice, speed)
        dst = self._path(key)
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(wav, dst)
        idx = read_json(self.index, {}) or {}
        idx[key] = {"voice": voice, "speed": speed, "chars": len(text)}
        write_json(self.index, idx)
        return dst

    def get_or_make(self, text: str, make: Callable[[Path], None], voice: str = "", speed: float = 1.0) -> tuple[Path, bool]:
        """(wav, hit). 미스면 make(임시경로) 로 생성 후 캐시에 넣는다."""
        hit = self.get(text, voice, speed)
        if hit:
            return hit, True
        tmp = self.root / "_tmp.wav"
        tmp.parent.mkdir(parents=True, exist_ok=True)
        make(tmp)
        if not tmp.is_file() or tmp.stat().st_size == 0:
            raise RuntimeError("TTS 생성 결과가 비었다")
        out = self.put(text, tmp, voice, speed)
        tmp.unlink()
        return out, False
