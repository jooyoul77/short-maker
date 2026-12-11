"""Phase 57: Qwen3-TTS 1.7B CustomVoice 1문장 생성 워커 — tts_venv 파이썬으로만 실행한다.

    tts_venv\\Scripts\\python.exe tools\\qwen3_tts_worker.py --text "..." --out rendered\\qwen3_tts_sample.wav

결과는 마지막 줄에 JSON 한 줄(RESULT {...})로 출력한다 (tools/audio_anima_bench.py 가 읽음).
flash-attn 은 윈도우 빌드가 어려워 sdpa 로 실행한다.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODEL_DIR = ROOT / "models_audio" / "Qwen__Qwen3-TTS-12Hz-1.7B-CustomVoice"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--text", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--speaker", default="Sohee")
    ap.add_argument("--language", default="Korean")
    ap.add_argument("--instruct", default="")
    a = ap.parse_args()
    res = {"ok": False, "model_dir": str(MODEL_DIR), "speaker": a.speaker, "language": a.language,
           "instruct": a.instruct, "attn_implementation": "sdpa"}
    try:
        try:                                   # Ollama VRAM 언로드 (#196). 실패해도 합성은 계속
            sys.path.insert(0, str(ROOT))
            from ai_gateway.vram_guard import free_gpu
            res["vram_unload"] = free_gpu(comfy=False)
        except Exception:  # noqa: BLE001
            res["vram_unload"] = "import_failed"
        import soundfile as sf
        import torch
        from qwen_tts import Qwen3TTSModel
        res["torch"], res["cuda"] = torch.__version__, torch.cuda.is_available()
        t0 = time.time()
        model = Qwen3TTSModel.from_pretrained(str(MODEL_DIR), device_map="cuda:0", dtype=torch.bfloat16,
                                              attn_implementation="sdpa")
        res["load_sec"] = round(time.time() - t0, 2)
        try:
            res["supported_speakers"] = list(model.get_supported_speakers())
        except Exception:  # noqa: BLE001
            pass
        torch.cuda.reset_peak_memory_stats()
        t1 = time.time()
        kw = {"text": a.text, "language": a.language, "speaker": a.speaker}
        if a.instruct:
            kw["instruct"] = a.instruct
        wavs, sr = model.generate_custom_voice(**kw)
        res["generate_sec"] = round(time.time() - t1, 2)
        out = Path(a.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        sf.write(str(out), wavs[0], sr)
        res.update({"ok": True, "out": str(out), "sample_rate": sr,
                    "audio_sec": round(len(wavs[0]) / sr, 2),
                    "peak_vram_mb": round(torch.cuda.max_memory_allocated() / 2**20)})
        res["rtf"] = round(res["generate_sec"] / max(res["audio_sec"], 1e-6), 2)
    except Exception as e:  # noqa: BLE001
        res["error"] = f"{type(e).__name__}: {e}"
    print("RESULT " + json.dumps(res, ensure_ascii=False))
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
