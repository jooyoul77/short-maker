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
import os
import re
import sys
import time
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


HOOK_KEYWORD_MAX_WORDS = 4
_PROPER = re.compile(r"\b[A-Z][A-Za-z0-9]{1,}\b")
_WORD_STRIP = re.compile(r"^[\W_]+|[\W_]+$")


def _words(t: str) -> list[str]:
    return [w for w in (_WORD_STRIP.sub("", x) for x in str(t).split()) if w]


def check_hook_warnings(order: dict) -> list[str]:
    """훅 한국어 경고(FAIL 아님, warn): ① 구체성(숫자·고유명) ② 핵심어 앞배치(4단어 이내) ③ 루프 엔딩."""
    warn: list[str] = []
    lines = _script_lines(order)
    hook_text = str(order.get("hook_text") or "").strip() or (lines[0] if lines else "")
    if hook_text:
        names = [str(order.get(k) or "").strip() for k in ("brand", "product", "product_name")]
        if not (NUMBER.search(hook_text) or _PROPER.search(hook_text) or any(n and n in hook_text for n in names)):
            warn.append("[훅-구체성] 훅에 숫자·고유명(브랜드·제품명)이 없음 — 구체적인 숫자나 이름을 넣으세요")
        kw = next((str(order.get(k)).strip() for k in ("hook_keyword", "keyword", "main_keyword")
                   if str(order.get(k) or "").strip()), "")
        if kw:
            ws = _words(hook_text)
            pos = next((i for i, w in enumerate(ws) if kw in w), None)
            if pos is None or pos >= HOOK_KEYWORD_MAX_WORDS:
                warn.append(f"[훅-핵심어] 핵심어 '{kw}' 가 훅 앞 {HOOK_KEYWORD_MAX_WORDS}단어 안에 없음 — 핵심어를 앞으로 당기세요")
    if len(lines) >= 2:
        f, l = _words(lines[0]), _words(lines[-1])
        if f and l and f[0] != l[0]:
            warn.append(f"[루프엔딩] 마지막 문장 첫 단어 '{l[0]}' 가 첫 문장 첫 단어 '{f[0]}' 와 다름 — 처음 단어를 다시 써서 반복 시청을 유도하세요")
    return warn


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
# 단점 컷 포함 모든 이미지 프롬프트에서 낡음·황변·헤짐·오염·파손 금지 (주열님 지시 2026-12-20, short_27)
WORN_PATTERNS = [r"worn(?:\s|-)?out", r"\bworn\b", r"yellow(?:ed|ing)", r"frayed", r"fray(?:ing)?", r"tattered",
                 r"stained", r"dirty", r"damaged", r"loose threads?", r"torn edges?", r"낡은", r"누렇", r"황변", r"헤진", r"실밥", r"오염", r"파손"]


def check_worn_prompts(order: dict) -> list[str]:
    hits = []
    for key, text in _walk({"stills": order.get("stills") or [], "product_en": order.get("product_en") or ""}):
        if not PROMPT_KEY.search(key) or "negative" in key.lower():
            continue
        t = NEGATED.sub(" ", text)
        for p in WORN_PATTERNS:
            m = re.search(p, t, re.I)
            if m:
                hits.append(f"{key}: '{m.group(0)}'")
                break
    if not hits:
        return []
    return [f"[낡음] 이미지 프롬프트에 낡음·황변·헤짐·오염 표현 금지 — {', '.join(hits[:3])} (단점 컷도 깨끗한 새 제품으로)"]


def check_shorts_order(order: dict) -> dict:
    if not isinstance(order, dict):
        return {"passes": False, "reasons": ["[형식] 주문서는 JSON 객체여야 합니다"], "metrics": {}}
    reasons: list[str] = []
    r1, cuts = check_rhythm(order)
    r2 = check_hands(order)
    r3, concepts = check_one_concept(order)
    r4, hook = check_hook(order)
    r5 = check_still_duration(_scene_durs(order))
    r6 = check_worn_prompts(order)
    reasons += r1 + r2 + r3 + r4 + r5 + r6
    warnings = check_scene_variety([{"type": sc.get("type") or sc.get("mode"), "variant": sc.get("variant") or sc.get("style"),
                                     "dur": _num(sc.get("dur") or sc.get("duration") or sc.get("sec")) or 0}
                                    for sc in _scenes(order)]) if _scenes(order) else []
    warnings += check_hook_warnings(order)
    return {
        "passes": not reasons,
        "reasons": reasons,
        "warnings": warnings,
        "metrics": {"cuts": cuts, "concepts": concepts, "hook": hook,
                    "real_photo_mode": bool(order.get("real_photo_mode"))},
    }


# ====================================================================== 업로드 전 게이트 (작업 지시서 #103)
FRAME_FRACS = (0.15, 0.40, 0.65, 0.85)
STT_MIN_RATIO = 0.80          # 전체 글자 유사도
NUM_MISS_MAX = 0.20           # 숫자·단위 구절 누락/오인식률 상한
# Cohere 2b 조건부 구제 (#158): 숫자 오탐(number_misread) 단독 컷에만 2차 교차검증
COHERE_RESCUE_MODEL = "2b"
COHERE_RESCUE_ENV = "SHORTS_COHERE_RESCUE"      # "0" 이면 끔. 기본 켜짐.
COHERE_RESCUE_MAX_CUTS = 8                      # 이보다 많으면 TTS 자체 문제로 보고 Whisper 판정 유지
COHERE_RESCUE_MAX_SEC = 12.0                    # 컷 하나에서 2b 에 넣는 최대 길이
COHERE_RESCUE_PAD = (0.15, 0.15)                # 앞/뒤 여유(초)
COHERE_RESCUE_TIMEOUT = 900                     # 서브프로세스 상한(초)
_RESCUE_REASONS = {"number_misread"}            # unit_misread 는 대상 아님(verify_cut 이 단위를 비교하지 않는다)
_KO_NUM_CH = "영일이삼사오육칠팔구십백천만억조"
_NUM_UNITS = "밀리리터|리터|kg|cm|mm|개월|원|개|병|명|초|분|시간|번|장|대|도|퍼센트|프로|배|표|건|회|차|주|곳"
# normalize_tts_text 후엔 1000 이상 수가 한글 읽기라 한글 숫자열만 본다 (짧은 아라비아 수는 STT 표기가 갈려 제외)
_NUM_SPAN = re.compile(rf"(?:\d[\d,]*(?:\.\d+)?(?![\d,])|[{_KO_NUM_CH}]{{2,}}(?:\s+[{_KO_NUM_CH}]+)*)(?:\s*(?:{_NUM_UNITS}))?")


def _probe_stream(video: Path) -> dict:
    import subprocess
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                        "stream=width,height:format=duration", "-of", "json", str(video)],
                       capture_output=True, text=True)
    try:
        d = json.loads(r.stdout or "{}")
        s = (d.get("streams") or [{}])[0]
        return {"width": int(s.get("width") or 0), "height": int(s.get("height") or 0),
                "duration": float((d.get("format") or {}).get("duration") or 0)}
    except (ValueError, TypeError):
        return {"width": 0, "height": 0, "duration": 0.0}


def _edge_has_stroke(g, xs, sw, y0, y1, sh) -> bool:
    """원본 해상도 가장자리 띠(자막 높이대)에 어두운 외곽선 픽셀이 있는지."""
    w, h = g.size
    x_lo, x_hi = int(min(xs) * w / sw), int((max(xs) + 1) * w / sw)
    strip = g.crop((x_lo, int(y0 * h / sh), x_hi, int(y1 * h / sh)))
    return strip.getextrema()[0] < 45


