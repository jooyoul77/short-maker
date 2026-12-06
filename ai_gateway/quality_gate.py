"""제작 전 자동 1차 필터 (Phase 70, 작업 지시서 #63).

기획·대본·프롬프트가 렌더링(이미지/영상 생성)으로 넘어가기 전에 `STANDARDS.md` 기준선에
어긋나면 FAIL 로 막아 GPU 시간을 아낀다. 네트워크·GPU 불필요(순수 문자열 검사).

    from ai_gateway.quality_gate import check_shorts_order
    r = check_shorts_order(order)   # {"passes": bool, "reasons": [...], "metrics": {...}}

차단 조건
  1) 컷 리듬: 예상 평균 컷 > 1.8초 또는 첫 컷 > 1.5초
  2) AI 손 생성 프롬프트(hand·hands·fingers·손가락·손 클로즈업 …) — real_photo_mode 는 제외
  3) 1편 = 1개념 위반: 한 편에 지표/주제 2개 이상
  4) 첫 3초 훅(질문·숫자·장면) 누락
  5) 정지 화면 > 4.0초 (작업 지시서 #80, 롱폼·쇼츠 공통) — 줌/팬/강조 또는 컷 전환 필수
경고(차단 아님): 같은 장면 스타일 3회 연속, 1분당 시각 요소 3종 미만

CLI: python -m ai_gateway.quality_gate 주문서.json [...]
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RHYTHM_PRESET = Path(__file__).resolve().parent / "presets" / "coupang_rhythm.json"

MAX_AVG_CUT_SEC = 1.8
MAX_FIRST_CUT_SEC = 1.5
HOOK_WINDOW_SEC = 3.0
MAX_STILL_SEC = 4.0          # 한 화면 정지 최대 길이(롱폼·쇼츠 공통)
MIN_VISUAL_KINDS_PER_MIN = 3
MAX_SAME_STYLE_RUN = 2       # 같은 스타일 3회 연속 금지
SPEECH_CPS = 7.0            # 한국어 TTS 대략 초당 7자(공백 제외)

# ---------------------------------------------------------------- 2) 손
HAND_PATTERNS = [
    r"\bhands?\b", r"\bfingers?\b", r"\bfingertips?\b", r"\bpalms?\b", r"\bthumbs?\b",
    r"\bknuckles?\b", r"\bwrists?\b",
    r"손가락", r"손바닥", r"손\s*클로즈업", r"손으로", r"손에\s*(쥐|들)", r"두\s*손", r"한\s*손",
]
# "no hands", "without fingers" 처럼 빼라는 말은 손 생성 요청이 아니다
NEGATED = re.compile(r"\b(no|without|not|never|avoid)\s+(\w+\s+){0,2}?(hands?|fingers?|fingertips?|palms?|thumbs?)\b",
                     re.I)
PROMPT_KEY = re.compile(r"(prompt|_en$|^visual|^motion|^shot|^image_desc|^scene_desc)", re.I)

# ---------------------------------------------------------------- 3) 1편 1개념
INDICATORS: dict[str, list[str]] = {
    "볼린저밴드": [r"볼린저", r"\bbollinger\b", r"밴드\s*(상단|하단|중심|폭|돌파|수축|확장|위|아래)"],
    "RSI": [r"\bRSI\b", r"알에스아이"],
    "MACD": [r"\bMACD\b", r"맥디"],
    "거래량": [r"거래량", r"\bvolume\b"],
    "이동평균선": [r"이동\s*평균", r"이평선", r"\d+\s*일선", r"골든\s*크로스", r"데드\s*크로스"],
    "스토캐스틱": [r"스토캐스틱", r"\bstochastic\b"],
    "일목균형표": [r"일목", r"\bichimoku\b"],
    "OBV": [r"\bOBV\b"],
    "CCI": [r"\bCCI\b"],
    "ATR": [r"\bATR\b"],
    "VWAP": [r"\bVWAP\b"],
    "피보나치": [r"피보나치", r"\bfibonacci\b"],
    "PER": [r"\bPER\b", r"주가수익비율"],
    "PBR": [r"\bPBR\b", r"주가순자산비율"],
}
TOPIC_KEYS = ("indicator", "indicators", "concept", "concepts", "topic", "topics", "products")
TEXT_KEYS = ("title", "hook_text", "cover_title")

# ---------------------------------------------------------------- 4) 훅
QUESTION = re.compile(r"(\?|？|[까죠요나니가]\s*$|있죠|있나요|아세요|했나요|봤나요|왜\s|뭘까|어떻게)")
NUMBER = re.compile(r"(\d|[한두세네]\s*(번|개|초|분|배|가지|단계)|다섯|여섯|일곱|여덟|아홉|열\s*(번|개|초))")
SCENE_MODES = {"before_after", "hook_scene", "reveal", "shock"}


# ====================================================================== 공통
def _walk(o, key: str = ""):
    """(키, 문자열 값) 을 재귀로 돌려준다."""
    if isinstance(o, dict):
        for k, v in o.items():
            yield from _walk(v, str(k))
    elif isinstance(o, list):
        for v in o:
            yield from _walk(v, key)
    elif isinstance(o, str):
        yield key, o


def _scenes(order: dict) -> list[dict]:
    sc = order.get("scenes")
    return [s for s in sc if isinstance(s, dict)] if isinstance(sc, list) else []


def _script_lines(order: dict) -> list[str]:
    s = order.get("script")
    if isinstance(s, list):
        return [str(x).strip() for x in s if str(x).strip()]
    if isinstance(s, str) and s.strip():
        return [x.strip() for x in re.split(r"(?<=[.!?？])\s+|\n", s) if x.strip()]
    lines = [str(sc.get("narration", "")).strip() for sc in _scenes(order) if sc.get("narration")]
    if lines:
        return lines
    n = str(order.get("narration") or "").strip()
    return [x.strip() for x in re.split(r"(?<=[.!?？])\s+", n) if x.strip()] if n else []


def _narration(order: dict) -> str:
    n = order.get("narration")
    if isinstance(n, str) and n.strip():
        return n.strip()
    return " ".join(_script_lines(order))


def _speech_sec(text: str) -> float:
    return len(re.sub(r"\s", "", text)) / SPEECH_CPS


def _num(v) -> float | None:
    try:
        f = float(v)
        return f if f > 0 else None
    except (TypeError, ValueError):
        return None


# ====================================================================== 1) 리듬
def _explicit_cuts(order: dict) -> list[float]:
    for k in ("cut_durations", "cut_secs", "rhythm"):
        v = order.get(k)
        if isinstance(v, list):
            d = [x for x in (_num(i) for i in v) if x]
            if d:
                return d
    cuts = order.get("cuts")
    if isinstance(cuts, list):
        d = [_num(c.get("dur") or c.get("duration") or c.get("sec")) for c in cuts if isinstance(c, dict)]
        if d and all(d):
            return d
    return []


def _cut_count(order: dict) -> int:
    for k in ("cut_count", "cuts_total"):
        if _num(order.get(k)):
            return int(order[k])
    if isinstance(order.get("cuts"), list) and order["cuts"]:
        return len(order["cuts"])
    sc = _scenes(order)
    if sc:   # 경제 카툰: 씬마다 cuts 목록 (split 2컷은 2컷으로 센다)
        n = 0
        for s in sc:
            cs = s.get("cuts")
            if isinstance(cs, list) and cs:
                for c in cs:
                    n += len(c["split"]) if isinstance(c, dict) and isinstance(c.get("split"), list) else 1
            else:
                n += 1
        return n
    if isinstance(order.get("scenes"), int) and order["scenes"] > 0:
        return int(order["scenes"])
    return max(len(_script_lines(order)), 1)


def _rhythm_preset() -> dict:
    try:
        return json.loads(RHYTHM_PRESET.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"hook_cut_target_sec": 1.5, "body_cut_target_sec": 1.3}


def estimate_cuts(order: dict) -> dict:
    """{first, avg, count, total, method} — 명시 컷 길이 > 실사진 리듬 템플릿 > 내레이션 길이 ÷ 컷 수."""
    d = _explicit_cuts(order)
    if d:
        return {"first": d[0], "avg": sum(d) / len(d), "count": len(d), "total": sum(d), "method": "explicit"}
    total = _num(order.get("duration_sec")) or _speech_sec(_narration(order))
    if order.get("real_photo_mode"):    # Phase 66: 파이프라인이 쿠팡 리듬(훅 1.5·본문 1.3초)으로 컷을 자른다
        p = _rhythm_preset()
        first = float(p.get("hook_cut_target_sec", 1.5))
        body = float(p.get("body_cut_target_sec", 1.3))
        n = max(int(round(1 + max(total - first, 0) / body)), 1)
        return {"first": first, "avg": (first + body * (n - 1)) / n, "count": n, "total": round(total, 2),
                "method": "coupang_rhythm"}
    n = _cut_count(order)
    avg = total / n if total else 0.0
    first = _num(order.get("first_cut_sec")) or _num(order.get("hook_clip_max_sec")) or avg
    return {"first": first, "avg": avg, "count": n, "total": round(total, 2), "method": "narration/cuts"}


def check_rhythm(order: dict) -> tuple[list[str], dict]:
    e = estimate_cuts(order)
    out = []
    if e["avg"] > MAX_AVG_CUT_SEC:
        out.append(f"[리듬] 예상 평균 컷 {e['avg']:.2f}초 > {MAX_AVG_CUT_SEC}초 "
                   f"(총 {e['total']:.1f}초 / {e['count']}컷) — 컷을 늘리거나 cut_durations 로 0.9~1.7초를 맞추세요")
    if e["first"] > MAX_FIRST_CUT_SEC:
        out.append(f"[리듬] 첫 컷 {e['first']:.2f}초 > {MAX_FIRST_CUT_SEC}초 — 첫 컷은 0.6~1.2초")
    return out, {k: (round(v, 2) if isinstance(v, float) else v) for k, v in e.items()}


# ====================================================================== 2) 손
def find_hand_prompts(order: dict) -> list[str]:
    hits = []
    for key, text in _walk(order):
        if not PROMPT_KEY.search(key) or "negative" in key.lower():
            continue
        t = NEGATED.sub(" ", text)
        for p in HAND_PATTERNS:
            m = re.search(p, t, re.I)
            if m:
                hits.append(f"{key}: '{m.group(0)}'")
                break
    return hits


def check_hands(order: dict) -> list[str]:
    if order.get("real_photo_mode"):
        # 실제 사진은 손이 있어도 된다. 단 부족한 장면을 채우는 FLUX 정지컷(stills, Phase 72)은 무인물이어야 한다
        hits = find_hand_prompts({"stills": order.get("stills") or []})
    else:
        hits = find_hand_prompts(order)
    if not hits:
        return []
    return [f"[손] AI 손 생성 프롬프트 금지 — {', '.join(hits[:3])}"
            + (f" 외 {len(hits) - 3}곳" if len(hits) > 3 else "")
            + " (손 장면은 실제 사진 모드 또는 before→after 컷으로)"]


# ====================================================================== 3) 1편 1개념
def find_concepts(order: dict) -> list[str]:
    texts = [str(order.get(k) or "") for k in TEXT_KEYS] + _script_lines(order) + [_narration(order)]
    blob = "\n".join(texts)
    found = [name for name, pats in INDICATORS.items() if any(re.search(p, blob, re.I) for p in pats)]
    for k in TOPIC_KEYS:
        v = order.get(k)
        if isinstance(v, list):
            for x in v:
                s = str(x.get("name") if isinstance(x, dict) else x).strip()
                if s and s not in found:
                    found.append(s)
    return found


def check_one_concept(order: dict) -> tuple[list[str], list[str]]:
    c = find_concepts(order)
    if len(c) >= 2:
        return [f"[1편 1개념] 지표/주제 {len(c)}개 동시 설명({', '.join(c)}) — 1편에 1개만"], c
    return [], c


# ====================================================================== 4) 훅
def hook_info(order: dict) -> dict:
    """첫 3초 안에 질문·숫자·장면 훅이 있는지."""
    scene = bool(order.get("hook_scene"))
    sc = _scenes(order)
    if sc:
        s0 = sc[0]
        scene = scene or bool(s0.get("hook_scene")) \
            or str(s0.get("mode") or s0.get("type") or "").lower() in SCENE_MODES
    if isinstance(order.get("before_after"), list) and order["before_after"]:
        lines = _script_lines(order)
        first = lines[0] if lines else ""
        scene = scene or any(isinstance(b, dict) and str(b.get("match", "")).strip() and
                             str(b["match"]).strip() in first for b in order["before_after"])
    # 화면 훅 문구는 0초부터 뜬다 → 통째로 본다. 내레이션은 첫 3초 분량(≈21자)만 본다.
    hook_text = str(order.get("hook_text") or "").strip()
    lines = _script_lines(order)
    spoken = ""
    if lines:
        limit = int(HOOK_WINDOW_SEC * SPEECH_CPS)
        acc = ""
        for ch in lines[0]:
            acc += ch
            if len(re.sub(r"\s", "", acc)) >= limit:
                break
        spoken = acc if len(re.sub(r"\s", "", lines[0])) > limit else lines[0]
    cands = [t for t in (hook_text, spoken) if t]
    q = any(QUESTION.search(t) for t in cands)
    n = any(NUMBER.search(t) for t in cands)
    return {"question": q, "number": n, "scene": scene, "hook_text": hook_text, "first_3s_speech": spoken}


def check_hook(order: dict) -> tuple[list[str], dict]:
    h = hook_info(order)
    if h["question"] or h["number"] or h["scene"]:
        return [], h
    return ["[훅] 첫 3초 훅(질문 '?'·숫자·장면) 없음 — hook_text 나 첫 문장을 질문/숫자로, 또는 hook_scene 지정"], h


# ====================================================================== 5) 정지 화면·장면 다양성 (#80)
def _scene_durs(order: dict) -> list[float]:
    d = list(_explicit_cuts(order))
    for sc in _scenes(order):
        v = _num(sc.get("dur") or sc.get("duration") or sc.get("sec"))
        if v:
            d.append(v)
    return d


def check_still_duration(durs: list[float], what: str = "컷") -> list[str]:
    """컷/장면 하나가 4.0초를 넘으면 FAIL 사유."""
    bad = [x for x in durs if x > MAX_STILL_SEC + 1e-6]
    if not bad:
        return []
    return [f"[정지] {what} {len(bad)}개가 {MAX_STILL_SEC:.0f}초 초과(최대 {max(bad):.1f}초) — "
            f"{MAX_STILL_SEC:.0f}초 넘는 정지 화면 금지, 줌/팬/강조 또는 컷 전환으로 쪼개세요"]


def check_scene_variety(items: list[dict]) -> list[str]:
    """items: [{type, variant?, dur}] 시간순. 같은 스타일 3연속·1분 창 시각 요소 3종 미만이면 경고 목록."""
    warn: list[str] = []
    keys = [(i.get("type"), i.get("variant")) for i in items]
    run = 1
    for k in range(1, len(keys)):
        run = run + 1 if keys[k] == keys[k - 1] else 1
        if run > MAX_SAME_STYLE_RUN:
            warn.append(f"[다양성] 같은 장면 스타일 {keys[k]} 3회 연속(장면 {k - 1}~{k + 1}) — 중간에 다른 요소를 끼우세요")
            break
    t, starts = 0.0, []
    for i in items:
        starts.append(t)
        t += float(i.get("dur") or 0)
    for w0 in range(0, int(t // 60) + 1):
        lo, hi = w0 * 60.0, min((w0 + 1) * 60.0, t)
        if hi - lo < 30:   # 짧은 꼬리 구간은 제외
            continue
        kinds = {items[k].get("type") for k in range(len(items)) if starts[k] < hi and starts[k] + float(items[k].get("dur") or 0) > lo}
        if len(kinds) < MIN_VISUAL_KINDS_PER_MIN:
            warn.append(f"[다양성] {w0}분대 시각 요소 {len(kinds)}종 < {MIN_VISUAL_KINDS_PER_MIN}종 (차트·카드·실사/일러스트·텍스트 강조 혼합)")
    return warn


def check_plan(items: list[dict]) -> dict:
    """렌더러용: 장면 계획(type·variant·dur) 검사 → {passes, reasons, warnings}."""
    reasons = check_still_duration([float(i.get("dur") or 0) for i in items], "장면")
    return {"passes": not reasons, "reasons": reasons, "warnings": check_scene_variety(items)}


# ====================================================================== 진입점
def check_shorts_order(order: dict) -> dict:
    if not isinstance(order, dict):
        return {"passes": False, "reasons": ["[형식] 주문서는 JSON 객체여야 합니다"], "metrics": {}}
    reasons: list[str] = []
    r1, cuts = check_rhythm(order)
    r2 = check_hands(order)
    r3, concepts = check_one_concept(order)
    r4, hook = check_hook(order)
    r5 = check_still_duration(_scene_durs(order))
    reasons += r1 + r2 + r3 + r4 + r5
    warnings = check_scene_variety([{"type": sc.get("type") or sc.get("mode"), "variant": sc.get("variant") or sc.get("style"),
                                     "dur": _num(sc.get("dur") or sc.get("duration") or sc.get("sec")) or 0}
                                    for sc in _scenes(order)]) if _scenes(order) else []
    return {
        "passes": not reasons,
        "reasons": reasons,
        "warnings": warnings,
        "metrics": {"cuts": cuts, "concepts": concepts, "hook": hook,
                    "real_photo_mode": bool(order.get("real_photo_mode"))},
    }


def main(argv=None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args:
        print("사용법: python -m ai_gateway.quality_gate 주문서.json [...]")
        return 2
    bad = 0
    for a in args:
        r = check_shorts_order(json.loads(Path(a).read_text(encoding="utf-8-sig")))
        print(f"{'PASS' if r['passes'] else 'FAIL'}  {a}")
        for x in r["reasons"]:
            print("   - " + x)
        for x in r.get("warnings", []):
            print("   ! " + x)
        bad += not r["passes"]
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
