"""voice_studio 어댑터(테스트계): TTS 대본 정규화 + 캐시 키 + 오디오 계약(props.audio)만 만든다.

실합성(GPU)은 외부 storygen-studio voice_studio 몫. 파일이 없으면 muted=True 로 계약을 지킨다.
"""
from __future__ import annotations

from pathlib import Path


def plan(lines: list[str], voice: str = "") -> list[dict]:
    from sm.engines.product import tts_plan
    return tts_plan(lines, voice)


def audio_contract(wav: Path | None = None, duration_s: float = 0.0) -> dict:
    if wav and Path(wav).is_file():
        return {"file": Path(wav).name, "url": None, "muted": False, "duration_s": duration_s}
    return {"file": None, "muted": True}