def _frame_checks(im, expect: str) -> list[str]:
    """프레임 1장 규칙 검증 → 문제 목록. 검은 화면·단색·상하좌우 여백·자막 잘림."""
    from PIL import ImageStat
    problems: list[str] = []
    g = im.convert("L")
    st = ImageStat.Stat(g)
    if st.mean[0] < 12:
        problems.append("검은 화면")
    elif st.stddev[0] < 6:
        problems.append("단색/빈 화면")
    w, h = g.size
    small = g.resize((max(1, w // 8), max(1, h // 8)))
    sw, sh = small.size
    px = small.load()
    dark_rows = [all(px[x, y] < 16 for x in range(sw)) for y in range(sh)]
    if expect == "portrait":
        top = next((i for i, d in enumerate(dark_rows) if not d), sh)
        bot = next((i for i, d in enumerate(reversed(dark_rows)) if not d), sh)
        if top > sh * 0.12 or bot > sh * 0.12:
            problems.append(f"위/아래 검은 여백 과다({top / sh:.0%}/{bot / sh:.0%})")
    # 자막 잘림: 자막 띠(화면 55~80%)에서 밝은(흰/노랑 글자) 픽셀이 좌우 가장자리에 붙어 있으면 잘린 것.
    # 단, 한쪽 가장자리 띠가 **거의 전부 밝고 어두운 픽셀이 하나도 없으면** 그것은 흰 배경 사진이지 잘린 자막이 아니다
    # (2026-12-18 short_22: 흰 배경 상품 프레임을 자막 잘림으로 오탐 → 상품 쇼츠가 업로드 게이트에서 막혔다).
    # 잘린 자막은 검은 외곽선(stroke)을 두르므로 띠 안에 어두운 픽셀이 반드시 남는다. 좌·우를 따로 본다.
    y0, y1 = int(sh * 0.55), int(sh * 0.80)
    edge = max(1, int(sw * 0.012))
    for xs, label in ((list(range(edge)), "왼쪽"), (list(range(sw - edge, sw)), "오른쪽")):
        band = (y1 - y0) * len(xs)
        if not band:
            continue
        vals = [px[x, y] for y in range(y0, y1) for x in xs]
        bright = sum(1 for v in vals if v > 235)
        dark = sum(1 for v in vals if v < 60)
        if bright / band > 0.98 and dark == 0:      # 흰 배경(자막 없음) — 이 가장자리는 넘어간다
            continue
        if bright / band > 0.12:
            # 2026-12-20 short_27(carbon_mat): 흰 배경+회색 담요+은색 배지가 가장자리에 걸려 오탐.
            # 잘린 자막은 원본 해상도에서 검은 외곽선(<45) 픽셀이 가장자리 띠에 반드시 있다. 없으면 사진이다.
            if not _edge_has_stroke(g, xs, sw, y0, y1, sh):
                continue
            problems.append(f"자막이 화면 가장자리에서 잘림({label})")
            break
    return problems


def frame_audit(video, out_dir=None, expect: str = "portrait", min_height: int = 1280) -> dict:
    """렌더된 MP4 의 15/40/65/85% 4프레임을 뽑아 규칙 검증 (해상도·검은 화면·여백·자막 잘림)."""
    import subprocess
    from PIL import Image
    video = Path(video)
    out_dir = Path(out_dir or (Path(__file__).resolve().parents[1] / "output" / "qc_frames"))
    out_dir.mkdir(parents=True, exist_ok=True)
    info = _probe_stream(video)
    res: dict = {"ok": False, "video": str(video), **info, "frames": [], "problems": []}
    if info["duration"] <= 0:
        res["problems"].append("영상 길이를 못 읽음")
        return res
    if expect == "portrait" and not (info["height"] > info["width"] and info["height"] >= min_height):
        res["problems"].append(f"해상도/비율 부적합: {info['width']}x{info['height']} (세로 {min_height}px 이상 필요)")
    elif expect == "landscape" and not (info["width"] > info["height"] and info["width"] >= 1280):
        res["problems"].append(f"해상도/비율 부적합: {info['width']}x{info['height']}")
    paths = []
    for i, frac in enumerate(FRAME_FRACS, 1):
        p = out_dir / f"{video.stem}_qc{i}.jpg"
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{info['duration'] * frac:.2f}", "-i", str(video),
                        "-frames:v", "1", "-q:v", "3", str(p)], check=False)
        if not p.is_file():
            res["problems"].append(f"프레임 {i}({int(frac * 100)}%) 추출 실패")
            continue
        with Image.open(p) as im:
            im.load()
            pr = _frame_checks(im, expect)
        paths.append(p)
        res["frames"].append({"at": frac, "path": str(p), "problems": pr})
        res["problems"] += [f"{int(frac * 100)}% 프레임: {x}" for x in pr]
    if len(paths) == 4:
        sheet = Image.new("RGB", (4 * 270, 480))
        for i, p in enumerate(paths):
            with Image.open(p) as im:
                sheet.paste(im.convert("RGB").resize((270, 480)), (i * 270, 0))
        sp = out_dir / f"{video.stem}_qc_sheet.jpg"
        sheet.save(sp, quality=88)
        res["sheet"] = str(sp)
    res["ok"] = not res["problems"]
    return res


# ---------------------------------------------------------------- 롱폼 전수 컷 스캔 (작업 지시서 #111)
LONGFORM_SEC = 180.0          # 가로 영상이 이보다 길면(또는 컷 목록이 있으면) 4프레임 대신 전수 검사
SCAN_FPS, SCAN_W, SCAN_H = 4, 480, 270
SCAN_BAND = (0.12, 0.62)      # 검사 영역(세로 비율): 워터마크·자막·앵커 PIP·뉴스 바를 뺀 본화면
CUT_PROBE_SEC = 0.5           # 전환 직후 0.35초 페이드를 지난 시점의 프레임을 본다
STILL_DIFF = 0.6              # 기준 프레임과의 평균 밝기 차(0~255)가 이 미만이면 정지
CUT_DIFF = 12.0               # 컷 목록이 없을 때 전환으로 보는 프레임 간 차
FLAT_BLOCK_MAX = 0.92         # 평평한 블록 비율이 이 이상이면 그림이 안 뜬 화면


def find_cuts(video: Path) -> Path | None:
    """렌더러가 남긴 컷 목록 {영상}_cuts.json."""
    video = Path(video)
    for stem in dict.fromkeys((video.stem, re.sub(r"_final$", "", video.stem))):
        p = video.with_name(stem + "_cuts.json")
        if p.is_file():
            return p
    return None


def _gray_frames(video: Path):
    import subprocess
    import numpy as np
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-i", str(video), "-an", "-vf",
                          f"fps={SCAN_FPS},scale={SCAN_W}:{SCAN_H},format=gray", "-f", "rawvideo", "-"],
                         stdout=subprocess.PIPE)
    try:
        while True:
            buf = p.stdout.read(SCAN_W * SCAN_H)
            if len(buf) < SCAN_W * SCAN_H:
                break
            yield np.frombuffer(buf, np.uint8).reshape(SCAN_H, SCAN_W)
    finally:
        p.stdout.close()
        p.wait()


