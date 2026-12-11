"""Qwen3-TTS 1.7B Base 참조 음성 복제 배치 워커 — 잠근 앵커 음성으로 같은 음색을 계속 뽑는다 (작업 지시서 #209).

    tts_venv\\Scripts\\python.exe tools\\qwen3_tts_clone_worker.py --jobs jobs.json [--force]

jobs.json = {"language": "Korean", "ref_audio": "studio/assets/voices/anchor_v2_seed202_pause.wav",
             "ref_text": "경제 소식입니다. ...", "x_vector_only_mode": false,
             "sampling": {...}, "items": [{"text": "...", "out": "a.wav", "seed": 202}...]}
- 참조 음성 + 그 대본(ICL 모드)으로 화자 임베딩과 오디오 코드를 한 번만 만들어(`create_voice_clone_prompt`)
  모든 항목에 재사용한다 — 항목마다 프롬프트를 다시 계산하지 않으므로 11컷이 같은 조건이 된다.
- 항목마다 `torch.manual_seed(seed)` + `torch.cuda.manual_seed_all(seed)` 로 시드를 고정한 뒤 `generate_voice_clone()`.
- 진행은 stdout 에 `PROGRESS i/n`, 항목마다 `RESULT {json}` 한 줄. 실패 항목은 `RESULT {"ok": false}` 로 남기고 다음 항목을 계속한다.
- 실존 인물 복제에 쓰지 않는다. 참조 음성은 #207 에서 만든 가상 아나운서(VoiceDesign, Apache-2.0)뿐이다.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODEL_DIR = ROOT / "models_audio" / "Qwen__Qwen3-TTS-12Hz-1.7B-Base"
DEFAULT_SAMPLING = {"do_sample": True, "temperature": 0.9, "top_k": 50, "top_p": 1.0, "repetition_penalty": 1.05}
# 공식 예제(examples/test_model_12hz_base.py)의 생성 인자. 설치본이 모르는 인자면 아래에서 빼고 다시 부른다.
EXTRA_GEN = {"max_new_tokens": 2048, "subtalker_dosample": True, "subtalker_top_k": 50,
             "subtalker_top_p": 1.0, "subtalker_temperature": 0.9}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--jobs", required=True)
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    jobs = json.loads(Path(a.jobs).read_text(encoding="utf-8"))
    items = jobs.get("items") or []
    res = {"ok": False, "done": 0, "failed": 0, "skipped": 0, "total": len(items), "model_dir": str(MODEL_DIR),
           "ref_audio": jobs.get("ref_audio"), "ref_text": jobs.get("ref_text"),
           "x_vector_only_mode": bool(jobs.get("x_vector_only_mode")),
           "language": jobs.get("language") or "Korean",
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
        ref_audio, ref_text = jobs.get("ref_audio"), jobs.get("ref_text")
        prompt = None
        t1 = time.time()
        try:                                   # 참조 프롬프트는 한 번만(11컷이 같은 조건이 된다)
            prompt = model.create_voice_clone_prompt(ref_audio=ref_audio, ref_text=ref_text,
                                                     x_vector_only_mode=bool(jobs.get("x_vector_only_mode")))
            res["prompt_mode"] = "cached"
        except Exception as e:  # noqa: BLE001 — 설치본에 없으면 항목마다 직접 넘긴다
            res["prompt_mode"] = "per_item"
            res["prompt_error"] = f"{type(e).__name__}: {str(e)[:200]}"
        res["prompt_sec"] = round(time.time() - t1, 2)
        sampling = res["sampling"]
        for i, it in enumerate(items):
            out = Path(it["out"])
            item = {"out": str(out), "seed": it.get("seed"), "chars": len(it.get("text") or "")}
            if out.exists() and out.stat().st_size > 1000 and not a.force:
                item.update(ok=True, skipped=True)
                res["skipped"] += 1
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
                kw = {"text": it["text"], "language": it.get("language") or res["language"]}
                if prompt is not None:
                    kw["voice_clone_prompt"] = prompt
                else:
                    kw.update(ref_audio=ref_audio, ref_text=ref_text,
                              x_vector_only_mode=bool(jobs.get("x_vector_only_mode")))
                t2 = time.time()
                try:
                    wavs, sr = model.generate_voice_clone(**kw, **sampling, **EXTRA_GEN)
                    item["extra_gen"] = True
                except TypeError as e:         # 생성 인자를 모르는 설치본 — 기본 인자로 한 번만 다시
                    wavs, sr = model.generate_voice_clone(**kw, **sampling)
                    item["extra_gen"] = False
                    item["extra_gen_error"] = f"{type(e).__name__}: {str(e)[:160]}"
                out.parent.mkdir(parents=True, exist_ok=True)
                sf.write(str(out), wavs[0], sr)
                item.update(ok=True, sample_rate=sr, audio_sec=round(len(wavs[0]) / sr, 2),
                            gen_sec=round(time.time() - t2, 2),
                            peak_vram_mb=round(torch.cuda.max_memory_allocated() / 2**20)
                            if torch.cuda.is_available() else None)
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
