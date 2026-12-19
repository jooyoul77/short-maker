"""훅 조사·경쟁 영상 분석: 제목/첫 자막 패턴 분류 + 3축 분석(reverse-video measure 출력) 가산 → 상위 3종.

훅 유형은 CONTENT_CONVERSION_FRAMEWORK §3-1A 5종(pain/number/compare/mistake/before_after)으로 정규화한다.
조사 패턴 → 유형: 공감→pain, 숫자→number, 비교→compare, 손실회피→mistake, 반전→before_after.
"""
from __future__ import annotations

import re

HOOK_TYPES = ("pain", "number", "compare", "mistake", "before_after")
RULES = {
    "mistake": re.compile(r"(모르|놓치|손해|후회|버리|실수|하지\s*마|안\s*사면|돈\s*날)"),
    "before_after": re.compile(r"(반전|알고\s*보니|써보니|전후|before|after|달라졌|막상)", re.I),
    "compare": re.compile(r"(vs|VS|비교|차이|보다|대신)"),
    "pain": re.compile(r"(불편|짜증|지긋|힘들|매번|또\s|고민|스트레스)"),
    "number": re.compile(r"\d"),
}
ORDER = ("mistake", "before_after", "compare", "pain", "number")


def classify_hook(text: str) -> str | None:
    for t in ORDER:
        if RULES[t].search(text or ""):
            return t
    return None


def axes_score(axes: dict | None) -> float:
    """reverse-video/video-analyzer 3축(hook·pacing·packaging 0~1) 평균. 없으면 0."""
    if not axes:
        return 0.0
    vals = [float(axes[k]) for k in ("hook", "pacing", "packaging") if k in axes]
    return sum(vals) / len(vals) if vals else 0.0


def analyze(videos: list[dict], top: int = 3) -> dict:
    """videos: [{title, first_caption?, views?, axes?}] → 유형별 점수·상위 후보."""
    agg: dict[str, dict] = {}
    for v in videos:
        t = classify_hook(f"{v.get('first_caption', '')} {v.get('title', '')}")
        if not t:
            continue
        a = agg.setdefault(t, {"type": t, "score": 0.0, "count": 0, "examples": []})
        views = max(float(v.get("views") or 0), 0.0)
        a["score"] += 1.0 + views ** 0.5 / 1000 + axes_score(v.get("axes"))
        a["count"] += 1
        if len(a["examples"]) < 3:
            a["examples"].append(v.get("first_caption") or v.get("title", ""))
    ranked = sorted(agg.values(), key=lambda x: (-x["score"], ORDER.index(x["type"])))
    for r in ranked:
        r["score"] = round(r["score"], 3)
    return {"schema": "sm_hook_v1", "n_videos": len(videos), "candidates": ranked[:top]}
