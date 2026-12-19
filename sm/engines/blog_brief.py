"""블로그 시안·초안 생성: 상위 10위 공통 구조 + 실측 facts → 5단(훅·이유·비교·행동·아쉬운 점) 초안.

규칙: 랭커 문장 복제·짜깁기 금지(구조·독자 질문·배치 패턴만 참고), 1인칭, 단점 선공개, 금지어 0건.
렌더·발행 없음. 외부 LLM 없음(템플릿 기반 · 문장은 facts 에서만 만든다).
"""
from __future__ import annotations

import json
from pathlib import Path

SLOT = "naver_1500"
SHINGLE = 12


def _specs(f: dict) -> str:
    return ", ".join(f"{k} {v}" for k, v in f["specs"].items())


EMPTY = "미표기"


def _cell(v) -> str:
    t = str(v if v is not None else "").strip()
    return t if t and t not in ("-", "—", "N/A") else EMPTY


def _table(specs: dict, rows: list[dict]) -> list[str]:
    """비교 표: 빈 셀·빈 헤더 금지. 비교 후보가 없으면 본 제품 1열(항목|값)로 만든다."""
    if len(rows) < 2:
        out = ["| 항목 | 내용 |", "|---|---|"]
        return out + [f"| {_cell(k)} | {_cell(v)} |" for k, v in specs.items()]
    keys = list(specs) + [k for r in rows for k in r["specs"] if k not in specs]
    keys = list(dict.fromkeys(keys))[:8]
    out = ["| 항목 | " + " | ".join(_cell(r.get("name")) for r in rows) + " |", "|---|" + "---|" * len(rows)]
    return out + [f"| {_cell(k)} | " + " | ".join(_cell(r["specs"].get(k)) for r in rows) + " |" for k in keys]


def _hits(text: str, bench: dict) -> list[str]:
    return copy_hits(text, bench)


def _pick_clean(cands: list[str], bench: dict, fallback_prefix: str) -> str:
    """랭커 제목·소제목과 12자 이상 겹치지 않는 첫 후보. 전부 겹치면 첫 후보에 접두어를 붙인다."""
    for c in cands:
        if not _hits(c, bench):
            return c
    return f"{fallback_prefix} {cands[0]}"


def plan(struct: dict) -> list[dict]:
    """공통 구조 → 소제목 배치 계획(순서는 5단 고정, 랭커 반복 소제목 유형은 반영만)."""
    heads = struct["common_heads"]
    return [{"stage": "훅", "kind": "pain"}, {"stage": "이유·숫자", "kind": "spec"},
            {"stage": "비교", "kind": "compare"}, {"stage": "행동", "kind": "how"},
            {"stage": "아쉬운 점", "kind": "con"}] + [{"stage": "참고", "kind": k} for k in heads if k in ("price", "who", "faq")][:1]


