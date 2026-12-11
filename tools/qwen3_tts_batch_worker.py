"""Qwen3-TTS 배치 워커 — 모델을 1번만 올려 여러 문장을 합성한다 (stats_longform 롱폼용). tts_venv 파이썬으로만 실행.

    tts_venv\Scripts\python.exe tools\qwen3_tts_batch_worker.py --jobs jobs.json
jobs.json = {"speaker": "Sohee", "language": "Korean", "instruct": "...", "items": [{"text": "...", "out": "a.wav"}, ...]}
out 이 있고 사이드카(<out>.hash)의 대본·화자·지시·언어 해시가 같을 때만 건너뛴다(이어하기). --force 는 전부 재합성. 진행은 stdout 에 'PROGRESS i/n', 끝에 RESULT {json}.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODEL_DIR = ROOT / "models_audio" / "Qwen__Qwen3-TTS-12Hz-1.7B-CustomVoice"


def tts_hash(text: str, speaker: str, instruct: str, language: str) -> str:
    return hashlib.sha256("\x00".join((text, speaker, instruct, language)).encode("utf-8")).hexdigest()[:16]


def sidecar(out: Path) -> Path:
    return out.with_suffix(out.suffix + ".hash")


def should_synth(out: Path, digest: str, force: bool = False) -> bool:
    if force or not out.exists() or out.stat().st_size <= 1000:
        return True
    try:
        return sidecar(out).read_text(encoding="utf-8").strip() != digest
    except (OSError, ValueError):
        return True


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--jobs", required=True)
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    jobs = json.loads(Path(a.jobs).read_text(encoding="utf-8"))
    res = {"ok": False, "done": 0, "total": len(jobs["items"]), "skipped": 0, "synth": 0}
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
        t0 = time.time()
        model = Qwen3TTSModel.from_pretrained(str(MODEL_DIR), device_map="cuda:0", dtype=torch.bfloat16,
                                              attn_implementation="sdpa")
        res["load_sec"] = round(time.time() - t0, 1)
        audio = 0.0
        for i, it in enumerate(jobs["items"]):
            out = Path(it["out"])
            kw = {"text": it["text"], "language": it.get("language") or jobs.get("language", "Korean"),
                  "speaker": it.get("speaker") or jobs.get("speaker", "Sohee")}
            instruct = it.get("instruct") or jobs.get("instruct")
            if instruct:
                kw["instruct"] = instruct
            digest = tts_hash(kw["text"], kw["speaker"], instruct or "", kw["language"])
            if not should_synth(out, digest, a.force):
                res["done"] += 1
                res["skipped"] += 1
                continue
            sidecar(out).unlink(missing_ok=True)          # 쓰다가 죽으면 다음에 다시 합성
            wavs, sr = model.generate_custom_voice(**kw)
            out.parent.mkdir(parents=True, exist_ok=True)
            sf.write(str(out), wavs[0], sr)
            sidecar(out).write_text(digest, encoding="utf-8")
            res["synth"] += 1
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
