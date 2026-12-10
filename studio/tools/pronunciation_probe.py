"""단어 하나만 후보 표기별로 TTS→STT 해 가장 CER 이 낮은 표기를 레지스트리에 캐시한다 (작업 지시서 #189).

    studio\\.venv\\Scripts\\python.exe -m studio.tools.pronunciation_probe "엔스케일" [--dry-run] [--order order.json]
"""
from __future__ import annotations

import argparse
import json
import os
import re
import tempfile
from pathlib import Path

from studio.core.paths import ROOT
from studio.tools import voice_metrics as vm

REGISTRY = ROOT / "output" / "qc" / "pronunciation_registry.json"
SCHEMA = "pronunciation_registry_v1"


def _load() -> dict:
    try:
        words = json.loads(Path(REGISTRY).read_text(encoding="utf-8-sig"))["words"]
        return words if isinstance(words, dict) else {}
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def lookup(word: str) -> dict:
    e = _load().get(word)
    if isinstance(e, str):
        return {"best": e}
    return e if isinstance(e, dict) else {}


def put(word: str, entry) -> None:
    path = Path(REGISTRY)
    words = _load()
    words[word] = entry
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps({"schema": SCHEMA, "words": words}, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def apply_registry(text: str) -> str:
    """공백 단위 토큰 전체(끝 문장부호 제외)가 키인 것만 바꾼다. 부분 문자열은 건드리지 않는다."""
    words = _load()
    if not words:
        return text

    def rep(m: re.Match) -> str:
        tok = m.group(0)
        stem = tok.rstrip(".,!?？")
        e = words.get(stem)
        best = e if isinstance(e, str) else (e or {}).get("best")
        return best + tok[len(stem):] if best else tok
    return re.sub(r"\S+", rep, text)


def variants(word: str) -> list[str]:
    from studio.pipeline.number_ko import load_pronunciation
    out = [word]
    if re.fullmatch(r"[가-힣 ]+", word):
        out.append(" ".join(word.replace(" ", "")))
    val = load_pronunciation()["replace"].get(word)
    if val:
        out.append(val)
    return list(dict.fromkeys(out))


def probe(word: str, *, speak=None, transcribe=None, order: dict | None = None, work=None, save: bool = True) -> dict:
    if speak is None:
        from studio.pipeline.focus_short import _speak_order as speak
    if transcribe is None:
        from ai_gateway import kinetic_subs as ks
        transcribe = ks.transcribe_words
    base = Path(work) if work else ROOT / "work" / "pronunciation_probe"
    base.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="probe_", dir=base))
    ref, rows = vm.canon(word), []
    for i, text in enumerate(variants(word)):
        row = {"text": text, "heard": "", "cer": None}
        try:
            wav = tmp / f"v{i}.wav"
            r = speak(text, wav, order or {})
            if not r.get("ok"):
                raise RuntimeError(str(r.get("error") or "TTS 실패"))
            words = transcribe(wav)
            if words is None:
                raise RuntimeError("STT 결과 없음")
            row["heard"] = words if isinstance(words, str) else " ".join(w["word"] for w in words)
            row["cer"] = round(vm.best_match_cer(ref, vm.canon(row["heard"]))[0], 3)
        except Exception as e:  # noqa: BLE001 — 후보 하나의 실패는 건너뛴다
            row["error"] = f"{type(e).__name__}: {str(e)[:200]}"
        rows.append(row)
    done = [r for r in rows if r["cer"] is not None]
    best = min(done, key=lambda r: r["cer"], default=None)     # 동점이면 앞 후보(원형 우선)
    limit = vm.term_threshold(word)
    res = {"word": word, "best": best and best["text"], "cer": best and best["cer"], "variants": rows,
           "saved": False}
    if best is None:
        res["reason"] = "모든 후보 합성·STT 실패"
    elif best["cer"] > limit:
        res["reason"] = f"최소 CER {best['cer']} > 임계 {limit}"
    elif save:
        put(word, {"best": res["best"], "cer": res["cer"], "variants": rows})
        res["saved"] = True
    return res


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("word")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--order")
    a = ap.parse_args(argv)
    if a.dry_run:
        print(json.dumps({"word": a.word, "variants": variants(a.word)}, ensure_ascii=False))
        return 0
    order = json.loads(Path(a.order).read_text(encoding="utf-8-sig")) if a.order else None
    res = probe(a.word, order=order)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res["saved"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
