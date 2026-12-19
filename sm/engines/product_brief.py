"""시안 생성: 조사 raw + 훅 후보 → §3-1A L1~L6(45초) 시안 JSON/마크다운. 렌더·발행 없음."""
from __future__ import annotations

import json
import re
from pathlib import Path

from sm.engines.price_range import to_range

SLOTS = [("L1", "훅", 0, 3), ("L2", "문제 심화", 3, 9), ("L3", "증거", 9, 24),
         ("L4", "단점 선공개", 24, 33), ("L5", "추천·비추천", 33, 40), ("L6", "아웃트로+CTA", 40, 45)]


# 가격 상한·범위 표현: "5만원 이하", "3천원대", "10만 원 미만" (수식어가 붙은 것만 주장으로 본다)
PRICE_CLAIM = re.compile(r"(\d[\d,]*(?:\.\d+)?)\s*(만|천)?\s*원?\s*(이하|미만|이내|대|안팎)")


def _claim_won(num: str, unit: str | None) -> float:
    return float(num.replace(",", "")) * {"만": 10000, "천": 1000, None: 1}[unit]


def price_conflicts(line: str, price_min: int | None) -> list[str]:
    """훅 문장의 가격 상한/범위 주장이 실제 최저가와 어긋나면 해당 표현 목록. 최저가 없으면 검증 불가라 빈 목록."""
    if not price_min:
        return []
    bad = []
    for m in PRICE_CLAIM.finditer(line or ""):
        v = _claim_won(m.group(1), m.group(2))
        if not m.group(2) and v < 1000:  # "3대"처럼 단위 없는 작은 수는 가격 표현이 아니다
            continue
        kind = m.group(3)
        if kind in ("이하", "이내", "안팎"):
            ok = price_min <= v * (1.1 if kind == "안팎" else 1)
        elif kind == "미만":
            ok = price_min < v
        else:  # N천원대·N만원대 = [v, 다음 자릿수 직전]
            span = 10000 if m.group(2) == "만" else 1000
            ok = v <= price_min < v + span
        if not ok:
            bad.append(m.group(0))
    return bad


def safe_hook(line: str, price_min: int | None) -> str:
    """② 충돌 표현을 실제 최저가 표기로 바꾼다(숫자·단위 외 문구는 유지)."""
    return PRICE_CLAIM.sub(f"{to_range(price_min)}부터" if price_min else "", line)


def pick_hook(cands: list[dict], recent: list[str], price_min: int | None, name: str) -> tuple[dict, str, dict]:
    """①다음 순위 훅 폴백 → ②최저가 기준 재작성 → ③끝까지 충돌이면 blocked 표시(QA 가 차단)."""
    order = [c for c in cands if c["type"] not in recent] + [c for c in cands if c["type"] in recent]
    first = order[0]
    first_ex = (first["examples"] or [name])[0]
    chk = {"status": "ok", "min_price": price_min, "conflicts": []}
    for c in order:
        for ex in (c["examples"] or [name]):
            bad = price_conflicts(ex, price_min)
            if not bad:
                if ex != first_ex:
                    chk = {"status": "fallback", "min_price": price_min, "conflicts": price_conflicts(first_ex, price_min),
                           "original": first_ex, "from_type": first["type"]}
                return c, ex, chk
    fixed = safe_hook(first_ex, price_min)
    bad = price_conflicts(fixed, price_min)
    chk = {"status": "blocked" if bad else "rewritten", "min_price": price_min,
           "conflicts": price_conflicts(first_ex, price_min), "original": first_ex}
    return first, fixed, chk


def _spec_line(specs: dict, n: int = 3) -> str:
    return " · ".join(f"{k} {v}" for k, v in list(specs.items())[:n])


