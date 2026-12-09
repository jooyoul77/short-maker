"""Qwen3-ForcedAligner 일괄 정렬 브리지 (작업 지시서 #146) — `.venv-align` 파이썬 전용.

  .venv-align\\Scripts\\python.exe tools\\qwen_align_batch.py --in req.json --out res.json
  .venv-align\\Scripts\\python.exe tools\\qwen_align_batch.py --wav a.wav --text "발화형 대본" --out res.json

모델은 한 번만 올린다. 항목 하나가 실패해도 계속하고 errors 에 남긴다.
종료코드 2 = 인자 오류·모델 로드 실패, 그 밖에는 0.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODEL = "Qwen/Qwen3-ForcedAligner-0.6B"
MAX_SEC = 240.0


def _field(u, *names):
    for n in names:
        v = u.get(n) if isinstance(u, dict) else getattr(u, n, None)
        if v is not None:
            return v
    raise ValueError(f"unit 에 {names} 가 없음: {type(u).__name__}")


def extract_units(res) -> list[dict]:
    """align() 결과 모양이 무엇이든 [{"w","start","end"}] 로 바꾼다. (0.0.6 은 [ForcedAlignResult(items=[...])])"""
    if isinstance(res, list) and res and isinstance(res[0], list):
        seq = res[0]
    else:
        head = res[0] if isinstance(res, list) and res else res
        seq = None
        for name in ("items", "words", "units"):
            v = getattr(head, name, None)
            if v is not None and not callable(v):
                seq = v
                break
        if seq is None:
            seq = res if isinstance(res, list) and res and hasattr(res[0], "start_time") else head
    return [{"w": str(_field(u, "text", "w")),
             "start": round(float(_field(u, "start_time", "start")), 3),
             "end": round(float(_field(u, "end_time", "end")), 3)} for u in seq]


def write(path: str, data: dict) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser(description="Qwen3 강제정렬 (일괄)")
    ap.add_argument("--in", dest="inp", help="요청 JSON")
    ap.add_argument("--out", required=True, help="결과 JSON")
    ap.add_argument("--wav")
    ap.add_argument("--text")
    a = ap.parse_args()
    if bool(a.inp) == bool(a.wav and a.text):
        ap.error("--in 하나 또는 --wav 와 --text 둘 다를 주세요")
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

    if not os.environ.get("HF_HOME"):
        os.environ["HF_HOME"] = str(ROOT / ".venv-align" / "hf")
    os.environ.setdefault("HF_HUB_OFFLINE", "1")     # 모델이 없으면 새로 받지 않고 실패한다
    out = {"ok": False, "model": MODEL, "device": "cuda", "hf_home": os.environ["HF_HOME"],
           "load_sec": 0.0, "items": [], "errors": []}
    try:
        if a.inp:
            req = json.loads(Path(a.inp).read_text(encoding="utf-8-sig"))
        else:
            req = {"items": [{"id": Path(a.wav).stem, "wav": a.wav, "text": a.text}]}
        name = out["model"] = req.get("model") or MODEL
        language = req.get("language") or "Korean"
        items = list(req["items"])

        import soundfile as sf
        import torch
        from qwen_asr import Qwen3ForcedAligner

        if not torch.cuda.is_available():
            raise RuntimeError("cuda 를 쓸 수 없음 (CPU 로는 돌리지 않는다)")
        t0 = time.time()
        model = Qwen3ForcedAligner.from_pretrained(name, dtype=torch.bfloat16, device_map="cuda")
        out["load_sec"] = round(time.time() - t0, 2)
    except Exception as e:
        out["error"] = f"{type(e).__name__}: {str(e)[:300]}"
        write(a.out, out)
        print(f"실패: {out['error']}")
        return 2

    for it in items:
        iid = str(it.get("id"))
        try:
            wav_sec = float(sf.info(it["wav"]).duration)
            if wav_sec > MAX_SEC:
                raise ValueError(f"너무 김(>{MAX_SEC:.0f}s)")
            t0 = time.time()
            res = model.align(audio=str(it["wav"]), text=it["text"], language=language)
            out["items"].append({"id": iid, "wav_sec": round(wav_sec, 3), "align_sec": round(time.time() - t0, 2),
                                 "units": extract_units(res)})
        except Exception as e:
            out["errors"].append({"id": iid, "error": f"{type(e).__name__}: {str(e)[:200]}"})
    out["ok"] = True
    write(a.out, out)
    print(f"모델 {out['model']} (cuda)")
    print(f"로드 {out['load_sec']}초")
    print(f"항목 {len(items)}개 · 실패 {len(out['errors'])}개")
    return 0


if __name__ == "__main__":
    sys.exit(main())
