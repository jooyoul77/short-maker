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


def script_warnings(*texts) -> list[str]:
    return [LINK_WARN] if has_link_word(*texts) else []


def is_product(o: dict, genre: dict | None = None) -> bool:
    fam = (genre or {}).get("family")
    return o.get("template") == "product_short" or fam == "product"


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
    beats = o.get("beats") if isinstance(o.get("beats"), dict) else {}
    warns += script_warnings(o.get("narration"), o.get("title"), *beats.values())
    o["_warnings"] = list(dict.fromkeys(warns))
    return o
