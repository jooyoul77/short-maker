"""실수 방어용 장르 프리셋·가드 (Phase 17). worker.validate_order 와 웹 UI(api)가 같이 쓴다.

- presets/genre_*.json : product_fast / product_hq / story_scenic. 주문의 `genre` 키로 기본값을 채운다
  (주문에 직접 적은 키가 항상 우선. 단, 아래 가드는 그 뒤에 적용).
- 제품 가드: template/장르가 제품(product_short)인데 chain_last_frame=true 면 경고 + 자동 false.
  주문에 force_chain=true 가 있으면 허용(경고만). 단 genre=product_hq(lock_chain_false)는 force_chain 이 있어도 false.
- 링크 가드: 대본에 '링크' 가 있으면 '고정댓글' 안내 경고 (CTA 이미지에 영어 문구가 그려지는 사고 방지). 차단은 안 함.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from studio.core.paths import PRESETS

LINK_WARN = ("대본에 '링크'가 있습니다. 쇼츠 대본/자막에는 '링크' 대신 '고정댓글에서 확인하세요'로 쓰는 것을 권장합니다 "
             "(CTA 장면에 영어 문구·글자가 그려지는 사고 방지).")
CHAIN_WARN = ("제품 쇼츠(product_short/제품 장르)에서는 chain_last_frame 을 쓰면 컷이 겹쳐 보이는 문제가 있어 자동으로 false 로 막았습니다 "
              "(정말 필요하면 주문에 \"force_chain\": true).")
CHAIN_LOCK_WARN = "genre=product_hq 는 chain_last_frame 을 항상 false 로 유지합니다 (force_chain 으로도 풀 수 없음)."
CHAIN_FORCED_WARN = "제품 쇼츠에서 force_chain=true 로 chain_last_frame 을 강제로 켰습니다 (컷 겹침 주의)."


class GenreError(ValueError):
    pass


def genre_file(name: str) -> Path:
    if not re.fullmatch(r"[a-z0-9_]+", name or ""):
        raise GenreError(f"잘못된 장르 이름: {name!r}")
    f = PRESETS / f"genre_{name}.json"
    if not f.is_file():
        raise GenreError(f"장르 프리셋이 없습니다: genre_{name}.json (사용 가능: {', '.join(g['id'] for g in list_genres())})")
    return f


def load_genre(name: str, _depth: int = 0) -> dict:
    """extends 를 풀어 합친 장르 dict: {family, template, tone, order{}, lock_chain_false}."""
    if _depth > 3:
        raise GenreError("장르 extends 가 너무 깊습니다.")
    d = json.loads(genre_file(name).read_text(encoding="utf-8"))
    if d.get("extends"):
        base = load_genre(str(d["extends"]), _depth + 1)
        merged = {**base, **{k: v for k, v in d.items() if k not in ("order", "extends")}}
        merged["order"] = {**base.get("order", {}), **d.get("order", {})}
        return merged
    d.setdefault("order", {})
    return d


def list_genres() -> list[dict]:
    out = []
    for f in sorted(PRESETS.glob("genre_*.json")):
        try:
            c = json.loads(f.read_text(encoding="utf-8")).get("_comment", "")
        except Exception:
            c = "(JSON 오류)"
        out.append({"id": f.stem[len("genre_"):], "comment": c})
    return out


def has_link_word(*texts) -> bool:
    return any("링크" in str(t) for t in texts if t)


# Phase 23: AI 번역투 (BRAND_DESIGN_SYSTEM.md §대본). 경고만, 차단은 안 함.
TRANSLATIONESE = ["을 통해", "를 통해", "측면에서", "제공합니다", "제공해 드립니다", "에 있어서", "할 수 있습니다",
                  "혁신적인", "다양한 기능"]


def translationese(*texts) -> list[str]:
    joined = " ".join(str(t) for t in texts if t)
    return [w for w in TRANSLATIONESE if w in joined]


def script_warnings(*texts) -> list[str]:
    out = [LINK_WARN] if has_link_word(*texts) else []
    hits = translationese(*texts)
    if hits:
        out.append(f"대본에 AI 번역투가 있습니다({', '.join(hits)}). 사람이 말하듯 짧은 구어체로 바꾸세요 "
                   f"(예: '~을 통해 제공합니다' -> '~하면 돼요').")
    return out


BENEFIT_WORDS = ["컷", "끝", "만에", "필수", "꿀템", "종결", "편한", "편해", "절약", "할인", "특가", "품절", "그만", "해결", "검증"]


def score_title(t: str) -> float:
    """유튜브 제목 점수 (Phase 23 규칙): 구체적 숫자 + 혜택어 + 질문/감탄 + 40자 이내, '링크'·영어 감점."""
    body = re.sub(r"#\S+", "", t).strip()
    s = 0.0
    if re.search(r"\d", body):
        s += 3
    if re.search(r"\d[\d,]*\s?(원|초|분|개|%|배)", body):
        s += 2
    s += min(2, sum(1 for w in BENEFIT_WORDS if w in body))
    if re.search(r"[?!]", body):
        s += 1
    if len(body) > 40:
        s -= 2
    if len(body) < 10:
        s -= 1
    if "링크" in t:
        s -= 5
    if re.search(r"[A-Za-z]{3,}", body):
        s -= 3
    return s


def pick_title(cands: list[str]) -> tuple[str, list[tuple[float, str]]]:
    """후보(보통 3개) 중 최고 점수 1개. 동점이면 앞쪽(먼저 쓴 것)."""
    scored = [(score_title(c), c) for c in cands if c and str(c).strip()]
    if not scored:
        raise ValueError("title_candidates 가 비었습니다.")
    best = max(scored, key=lambda x: x[0])
    return best[1], scored


def is_product(o: dict, genre: dict | None = None) -> bool:
    fam = (genre or {}).get("family")
    return o.get("template") == "product_short" or fam == "product"


BA_HINT_WORDS = ("다져", "다지기", "다집", "거품", "기름때", "얼룩", "찌든", "익어", "끓여", "말끔")


def apply_order_guards(o: dict) -> dict:
    """장르 기본값 적용 → 제품 chain 가드 → 링크 경고. 새 dict 를 돌려주며 경고는 o['_warnings'] 에 담는다.
    장르/force_chain 이 없는 기존(3호기·4호기) 주문은 chain 가드 외에는 바뀌지 않는다."""
    o = dict(o)
    warns: list[str] = list(o.get("_warnings") or [])
    genre = None
    if o.get("genre"):
        genre = load_genre(str(o["genre"]))
        for k, v in genre.get("order", {}).items():
            o.setdefault(k, v)
        if genre.get("template") and not o.get("template"):
            o["template"] = genre["template"]
        if genre.get("tone") and not o.get("tone"):
            o["tone"] = genre["tone"]
    if is_product(o, genre) and o.get("chain_last_frame"):
        if genre and genre.get("lock_chain_false"):
            o["chain_last_frame"] = False
            warns.append(CHAIN_LOCK_WARN)
        elif o.get("force_chain"):
            warns.append(CHAIN_FORCED_WARN)
        else:
            o["chain_last_frame"] = False
            warns.append(CHAIN_WARN)
    if is_product(o, genre) and "real_photo_mode" not in o:
        # Phase 72(작업 지시서 #66): 제품 쇼츠 기본 = 실사진/무인물 정지컷 포커스 이동 + 소희 음성 + 동적 자막
        # (AI 동영상 I2V 생성 안 함). 예전 I2V 파이프라인은 주문서에 "real_photo_mode": false 를 적을 때만.
        o["real_photo_mode"] = True
        o.setdefault("no_i2v", True)   # 작업 지시서 #76: I2V(Wan/LTX/ComfyUI 영상) 기본 비활성
        warns.append("제품 쇼츠 기본값: real_photo_mode=true (실사진·정지컷 포커스 이동, AI 동영상 생성 안 함). "
                     "예전 I2V 방식은 \"real_photo_mode\": false")
    cands = o.get("title_candidates")
    if isinstance(cands, list) and cands and not o.get("title"):   # Phase 23: 제목 후보 3개 -> 최적 1개
        best, scored = pick_title([str(c) for c in cands])
        o["title"] = best
        warns.append("제목 자동 선택: " + " / ".join(f"{c}({s:g})" for s, c in scored) + f" -> {best}")
    beats = o.get("beats") if isinstance(o.get("beats"), dict) else {}
    warns += script_warnings(o.get("narration"), o.get("title"), *beats.values())
    # Phase 24: 기계 작동·조리 변화·세척 결과 문장이 있는데 before_after 가 없으면 권장 (자동 적용은 하지 않는다)
    hits = [k for k in BA_HINT_WORDS if k in str(o.get("narration") or "")]
    if hits and not o.get("before_after"):
        warns.append(f"물리 작동/변화 문장({', '.join(hits[:3])})이 있습니다. 억지 I2V 대신 "
                     f"\"before_after\": [{{\"match\": \"<그 문장>\"}}] 로 비포->애프터 빠른 컷을 권장합니다.")
    # Phase 37: 실사용 효과음 값 검사
    if "sfx_profile" in o and str(o["sfx_profile"] or "none").strip().lower() not in ("spray", "wipe", "boil", "chop", "none"):
        warns.append(f"sfx_profile '{o['sfx_profile']}' 은 모르는 값입니다 (spray|wipe|boil|chop|none). 실사용 효과음 없이 진행합니다.")
    o["_warnings"] = list(dict.fromkeys(warns))
    return o
