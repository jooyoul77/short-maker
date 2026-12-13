"""아나운서 방송 음질 마스터링 (Phase 61, 작업 지시서 #54).

Qwen3-TTS(소희) 같은 TTS 음성에 뉴스·경제 아나운서 음역대 EQ + 방송 컴프레서 + -14 LUFS 를 FFmpeg 한 번으로 씌운다.

    from ai_gateway.audio_mastering import master_announcer_voice
    master_announcer_voice("in.wav", "out.wav")
"""
from __future__ import annotations

import shutil
import subprocess
import time
from pathlib import Path

# 80Hz 하이패스(웅웅거림 제거) → 200Hz 중저음 펀치 → 3.5kHz 명료도 → 방송 컴프레서 → 유튜브 기준 -14 LUFS
ANNOUNCER_FILTER = (
    "highpass=f=80,"
    "equalizer=f=200:t=q:w=1.2:g=2.5,"
    "equalizer=f=3500:t=q:w=1.5:g=3.0,"
    "acompressor=threshold=-18dB:ratio=3.5:attack=10:release=120,"
    "loudnorm=I=-14:TP=-1.5:LRA=7"
)


def get_announcer_filter() -> str:
    """영상 렌더에서 `-af` 로 바로 쓸 수 있는 필터 문자열."""
    return ANNOUNCER_FILTER


def _ffmpeg() -> str:
    exe = shutil.which("ffmpeg")
    if not exe:
        try:
            import imageio_ffmpeg  # type: ignore
            exe = imageio_ffmpeg.get_ffmpeg_exe()
        except Exception:
            exe = None
    if not exe:
        raise RuntimeError("ffmpeg 를 찾지 못했습니다 (PATH 에 ffmpeg 필요).")
    return exe


def build_command(in_wav: str | Path, out_wav: str | Path, sample_rate: int = 48000) -> list[str]:
    return [_ffmpeg(), "-y", "-hide_banner", "-loglevel", "error", "-i", str(in_wav),
            "-af", ANNOUNCER_FILTER, "-ar", str(sample_rate), "-ac", "1", "-c:a", "pcm_s16le", str(out_wav)]


def master_announcer_voice(in_wav: str | Path, out_wav: str | Path, sample_rate: int = 48000) -> dict:
    """in_wav 를 아나운서 방송 음질로 마스터링해 out_wav 로 저장. 걸린 시간 등 정보를 dict 로 돌려준다."""
    in_wav, out_wav = Path(in_wav), Path(out_wav)
    if not in_wav.exists():
        raise FileNotFoundError(in_wav)
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()
    r = subprocess.run(build_command(in_wav, out_wav, sample_rate), capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    sec = round(time.perf_counter() - t0, 3)
    if r.returncode != 0 or not out_wav.exists():
        raise RuntimeError(f"ffmpeg 마스터링 실패: {r.stderr.strip()[:400]}")
    return {"in": str(in_wav), "out": str(out_wav), "seconds": sec, "filter": ANNOUNCER_FILTER,
            "sample_rate": sample_rate}


def measure_loudness(wav: str | Path) -> dict:
    """loudnorm 측정 모드로 통합 음량(LUFS)·트루피크를 잰다."""
    import json
    import re
    r = subprocess.run([_ffmpeg(), "-hide_banner", "-i", str(wav), "-af", "loudnorm=print_format=json",
                        "-f", "null", "-"], capture_output=True, text=True, encoding="utf-8", errors="replace")
    m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", r.stderr, re.S)
    if not m:
        return {}
    d = json.loads(m.group(0))
    return {"lufs": float(d["input_i"]), "true_peak": float(d["input_tp"]), "lra": float(d["input_lra"])}


# #267: 경제 채널(`숫자로 읽는 세상`) 앵커 마스터 — tools/voice_anchor_266.py ANCHOR_MASTER 와 같은 문자열
ECON_ANCHOR_FILTER = (
    "highpass=f=90,"
    "equalizer=f=180:t=q:w=1.2:g=1.5,"
    "equalizer=f=3200:t=q:w=1.4:g=3.0,"
    "equalizer=f=5200:t=q:w=1.6:g=2.0,"
    "equalizer=f=900:t=q:w=1.2:g=-1.5,"
    "acompressor=threshold=-20dB:ratio=4:attack=5:release=100,"
    "loudnorm=I=-14:TP=-1.5:LRA=6"
)


def get_econ_anchor_filter() -> str:
    return ECON_ANCHOR_FILTER


def master_econ_anchor_voice(in_wav: str | Path, out_wav: str | Path | None = None, sample_rate: int = 48000) -> dict:
    """경제 앵커 마스터. out_wav 생략/같은 경로면 임시 파일에 쓴 뒤 교체(원본 파괴 금지). 실패는 RuntimeError."""
    import os
    in_wav = Path(in_wav)
    if not in_wav.exists():
        raise FileNotFoundError(in_wav)
    final = Path(out_wav) if out_wav else in_wav
    inplace = final.resolve() == in_wav.resolve()
    dst = final.with_name(final.stem + ".tmp.wav") if inplace else final
    dst.parent.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()
    r = subprocess.run([_ffmpeg(), "-y", "-hide_banner", "-loglevel", "error", "-i", str(in_wav),
                        "-af", ECON_ANCHOR_FILTER, "-ar", str(sample_rate), "-ac", "1", "-c:a", "pcm_s16le", str(dst)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    sec = round(time.perf_counter() - t0, 3)
    if r.returncode != 0 or not dst.exists():
        if inplace and dst.exists():
            dst.unlink()
        raise RuntimeError(f"ffmpeg 경제 앵커 마스터링 실패: {r.stderr.strip()[:400]}")
    if inplace:
        os.replace(dst, final)
    ld = measure_loudness(final)
    return {"in": str(in_wav), "out": str(final), "seconds": sec, "filter": ECON_ANCHOR_FILTER,
            "sample_rate": sample_rate, "lufs": ld.get("lufs"), "true_peak": ld.get("true_peak")}
