"""경제 채널(`숫자로 읽는 세상`) 기본 성우 잠금 (#267).

    python -m ai_gateway.econ_voice --sample --out work/267_econ_voice
    python -m ai_gateway.econ_voice --text "문장" --out work/x/a.wav [--no-master] [--json]

Edge SunHi +15% · +3Hz + 경제 앵커 마스터(audio_mastering.ECON_ANCHOR_FILTER). 속도는 rate 안에 이미 있으므로 atempo 는 1.0.
리빙픽 제품 쇼츠는 이 값을 쓰지 않는다(소희 유지). studio 를 import 하지 않는다(ffmpeg 탐색만 try 안에서).
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import re
import shutil
import subprocess
import sys
import time
import wave
from array import array
from pathlib import Path

SCHEMA = "econ_voice_v1"
ENGINE = "gemini_kore"                # #409: Gemini Kore → 로컬 Qwen 복제만. Edge 는 주문서에 명시할 때만
VOICE, RATE, PITCH = "ko-KR-SunHiNeural", "+15%", "+3Hz"
SPEED = 1.0                            # atempo 배수 (rate 안에 이미 반영)
LEAD_MS, TAIL_MS, THRESHOLD_DB = 0.0, 80.0, -45.0
MASTER_VERSION = "anchor266"           # 캐시 키에 들어간다
ENGINES = ("gemini_kore", "edge_sunhi", "anchor_v2", "qwen")
_SPEEDS = {"gemini_kore": 1.0, "edge_sunhi": 1.0, "anchor_v2": 1.0, "qwen": 1.17}
SAMPLE_TEXT = ("미국 십 년물 국채 금리가 사점 팔팔 퍼센트까지 올랐는데, 유가는 오히려 칠 퍼센트 넘게 급락했습니다. "
               "이유는 단 하나, 공급 과잉 우려 때문입니다.")


def params(order: dict | None = None) -> dict:
    o = order or {}
    eng = o.get("tts_engine") or ("edge_sunhi" if any(o.get(k) for k in ("voice", "rate", "pitch")) else ENGINE)
    if eng not in ENGINES:
        raise ValueError("tts_engine: gemini_kore | edge_sunhi | anchor_v2 | qwen 중 하나여야 합니다")
    p = {"engine": eng, "voice": VOICE, "rate": RATE, "pitch": PITCH, "speed": _SPEEDS[eng], "master": MASTER_VERSION}
    if eng == "edge_sunhi":
        for k in ("voice", "rate", "pitch"):
            if o.get(k):
                p[k] = o[k]
    return p


def _ffmpeg() -> str:
    exe = shutil.which("ffmpeg")
    if not exe:
        try:
            from studio.pipeline.ffmpeg import ensure_tools
            ensure_tools()
        except Exception:  # noqa: BLE001
            pass
        exe = shutil.which("ffmpeg")
    if not exe:
        raise RuntimeError("ffmpeg 를 찾지 못했습니다.")
    return exe


def synth_mp3(text: str, out_mp3, *, voice: str = VOICE, rate: str = RATE, pitch: str = PITCH, tries: int = 3) -> None:
    import edge_tts
    out_mp3 = Path(out_mp3)
    out_mp3.parent.mkdir(parents=True, exist_ok=True)
    for k in range(1, tries + 1):
        try:
            asyncio.run(edge_tts.Communicate(text, voice, rate=rate, pitch=pitch).save(str(out_mp3)))
            if out_mp3.exists() and out_mp3.stat().st_size > 1000:
                return
        except Exception as e:  # noqa: BLE001
            if k == tries:
                raise RuntimeError(f"edge-tts 실패: {type(e).__name__}: {e}") from e
        if k < tries:
            time.sleep(2)
    raise RuntimeError("edge-tts 실패: 빈 결과")


def to_wav(src, out, sample_rate: int = 48000) -> None:
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    r = subprocess.run([_ffmpeg(), "-y", "-hide_banner", "-loglevel", "error", "-i", str(src), "-ar", str(sample_rate),
                        "-ac", "1", "-c:a", "pcm_s16le", str(out)], capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise RuntimeError(f"ffmpeg wav 변환 실패: {r.stderr.strip()[:300]}")


def trim_pcm(wav, keep_lead_ms: float = LEAD_MS, keep_tail_ms: float = TAIL_MS, threshold_db: float = THRESHOLD_DB) -> dict:
    """앞뒤 무음을 샘플 단위로 정확히 자른다(16bit 모노 PCM 전제, 제자리 저장)."""
    with wave.open(str(wav), "rb") as w:
        nch, width, rate = w.getnchannels(), w.getsampwidth(), w.getframerate()
        if nch != 1 or width != 2:
            raise ValueError("16bit 모노 wav 아님")
        data = array("h")
        data.frombytes(w.readframes(w.getnframes()))
    limit = int(32768 * (10 ** (threshold_db / 20)))
    first = next((i for i, v in enumerate(data) if abs(v) > limit), 0)
    last = next((i for i in range(len(data) - 1, -1, -1) if abs(data[i]) > limit), len(data) - 1)
    a = max(0, first - int(rate * keep_lead_ms / 1000))
    b = min(len(data), last + int(rate * keep_tail_ms / 1000))
    with wave.open(str(wav), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(data[a:b].tobytes())
    return {"before_sec": round(len(data) / rate, 3), "after_sec": round((b - a) / rate, 3),
            "lead_ms": round((first - a) / rate * 1000, 1)}


def lead_silence(wav, threshold_db: float = -45.0) -> float:
    r = subprocess.run([_ffmpeg(), "-hide_banner", "-i", str(wav), "-af", f"silencedetect=n={threshold_db}dB:d=0.01",
                        "-f", "null", "-"], capture_output=True, text=True, encoding="utf-8", errors="replace")
    found = [(float(a), float(b)) for a, b in
             re.findall(r"silence_start: ([\d.]+).*?silence_end: ([\d.]+)", r.stderr or "", re.S)]
    if not found:
        return 0.0
    a, b = found[0]
    return round(b, 3) if a < 0.02 else 0.0


def _seconds(wav) -> float:
    with wave.open(str(wav)) as w:
        return round(w.getnframes() / w.getframerate(), 3)


def master_file(in_wav, out_wav=None) -> dict:
    from ai_gateway.audio_mastering import master_econ_anchor_voice
    return master_econ_anchor_voice(in_wav, out_wav)


def speak(text: str, out_wav, *, voice: str = VOICE, rate: str = RATE, pitch: str = PITCH,
          master: bool = True, work_dir=None) -> dict:
    out_wav = Path(out_wav)
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(work_dir) if work_dir else out_wav.parent
    tmp.mkdir(parents=True, exist_ok=True)
    mp3 = tmp / (out_wav.stem + ".edge.mp3")
    synth_mp3(text, mp3, voice=voice, rate=rate, pitch=pitch)
    to_wav(mp3, out_wav)
    trim_pcm(out_wav)
    lufs = tp = None
    if master:
        m = master_file(out_wav)
        lufs, tp = m.get("lufs"), m.get("true_peak")
    return {"ok": True, "engine": "edge_sunhi", "voice": voice, "rate": rate, "pitch": pitch, "seconds": _seconds(out_wav),
            "lead_silence": lead_silence(out_wav), "lufs": lufs, "true_peak": tp, "master": MASTER_VERSION if master else None}


def speak_many(items: list[dict], *, order: dict | None = None, work_dir=None, log=print) -> dict:
    """문장 배치. 마스터는 하지 않는다(전체 내레이션에 한 번). 한 문장 실패는 3회 재시도 후 예외."""
    p = params(order)
    if p["engine"] == ENGINE:
        from ai_gateway import econ_tts
        return econ_tts.speak_batch(items, order=order, log=log)
    lead_max, failures = 0.0, []
    for n, it in enumerate(items, 1):
        out = Path(it["out"])
        err = None
        for _ in range(3):
            try:
                r = speak(it["text"], out, voice=p["voice"], rate=p["rate"], pitch=p["pitch"], master=False,
                          work_dir=work_dir)
                lead_max = max(lead_max, r["lead_silence"])
                err = None
                break
            except Exception as e:  # noqa: BLE001
                err = e
        if err is not None:
            failures.append(n)
            raise RuntimeError(f"SunHi 합성 실패({n}번째 문장 '{it['text'][:20]}'): {err}") from err
        if n % 20 == 0:
            log(f"  SunHi {n}/{len(items)}")
    return {"engine": "edge_sunhi", "voice": p["voice"], "rate": p["rate"], "pitch": p["pitch"], "count": len(items),
            "lead_max": lead_max, "failures": failures}


def _sha16(path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()[:16]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="경제 채널 기본 성우(#267)")
    ap.add_argument("--sample", action="store_true")
    ap.add_argument("--text")
    ap.add_argument("--text-file")
    ap.add_argument("--out", default="work/267_econ_voice")
    ap.add_argument("--no-master", action="store_true")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    if a.sample:
        text, out_dir = SAMPLE_TEXT, Path(a.out)
        wav = out_dir / "sample_267_sunhi.wav"
    else:
        text = a.text or (Path(a.text_file).read_text(encoding="utf-8") if a.text_file else None)
        if not text:
            ap.error("--sample 또는 --text/--text-file 필요")
        wav = Path(a.out)
        out_dir = wav.parent
    out_dir.mkdir(parents=True, exist_ok=True)
    r = speak(text, wav, master=not a.no_master)
    mp3 = wav.with_suffix(".mp3")
    subprocess.run([_ffmpeg(), "-y", "-hide_banner", "-loglevel", "error", "-i", str(wav), "-c:a", "libmp3lame",
                    "-b:a", "192k", str(mp3)], capture_output=True)
    rep = {"schema": SCHEMA, "engine": "edge_sunhi", "voice": r["voice"], "rate": r["rate"], "pitch": r["pitch"], "speed": SPEED,
           "master": None if a.no_master else MASTER_VERSION, "master_version": MASTER_VERSION, "seconds": r["seconds"],
           "lead_silence": r["lead_silence"], "lufs": r["lufs"], "true_peak": r["true_peak"], "sha256_16": _sha16(wav)}
    (out_dir / "report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(rep, ensure_ascii=False, indent=None if a.json else 2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
