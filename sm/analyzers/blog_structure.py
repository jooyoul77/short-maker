"""상위 10위 공통 구조 추출: 중앙값 수치 + 반복 소제목 패턴 + 독자 질문 상위. 문장 단위 정보는 다루지 않는다."""
from __future__ import annotations

import re
from collections import Counter
from statistics import median

HEAD_KINDS = (("spec", re.compile(r"(스펙|사양|크기|무게|용량|성능|실측)")), ("price", re.compile(r"(가격|최저가|비용|얼마)")),
              ("compare", re.compile(r"(비교|vs|VS|차이)")), ("con", re.compile(r"(단점|아쉬|주의|한계|불편)")),
              ("who", re.compile(r"(추천|누구|어떤 분|비추천)")), ("faq", re.compile(r"(\?|질문|FAQ)")),
              ("how", re.compile(r"(방법|사용법|후기|써보니|사용)")))


def head_kind(h: str) -> str:
    return next((k for k, rx in HEAD_KINDS if rx.search(h)), "other")


def analyze(bench: dict) -> dict:
    posts = bench["posts"]
    n = len(posts)
    med = lambda k: int(median([p[k] for p in posts]))  # noqa: E731
    flow = Counter(head_kind(h) for p in posts for h in p["h2"] + p["h3"])
    first = Counter(head_kind((p["h2"] or ["-"])[0]) for p in posts)
    pats = Counter(t for p in posts for t in p["title_patterns"])
    cta = [x for p in posts for x in p["cta_pos"]]
    return {"n": n, "median": {"chars": med("chars"), "h2": int(median([len(p["h2"]) for p in posts])),
                               "images": med("images"), "tables": med("tables"), "checklist": med("checklist")},
            "title_patterns": [k for k, _ in pats.most_common(3)],
            "common_heads": [k for k, c in flow.most_common() if k != "other" and c >= max(2, n // 3)],
            "first_head": first.most_common(1)[0][0],
            "question_share": round(sum(1 for p in posts if p["question_heads"]) / n, 2),
            "cta_pos_median": round(median(cta), 2) if cta else None,
            "reader_questions": bench.get("reader_questions", [])[:5]}
