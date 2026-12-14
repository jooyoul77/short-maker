"""#296 STT 환각·오청취 의심 분류. 게이트 임계값은 건드리지 않는다 — 기록이 기본이고, 재분류는 ①만 허용한다.

  allophone_equivalent : 실패 이유가 mispronounced 뿐이고, STT 원문을 stt_equiv 로 되돌려 jamo 비교하면 CUT_CER_MAX 이내 → 그 컷만 pass 로 재분류
                         (숫자·단위 이유가 하나라도 있으면 재분류 금지)
  repeat_loop          : 같은 단어 3회 이상 연속 / 대본에 없는 상투구 → 기록만
  boundary_shift       : 경계 시각과 STT 첫 단어가 0.5초 이상 어긋남 → 기록만 (boundaries 를 넘겼을 때만)
재분류 상한: 영상당 3컷 또는 전체 컷의 2% 중 작은 값. 넘으면 하나도 재분류하지 않고 suspects_over_limit 로 적는다.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

RECLASS_MAX = 3
RECLASS_FRAC = 0.02
SHIFT_SEC = 0.5
STOCK_PHRASES = ("구독과 좋아요", "다음 영상에서 만나요", "감사합니다")
_CLEAN = re.compile(r"[^\w가-힣]+")


def _words(text: str) -> list[str]:
    return [w for w in _CLEAN.sub(" ", text or "").split() if w]


def is_repeat_loop(stt: str, tts: str) -> str | None:
    ws = _words(stt)
    run = 1
    for a, b in zip(ws, ws[1:]):
        run = run + 1 if a == b else 1
        if run >= 3:
            return f"'{a}' {run}회 연속"
    for p in STOCK_PHRASES:
        if p in (stt or "") and p not in (tts or ""):
            return f"대본에 없는 상투구 '{p}'"
    return None


def is_allophone(cut: dict) -> float | None:
    """mispronounced 단독 사유일 때, stt_equiv 복원 뒤 jamo CER (CUT_CER_MAX 이내면 값, 아니면 None)."""
    from studio.pipeline.number_ko import apply_pronunciation
    from studio.tools import voice_metrics as vm
    types = {r["type"] for r in cut.get("reasons", [])}
    if types != {"mispronounced"}:
        return None
    restored = apply_pronunciation(apply_pronunciation(cut.get("stt", ""), "stt_equiv"), "stt_equiv")
    cer = vm.jamo_cer(cut.get("tts", ""), restored)
    return cer if cer <= vm.CUT_CER_MAX else None


def classify(error_cuts: list[dict], total_cuts: int, *, boundaries: dict | None = None,
             first_heard: dict | None = None, out_path: Path | None = None, video: str = "",
             reclassify: bool = True) -> tuple[list[dict], dict]:
    """→ (남은 error_cuts, summary). boundaries/first_heard: {cut번호: 초} (있을 때만 boundary_shift 판정)."""
    rows, allo, rep, shift = [], [], 0, 0
    for c in error_cuts:
        cut = c.get("cut")
        cer = is_allophone(c)
        if cer is not None:
            allo.append(c)
            rows.append({"video": video, "cut": cut, "kind": "allophone_equivalent", "cer": round(cer, 3),
                         "tts": c.get("tts"), "stt": c.get("stt")})
        why = is_repeat_loop(c.get("stt", ""), c.get("tts", ""))
        if why:
            rep += 1
            rows.append({"video": video, "cut": cut, "kind": "repeat_loop", "detail": why, "stt": c.get("stt")})
        if boundaries and first_heard and cut in boundaries and cut in first_heard:
            d = abs(float(boundaries[cut]) - float(first_heard[cut]))
            if d >= SHIFT_SEC:
                shift += 1
                rows.append({"video": video, "cut": cut, "kind": "boundary_shift", "shift_sec": round(d, 2)})
    limit = min(RECLASS_MAX, int(total_cuts * RECLASS_FRAC))
    over = len(allo) > limit
    reclassified = [] if (over or not reclassify) else [c.get("cut") for c in allo]
    kept = [c for c in error_cuts if c.get("cut") not in reclassified]
    summary = {"allophone": len(allo), "repeat": rep, "shift": shift, "reclassified": reclassified,
               "limit": limit, **({"suspects_over_limit": True} if over and allo else {})}
    if out_path and rows:
        try:
            p = Path(out_path)
            p.parent.mkdir(parents=True, exist_ok=True)
            with open(p, "a", encoding="utf-8", newline="\n") as f:
                for r in rows:
                    f.write(json.dumps(r, ensure_ascii=False) + "\n")
        except OSError:
            pass
    return kept, summary