def _scan_problems(band) -> list[str]:
    """본화면 영역 1장 → 검은 화면 / 단색 / 이미지 로딩 실패."""
    import numpy as np
    if band.mean() < 12 and np.percentile(band, 99) < 40:
        return ["검은 화면"]
    if band.std() < 6:
        return ["단색/빈 화면"]
    h, w = (band.shape[0] // 16) * 16, (band.shape[1] // 16) * 16
    blocks = band[:h, :w].reshape(h // 16, 16, w // 16, 16).astype(np.float32)
    if (blocks.std(axis=(1, 3)) < 1.0).mean() >= FLAT_BLOCK_MAX:
        return ["이미지 로딩 실패 의심(화면 대부분이 평면)"]
    return []


def scan_longform_frames(video, cuts=None, out_dir=None) -> dict:
    """모든 컷/챕터 전환마다 1프레임 검사 + 전 구간 4초 초과 정지 검사 + 컷 목록의 UI 겹침 검사.
    cuts: 컷 목록 JSON 경로 또는 dict {"cuts": [{t, dur, chapter?}], "ui_boxes": [...]}. 없으면 영상에서 전환을 찾는다."""
    import numpy as np
    from PIL import Image
    video = Path(video)
    out_dir = Path(out_dir or (ROOT / "output" / "qc_frames"))
    info = _probe_stream(video)
    res: dict = {"ok": False, "video": str(video), **info, "mode": "longform_scan", "frames": [], "stills": [],
                 "ui_overlaps": [], "problems": []}
    if info["duration"] <= 0:
        res["problems"].append("영상 길이를 못 읽음")
        return res
    if not (info["width"] > info["height"] and info["width"] >= 1280):
        res["problems"].append(f"해상도/비율 부적합: {info['width']}x{info['height']}")
    cuts = cuts or find_cuts(video)
    if isinstance(cuts, (str, Path)):
        cuts = json.loads(Path(cuts).read_text(encoding="utf-8"))
    planned = (cuts or {}).get("cuts") or []
    res["cuts_source"] = "render_plan" if planned else "detected"
    probes: dict[int, list[dict]] = {}
    for n, c in enumerate(planned, 1):
        at = float(c["t"]) + min(CUT_PROBE_SEC, float(c.get("dur") or 1.0) / 2)
        probes.setdefault(int(round(at * SCAN_FPS)), []).append(
            {"cut": n, "t": round(float(c["t"]), 2), "at": at, "chapter": c.get("chapter")})
    y0, y1 = int(SCAN_H * SCAN_BAND[0]), int(SCAN_H * SCAN_BAND[1])
    out_dir.mkdir(parents=True, exist_ok=True)
    ref = prev = None
    ref_i = count = 0
    pending: list[int] = []          # 컷 목록이 없을 때: 전환을 찾은 뒤 검사할 프레임 번호

    def check(i: int, frame, item: dict) -> None:
        item = {**item, "timestamp": _clock(item["t"]), "problems": _scan_problems(frame[y0:y1])}
        if item["problems"]:
            path = out_dir / f"{video.stem}_cut{item['cut']:03d}.jpg"
            Image.fromarray(frame).save(path)
            item["path"] = str(path)
            res["problems"] += [f"컷 {item['cut']} ({item['timestamp']}): {x}" for x in item["problems"]]
        res["frames"].append(item)

    def close_still(end_i: int) -> None:
        sec = (end_i - ref_i) / SCAN_FPS
        if ref is not None and sec > MAX_STILL_SEC + 1.0 / SCAN_FPS:
            start = ref_i / SCAN_FPS
            res["stills"].append({"start": round(start, 2), "sec": round(sec, 2), "timestamp": _clock(start)})
            res["problems"].append(f"{_clock(start)} 부터 {sec:.1f}초 정지 화면 (>{MAX_STILL_SEC:.0f}초)")

    for i, frame in enumerate(_gray_frames(video)):
        count = i + 1
        band = frame[y0:y1].astype(np.int16)
        for item in probes.pop(i, []):
            check(i, frame, item)
        if not planned:
            if prev is None or np.abs(band - prev).mean() >= CUT_DIFF:
                pending.append(i + int(CUT_PROBE_SEC * SCAN_FPS))
            if pending and i >= pending[0]:
                pending.pop(0)
                n = len(res["frames"]) + 1
                check(i, frame, {"cut": n, "t": round(i / SCAN_FPS - CUT_PROBE_SEC, 2), "at": i / SCAN_FPS})
        if ref is None or np.abs(band - ref).mean() >= STILL_DIFF:
            close_still(i)
            ref, ref_i = band, i
        prev = band
    close_still(count)
    for items in probes.values():     # 영상이 컷 목록보다 짧다
        for item in items:
            res["problems"].append(f"컷 {item['cut']} ({_clock(item['t'])}): 프레임 없음")
    if count == 0:
        res["problems"].append("프레임을 읽지 못함")
    elif abs(count / SCAN_FPS - info["duration"]) > 2.0:
        res["problems"].append(f"디코딩된 길이 {count / SCAN_FPS:.0f}초 ≠ 영상 길이 {info['duration']:.0f}초")
    res["ui_overlaps"] = check_ui_overlap((cuts or {}).get("ui_boxes") or [])
    res["problems"] += [x["detail"] for x in res["ui_overlaps"]]
    res["cuts_checked"] = len(res["frames"])
    res["ok"] = not res["problems"]
    return res


def check_ui_overlap(boxes: list[dict]) -> list[dict]:
    """앵커 PIP 상자가 뉴스 자막바·자막·차트 핵심 수치 상자와 겹치는지. boxes: [{kind, name, box: [x0,y0,x1,y1]}].
    PIP 에 "shape": "circle" 이 있으면 투명한 모서리만 스치는 것은 겹침으로 보지 않는다."""
    out = []
    for pip in (b for b in boxes if b["kind"] == "pip"):
        a = pip["box"]
        for b in boxes:
            if b["kind"] == "pip":
                continue
            c = b["box"]
            w, h = min(a[2], c[2]) - max(a[0], c[0]), min(a[3], c[3]) - max(a[1], c[1])
            if w > 0 and h > 0 and pip.get("shape") == "circle":
                cx, cy, r = (a[0] + a[2]) / 2, (a[1] + a[3]) / 2, min(a[2] - a[0], a[3] - a[1]) / 2
                if (cx - min(max(cx, c[0]), c[2])) ** 2 + (cy - min(max(cy, c[1]), c[3])) ** 2 >= r * r:
                    continue
            if w > 0 and h > 0:
                out.append({"with": b["kind"], "name": b.get("name", ""), "area": round(w * h),
                            "detail": f"[UI 겹침] 앵커 PIP ↔ {b.get('name') or b['kind']} ({w:.0f}x{h:.0f}px)"})
    return out


def frame_gate(video, out_dir=None, expect: str = "portrait") -> dict:
    """롱폼(가로 + 컷 목록이 있거나 3분 이상)은 전수 컷 스캔, 그 밖은 4프레임 샘플."""
    if expect == "landscape" and (find_cuts(video) or _probe_stream(Path(video))["duration"] >= LONGFORM_SEC):
        return scan_longform_frames(video, out_dir=out_dir)
    return frame_audit(video, out_dir, expect)


def _norm_ko(s: str) -> str:
    return re.sub(r"[^0-9A-Za-z가-힣]", "", s or "")


def number_spans(text: str) -> list[str]:
    """대본에서 숫자·단위 구절(한글 읽기/아라비아)을 공백 없이 뽑는다."""
    out = []
    for m in _NUM_SPAN.finditer(text or ""):
        s = _norm_ko(m.group(0))
        if s:
            out.append(s)
    return out


_KD = {c: i for i, c in enumerate("영일이삼사오육칠팔구")}
_KS = {"십": 10, "백": 100, "천": 1000}
_KB = {"만": 10 ** 4, "억": 10 ** 8, "조": 10 ** 12}
_VAL_UNITS = ("밀리리터|리터|kg|cm|mm|개월|퍼센트|프로|%|유로|달러|원|개|병|명|초|분|시간|번|장|대|도|배|년|월|일|위|호|포인트|점|엔|인치")
# #145: 숫자에 조사가 바로 붙은 토큰(삼십보다·30이하)도 수로 본다. 긴 조사가 먼저 와야 한다.
# 조사 경계는 '30일까지'(날짜)·'30이에요'의 일·이를 수사에 붙이지 않는다(_VAL_RUN 의 lookbehind).
_KO_PARTICLE = ("으로부터|으로서|으로써|에서는|에서도|까지는|부터는|이라고는|이라고|"
                "보다|이하|이상|부터|까지|이나|이란|이랑|으로|에서|에게|에는|에도|"
                "은|는|이|가|을|를|에|의|도|만|로|과|와|랑|씩|쯤")
_ARAB = r"\d[\d,]*(?:\.\d+)?(?![\d,])"       # 자릿수 접두사 백트래킹 금지('82표'→'8')
_WEAK_UNITS = "표|건|회|차|주|곳"                  # 수사 2자 이상·아라비아 수 + 단위일 때만 인정
_KTOK = rf"(?<![가-힣])[{_KO_NUM_CH}]+"
_KDEC = r"(?:\s*[점쩜]\s*(?:[영일이삼사오육칠팔구]\s*)+)?"
_VAL_RUN = re.compile(rf"(?:{_ARAB}|{_KTOK})(?:\s*(?:{_ARAB}|[{_KO_NUM_CH}]+))*{_KDEC}\s*([만억조])?(?:(?![가-힣])|(?=\s*(?:{_VAL_UNITS}))|(?=\s+(?:{_WEAK_UNITS}))|(?<!일)(?<![\d일]이)(?=(?:{_KO_PARTICLE}))(?P<particle>))")


def _eval_run(run: str) -> float | None:
    """'사천이백삼십사만'·'64만 9천'·'4,234만'·'4,234,000'·'이십일 점 육' → 숫자 값."""
    run = run.strip()
    frac = 0.0
    big = 1.0                                  # #126: '148.5만'·'백사십팔 점 오 만' → 소수 전체에 만·억·조를 곱한다
    mbig = re.search(r"(?:\s*[점쩜]\s*(?:[영일이삼사오육칠팔구]\s*)+|[.]\d+)\s*([만억조])\s*$", run)
    if mbig:
        big = float(_KB[mbig.group(1)])
        run = run[:mbig.start(1)].strip()          # 소수부는 남기고 만·억·조만 떼어 낸다
    m = re.search(r"\s*[점쩜]\s*((?:[영일이삼사오육칠팔구]\s*)+)$", run)
    if m:
        digits = "".join(str(_KD[c]) for c in m.group(1) if c in _KD)
        frac = float("0." + digits) if digits else 0.0
        run = run[:m.start()]
    total = section = cur = 0
    seen_cur = False
    for tok in re.findall(rf"{_ARAB}|[{_KO_NUM_CH}]", run):
        if tok[0].isdigit():
            v = float(tok.replace(",", ""))
            cur, seen_cur = (int(v) if v == int(v) else v), True
            if v != int(v) and not frac:
                frac, cur = v - int(v), int(v)
        elif tok in _KD:
            cur, seen_cur = _KD[tok], True
        elif tok in _KS:
            section += (cur if seen_cur and cur else 1) * _KS[tok]
            cur, seen_cur = 0, False
        elif tok in _KB:
            section += cur
            total += (section or 1) * _KB[tok]
            section, cur, seen_cur = 0, 0, False
    val = total + section + cur + frac
    return float(val) * big


_MONEY_PCT = {"원": "원", "달러": "달러", "유로": "유로", "엔": "엔", "%": "%", "퍼센트": "%", "프로": "%"}
# 작업 지시서 #173: 한글 수사에 단위가 공백 없이 붙은 표기('삼십사세'·'29개월')를 수사/단위로 띄운다.
_KO_NUM_CHARS = "영일이삼사오육칠팔구십백천만억조"
_GLUE_UNIT = re.compile(r"(\d+|[" + _KO_NUM_CHARS + "]{2,})(?=(개월|세|살|가지|개(?!월))[가-힣])")


_GLUE_WEAK = re.compile(rf"(\d[\d,]*(?:\.\d+)?|[{_KO_NUM_CHARS}]{{2,}})(?=(?:{_WEAK_UNITS}))")
# 월 표준 발음(선례: script_pronounce_guard._readings) — 시월=십월, 유월=육월, 정월=일월
MONTH_ALIAS = {"시월": "십월", "유월": "육월", "정월": "일월"}
_MONTH_RE = re.compile(rf"(?<![가-힣])({'|'.join(MONTH_ALIAS)})")


def _restore_months(text: str) -> str:
    """'시월'→'십월', '유월'→'육월'. 낱말 속(예: '개시월')은 건드리지 않는다."""
    return _MONTH_RE.sub(lambda m: MONTH_ALIAS[m.group(0)], text or "")


def _num_space(text: str) -> str:
    # '삼십사세면' → '삼십사 세면'. 두 글자 이상 수사나 아라비아 수 + 단위일 때만 띄운다('만세' 같은 낱말 보호).
    return _GLUE_WEAK.sub(r"\1 ", _GLUE_UNIT.sub(r"\1 ", _restore_months(text or "")))


_DAY_IL = re.compile(r"(?<=[이삼사오육칠팔구\d])일")


def _mask_day_il(text: str) -> str:
    """#8053311195: '이십삼일'·'십이일' 의 날짜 '일(日)' 이 숫자 1 로 읽혀 21·11 이 되던 오류 방지.
    수사에서 낱자리 수 바로 뒤의 '일' 은 1 이 될 수 없다(소수 자릿수 '삼쩜 이 일' 은 제외). 같은 길이 문자로 바꿔 구절을 끊는다."""
    def sub(m: re.Match) -> str:
        head = text[max(0, m.start() - 12):m.start()]
        stretch = re.split(rf"[^{_KO_NUM_CH}\s점쩜]", head)[-1]
        return m.group(0) if re.search(r"[점쩜]", stretch) else "日"
    return _DAY_IL.sub(sub, text)


def _iter_numbers(text: str):
    """텍스트 속 숫자 구절 → (match, 값). '이'·'사' 같은 한 글자는 단위가 붙을 때만 수로 본다."""
    for m in _VAL_RUN.finditer(_num_space(_mask_day_il(text or ""))):
        run = m.group(0)
        # #145: 조사로 끊긴 한글 토큰은 '사이에'·'구조가'·'조사를' 같은 낱말일 수 있어 자릿수가 분명할 때만 수로 본다.
        if m.group("particle") is not None and not re.search(r"\d|[십백천]|[일이삼사오육칠팔구][만억]|[점쩜]\s*[영일이삼사오육칠팔구]", run):
            continue
        try:
            v = _eval_run(run)
        except (ValueError, KeyError):
            continue
        if v is None or v == 0:
            continue
        if re.fullmatch(r"[가-힣]", run.strip()) and not re.match(rf"\s*(?:{_VAL_UNITS})", text[m.end():m.end() + 6]):
            continue
        yield m, round(v, 6)


def number_items(text: str, min_value: float = 10.0) -> list[tuple[float, str]]:
    """(값, 단위) 목록. 단위는 금액·외화·퍼센트만 구분하고 나머지는 ''.
    10 미만 정수는 STT 표기가 갈려 금액·외화·퍼센트·소수만 남긴다."""
    out: list[tuple[float, str]] = []
    for m, v in _iter_numbers(text or ""):
        um = re.match(r"\s*(퍼센트|프로|%|유로|달러|원|엔(?!진))", text[m.end():m.end() + 6])
        unit = _MONEY_PCT[um.group(1)] if um else ""
        month = bool(re.match(r"\s*월", text[m.end():m.end() + 3]))
        if v >= min_value or v != int(v) or unit or month:
            out.append((v, unit))
    return out


def number_values(text: str, min_value: float = 10.0) -> list[float]:
    """텍스트(한글 읽기/아라비아 뒤섞임)의 숫자를 값으로 변환."""
    return [v for v, _ in number_items(text, min_value)]


_DESIGNATOR_RE = re.compile(r"에프\s*([가-힣]+?)\s*에이")


def _designator_values(text: str) -> list[float]:
    """기종명 읽기('에프삼십오에이' = F-35A)의 숫자. 자막은 'F-35A' 로 쓰므로 대본 쪽에도 같은 값을 둔다."""
    return [v for m in _DESIGNATOR_RE.finditer(text) for v in number_values(m.group(1), 0)]


def _fmt_num(v: float, unit: str = "") -> str:
    return (f"{int(v)}" if v == int(v) else f"{v}") + unit


# ---------------------------------------------------------------- 컷(문장) 단위 검수 (작업 지시서 #110)
CUT_SIM_MIN = 0.75            # deprecated: 보고용 자모 유사도. 판정에 쓰지 않음(#197) — voice_metrics.CUT_CER_MAX
WORD_SIM_MIN = 0.65           # 3음절 이상 단어의 자모 유사도 하한
SYNC_START_MAX = 1.0          # 자막 등장 ↔ 말 시작 허용 차이(초)
ONSET_GAP_MIN = 0.15          # 말 시작으로 인정하려면 앞에 이만큼의 무음이 있어야 한다(초)
ONSET_LIFT_DB = 8.0           # 바닥(10%)과 말소리(90%) 차이가 이보다 작으면 판정 불가
FIRST_WORD_MAX_SEC = 1.0      # 이보다 긴 '첫 단어'는 앞 무음을 흡수했을 수 있다(보정 트리거, 판정 임계값 아님)
FIRST_WORD_MIN_PROB = 0.3     # 첫 단어 확률이 이보다 낮아도 같은 트리거
SYNC_END_LATE_MAX = 1.0       # 자막이 사라진 뒤에도 말이 이어지는 허용 시간
SYNC_END_EARLY_MAX = 2.0      # 말이 끝난 뒤에도 자막이 남는 허용 시간
MAX_RETRIES = 2
CANDIDATES_PATH = ROOT / "output" / "qc" / "pronunciation_candidates.json"


def split_cuts(script: str) -> list[str]:
    """대본 → 컷(문장) 목록. focus_short.sentences·longform.split_sentences 와 같은 경계."""
    return [x.strip() for x in re.split(r"(?<=[.!?？])\s+|\n+", script or "") if x.strip()]


def parse_srt(path) -> list[dict]:
    def sec(t: str) -> float:
        h, m, rest = t.split(":")
        return int(h) * 3600 + int(m) * 60 + float(rest.replace(",", "."))
    out = []
    for block in re.split(r"\n\s*\n", Path(path).read_text(encoding="utf-8-sig").replace("\r\n", "\n")):
        m = re.search(r"(\d+:\d+:\d+[,.]\d+)\s*-->\s*(\d+:\d+:\d+[,.]\d+)[^\n]*\n(.+)", block, re.S)
        if m:
            out.append({"start": sec(m.group(1)), "end": sec(m.group(2)), "text": " ".join(m.group(3).split())})
    return out


def find_srt(video: Path) -> Path | None:
    video = Path(video)
    for stem in dict.fromkeys((video.stem, re.sub(r"_final$", "", video.stem))):
        p = video.with_name(stem + ".srt")
        if p.is_file():
            return p
    return None


def _canon(text: str) -> str:
    """비교용 표준형: 발음 사전 적용 + 숫자 구절은 아라비아 값 + 글자·숫자만."""
    from studio.pipeline.number_ko import apply_pronunciation
    t = _num_space(apply_pronunciation(_native_to_digits(text or ""))).replace("%", " 퍼센트")
    out, last = [], 0
    for m, v in _iter_numbers(t):
        out += [t[last:m.start()], _fmt_num(v)]
        last = m.end()
    out.append(t[last:])
    return _norm_ko("".join(out).replace("퍼센트", "프로")).lower()


def _jamo(s: str) -> str:
    import unicodedata
    return unicodedata.normalize("NFD", s)


def _sim(a: str, b: str) -> float:
    import difflib
    return difflib.SequenceMatcher(None, a, b, autojunk=False).ratio() if a and b else 0.0


def _best_window(word: str, hay: str) -> tuple[float, str]:
    """hay(표준형) 안에서 word 와 가장 비슷한 구간 → (자모 유사도, 구간)."""
    target, best = _jamo(word), (0.0, "")
    for size in (len(word) - 1, len(word), len(word) + 1):
        for i in range(max(1, len(hay) - size + 1)):
            seg = hay[i:i + size]
            r = _sim(target, _jamo(seg))
            if r > best[0]:
                best = (r, seg)
    return best


def _assign(items: list[str], targets: list[str]) -> list[int]:
    """items(STT 단어·자막 줄)를 글자 정렬로 targets(컷 표준형) 번호에 배정한다."""
    import difflib
    ref = "".join(targets)
    owner = [i for i, t in enumerate(targets) for _ in t]
    canon = [_canon(x) for x in items]
    hyp = "".join(canon)
    if not ref or not hyp:
        return [0] * len(items)
    pos = [0] * len(hyp)
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, ref, hyp, autojunk=False).get_opcodes():
        for j in range(j1, j2):
            k = i1 + (j - j1) if tag == "equal" else i1 + (j - j1) * (i2 - i1) // max(1, j2 - j1)
            pos[j] = min(max(k, 0), len(ref) - 1)
    out, at, prev = [], 0, 0
    for c in canon:
        if c:
            prev = max(prev, owner[pos[at + len(c) // 2]])
            at += len(c)
        out.append(prev)
    return out


def _merge_split_numbers(words: list[dict]) -> list[dict]:
    """whisper 가 '4' ',850' 처럼 가른 숫자 조각을 앞 단어에 붙인다."""
    out: list[dict] = []
    for w in words:
        if out and re.match(r"[,.%]", w["word"]) and re.search(r"\d$", out[-1]["word"]):
            out[-1] = {**out[-1], "word": out[-1]["word"] + w["word"], "end": w.get("end")}
        else:
            out.append(dict(w))
    return out


_NAT_ONE = {"하나": 1, "한": 1, "둘": 2, "두": 2, "셋": 3, "세": 3, "넷": 4, "네": 4, "다섯": 5, "여섯": 6, "일곱": 7, "여덟": 8, "아홉": 9}
_NAT_TEN = {"열": 10, "스물": 20, "서른": 30, "마흔": 40, "쉰": 50, "예순": 60, "일흔": 70, "여든": 80, "아흔": 90}
_NAT_UNIT = "명|개|살|시|번|달|해|권|장|대|마리|" + _WEAK_UNITS        # 여든다섯표·여든둘 건
_NAT_NUM_RE = re.compile(r"(?:아흔|여든|일흔|예순|쉰|마흔|서른|스물|열|하나|한|둘|두|셋|세|넷|네|다섯|여섯|일곱|여덟|아홉)"
                         r"(?:하나|한|둘|두|셋|세|넷|네|다섯|여섯|일곱|여덟|아홉)?")


def _native_value(tok: str) -> float | None:
    tok = re.sub(rf"({_NAT_UNIT})$", "", (tok or "").strip())
    m = re.fullmatch(r"(아흔|여든|일흔|예순|쉰|마흔|서른|스물|열)(하나|한|둘|두|셋|세|넷|네|다섯|여섯|일곱|여덟|아홉)?", tok)
    if m:
        return float(_NAT_TEN[m.group(1)] + _NAT_ONE.get(m.group(2) or "", 0))
    return float(_NAT_ONE[tok]) if tok in _NAT_ONE else None


def _native_to_digits(text: str) -> str:
    """'여든다섯표'→'85표', '열여덟 명'→'18 명'. 한 글자 수사는 단위가 붙을 때만, 낱말 중간('두리번')은 그대로."""
    def rep(m: re.Match) -> str:
        tok = m.group(0)
        if m.start() and re.match(r"[가-힣]", text[m.start() - 1]):
            return tok
        v = _native_value(tok)
        if v is None:
            return tok
        if len(tok) == 1 and not re.match(rf"\s*(?:{_NAT_UNIT})", text[m.end():m.end() + 3]):
            return tok
        return str(int(v))
    return _NAT_NUM_RE.sub(rep, text or "")


def _union(base: list[float], extra: list[float]) -> list[float]:
    """같은 값을 두 번 세지 않게 합친다(예: '82개'는 기존 추출과 단위 추출이 둘 다 82 를 낸다)."""
    from collections import Counter
    return list((Counter(base) | Counter(extra)).elements())


def _digit_native_values(text: str) -> list[float]:
    """아라비아 숫자 + 고유어 단위('32발', '10명')는 기존 추출이 못 센다 → 값으로 보충(자막·STT 쪽)."""
    return [v for v in (float(m.group(1)) for m in re.finditer(rf"(?<![\d.,])(\d{{2,3}})\s*(?={_NAT_UNIT}|발)", text or "")) if v >= 10]


def native_items(text: str) -> list[tuple[float, str]]:
    """고유어 수사(+단위)만 (값, '') 로. 한 글자 수사(한·두·세)는 단위가 붙을 때만 인정한다."""
    out: list[tuple[float, str]] = []
    toks = re.findall(r"[가-힣]+", text or "")
    for i, t in enumerate(toks):
        v = _native_value(t)
        if v is None:
            continue
        has_unit = bool(re.search(rf"({_NAT_UNIT})$", t)) or (i + 1 < len(toks) and re.fullmatch(rf"{_NAT_UNIT}", toks[i + 1]))
        if has_unit or len(t) > 1:
            out.append((v, ""))
    return out


def _heard_numbers(text: str):
    """STT 문장의 (값 → 개수, 값 → 단위들). 원문·정규화 표기를 두 번 세지 않게 값마다 큰 쪽 개수만."""
    from collections import Counter
    from studio.pipeline.number_ko import normalize_tts_text
    from studio.tools.script_pronounce_guard import clock_hours
    count, units = Counter(), {}
    for variant in (text, normalize_tts_text(text)):
        items = number_items(variant, 0) + native_items(variant)
        for v, n in Counter(v for v, _ in items).items():
            count[v] = max(count[v], n)
        for v, u in items:
            units.setdefault(v, set()).add(u)
    # #195: 숫자에 바로 붙은 시각('2시')은 number_items 가 세지 않아 고유어 '두 시' 와 맞지 않는다
    for h in clock_hours(text or ""):
        count[float(h)] = max(count[float(h)], 1)
        units.setdefault(float(h), set()).add("")
    return count, units


def _silent_before(media, a: float, b: float, speech_from: float | None = None,
                   speech_to: float | None = None) -> bool | None:
    """media 의 [a, b) 가 무음인가. 10ms 프레임 최대 RMS 가 -40 dBFS 미만이거나 말소리 구간
    [speech_from, speech_to) RMS 보다 20 dB 이상 낮으면 True. 못 읽거나 50ms 미만이면 None (#134)."""
    try:
        from studio.pipeline.audio_kit import SR, db, frame_rms, read_wav
        if b - a < 0.05:
            return None
        x = read_wav(Path(media))
        seg = x[max(0, round(a * SR)):max(0, round(b * SR))]
        if len(seg) < round(0.05 * SR):
            return None
        peak = db(frame_rms(seg, 480).max())
        if peak < -40.0:
            return True
        if speech_from is None or speech_to is None:
            return False
        talk = x[max(0, round(speech_from * SR)):max(0, round(speech_to * SR))]
        if len(talk) < 480:
            return False
        level = db((frame_rms(talk, 480) ** 2).mean() ** 0.5)
        return bool(level - peak >= 20.0)
    except Exception:  # noqa: BLE001 — 판정 불가면 보정하지 않는다
        return None


def _voice_continues_after(media, v0: float | None, v1: float | None, s1: float | None,
                           margin_db: float = 6.0) -> bool | None:
    """#305: STT 가 말 끝을 일찍 끊었는지 완성 영상 소리로 확인한다(시작 쪽 _silent_before 의 짝).

    자막 끝(s1)이 말 끝(v1)보다 늦을 때, [v1, s1) 구간에도 말 구간과 비슷한 크기의 소리가
    이어지면 실제로는 말이 계속된 것이므로 STT 절단 오탐이다. 완성 영상은 BGM 때문에
    _silent_before 의 -40 dBFS/20 dB 판정이 안 먹으므로(#152), 말 구간과 꼬리 구간의
    90퍼센타일 프레임 RMS 차이로 본다. 말 구간보다 margin_db 이상 작으면(BGM 만 남음) False.
    못 재면 None — 부르는 쪽은 기존 판정을 유지한다(맞히지 않고 통과시키지 않는다).
    """
    try:
        import numpy as np
        from studio.pipeline.audio_kit import SR, db, frame_rms, read_wav
        if media is None or v1 is None or s1 is None or s1 - v1 < 0.05:
            return None
        x = read_wav(Path(media))
        talk_from = max(0.0, min(v0 if v0 is not None else v1 - 2.0, v1 - 0.5))
        talk = x[round(talk_from * SR):round(v1 * SR), 0]
        tail = x[round(v1 * SR):round(s1 * SR), 0]
        if len(tail) < round(0.1 * SR) or len(talk) < round(0.3 * SR):
            return None
        level = db(float(np.percentile(frame_rms(talk, 480), 90)))
        peak = db(float(np.percentile(frame_rms(tail, 480), 90)))
        return bool(peak >= level - margin_db)
    except Exception:  # noqa: BLE001 — 판정 불가면 기존 판정 유지
        return None


def _speech_onset(media, a: float, b: float, sub_start: float, hop_sec: float = 0.01) -> dict | None:
    """[a, b)에서 '앞 무음 → 말소리'로 올라서는 마지막 지점을 찾는다 (#152).
    완성 영상은 BGM 때문에 #134의 -40 dBFS/20 dB 판정이 안 먹으므로, 창 안의 바닥(10퍼센타일)과
    말소리(90퍼센타일) 차이를 기준으로 삼는다. 그 지점 뒤가 실제로 말소리로 이어지지 않으면
    (진짜로 늦은 자막) None — 판정을 통과시키지 않는다."""
    try:
        import numpy as np
        from studio.pipeline.audio_kit import SR, frame_rms, read_wav
        x = read_wav(Path(media))
        seg = x[max(0, round(a * SR)):max(0, round(b * SR))]
        hop = round(hop_sec * SR)
        if len(seg) < hop * 30:
            return None
        rms = frame_rms(seg, hop)
        lv = 20.0 * np.log10(np.maximum(rms, 1e-9))
        floor, peak = float(np.percentile(lv, 10)), float(np.percentile(lv, 90))
        if peak - floor < ONSET_LIFT_DB:
            return None
        thr = floor + max(6.0, (peak - floor) * 0.35)
        loud = lv >= thr
        need = max(2, int(round(ONSET_GAP_MIN / hop_sec)))
        cand, gap_frames, run = None, 0, 0
        for j, on in enumerate(loud):
            if on:
                if run >= need and (a + j * hop_sec) <= sub_start + 0.1:
                    cand, gap_frames = j, run
                run = 0
            else:
                run += 1
        if cand is None:
            return None
        tail = loud[cand:cand + need]
        after = loud[cand + need:cand + need * 4]
        if tail.size < need or tail.mean() < 0.8:     # 무음이 끝나면 곧 말소리여야 한다
            return None
        if after.size and after.mean() < 0.5:         # 그 뒤로 말이 이어져야 한다(늦은 자막과 구분)
            return None
        return {"onset": round(a + cand * hop_sec, 3), "gap_sec": round(gap_frames * hop_sec, 2),
                "floor_db": round(floor, 1), "peak_db": round(peak, 1), "threshold_db": round(thr, 1)}
    except Exception:        # noqa: BLE001 — 판정 불가면 보정하지 않는다
        return None


_WAIVABLE = {"mispronounced"}     # 음성 인식기(STT)가 잘못 들은 발음 불일치만. 숫자 불일치·자막 숫자 오류는 절대 면제하지 않는다.


def _apply_owner_listen_waiver(error_cuts: list[dict], video) -> tuple[list[dict], list[dict]]:
    """주열님이 귀로 확인했다고 기록한 컷의 '발음 불일치(mispronounced)' 사유만 뺀다(승인 2026-12-31).
    영상 옆 `<영상이름>.owner_listen.json` = {"owner": "...", "confirmed_at": "...", "cuts": [2, 8], "note": "..."}.
    파일이 없거나 깨졌으면 아무것도 면제하지 않는다. 면제 내역은 리포트(owner_waived)에 남는다."""
    try:
        wp = Path(str(video)).with_suffix(".owner_listen.json")
        if not wp.is_file():
            return error_cuts, []
        w = json.loads(wp.read_text(encoding="utf-8-sig"))
        cuts = {int(c) for c in w.get("cuts", [])}
        if not (w.get("owner") and w.get("confirmed_at") and cuts):
            return error_cuts, []
    except Exception:  # noqa: BLE001 — 읽기 실패는 면제 없음
        return error_cuts, []
    kept: list[dict] = []
    waived: list[dict] = []
    for c in error_cuts:
        if c.get("cut") not in cuts:
            kept.append(c)
            continue
        rs = [r for r in c.get("reasons", []) if (r.get("type") if isinstance(r, dict) else r) not in _WAIVABLE]
        if len(rs) != len(c.get("reasons", [])):
            waived.append({"cut": c.get("cut"), "owner": w["owner"], "confirmed_at": w["confirmed_at"]})
        if rs:
            kept.append({**c, "reasons": rs})
    return kept, waived



def audit_cuts(script: str, words: list[dict], subtitles: list[dict] | None = None,
               stats: list[dict] | None = None, media=None) -> list[dict]:
    """컷마다 ① 숫자(대본·자막·STT) ② 뭉개짐·오발음 ③ 자막-음성 타이밍 검사 → 문제 컷 목록.
    words: [{word, start?, end?}] (STT). subtitles: [{start, end, text}] (SRT).
    stats 에 list 를 주면 통과한 컷까지 모든 컷의 유사도·숫자 일치율·시각을 담는다(작업 지시서 #111).
    media(영상·wav)를 주면 whisper 가 문장 앞 무음을 첫 단어에 붙인 경우 말 시작을 자막 시작으로 보정한다(#134)."""
    from collections import Counter
    from studio.pipeline.number_ko import apply_pronunciation, normalize_tts_text
    from studio.tools import voice_metrics as vm
    from studio.tools.voice_precheck import compare_form
    shown = split_cuts(script)
    spoken = [normalize_tts_text(apply_pronunciation(x)) for x in shown]
    canon = [_canon(x) for x in spoken]
    words = _merge_split_numbers(words)
    heard_words: list[list[dict]] = [[] for _ in shown]
    for w, i in zip(words, _assign([w["word"] for w in words], canon)):
        heard_words[i].append(w)
    subs: list[list[dict]] = [[] for _ in shown]
    for c, i in zip(subtitles or [], _assign([c["text"] for c in subtitles or []], canon)):
        subs[i].append(c)
    heard = [apply_pronunciation(" ".join(w["word"] for w in ws), "stt_equiv") for ws in heard_words]
    nums = [_heard_numbers(h) for h in heard]
    left = [Counter(c) for c, _ in nums]
    for k, h in enumerate(heard):
        for v in _digit_native_values(h):
            if not any(vm.numbers_match(v, x) for x in left[k]):
                left[k][v] += 1                                       # STT 가 '32발' 로 적은 값도 들은 것으로 센다
    want = [number_items(x) + native_items(x) for x in spoken]
    missing: list[list[tuple[float, str]]] = [[] for _ in shown]
    wrong_unit: list[list[str]] = [[] for _ in shown]
    pending: list[tuple[int, float, str]] = []
    rounding: list[list[dict]] = [[] for _ in shown]

    def take(k: int, v: float, tol: bool) -> float | None:
        """k번 컷의 남은 STT 값에서 v 를 하나 소비 → 맞춘 값. tol 이면 소수 자릿수 잘림 허용(#197)."""
        h = v if left[k][v] > 0 else None
        if h is None and tol:
            h = next((h for h, n in left[k].items() if n > 0 and vm.numbers_match(v, h)), None)
        if h is not None:
            left[k][h] -= 1
        return h

    def matched(i: int, k: int, v: float, u: str, h: float) -> None:
        if h != v:
            rounding[i].append({"want": v, "heard": h})
        got = {x for x in nums[k][1].get(h, set()) if x}
        if k == i and u and got and u not in got:
            wrong_unit[i].append(f"{_fmt_num(v, u)} → {_fmt_num(h, '/'.join(sorted(got)))}")

    for tol in (False, True):                 # 먼저 자기 컷에서: 완전 일치 → 자릿수 차이
        rest = pending if tol else [(i, v, u) for i, items in enumerate(want) for v, u in items]
        pending = []
        for i, v, u in rest:
            h = take(i, v, tol)
            if h is None:
                pending.append((i, v, u))
            else:
                matched(i, i, v, u, h)
    for i, v, u in pending:                   # 컷 경계에서 넘어간 숫자는 앞뒤 컷의 남는 값으로
        for tol, j in [(t, j) for t in (False, True) for j in (i - 1, i + 1) if 0 <= j < len(shown)]:
            h = take(j, v, tol)
            if h is not None:
                matched(i, j, v, u, h)
                break
        else:
            missing[i].append((v, u))

    sub_res: dict[int, dict] = {}
    if subtitles:
        for i in range(len(shown)):
            sub_i = " ".join(c["text"] for c in subs[i])
            a_i = _union(number_values(spoken[i]) + [v for v, _ in native_items(spoken[i])] + _designator_values(spoken[i]), _digit_native_values(spoken[i]))
            norm_i = normalize_tts_text(apply_pronunciation(sub_i))
            b_i = _union(number_values(norm_i) + [v for v, _ in native_items(norm_i)], _digit_native_values(norm_i))     # 대본 쪽(a)과 같은 방식: '32발'→'서른두 발'도 센다
            lost_i, left_i, pairs_i = vm.match_values(a_i, Counter(b_i))
            sub_res[i] = {"a": a_i, "b": b_i, "lost": list(lost_i), "left": Counter(left_i), "pairs": pairs_i}
        for i in sub_res:      # 자막은 컷 경계에서 시간차로 이웃 컷에 걸린다: 한 컷의 부족분이 이웃 컷의 남는 값이면 서로 상쇄
            for v in list(sub_res[i]["lost"]):
                for j in (i - 1, i + 1):
                    if j in sub_res and sub_res[j]["left"][v] > 0:
                        sub_res[j]["left"][v] -= 1
                        sub_res[i]["lost"].remove(v)
                        break
        for i in sub_res:
            sub_res[i]["left"] = +sub_res[i]["left"]

    errors = []
    for i, text in enumerate(shown):
        reasons: list[dict] = []
        bad_words: list[dict] = []
        sub_text = " ".join(c["text"] for c in subs[i])
        if missing[i]:
            reasons.append({"type": "number_misread", "detail": "음성에서 못 들은 숫자: "
                            + ", ".join(_fmt_num(v, u) for v, u in missing[i]),
                            "numbers": [_fmt_num(v) for v, _ in missing[i]]})
        if wrong_unit[i]:
            reasons.append({"type": "unit_misread", "detail": "단위가 다름: " + ", ".join(wrong_unit[i])})
        sub_rounding: list[dict] = []
        if subtitles:
            a, b, pairs = sub_res[i]["a"], sub_res[i]["b"], sub_res[i]["pairs"]
            lost, left_over = sub_res[i]["lost"], sub_res[i]["left"]
            sub_rounding = [{"want": w, "subtitle": h} for w, h in pairs]
            if lost or left_over:
                reasons.append({"type": "number_subtitle", "detail":
                                f"자막 숫자 {[_fmt_num(v) for v in b]} ≠ 대본 숫자 {[_fmt_num(v) for v in a]}",
                                **({"rounding": sub_rounding} if sub_rounding else {})})
        near = _canon(" ".join(heard[max(0, i - 1):i + 2]))
        mine = _canon(heard[i])
        sim = _sim(_jamo(canon[i]), _jamo(mine))
        for tok in spoken[i].split():
            c = _canon(tok)
            if len(c) < 3 or any(ch.isdigit() for ch in c) or number_values(tok, 0) or _native_value(tok) is not None or c in near:
                continue
            r, seg = _best_window(c, mine or near)
            if r < WORD_SIM_MIN:
                bad_words.append({"expected": tok, "heard": seg, "similarity": round(r, 3)})
        # #197: 선검증과 같은 자모 CER·같은 표준형. 두 표기 중 하나라도 기준 안이면 통과
        cer, unknown = vm.jamo_cer(canon[i], mine), False
        if canon[i] and cer > vm.CUT_CER_MAX:
            said = " ".join(w["word"] for w in heard_words[i])
            cer = min(cer, vm.jamo_cer(compare_form(spoken[i]), compare_form(said)))
        over = bool(canon[i]) and cer > vm.CUT_CER_MAX
        if over and mine and not bad_words:   # 어절 수까지 다르면 컷 경계를 믿을 수 없다 → unknown
            unknown = len(heard[i].split()) != len(spoken[i].split())
        if canon[i] and (bad_words or (over and not unknown)):
            detail = f"음절 유사도 {sim:.2f} · CER {cer:.2f}"
            if bad_words:
                detail += " · " + ", ".join(f"{w['expected']}→{w['heard']}" for w in bad_words)
            reasons.append({"type": "mispronounced", "detail": detail, "words": bad_words})
        times = [w for w in heard_words[i] if w.get("start") is not None and w.get("end") is not None]
        # 문장 앞의 숨소리·군말("하,")은 whisper 가 한 글자로 적는다 — 대본 첫머리가 아니면 말 시작으로 치지 않는다
        while len(times) > 1 and len(_canon(times[0]["word"])) <= 1 and not canon[i].startswith(_canon(times[0]["word"])):
            times = times[1:]
        v0, v1 = (times[0]["start"], times[-1]["end"]) if times else (None, None)
        s0, s1 = (subs[i][0]["start"], subs[i][-1]["end"]) if subs[i] else (None, None)
        raw_v0, onset = None, None
        if (media is not None and v0 is not None and s0 is not None and s0 - v0 > SYNC_START_MAX
                and _silent_before(media, v0, s0, s0, v1) is True):
            raw_v0, v0 = v0, s0
        elif media is not None and v0 is not None and s0 is not None and times:
            first = times[0]
            dur0 = float(first.get("end") or 0) - float(first.get("start") or 0)
            low_prob = first.get("prob") is not None and float(first["prob"]) < FIRST_WORD_MIN_PROB
            if (dur0 > FIRST_WORD_MAX_SEC or low_prob) and s0 - v0 >= 0.3:
                found = _speech_onset(media, v0, s0 + 0.6, s0)
                if found and found["onset"] - v0 >= 0.3 and abs(s0 - found["onset"]) <= SYNC_START_MAX:
                    raw_v0, v0, onset = v0, found["onset"], found
        adjusted = {}
        if raw_v0 is not None:
            adjusted = {"voice_start_raw": raw_v0, "voice_start": v0}
            if onset is not None:
                adjusted["onset_adjust"] = onset
        if subtitles and times and canon[i]:
            if s0 is None:
                reasons.append({"type": "timing", "detail": "이 문장의 자막이 없음"})
            else:
                off = []
                if abs(v0 - s0) > SYNC_START_MAX:
                    off.append(f"말 시작 {v0:.2f}s ↔ 자막 등장 {s0:.2f}s")
                if v1 - s1 > SYNC_END_LATE_MAX:
                    off.append(f"자막이 {s1:.2f}s 에 사라졌는데 말은 {v1:.2f}s 까지")
                if s1 - v1 > SYNC_END_EARLY_MAX and _voice_continues_after(media, v0, v1, s1) is not True:
                    off.append(f"말이 {v1:.2f}s 에 끝났는데 자막은 {s1:.2f}s 까지")
                if off:
                    reasons.append({"type": "timing", "detail": " · ".join(off)})
        if stats is not None:
            total = len(want[i])
            stats.append({"cut": i + 1, "similarity": round(sim, 3) if canon[i] else 1.0,
                          "cer": round(cer, 3) if canon[i] else 0.0,
                          **({"pronunciation": "unknown"} if unknown else {}),
                          **({"number_rounding": rounding[i]} if rounding[i] else {}),
                          **({"rounding": sub_rounding} if sub_rounding else {}),
                          "number_match": round(1 - (len(missing[i]) + len(wrong_unit[i])) / total, 3) if total else 1.0,
                          "start": s0 if s0 is not None else v0, "end": s1 if s1 is not None else v1, **adjusted})
        if reasons:
            errors.append({"cut": i + 1, "index": i, "start": s0 if s0 is not None else v0,
                           "end": s1 if s1 is not None else v1, "voice_start": v0, "voice_end": v1,
                           "script": text, "subtitle": sub_text or None, "tts": spoken[i], "stt": heard[i],
                           "similarity": round(sim, 3), "reasons": reasons, **adjusted})
    return errors


def _clock(sec: float | None) -> str | None:
    if sec is None:
        return None
    m, x = divmod(max(float(sec), 0.0), 60)
    return f"{int(m):02d}:{x:04.1f}"


def failed_cut_list(error_cuts: list[dict], stats: list[dict]) -> list[dict]:
    """컷 번호·타임스탬프 요약 (작업 지시서 #111). 통째로 안 들린 컷은 앞 컷 끝 ~ 다음 컷 시작으로 위치를 잡는다."""
    out = []
    for c in error_cuts:
        i, st = c["index"], stats[c["index"]]
        start, end = st["start"], st["end"]
        if start is None:
            start = next((x["end"] for x in reversed(stats[:i]) if x["end"] is not None), 0.0)
        if end is None:
            end = next((x["start"] for x in stats[i + 1:] if x["start"] is not None), None)
        out.append({"cut": c["cut"], "start": start, "end": end, "timestamp": _clock(start),
                    "similarity": st["similarity"], "number_match": st["number_match"],
                    "reasons": [r["type"] for r in c["reasons"]], "script": c["script"]})
    return out


def cohere_rescue_targets(error_cuts: list[dict]) -> tuple[list[dict], list[dict]]:
    """구제 대상(숫자 오탐 단독 컷)과 건너뛴 컷. 순수 함수."""
    targets, skipped = [], []
    for c in error_cuts or []:
        types = {r["type"] for r in c.get("reasons", [])}
        if not (types & _RESCUE_REASONS):
            continue
        other = types - _RESCUE_REASONS
        if other:
            skipped.append({"cut": c["cut"], "why": "다른 사유 동반: " + ",".join(sorted(other))})
        else:
            targets.append(c)
    return targets, skipped


def _extract_cut_wav(media, start, end, out_dir, pad=COHERE_RESCUE_PAD, name: str = "cohere_cut") -> tuple:
    """media 의 [start-pad, end+pad] 를 16kHz 모노 16-bit wav 로 자른다. 실패는 (None, 사유)."""
    import subprocess
    try:
        from stats_longform.common import ffmpeg_bin
        if end is None:
            dur = _probe_stream(Path(media)).get("duration") or 0.0
            if not dur:
                r = subprocess.run([ffmpeg_bin("ffprobe"), "-v", "error", "-show_entries", "format=duration",
                                    "-of", "default=nw=1:nk=1", str(media)], capture_output=True, text=True)
                dur = float((r.stdout or "0").strip() or 0)
            if not dur:
                return None, "끝 시각을 알 수 없음"
            end = dur
        a = max(0.0, float(start or 0.0) - pad[0])
        b = float(end) + pad[1]
        length = min(COHERE_RESCUE_MAX_SEC, b - a)
        if length < 0.2:
            return None, "구간 너무 짧음"
        out_dir = Path(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        out = out_dir / f"{name}.wav"
        r = subprocess.run([ffmpeg_bin(), "-v", "error", "-y", "-ss", f"{a:.3f}", "-t", f"{length:.3f}",
                            "-i", str(media), "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(out)],
                           capture_output=True, text=True)
        if r.returncode != 0 or not out.is_file():
            return None, ("ffmpeg 실패: " + (r.stderr or "")[:150])
        return out, ""
    except Exception as e:  # noqa: BLE001
        return None, str(e)[:200]


def cohere_rescue_cuts(media, error_cuts: list[dict], stats: list[dict], *, root=None, out_dir=None,
                       model: str = COHERE_RESCUE_MODEL, timeout: int = COHERE_RESCUE_TIMEOUT) -> dict:
    """숫자 오탐 컷만 Cohere 2b 로 한 번에 다시 받아써 구제. 예외를 던지지 않는다."""
    base = {"rescued": [], "kept": [], "skipped": []}
    try:
        targets, skipped = cohere_rescue_targets(error_cuts)
        base["skipped"] = skipped
        if not targets:
            return {"called": False, "reason": "숫자 오탐 컷 없음", **base}
        if len(targets) > COHERE_RESCUE_MAX_CUTS:
            return {"called": False, "reason": f"숫자 오탐 컷 {len(targets)}개 > 상한 {COHERE_RESCUE_MAX_CUTS} — TTS 자체 문제 의심", **base}
        from ai_gateway import cohere_stt
        ok, why = cohere_stt.available(root) if root is not None else cohere_stt.available()
        if not ok:
            return {"called": False, "reason": why, **base}
        import tempfile
        work = Path(out_dir) if out_dir else Path(tempfile.mkdtemp(prefix="cohere_rescue_"))
        spans = {f["cut"]: f for f in failed_cut_list(targets, stats)}
        items, used = [], []
        for c in targets:
            f = spans.get(c["cut"], {})
            wav, why = _extract_cut_wav(media, f.get("start"), f.get("end"), work, name=f"cohere_cut_{c['cut']}")
            if wav is None:
                base["skipped"].append({"cut": c["cut"], "why": why})
                continue
            items.append((str(c["cut"]), str(wav)))
            used.append(c)
        if not items:
            return {"called": False, "reason": "구간 추출 실패", **base}
        t0 = time.time()
        res = cohere_stt.transcribe(items, model=model, timeout=timeout)
        out = {"called": True, "model": model, "ok": bool(res.get("ok")), "error": res.get("error"),
               "elapsed_sec": round(time.time() - t0, 2), "rescued_cuts": [], "rescued": [], "kept": [],
               "skipped": base["skipped"]}
        if not res.get("ok"):
            out["kept"] = [{"cut": c["cut"], "why": "2b 실행 실패"} for c in used]
            return out
        got = {str(it["id"]): it for it in res.get("items", []) if it.get("ok")}
        for c in used:
            it = got.get(str(c["cut"]))
            if it is None:
                out["kept"].append({"cut": c["cut"], "why": "2b 결과 없음"})
                continue
            v = cohere_stt.verify_cut(c["script"], it.get("text") or "")
            row = {"cut": c["cut"], "ratio": v["ratio"], "numbers_ok": v["numbers_ok"],
                   "missing": v["missing_numbers"], "match": v["match"], "text": (it.get("text") or "")[:120]}
            (out["rescued"] if v["match"] else out["kept"]).append(row)
        out["rescued_cuts"] = [r["cut"] for r in out["rescued"]]
        return out
    except Exception as e:  # noqa: BLE001
        return {"called": False, "reason": f"오류: {str(e)[:200]}", **base}


def audio_stt_audit(video, script: str, transcribe=None, min_ratio: float = STT_MIN_RATIO,
                    num_miss_max: float = NUM_MISS_MAX, subtitles=None, cohere_rescue=None,
                    cohere_root=None, display_script: str | None = None, suspects_out=None,
                    second_transcribe=None) -> dict:
    """영상(또는 wav) 음성을 로컬 faster-whisper(GPU)로 받아쓰고 대본·자막과 비교.
    script 는 TTS 에 실제 넣은 한글 읽기 대본(가격·수량이 한글)이어야 한다 — 아니면 normalize 한다.
    subtitles: SRT 경로 또는 [{start, end, text}] (있으면 자막 숫자·타이밍도 검사).
    transcribe 는 문자열 또는 [{word, start, end}] 를 돌려준다.
    ok = 전체 유사도·숫자 누락률 기준 통과 + 문제 컷(failed_cuts) 0개.
    평균에 묻히지 않게 컷 최저 유사도(min_cut_similarity)·최저 숫자 일치율(min_cut_number_match)도 돌려준다."""
    import difflib
    from collections import Counter
    from studio.pipeline.number_ko import apply_pronunciation, normalize_tts_text
    from studio.tools import voice_metrics as vm
    exp = normalize_tts_text(apply_pronunciation(script or ""))
    if not _norm_ko(exp):
        return {"ok": False, "error": "비교할 대본 없음", "ratio": 0.0, "number_miss_rate": 1.0, "error_cuts": [],
                "failed_cuts": []}
    transcribe_given = transcribe is not None
    if transcribe is None:
        from ai_gateway import kinetic_subs as ks

        def transcribe(v):  # noqa: E306
            return ks.transcribe_words(v, model_size="small")
    raw = transcribe(str(video))
    words = [{"word": w} for w in raw.split()] if isinstance(raw, str) else list(raw)
    heard = " ".join(w["word"] for w in _merge_split_numbers(words))
    heard = re.sub(r"\s+([,.%])(?=\d|\s|$)", r"\g<1>", heard)
    heard = apply_pronunciation(apply_pronunciation(heard, "stt_equiv"))
    exp_c, heard_c = _canon(exp), _canon(heard)     # #126: 한글 수사·아라비아·띄어쓰기가 달라도 같은 값이면 같은 표준형
    ratio = difflib.SequenceMatcher(None, exp_c, heard_c).ratio() if heard_c else 0.0
    want = number_values(exp)
    have = _heard_numbers(heard)[0]
    missing, _left, trunc_pairs = vm.match_values(want, have)
    miss_rate = len(missing) / len(want) if want else 0.0
    trunc = [(w, h) for w, h in trunc_pairs if w != h]
    if trunc and second_transcribe is None and os.environ.get("SHORTS_STT_SECOND", "1").strip() != "0" \
            and transcribe_given is False:
        from ai_gateway import kinetic_subs as _ks

        def second_transcribe(v):  # noqa: E306 — 더 큰 모델 재청취(소수 끝자리 확인)
            return _ks.transcribe_words(v, model_size="large-v3")
    if trunc and second_transcribe is not None:
        # 2026-12-20 nasdaq: small 이 6.22 를 6.2 로 듣고도 경고만 남기고 통과했다. 큰 모델도 끝자리를 못 들으면 실패로 본다.
        raw2 = second_transcribe(str(video))
        words2 = [{"word": w} for w in raw2.split()] if isinstance(raw2, str) else list(raw2)
        heard2 = " ".join(w["word"] for w in _merge_split_numbers(words2))
        heard2 = re.sub(r"\s+([,.%])(?=\d|\s|$)", r"\g<1>", heard2)
        heard2 = apply_pronunciation(apply_pronunciation(heard2, "stt_equiv"))
        _m2, _l2, t2 = vm.match_values(want, _heard_numbers(heard2)[0])
        trunc = [(w, h) for w, h in t2 if w != h] if not _m2 else trunc
        trunc_pairs = t2 if not _m2 else trunc_pairs
    if isinstance(subtitles, (str, Path)):
        subtitles = parse_srt(subtitles)
    stats: list[dict] = []
    error_cuts = audit_cuts(script, words, subtitles, stats, media=str(video))
    want_rescue = (bool(cohere_rescue) if cohere_rescue is not None
                   else os.environ.get(COHERE_RESCUE_ENV, "1").strip() != "0")
    rescue = None
    if want_rescue and error_cuts:
        rescue = cohere_rescue_cuts(video, error_cuts, stats, root=cohere_root)
        rescued = {r["cut"] for r in rescue.get("rescued", [])}
        if rescued:
            keep = []
            for c in error_cuts:
                if c["cut"] not in rescued:
                    keep.append(c)
                    continue
                for r in c["reasons"]:          # 이 컷의 number_misread 가 들고 온 값들을 전역 missing 에서 뺀다
                    for sv in r.get("numbers") or []:
                        try:
                            missing.remove(float(sv))
                        except (ValueError, TypeError):
                            pass
                if c["index"] < len(stats):
                    stats[c["index"]]["number_match"] = 1.0
                    stats[c["index"]]["cohere_rescued"] = True
            error_cuts = keep
            miss_rate = len(missing) / len(want) if want else 0.0
    if error_cuts and transcribe_given is False and os.environ.get("SHORTS_STT_SECOND", "1").strip() != "0":
        # 2026-12-20 nasdaq: small 만 '나스닥100'→'나스딱팩'·'투자 권유가'→'수저건이' 로 오인해 멀쩡한 컷을 떨궜다.
        # 더 큰 모델(large-v3)로 같은 컷 검사를 다시 해서 오류가 하나도 없을 때만 인정한다(큰 모델도 틀리면 그대로 실패).
        try:
            from ai_gateway import kinetic_subs as _ks2
            w2 = list(_ks2.transcribe_words(str(video), model_size="large-v3"))
            st2: list[dict] = []
            ec2 = audit_cuts(script, w2, subtitles, st2, media=str(video))
            if not ec2:
                heard2 = " ".join(w["word"] for w in _merge_split_numbers(w2))
                heard2 = re.sub(r"\s+([,.%])(?=\d|\s|$)", r"\g<1>", heard2)
                heard2 = apply_pronunciation(apply_pronunciation(heard2, "stt_equiv"))
                m2, _l2, tp2 = vm.match_values(want, _heard_numbers(heard2)[0])
                if not m2 and not [1 for a_, b_ in tp2 if a_ != b_]:
                    error_cuts, stats, missing, trunc_pairs, trunc = [], st2, m2, tp2, []
                    heard = heard2
                    exp_c, heard_c = _canon(exp), _canon(heard)
                    ratio = difflib.SequenceMatcher(None, exp_c, heard_c).ratio() if heard_c else 0.0
                    miss_rate = 0.0
        except Exception:  # noqa: BLE001 — 2차 판정 실패는 1차 결과를 유지
            pass
    error_cuts, owner_waived = _apply_owner_listen_waiver(error_cuts, video)
    suspects = None
    if os.environ.get("SHORTS_STT_SUSPECTS", "1").strip() != "0":     # #296: 환각 의심 분류(임계값 불변, ① 만 재분류)
        from ai_gateway import stt_suspects
        error_cuts, suspects = stt_suspects.classify(
            error_cuts, len(split_cuts(script)), out_path=suspects_out, video=str(video))
    worst = min(stats, key=lambda x: x["similarity"], default=None)
    ok = ratio >= min_ratio and miss_rate <= num_miss_max and not error_cuts and not trunc
    result = {"ok": ok, "ratio": round(ratio, 3), "threshold": min_ratio, "number_spans": len(want),
            "number_miss_rate": round(miss_rate, 3), "number_miss_max": num_miss_max,
            "decimal_truncated": [[w, h] for w, h in trunc],   # 소수 끝자리를 큰 모델도 못 들은 값 → 실패(2026-12-20)
            "missing_numbers": [_fmt_num(v) for v in missing], "cuts_total": len(split_cuts(script)),
            "subtitles_checked": bool(subtitles), "error_cuts": error_cuts,
            "silence_adjusted": [{"cut": x["cut"], "voice_start_raw": x["voice_start_raw"],
                                  "voice_start": x["voice_start"]} for x in stats if "voice_start_raw" in x],
            "failed_cuts": failed_cut_list(error_cuts, stats), "owner_waived": owner_waived,
            "min_cut_similarity": worst["similarity"] if worst else None, "min_cut": worst["cut"] if worst else None,
            "min_cut_threshold": vm.CUT_CER_MAX,
            "min_cut_cer": max((x["cer"] for x in stats), default=None),
            "min_cut_number_match": min((x["number_match"] for x in stats), default=1.0),
            "error_counts": dict(Counter(r["type"] for c in error_cuts for r in c["reasons"])),
            "heard": heard[:400], "expected": exp[:400]}
    if rescue is not None:
        result["cohere_rescue"] = rescue
    if suspects is not None:
        result["suspects"] = suspects
    if display_script is not None:      # #296: 자막 숫자 검사를 display 기준으로 바꾸는 일은 다음 실행(현재는 기록만)
        result["display_script_given"] = True
    return result


def plan_fixes(script: str, stt: dict, attempt: int) -> list[dict]:
    """문제 컷만 읽기 보정 → [{index, old, tts}]. 1차: 발음 사전 + 띄어쓰기, 2차: 남은 숫자까지 한글 읽기.
    자막 숫자·타이밍만 걸린 컷은 재합성으로 못 고치므로 뺀다(#134)."""
    from studio.pipeline.number_ko import apply_pronunciation, respace_tts_text, spell_numbers
    sents = split_cuts(script)
    bad = [c["index"] for c in stt.get("error_cuts", [])
           if any(r["type"] not in ("number_subtitle", "timing") for r in c["reasons"])]
    if not stt.get("error_cuts"):          # 컷은 못 짚었는데 전체 기준에 걸리면 숫자 문장(없으면 전부)
        bad = [i for i, x in enumerate(sents) if number_values(x)] or list(range(len(sents)))
    out = []
    for i in bad:
        new = apply_pronunciation(sents[i])
        if attempt >= 2:
            new = spell_numbers(new)
        out.append({"index": i, "old": sents[i], "tts": respace_tts_text(new)})
    return out


def record_candidates(video: Path, error_cuts: list[dict], path: Path | None = None) -> Path:
    """오발음 표현을 후보 파일에 누적 (확인 후 pronunciation_dict.json 으로 옮긴다)."""
    path = Path(path or CANDIDATES_PATH)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    for c in error_cuts:
        found = []
        for r in c["reasons"]:
            if r["type"] == "mispronounced":
                found += [(w["expected"], w["heard"]) for w in r.get("words", [])]
            elif r["type"] in ("number_misread", "unit_misread"):
                found.append((c["tts"], c["stt"]))
        for expected, got in found:
            e = data.setdefault(expected, {"count": 0, "heard": [], "videos": []})
            e["count"] += 1
            e["heard"] = list(dict.fromkeys(e["heard"] + [got]))[-5:]
            e["videos"] = list(dict.fromkeys(e["videos"] + [video.name]))[-5:]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def srt_cut_bounds(video) -> list[float]:
    """영상 옆 .srt 의 각 자막 시작·끝 시각(초) = 컷 경계. 없으면 빈 목록."""
    p = find_srt(Path(video))
    if not p:
        return []
    try:
        txt = p.read_text(encoding="utf-8-sig")
    except OSError:
        return []
    ts = re.findall(r"(\d+):(\d\d):(\d\d)[,.](\d{3})\s*-->\s*(\d+):(\d\d):(\d\d)[,.](\d{3})", txt)
    out: list[float] = []
    for m in ts:
        a, b = (int(m[0]) * 3600 + int(m[1]) * 60 + int(m[2]) + int(m[3]) / 1000,
                int(m[4]) * 3600 + int(m[5]) * 60 + int(m[6]) + int(m[7]) / 1000)
        out += [a, b]
    return sorted(set(out))


def audio_defect_gate(video, bounds=None) -> dict:
    """파형 검사: 클리핑(포화 샘플)·True Peak > -0.5 dBTP·말미 노이즈 버스트·컷 경계 급단절.
    STT 는 문맥으로 깨진 소리를 보정해 '지직'을 못 잡으므로 파형을 직접 본다. 검사 실패(도구 오류)는 통과시키지 않는다."""
    from ai_gateway import audio_defects as AD
    try:
        from stats_longform.common import ffmpeg_bin
        if bounds is None:
            bounds = srt_cut_bounds(video)
        r = AD.audit_video(video, ffmpeg_bin(), bounds)
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "issues": [f"오디오 파형 검사 실패: {str(e)[:120]}"]}
    r["ok"] = not r["issues"]
    return r


def run_upload_gate(video, script: str, rerender=None, transcribe=None, expect: str = "portrait",
                    out_dir=None, subtitles=None, max_retries: int = MAX_RETRIES,
                    use_sidecar: bool = True, cohere_rescue=None) -> dict:
    """업로드 직전 최종 게이트. frame_audit + audio_stt_audit 가 모두 PASS 여야 ok.
    STT 불합격이면 문제 컷만 보정해 rerender(new_tts_text, fixes) → 재검수, 최대 max_retries 회
    (rerender 가 없으면 재시도 없이 불합격). 끝내 불합격이면 {영상}_error_cuts.json 을 남긴다.
    subtitles 를 안 주면 영상 옆 같은 이름의 .srt 를 찾아 매번 다시 읽는다."""
    video = Path(video)
    out_dir = Path(out_dir or (ROOT / "output" / "qc_frames"))
    from studio.pipeline import script_sidecar as _sc
    side = _sc.read(video) if use_sidecar else None     # #123: 이 mp4 가 실제로 읽은 대본이 있으면 그것으로 검수
    if side:
        script = side

    def check(text: str) -> dict:
        return audio_stt_audit(video, text, transcribe, subtitles=subtitles or find_srt(video),
                               cohere_rescue=cohere_rescue, cohere_root=None)

    rep: dict = {"video": str(video), "rerendered": False, "attempts": [],
                 "script_source": str(_sc.txt_path(video)) if side else "caller"}
    rep["frames"] = frame_gate(video, out_dir, expect)
    rep["audio_defects"] = audio_defect_gate(video)
    from ai_gateway.jitter_check import check_jitter    # #95110: 프레임 간 떨림(위상 상관) 검출, 초과 시 QA FAIL
    _jf, _jd = check_jitter(video)
    rep["jitter"] = {"ok": not _jf, "fails": _jf, **_jd}
    rep["stt"] = check(script)
    from ai_gateway.voice_guard import voice_gate
    rep["voice"] = voice_gate(video)                    # #408: 지정 성우와 다른 목소리면 불합격
    text = script
    for attempt in range(1, max_retries + 1):
        if rerender is None or rep["stt"]["ok"] or rep["stt"].get("error"):
            break
        fixes = plan_fixes(text, rep["stt"], attempt)
        if not fixes:
            rep["rerender_skipped"] = "재합성으로 고칠 수 있는 컷 없음 (자막 숫자를 직접 고치세요)"
            break
        sents = split_cuts(text)
        for f in fixes:
            sents[f["index"]] = f["tts"]
        text = " ".join(sents)
        try:
            rerender(text, fixes)
        except Exception as e:  # noqa: BLE001
            rep["rerender_error"] = str(e)[:300]
            break
        rep.setdefault("stt_first", rep["stt"])
        rep["rerendered"] = True
        rep["retry_tts_text"] = text
        rep["frames"] = frame_gate(video, out_dir, expect)
        rep["stt"] = check(text)
        rep["attempts"].append({"attempt": attempt, "fixes": fixes, "ok": rep["stt"]["ok"],
                                "error_cuts": [c["cut"] for c in rep["stt"].get("error_cuts", [])]})
    if rep["rerendered"]:
        rep["voice"] = voice_gate(video)
    rep["ok"] = bool(rep["frames"]["ok"] and rep["stt"]["ok"] and rep["audio_defects"]["ok"] and rep["voice"]["ok"]
                    and rep["jitter"]["ok"])
    rep["status"] = "PASS" if rep["ok"] else "qc_failed"
    try:                                    # #123: 최종 발화 대본을 mp4 옆에 갱신 (재업로드·재검수의 기준)
        _sc.write(video, text, gate=rep["status"])
    except OSError as e:
        rep["script_sidecar_error"] = str(e)[:200]
    rep["failed_cuts"] = rep["stt"].get("failed_cuts", [])
    rep["cohere_2b_rescued"] = [r["cut"] for r in (rep["stt"].get("cohere_rescue") or {}).get("rescued", [])]
    err_path = out_dir / f"{video.stem}_error_cuts.json"
    if rep["stt"]["ok"]:
        err_path.unlink(missing_ok=True)
    else:
        rep["error_cuts"] = rep["stt"].get("error_cuts", [])
        out_dir.mkdir(parents=True, exist_ok=True)
        err_path.write_text(json.dumps(
            {"video": str(video), "status": "qc_failed", "retries": len(rep["attempts"]),
             "ratio": rep["stt"].get("ratio"), "number_miss_rate": rep["stt"].get("number_miss_rate"),
             "error": rep["stt"].get("error") or rep.get("rerender_error"), "failed_cuts": rep["failed_cuts"],
             "min_cut_similarity": rep["stt"].get("min_cut_similarity"), "error_cuts": rep["error_cuts"],
             "cohere_rescue": rep["stt"].get("cohere_rescue")},
            ensure_ascii=False, indent=2), encoding="utf-8")
        rep["error_cuts_path"] = str(err_path)
    first = (rep.get("stt_first") or rep["stt"]).get("error_cuts", [])
    if first:
        rep["pronunciation_candidates"] = str(record_candidates(video, first))
    return rep


def make_focus_short_rerender(order_path, out_dir, video_name: str | None = None):
    """focus_short 주문서로 문제 문장만 다시 합성해(tts_resynth) 같은 mp4 를 덮어쓰는 콜백."""
    order_path = Path(order_path)

    def _re(new_text: str, fixes: list[dict] | None = None) -> None:
        from studio.pipeline import focus_short as fs
        order = json.loads(order_path.read_text(encoding="utf-8-sig"))
        order["tts_text_override"] = new_text
        order["tts_resynth"] = fixes or []
        q = fs.DRIVE_OUT.parent
        fs.build(order, Path(out_dir), upload=False, reuse=True, bases=[order_path.parent, q, q / "clips"],
                 video_name=video_name)
    return _re


def script_from_order(order_path) -> str:
    return str(json.loads(Path(order_path).read_text(encoding="utf-8-sig")).get("narration") or "")


def main(argv=None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args:
        print("사용법: python -m ai_gateway.quality_gate 주문서.json [...]")
        print("        python -m ai_gateway.quality_gate --video 영상.mp4 --script 대본.txt|--order 주문서.json [--landscape]")
        return 2
    if args[0] == "--video":
        import argparse
        ap = argparse.ArgumentParser()
        ap.add_argument("--video", required=True)
        ap.add_argument("--script")
        ap.add_argument("--order")
        ap.add_argument("--srt")
        ap.add_argument("--landscape", action="store_true")
        a = ap.parse_args(args)
        text = (Path(a.script).read_text(encoding="utf-8-sig") if a.script
                else script_from_order(a.order) if a.order else "")
        rr = make_focus_short_rerender(a.order, Path(a.video).parent, Path(a.video).name) if a.order else None
        r = run_upload_gate(a.video, text, rr, expect="landscape" if a.landscape else "portrait", subtitles=a.srt)
        print(json.dumps(r, ensure_ascii=False, indent=2, default=str))
        return 0 if r["ok"] else 1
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
