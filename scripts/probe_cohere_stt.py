"""84번 컷 Cohere Transcribe 2 1회 실측 (작업 지시서 #156). 판정을 바꾸지 않는 기록 전용."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

SETUP = r"scripts\setup_cohere_venv.bat"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--wav", required=True)
    ap.add_argument("--script", required=True, help="이 wav 한 컷에 해당하는 대본 문장")
    ap.add_argument("--models", default="nano,2b")
    ap.add_argument("--baseline", default="whisper", choices=["whisper", "none"])
    ap.add_argument("--out", default="rendered/cohere_probe_cut84.json")
    a = ap.parse_args()
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    from ai_gateway import cohere_stt as cs
    ok, why = cs.available()
    if not ok:
        print(f"Cohere 환경 없음({why}). 설치: {SETUP}")
        return 2
    wav = Path(a.wav)
    rep = {"ok": False, "wav": str(wav), "script": a.script, "whisper": None, "models": {},
           "verdict": {"whisper_only_misread": None, "pick": None, "why": ""}}
    if a.baseline == "whisper":
        try:
            from ai_gateway.kinetic_subs import transcribe_words
            text = " ".join(w["word"] for w in transcribe_words(wav, model_size="small"))
            rep["whisper"] = {"text": text, **{k: v for k, v in cs.verify_cut(a.script, text).items()
                                                 if k in ("ratio", "numbers_ok")}}
        except Exception as e:
            rep["whisper"] = {"error": f"{type(e).__name__}: {e}"[:300]}
    for m in [x.strip() for x in a.models.split(",") if x.strip()]:
        res = cs.transcribe([("cut84", wav)], model=m)
        row = (res.get("items") or [{}])[0]
        entry = {"ok": bool(row.get("ok")), "error": res.get("error") or row.get("error"),
                 "load_sec": res.get("load_sec"), "infer_sec": row.get("infer_sec"),
                 "peak_vram_mb": row.get("peak_vram_mb"), "torch": res.get("torch"),
                 "transformers": res.get("transformers"), "text": row.get("text", "")}
        if entry["ok"]:
            entry.update(cs.verify_cut(a.script, entry["text"]))
        rep["models"][m] = entry
    good = {m: e.get("match") for m, e in rep["models"].items() if e.get("ok")}
    v = rep["verdict"]
    if good.get("nano") and (good.get("2b") or "2b" not in good):
        v["pick"], v["why"] = "nano", "nano 일치(빠름)"
    elif good.get("2b"):
        v["pick"], v["why"] = "2b", "nano 불일치/실패, 2b 일치"
    elif good:
        v["why"] = "실제 발음 문제 후보"
    else:
        v["why"] = "모델 실행 실패"
    w = rep["whisper"] or {}
    if good and "ratio" in w:
        v["whisper_only_misread"] = bool(any(good.values()) and not (w["numbers_ok"] and w["ratio"] >= cs.CROSS_SIM_MIN))
    rep["ok"] = bool(good)
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{'모델':8}{'ok':6}{'ratio':8}{'숫자':6}{'load':7}{'infer':7}{'VRAM':7}텍스트")
    for m, e in rep["models"].items():
        print(f"{m:8}{str(e['ok']):6}{str(e.get('ratio')):8}{str(e.get('numbers_ok')):6}{str(e.get('load_sec')):7}"
              f"{str(e.get('infer_sec')):7}{str(e.get('peak_vram_mb')):7}{(e.get('text') or e.get('error') or '')[:60]}")
    if w:
        print(f"whisper ratio={w.get('ratio')} numbers_ok={w.get('numbers_ok')} {(w.get('text') or w.get('error') or '')[:60]}")
    print(f"verdict: {v}  → {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
