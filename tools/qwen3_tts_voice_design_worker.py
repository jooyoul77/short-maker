"""Qwen3-TTS 1.7B VoiceDesign 배치 워커 — 글로 목소리를 설명해 새 음성을 만든다 (작업 지시서 #206). tts_venv 파이썬으로만 실행한다.

    tts_venv\\Scripts\\python.exe tools\\qwen3_tts_voice_design_worker.py --jobs jobs.json [--force]

jobs.json = {"language": "Korean", "instruct": "...", "sampling": {...},
             "items": [{"text": "...", "out": "a.wav", "seed": 101, "repeat_of": "선택"}...]}
- 항목마다 `torch.manual_seed(seed)` + `torch.cuda.manual_seed_all(seed)` 로 시드를 고정한 뒤 `generate_voice_design()` 을 부른다.
- instruction 만으로 목소리를 만들므로 참조 오디오·화자 임베딩·복제는 쓰지 않는다(라이선스 문제 없음, Apache-2.0).
- 진행은 stdout 에 `PROGRESS i/n`, 항목마다 `RESULT {json}` 한 줄. 실패 항목은 `RESULT {"ok": false}` 로 남기고 다음 항목을 계속한다.
- `repeat_of` 가 있으면 같은 조건(시드 포함)을 한 번 더 뽑아 시드 재현성 확인용 파일을 만든다.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODEL_DIR = ROOT / "models_audio" / "Qwen__Qwen3-TTS-12Hz-1.7B-VoiceDesign"
DEFAULT_SAMPLING = {"do_sample": True, "temperature": 0.9, "top_k": 50, "top_p": 1.0, "repetition_penalty": 1.05}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--jobs", required=True)
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    jobs = json.loads(Path(a.jobs).read_text(encoding="utf-8"))
    items = jobs.get("items") or []
    res = {"ok": False, "done": 0, "failed": 0, "total": len(items), "model_dir": str(MODEL_DIR),
           "instruct": jobs.get("instruct"), "language": jobs.get("language") or "Korean",
           "sampling": {**DEFAULT_SAMPLING, **(jobs.get("sampling") or {})}, "items": []}
    try:
        import soundfile as sf
        import torch
        from qwen_tts import Qwen3TTSModel
        try:                                   # Ollama VRAM 언로드 (#196). 실패해도 합성은 계속
            sys.path.insert(0, str(ROOT))
            from ai_gateway.vram_guard import free_gpu
            res["vram_free"] = free_gpu(comfy=False)
        except Exception:  # noqa: BLE001
            res["vram_free"] = "import_failed"
        res["torch"], res["cuda"] = torch.__version__, torch.cuda.is_available()
        t0 = time.time()
        model = Qwen3TTSModel.from_pretrained(str(MODEL_DIR), device_map="cuda:0", dtype=torch.bfloat16,
                                              attn_implementation="sdpa")
        res["load_sec"] = round(time.time() - t0, 1)
        try:
            res["tts_model_type"] = getattr(model.model, "tts_model_type", None)
        except Exception:  # noqa: BLE001
            pass
        sampling = res["sampling"]
        for i, it in enumerate(items):
            out = Path(it["out"])
            item = {"out": str(out), "seed": it.get("seed"), "chars": len(it.get("text") or "")}
            if out.exists() and out.stat().st_size > 1000 and not a.force:
                item.update(ok=True, skipped=True)
                res["done"] += 1
                res["items"].append(item)
                print(f"PROGRESS {i + 1}/{res['total']} (skip)", flush=True)
                print("RESULT " + json.dumps(item, ensure_ascii=False), flush=True)
                continue
            try:
                seed = int(it.get("seed") or 0)
                torch.manual_seed(seed)
                torch.cuda.manual_seed_all(seed)
                if torch.cuda.is_available():
                    torch.cuda.reset_peak_memory_stats()
                t1 = time.time()
                wavs, sr = model.generate_voice_design(
                    text=it["text"], language=it.get("language") or res["language"],
                    instruct=it.get("instruct") or res["instruct"], **sampling)
                out.parent.mkdir(parents=True, exist_ok=True)
                sf.write(str(out), wavs[0], sr)
                item.update(ok=True, sample_rate=sr, audio_sec=round(len(wavs[0]) / sr, 2),
                            gen_sec=round(time.time() - t1, 2),
                            peak_vram_mb=round(torch.cuda.max_memory_allocated() / 2**20) if torch.cuda.is_available() else None,
                            repeat_of=it.get("repeat_of"))
                res["done"] += 1
            except Exception as e:  # noqa: BLE001 — 한 항목 실패가 전체를 멈추지 않는다
                item.update(ok=False, error=f"{type(e).__name__}: {str(e)[:300]}")
                res["failed"] += 1
            res["items"].append(item)
            print(f"PROGRESS {i + 1}/{res['total']}", flush=True)
            print("RESULT " + json.dumps(item, ensure_ascii=False), flush=True)
        res["ok"] = res["failed"] == 0 and res["done"] == res["total"]
        res["total_audio_sec"] = round(sum(x.get("audio_sec") or 0 for x in res["items"]), 2)
    except Exception as e:  # noqa: BLE001
        res["error"] = f"{type(e).__name__}: {str(e)[:400]}"
    print("RESULT " + json.dumps(res, ensure_ascii=False))
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
