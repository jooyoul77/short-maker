"""제품 쇼츠 엔진 어댑터: TTS 대본 정규화(캐시 키) + Remotion 로컬 렌더 + 품질 게이트.

실제 TTS 합성(GPU)은 기존 focus_short.make_voice 를 쓰는 프로덕션 경로 몫이다.
테스트계는 정규화 결과(tts_text)와 캐시 키만 만들어 드리프트를 잡는다.
"""
from __future__ import annotations

from pathlib import Path

from sm.core.tts_cache import tts_key

from . import gate, remotion_engine


def tts_plan(lines: list[str], voice: str = "") -> list[dict]:
    from studio.pipeline.number_ko import normalize_tts_text
    out = []
    for ln in lines:
        t = normalize_tts_text(ln)
        out.append({"text": ln, "tts_text": t, "key": tts_key(t, voice)})
    return out


def render_local(order: dict, lines: list[str], out: Path) -> tuple[Path, list[str]]:
    mp4 = remotion_engine.render({"title": order["title"], "lines": lines}, out)
    return mp4, gate.check(mp4)
