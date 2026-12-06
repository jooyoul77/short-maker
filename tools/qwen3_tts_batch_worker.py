"""Qwen3-TTS 배치 워커 — 모델을 1번만 올려 여러 문장을 합성한다 (stats_longform 롱폼용). tts_venv 파이썬으로만 실행.

    tts_venv\Scripts\python.exe tools\qwen3_tts_batch_worker.py --jobs jobs.json
jobs.json = {"speaker": "Sohee", "language": "Korean", "instruct": "...", "items": [{"text": "...", "out": "a.wav"}, ...]}
이미 out 파일이 있으면 건너뛴다(이어하기). 진행은 stdout 에 'PROGRESS i/n', 끝에 RESULT {json}.
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODEL_DIR = ROOT / "models_audio" / "Qwen__Qwen3-TTS-12Hz-1.7B-CustomVoice"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--jobs", required=True)
    a = ap.parse_args()
    jobs = json.loads(Path(a.jobs).read_text(encoding="utf-8"))
    res = {"ok": False, "done": 0, "total": len(jobs["items"])}
    try:
        import soundfile as sf
        import torch
        from qwen_tts import Qwen3TTSModel
        t0 = time.time()
        model = Qwen3TTSModel.from_pretrained(str(MODEL_DIR), device_map="cuda:0", dtype=torch.bfloat16,
                                              attn_implementation="sdpa")
        res["load_sec"] = round(time.time() - t0, 1)
        audio = 0.0
        for i, it in enumerate(jobs["items"]):
            out = Path(it["out"])
            if out.exists() and out.stat().st_size > 1000:
                res["done"] += 1
                continue
            kw = {"text": it["text"], "language": jobs.get("language", "Korean"), "speaker": jobs.get("speaker", "Sohee")}
            if jobs.get("instruct"):
                kw["instruct"] = jobs["instruct"]
            wavs, sr = model.generate_custom_voice(**kw)
            out.parent.mkdir(parents=True, exist_ok=True)
            sf.write(str(out), wavs[0], sr)
            audio += len(wavs[0]) / sr
            res["done"] += 1
            print(f"PROGRESS {i + 1}/{res['total']} ({time.time() - t0:.0f}s, 음성 {audio:.0f}s)", flush=True)
        res["ok"] = True
        res["total_sec"] = round(time.time() - t0, 1)
    except Exception as e:  # noqa: BLE001
        res["error"] = f"{type(e).__name__}: {e}"
    print("RESULT " + json.dumps(res, ensure_ascii=False), flush=True)
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