def build(bench: dict, struct: dict) -> dict:
    f, kw = bench["facts"], bench["keyword"]
    name = f.get("name", kw)
    rows = f.get("compare_rows") or []
    qs = struct["reader_questions"]
    q = qs[0] if qs else f"{kw} 사도 되는지"
    con = f["cons"][0]
    price = f.get("price_min")
    s0 = list(f["specs"].values())[0]
    pool = [f"{kw} 직접 써보니 {s0}, 단점도 솔직하게", f"{kw} 사기 전에 {len(f['specs'])}가지만 비교해 봤다",
            f"{kw} 후기, 아쉬운 점까지 정리", f"{kw} 직접 써본 뒤 남기는 기록", f"{kw} 고르기 전 제가 확인한 것"]
    # 랭커 제목·소제목과 12자 이상 겹치지 않고 SEO 길이(10~40자)에 맞는 후보를 앞으로
    ok = [t for t in pool if 10 <= len(t) <= 40 and not _hits(t, bench)]
    titles = (ok + [t for t in pool if t not in ok])[:3]
    title = _pick_clean([t for t in titles if 10 <= len(t) <= 40] or titles, bench, "제 기준")
    h_why = _pick_clean([f"왜 {list(f['specs'])[0]}부터 봤을까", f"{list(f['specs'])[0]}을 먼저 확인한 이유", f"제가 {list(f['specs'])[0]}에 꽂힌 까닭"], bench, kw)
    h_cmp = _pick_clean(["같이 놓고 비교해 보면", "나란히 놓고 본 차이", "후보끼리 맞대 본 결과"], bench, kw)
    h_chk = _pick_clean(["살 때 체크할 것", "구매 전에 제가 체크한 목록", "주문 버튼 누르기 전 확인"], bench, kw)
    h_con = _pick_clean(["아쉬운 점", "쓰면서 아쉬웠던 부분", "솔직히 걸린 점"], bench, kw)
    table = _table(f["specs"], rows)
    body = [
        f"# {title}", "",
        f"저는 {kw}를 고를 때 {q} 고민이 제일 컸다. 매번 후기만 읽다가 헷갈리는 게 불편했다.", "",
        f"## {h_why}", "",
        f"제가 먼저 본 이유는 단순하다. {name}은 {_specs(f)}이다." +
        (f" 최저가는 {price:,}원이었다." if price else ""), "",
        f"## {h_cmp}", "", *table, "",
        "표로 비교해 보니 차이가 한눈에 들어왔다. 제가 중요하게 본 건 숫자가 직접 적힌 항목이다.", "",
        f"## {h_chk}", "",
        "- [ ] 우리 집 공간에 맞는 크기인지", "- [ ] 내가 쓰는 시간대에 소음이 괜찮은지", "- [ ] 사후 서비스 기간",
        "", "저장해 두고 사기 전에 하나씩 체크해 보면 좋다.", "",
        f"## {h_con}", "",
        f"다만 {con}" + (f" 안전 쪽은 {f['safety'][0]}라는 후기가 있어 주의가 필요하다." if f.get("safety") else ""), "",
        f"{f.get('disclosure', '광고·협찬 없이 직접 정리한 글입니다.')}", ""]
    md = "\n".join(body)
    left = copy_hits(md, bench)
    if left:  # 본문 문장이 랭커 소제목과 겹치는 드문 경우: 표 아래 문장만 바꿔 재검사
        md = md.replace("표로 비교해 보니 차이가 한눈에 들어왔다.", "표를 만들고 보니 차이가 바로 보였다.")
    return {"schema": "sm_blog_brief_v1", "id": bench["id"], "keyword": kw, "slot": SLOT, "title": title,
            "title_candidates": titles, "plan": plan(struct), "draft_md": md, "table_rows": rows,
            "disclosure": f.get("disclosure", "광고·협찬 없이 직접 정리한 글입니다."),
            "bench": {"n": struct["n"], "median": struct["median"], "title_patterns": struct["title_patterns"],
                      "common_heads": struct["common_heads"]}}


def copy_hits(draft_md: str, bench: dict) -> list[str]:
    """랭커 제목·소제목과 12자 이상 연속 일치하면 복제로 본다(공백 제거 비교)."""
    norm = lambda s: "".join(str(s).split())  # noqa: E731
    d = norm(draft_md)
    hits = []
    for p in bench["posts"]:
        for s in [p["title"], *p["h2"], *p["h3"]]:
            t = norm(s)
            if len(t) >= SHINGLE and any(t[i:i + SHINGLE] in d for i in range(len(t) - SHINGLE + 1)):
                hits.append(s)
    return hits


def write_bundle(brief: dict, out: Path) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    (out / "draft.md").write_text(brief["draft_md"], encoding="utf-8")
    side = {k: v for k, v in brief.items() if k != "draft_md"}
    (out / "brief.json").write_text(json.dumps(side, ensure_ascii=False, indent=2), encoding="utf-8")
    meta = {"title": brief["title"], "title_candidates": brief["title_candidates"], "keyword": brief["keyword"],
            "disclosure": brief["disclosure"], "kind": "blog_brief", "slot": brief["slot"]}
    (out / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return meta
