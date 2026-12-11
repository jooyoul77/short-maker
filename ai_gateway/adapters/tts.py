"""TTS 어댑터 (Phase 58) — Qwen3-TTS 1.7B CustomVoice(Sohee, 기본) · edge-tts(빠른 폴백).

Qwen3-TTS 는 ComfyUI·studio venv 와 분리된 tts_venv(torch cu128 + qwen-tts)에서 tools/qwen3_tts_worker.py 를
하위 프로세스로 돌린다(마지막 줄 `RESULT {...}` JSON 을 읽음). 실행 전에 ComfyUI·Ollama VRAM 을 비운다.
edge-tts 는 studio venv 에서 바로 MS 클라우드 음성(ko-KR-SunHiNeural)을 받아 ffmpeg 로 wav 변환한다(GPU 0).
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import os
import shutil
import subprocess
import time
import wave
from pathlib import Path

from .base import TTSRequest, TTSResult

ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = ROOT / "output" / "ai_gateway"
WORKER = ROOT / "tools" / "qwen3_tts_worker.py"


def default_out(model_id: str, text: str, ext: str = ".wav") -> Path:
    h = hashlib.sha1(text.encode("utf-8")).hexdigest()[:10]
    return OUT_DIR / f"{model_id}_{h}{ext}"


def wav_info(p: Path) -> tuple[float | None, int | None]:
    try:
        with wave.open(str(p)) as w:
            return round(w.getnframes() / w.getframerate(), 2), w.getframerate()
    except Exception:  # noqa: BLE001
        return None, None


def _base(m: dict, **kw) -> TTSResult:
    return TTSResult(model=m["id"], commercial_ok=m["commercial_ok"], license=m["license"], **kw)


class Qwen3TTSAdapter:
    def __init__(self, runner=subprocess.run, free_vram=True):
        self.runner, self.free_vram = runner, free_vram

    def _free_gpu(self) -> dict | None:
        """ComfyUI free + Ollama 언로드 (#196). free_vram=False 면 전체 생략."""
        if not self.free_vram:
            return None
        from .. import vram_guard
        return vram_guard.free_gpu(comfy=True, ollama=True)

    def generate(self, m: dict, req: TTSRequest) -> TTSResult:
        speaker = req.speaker or m.get("default_voice", "Sohee")
        py = ROOT / m["venv_python"]
        if not req.text.strip():
            return _base(m, ok=False, speaker=speaker, error="text 비어 있음")
        out = Path(req.out_path) if req.out_path else default_out(m["id"], f"{speaker}|{req.instruct}|{req.text}")
        out.parent.mkdir(parents=True, exist_ok=True)
        cmd = [str(py), str(WORKER), "--text", req.text, "--out", str(out), "--speaker", speaker,
               "--language", req.language or "Korean"]
        if req.instruct:
            cmd += ["--instruct", req.instruct]
        vram = self._free_gpu()
        t0 = time.time()
        try:
            p = self.runner(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                            timeout=req.timeout_sec)
        except subprocess.TimeoutExpired:
            return _base(m, ok=False, speaker=speaker, elapsed_sec=round(time.time() - t0, 2),
                         error=f"시간 초과 {req.timeout_sec}s")
        wall = round(time.time() - t0, 2)
        line = next((ln for ln in reversed((p.stdout or "").splitlines()) if ln.startswith("RESULT ")), None)
        if not line:
            return _base(m, ok=False, speaker=speaker, elapsed_sec=wall,
                         error=f"exit {p.returncode}: {((p.stderr or '') + (p.stdout or ''))[-600:]}")
        r = json.loads(line[7:])
        if not r.get("ok"):
            return _base(m, ok=False, speaker=speaker, elapsed_sec=wall, error=r.get("error"), extra=r)
        return _base(m, ok=True, path=str(out), speaker=speaker, audio_sec=r.get("audio_sec"),
                     sample_rate=r.get("sample_rate"), elapsed_sec=wall, peak_vram_mb=r.get("peak_vram_mb"),
                     extra={**{k: r.get(k) for k in ("load_sec", "generate_sec", "rtf", "attn_implementation", "torch")},
                            **({"vram_unload": vram} if vram else {})})


class EdgeTTSAdapter:
    def __init__(self, communicate=None, ffmpeg: str | None = None):
        self.communicate, self.ffmpeg = communicate, ffmpeg

    def generate(self, m: dict, req: TTSRequest) -> TTSResult:
        voice = req.speaker if req.speaker.startswith(("ko-KR-", "en-", "ja-")) else m.get("default_voice")
        if not req.text.strip():
            return _base(m, ok=False, speaker=voice, error="text 비어 있음")
        out = Path(req.out_path) if req.out_path else default_out(m["id"], f"{voice}|{req.rate}|{req.text}")
        out.parent.mkdir(parents=True, exist_ok=True)
        t0 = time.time()
        try:
            comm = self.communicate
            if comm is None:
                import edge_tts
                comm = edge_tts.Communicate
            mp3 = out if out.suffix.lower() == ".mp3" else out.with_suffix(".edge.mp3")
            asyncio.run(comm(req.text, voice, rate=req.rate).save(str(mp3)))
            if mp3 != out:
                ff = self.ffmpeg or shutil.which("ffmpeg") or "ffmpeg"
                subprocess.run([ff, "-y", "-loglevel", "error", "-i", str(mp3), "-ar", "24000", "-ac", "1", str(out)],
                               check=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0)
                mp3.unlink(missing_ok=True)
        except Exception as e:  # noqa: BLE001
            return _base(m, ok=False, speaker=voice, elapsed_sec=round(time.time() - t0, 2),
                         error=f"{type(e).__name__}: {e}")
        sec, sr = wav_info(out)
        return _base(m, ok=True, path=str(out), speaker=voice, audio_sec=sec, sample_rate=sr,
                     elapsed_sec=round(time.time() - t0, 2), extra={"note": "MS 클라우드(네트워크 필요), GPU 0"})
