"""Cohere Transcribe 2 교차 검증 (작업 지시서 #156) — shadow 전용, quality_gate 판정에 연결하지 않는다.

torch 는 import 하지 않는다. 모델은 `.venv-cohere` 의 tools/cohere_stt_batch.py 를 subprocess 로만 부른다.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from studio.core.paths import ROOT

MODEL_2B = "CohereLabs/cohere-transcribe-2.0"
MODEL_NANO = "CohereLabs/cohere-transcribe-2.0-nano"
MODELS = {"2b": MODEL_2B, "nano": MODEL_NANO}
CROSS_SIM_MIN = 0.90
BRIDGE = Path("tools") / "cohere_stt_batch.py"


def venv_python(root=ROOT) -> Path | None:
    env = os.environ.get("COHERE_STT_PYTHON")
    if env:
        p = Path(env)
    else:
        sub = ("Scripts", "python.exe") if sys.platform == "win32" else ("bin", "python")
        p = Path(root).joinpath(".venv-cohere", *sub)
    return p if p.is_file() else None


def available(root=ROOT) -> tuple[bool, str]:
    if venv_python(root) is None:
        return False, "COHERE_STT_PYTHON 파일 없음" if os.environ.get("COHERE_STT_PYTHON") else ".venv-cohere 없음"
    if not (Path(root) / BRIDGE).is_file():
        return False, f"{BRIDGE.as_posix()} 없음"
    return True, ""


def transcribe(items: list[tuple[str, Path]], model: str = "nano", language: str = "ko",
               root=ROOT, timeout: int = 900) -> dict:
    """[(id, wav)] → 브리지 결과 dict. 어떤 실패도 예외 대신 {"ok": False, "error", "items": []}."""
    ok, why = available(root)
    if not ok:
        return {"ok": False, "error": why, "items": []}
    model_id = MODELS.get(model, model)
    tmp = Path(tempfile.mkdtemp(prefix="cohere_stt_"))
    req, out = tmp / "req.json", tmp / "res.json"
    try:
        req.write_text(json.dumps({"model": model_id, "language": language,
                                   "items": [{"id": i, "wav": str(Path(w).resolve())} for i, w in items]},
                                  ensure_ascii=False), encoding="utf-8")
        p = subprocess.run([str(venv_python(root)), str(Path(root) / BRIDGE), "--in", str(req), "--out", str(out)],
                           capture_output=True, timeout=timeout, cwd=str(root))
        tail = ((p.stdout or b"") + (p.stderr or b"")).decode("utf-8", "replace")[-300:]
        if not out.is_file():
            return {"ok": False, "error": f"브리지 결과 없음(exit {p.returncode}): {tail}", "items": []}
        res = json.loads(out.read_text(encoding="utf-8"))
        res["exit_code"] = p.returncode
        if p.returncode != 0:
            res["ok"] = False
            res.setdefault("error", "; ".join(res.get("errors") or []) or tail)
        return res
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": f"시간초과 {timeout}s", "items": []}
    except Exception as e:
        return {"ok": False, "error": f"{type(e).__name__}: {e}"[:300], "items": []}


def verify_cut(script_cut: str, heard: str) -> dict:
    """대본 한 문장 ↔ 받아쓰기. quality_gate 와 같은 순수 함수로 비교(판정은 이 모듈 상수 기준)."""
    from ai_gateway.quality_gate import _canon, _heard_numbers, _sim, number_values
    from studio.pipeline.number_ko import apply_pronunciation, normalize_tts_text
    exp = normalize_tts_text(apply_pronunciation(script_cut))
    heard_n = apply_pronunciation(apply_pronunciation(heard, "stt_equiv"))
    ratio = _sim(_canon(exp), _canon(heard_n))
    have = dict(_heard_numbers(heard_n)[0])
    missing = []
    for v in number_values(exp):
        if have.get(v, 0) > 0:
            have[v] -= 1
        else:
            missing.append(f"{int(v)}" if v == int(v) else f"{v}")
    numbers_ok = not missing
    return {"match": numbers_ok and ratio >= CROSS_SIM_MIN, "ratio": round(ratio, 3), "numbers_ok": numbers_ok,
            "missing_numbers": missing, "expected": exp[:200], "heard": heard_n[:200]}


def crosscheck(video, script: str, failed_cuts: list[dict], models=("nano",), **kw) -> dict:
    """(다음 단계 A-2) 실패 컷만 구간 추출 → transcribe → verify_cut 으로 shadow 기록. 아직 구현하지 않는다."""
    raise NotImplementedError("#156 A-2 단계에서 구현")
