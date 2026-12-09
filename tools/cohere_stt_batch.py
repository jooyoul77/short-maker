"""Cohere Transcribe 2 일괄 받아쓰기 — `.venv-cohere` 전용 실행기 (작업 지시서 #156).

입력 JSON  {"model","language","items":[{"id","wav"}]}
출력 JSON  {"ok","model","torch","transformers","cuda","load_sec","items":[{id,ok,text,infer_sec,peak_vram_mb,error}],"errors"}
종료코드: 0 정상(항목 실패 포함) / 2 인자·모델 로드 실패.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import wave
from array import array
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_MODEL = "CohereLabs/cohere-transcribe-2.0-nano"


def read_wav_16k(path: str) -> list[float]:
    """stdlib wave 로 16-bit PCM → 16kHz 모노 float 리스트 (선형 리샘플, 판정용)."""
    with wave.open(str(path), "rb") as w:
        if w.getsampwidth() != 2:
            raise ValueError("16-bit PCM WAV 만 지원")
        ch, sr, n = w.getnchannels(), w.getframerate(), w.getnframes()
        raw = array("h")
        raw.frombytes(w.readframes(n))
    if sys.byteorder == "big":
        raw.byteswap()
    mono = [sum(raw[i:i + ch]) / (ch * 32768.0) for i in range(0, len(raw) - ch + 1, ch)]
    if sr == 16000 or not mono:
        return mono
    out_n = int(len(mono) * 16000 / sr)
    step = sr / 16000.0
    out = []
    for i in range(out_n):
        pos = i * step
        j = int(pos)
        frac = pos - j
        nxt = mono[j + 1] if j + 1 < len(mono) else mono[j]
        out.append(mono[j] * (1 - frac) + nxt * frac)
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="Cohere Transcribe 2 batch (venv-cohere)")
    ap.add_argument("--in", dest="inp", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    os.environ.setdefault("HF_HOME", str(ROOT / ".venv-cohere" / "hf"))
    try:
        req = json.loads(Path(a.inp).read_text(encoding="utf-8"))
    except Exception as e:
        print(f"입력 JSON 오류: {e}", file=sys.stderr)
        return 2
    model_id = req.get("model") or DEFAULT_MODEL
    lang = req.get("language") or "ko"
    res = {"ok": False, "model": model_id, "items": [], "errors": []}
    try:
        import torch
        import transformers
        from transformers import AutoModelForSpeechSeq2Seq, AutoProcessor
        res.update(torch=torch.__version__, transformers=transformers.__version__,
                   cuda=torch.cuda.get_device_name(0) if torch.cuda.is_available() else None)
        t0 = time.perf_counter()
        processor = AutoProcessor.from_pretrained(model_id)
        model = AutoModelForSpeechSeq2Seq.from_pretrained(model_id, device_map="auto")
        res["load_sec"] = round(time.perf_counter() - t0, 2)
    except Exception as e:
        res["errors"].append(f"모델 로드 실패: {type(e).__name__}: {e}"[:500])
        Path(a.out).write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
        return 2

    def run(audio):
        inputs = processor.apply_transcription_request(audio, language=lang, transcript_mode="clean")
        inputs = inputs.to(model.device, dtype=model.dtype)
        outputs = model.generate(**inputs)
        try:
            return processor.decode(outputs, skip_special_tokens=True,
                                    audio_chunk_index=inputs["audio_chunk_index"])[0]
        except TypeError:
            return processor.decode(outputs, skip_special_tokens=True)[0]

    for it in req.get("items", []):
        row = {"id": it.get("id"), "ok": False, "text": "", "infer_sec": None, "peak_vram_mb": None, "error": None}
        try:
            if torch.cuda.is_available():
                torch.cuda.reset_peak_memory_stats()
            t1 = time.perf_counter()
            try:
                text = run(str(it["wav"]))
            except Exception:
                text = run(read_wav_16k(it["wav"]))      # soundfile·torchcodec 문제 시 직접 읽기
            row.update(ok=True, text=str(text).strip(), infer_sec=round(time.perf_counter() - t1, 3))
            if torch.cuda.is_available():
                row["peak_vram_mb"] = round(torch.cuda.max_memory_allocated() / 1024 ** 2)
        except Exception as e:
            row["error"] = f"{type(e).__name__}: {e}"[:400]
            res["errors"].append(f"{row['id']}: {row['error']}")
        res["items"].append(row)
    res["ok"] = any(r["ok"] for r in res["items"]) or not res["items"]
    Path(a.out).write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