def build(raw: dict, hooks: dict, recent_types: list[str] | None = None) -> dict:
    """훅 후보 중 최근 5편과 겹치지 않는 첫 유형을 고른다(재탕 방지, 한 편 1유형)."""
    cands = hooks.get("candidates") or []
    if not cands:
        raise ValueError("훅 후보 없음")
    recent = (recent_types or [])[-5:]
    name, specs = raw["name"], raw["specs"]
    con = raw["reviews"]["cons"][0]
    safety = raw["reviews"].get("safety", [])
    price = raw.get("price_min")
    pick, hook_ex, hook_check = pick_hook(cands, recent, price, name)
    from sm.analyzers import video_axes
    vs = video_axes.summarize(raw.get("competitor_videos", []))
    avg_cut = (vs or {}).get("avg_cut_sec") or None
    tempo = f"; 경쟁 상위 쇼츠 {vs['n']}편 평균 컷 {avg_cut}초 템포" if avg_cut else ""
    slots = {
        "L1": {"line": f"{hook_ex}", "note": "첫 프레임에 제품, 숫자 1, CTA 금지" + (f"; 첫 컷 {vs['first_cut_sec']}초 안에 훅 전환(경쟁 상위 평균)" if vs and vs.get("first_cut_sec") else "")},
        "L2": {"line": f"{name}, 이런 불편 있었죠", "note": "상황 서술, 감정 문장 금지" + tempo},
        "L3": {"line": _spec_line(specs), "note": "실측 facts 그대로, 컷당 1정보; 끝에 설명란 소프트 CTA(자막만)" + tempo + (f"; 자막 초당 {vs['caption_cps']}자 안팎" if vs and vs.get("caption_cps") else "")},
        "L4": {"line": f"다만 {con}", "note": "단점 선공개 + 대처 1줄" + (f"; 안전주의: {safety[0]}" if safety else "")},
        "L5": {"line": "이런 분께 추천, 이런 분은 패스", "note": "양면 소구, 추천 1개"},
        "L6": {"line": "자세한 건 설명란·고정댓글에", "note": "하드 CTA 1회" + (f"; 가격대 {to_range(price)}(정확한 최저가는 meta.txt 에만)" if price else "")},
    }
    for sl in SLOTS:  # 슬롯별 권장 컷 수 = 슬롯 길이 ÷ 경쟁 평균 컷 길이
        if avg_cut:
            slots[sl[0]]["cuts"] = max(1, round((sl[3] - sl[2]) / avg_cut))
    return {"schema": "sm_product_brief_v1", "video_style": vs, "product_id": raw["id"], "name": name, "hook_type": pick["type"],
            "hook_candidates": [c["type"] for c in cands], "title_candidates": [
                f"{name} {list(specs.values())[0]}, 써보니", f"{name} 단점까지 솔직하게", f"{name} 사기 전 3가지"],
            "slots": [{"slot": s, "label": l, "start": a, "end": b, **slots[s]} for s, l, a, b in SLOTS],
            "hook_check": hook_check, "facts": {"specs": specs, "price_min": price, "price_range": to_range(price) if price else None, "safety": safety}}


def to_markdown(brief: dict) -> str:
    rows = [f"# 시안: {brief['name']} (훅 유형 `{brief['hook_type']}`)", "", "| 초 | 슬롯 | 대사 | 메모 |", "|---|---|---|---|"]
    rows += [f"| {s['start']}~{s['end']} | {s['slot']} {s['label']}{' ' + str(s['cuts']) + '컷' if s.get('cuts') else ''} | {s['line']} | {s['note']} |" for s in brief["slots"]]
    rows += ["", "제목 후보: " + " / ".join(brief["title_candidates"])]
    return "\n".join(rows) + "\n"


def write_bundle(brief: dict, out: Path) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    (out / "brief.json").write_text(json.dumps(brief, ensure_ascii=False, indent=2), encoding="utf-8")
    (out / "brief.md").write_text(to_markdown(brief), encoding="utf-8")
    meta = {"title": brief["title_candidates"][0], "title_candidates": brief["title_candidates"],
            "kind": "brief", "hook_type": brief["hook_type"], "product_id": brief["product_id"]}
    (out / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    f = brief.get("facts") or {}
    txt = [f"제목: {meta['title']}", f"영상 표기 가격대: {f.get('price_range') or '-'}"]
    if f.get("price_min"):
        txt.append(f"최저가(확인일 기준 {f['price_min']:,}원) — 정확한 가격은 설명란·고정댓글·리틀리 배지에만 사용")
    (out / "meta.txt").write_text("\n".join(txt) + "\n", encoding="utf-8")
    return meta
