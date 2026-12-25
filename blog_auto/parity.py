"""경제 쇼츠 동일 기준 개편(docs/specs/blog_auto_econ_parity.md). Test 환경 전용 순수 함수 모음.

네트워크 호출은 grounder 주입으로만 한다. 기존 발행 글은 건드리지 않는다.
"""
from __future__ import annotations

import re
from pathlib import Path

REQUIRED_AXES = {
    "fx": {"기준값": "{kw} 오늘 기준 환율·공식 고시 값",
           "비교": "{kw} 은행앱 vs 트래블카드 vs 현지환전 비교",
           "수수료함정": "{kw} 환전 수수료 함정 숨은 비용"},
    "econ": {"기준값": "{kw} 최신 공식 수치 통계",
             "비교": "{kw} 비교 대안 장단점",
             "함정": "{kw} 주의할 점 비용 함정"},
}
MIN_AXES = 2
SECTIONS = ["키워드·주제 선정", "자료 수집", "데이터 차트", "비교 장표", "특장점", "장단점"]
BASIS = {"official", "calc", "assumed"}
SENSITIVE = ("지폐", "화폐", "신권", "동전", "국기", "로고", "인물", "초상")
SAFE_KINDS = ["compare_card", "checklist_card", "chart"]


def _axes(kind: str) -> dict:
    return REQUIRED_AXES.get("fx" if kind in ("fx", "환율") else "econ")


FALLBACK_PROMPT = ("아래 뉴스 헤드라인(1차 자료)에서 '{q}' 와 조금이라도 관련된 사실(수치·비교·주의점)을 한국어 6줄 이내로 요약한다.\n"
                   "헤드라인에 없는 수치·사실은 절대 지어내지 않는다. 관련 사실이 하나도 없을 때만 정확히 NONE 만 출력한다.\n\n{lines}")


def free_fallback_grounder(query: str, *, rss=None, gen=None, limit: int = 8) -> dict:
    """무료 폴백: 뉴스 RSS 헤드라인 수집 → 무료 LLM 체인(Groq/NIM/로컬 등)이 헤드라인만으로 구조화.

    근거가 없거나 LLM 이 NONE 이면 ok=False(빈손 잡글 금지). basis 는 항상 assumed(공식 고시 아님).
    """
    try:
        if rss is None:
            from .facts import news_rss as rss
        toks = query.split()
        r = {}
        for q in dict.fromkeys([query, " ".join(toks[:2]), toks[0] if toks else query]):   # 긴 질의는 RSS 가 빈손 → 점차 짧게
            r = rss(q, limit=limit) or {}
            if r.get("ok") and len(str(r.get("text", "")).splitlines()) >= 2:
                break
    except Exception:
        return {"ok": False, "text": "", "urls": [], "error": "rss 실패"}
    lines = [ln.strip() for ln in str(r.get("text", "")).splitlines() if ln.strip()]
    if not r.get("ok") or len(lines) < 2:
        return {"ok": False, "text": "", "urls": [], "error": "rss 자료 부족"}
    try:
        if gen is None:
            from studio import gemini_text
            gen = lambda p: gemini_text.generate(p, config={"temperature": 0.1, "maxOutputTokens": 1024})  # noqa: E731
        out = gen(FALLBACK_PROMPT.format(q=query, lines="\n".join(f"- {x}" for x in lines)))
        text = str((out or {}).get("text") or "").strip()
    except Exception as e:
        return {"ok": False, "text": "", "urls": [], "error": f"{type(e).__name__}"[:100]}
    if not text or text.upper().startswith("NONE"):
        return {"ok": False, "text": "", "urls": [], "error": "구조화 근거 없음"}
    return {"ok": True, "text": text, "urls": [u for u in r.get("urls", []) if u][:5], "error": None,
            "basis": "assumed", "provider": (out or {}).get("provider", "")}


def collect_axes(facts: dict, kind: str, keyword: str, grounder, fallback=free_fallback_grounder) -> dict:
    """축마다 grounded 검색 1회(실패·429 면 무료 폴백 1회). facts['axes'][축] = {text, urls, basis, ok, via}."""
    axes = {}
    for name, q in _axes(kind).items():
        query = q.format(kw=keyword)
        try:
            g = grounder(query) or {}
        except Exception:
            g = {}
        via = "grounded"
        if not (g.get("ok") and str(g.get("text", "")).strip()) and fallback:
            try:
                fb = fallback(query) or {}
            except Exception:
                fb = {}
            if fb.get("ok"):
                g, via = fb, "free_fallback"
        ok = bool(g.get("ok") and str(g.get("text", "")).strip())
        urls = [u for u in g.get("urls", []) if u][:5]
        basis = g.get("basis") or ("official" if ok and urls else ("assumed" if ok else ""))
        axes[name] = {"ok": ok, "text": g.get("text", "") if ok else "", "urls": urls,
                      "basis": basis if ok else "", "via": via if ok else "", "error": g.get("error") if not ok else None}
    facts["axes"] = axes
    return facts


def filled_axes(facts: dict, kind: str) -> list[str]:
    ax = facts.get("axes") or {}
    return [n for n in _axes(kind) if (ax.get(n) or {}).get("ok")]


def facts_thin(facts: dict, kind: str) -> dict:
    """RSS·빈손 폴백만으론 통과 불가. 채운 축 < MIN_AXES 면 thin."""
    n = len(filled_axes(facts, kind))
    thin = facts.get("source") in ("rss", "none") and n < MIN_AXES or n < MIN_AXES
    return {"thin": bool(thin), "filled": n, "need": MIN_AXES}


def check_structure(body: str) -> list[str]:
    """6단 구조에서 빠진 단계 이름 목록."""
    heads = " ".join(re.findall(r"^#{1,4}\s*(.+)$", body, re.M)).replace(" ", "")
    alias = {"키워드·주제 선정": "왜 지금 이 주제일까요", "자료 수집": "확인된 사실부터 볼게요"}   # sectioned.DISPLAY
    return [s for s in SECTIONS if s.replace(" ", "") not in heads and alias.get(s, "\0").replace(" ", "") not in heads]


def check_basis(fact_used) -> list[str]:
    """CHK-BASIS: fact_used 필수, basis 3분류, official 은 src 필수."""
    if not fact_used:
        return ["fact_used_missing"]
    bad = []
    for i, f in enumerate(fact_used):
        b = (f or {}).get("basis")
        if b not in BASIS:
            bad.append(f"basis_invalid:{i}")
        elif b == "official" and not str((f or {}).get("src", "")).strip():
            bad.append(f"src_missing:{i}")
    return bad


def check_actiontable(body: str) -> list[str]:
    """CHK-ACTIONTABLE: 비교표(|---|) 또는 체크리스트(- [ ]) ≥1."""
    if re.search(r"^\s*\|?\s*:?-{3,}", body, re.M) or re.search(r"^\s*[-*]\s*\[[ xX]\]", body, re.M):
        return []
    return ["action_table_missing"]


def is_sensitive(*texts: str) -> bool:
    t = " ".join(str(x) for x in texts)
    return any(w in t for w in SENSITIVE)


def image_plan(*texts: str) -> dict:
    if is_sensitive(*texts):
        return {"allow_ai": False, "kinds": list(SAFE_KINDS), "reason": "sensitive_subject"}
    return {"allow_ai": True, "kinds": ["cover", "table", "scene"], "reason": ""}


def tradingview_widget(symbol: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9_.:\-]{2,30}", symbol or ""):
        return ""
    return ('<div class="tradingview-widget-container"><script type="text/javascript" '
            'src="https://s3.tradingview.com/external-embedding/embed-widget-mini-symbol-overview.js" async>'
            '{"symbol":"%s","width":"100%%","height":220,"locale":"kr"}</script></div>' % symbol)


def youtube_embed(video_id: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9_-]{3,20}", video_id or ""):
        return ""
    return (f'<iframe width="360" height="640" src="https://www.youtube.com/embed/{video_id}" '
            'frameborder="0" allowfullscreen></iframe>')


FLAG, SIGN = "confirm_required", "confirm_signed"


def build_confirm_package(out_dir: Path, body: str, images: list, fact_used: list, warnings: list) -> dict:
    """본문 요약·3분류 표·경고 + 이미지 썸네일 시트. 사인(sign) 전 발행 금지 플래그를 세운다."""
    from . import images as im
    out_dir = Path(out_dir)
    sheet = im.contact_sheet(out_dir / "confirm_sheet.png", [Path(p) for p in images])
    rows = "\n".join(f"| {f.get('value','')} | {f.get('basis','')} | {f.get('src','')} |" for f in fact_used or [])
    md = ("# 발행 전 컨펌 요약\n\n## 경고\n" + ("\n".join(f"- {w}" for w in warnings) or "- 없음") +
          "\n\n## 근거 3분류\n| 값 | 근거 | 출처 |\n|---|---|---|\n" + rows +
          f"\n\n## 본문 전문\n\n{body}\n")
    (out_dir / "confirm_summary.md").write_text(md, encoding="utf-8")
    (out_dir / FLAG).write_text("1", encoding="utf-8")
    (out_dir / SIGN).unlink(missing_ok=True)
    return {"sheet": str(sheet), "summary": str(out_dir / "confirm_summary.md")}


def sign(out_dir: Path) -> None:
    (Path(out_dir) / SIGN).write_text("ok", encoding="utf-8")


def approve_gate(out_dir: Path) -> dict:
    d = Path(out_dir)
    if not (d / FLAG).exists():
        return {"ok": True, "reason": ""}
    if not (d / "confirm_sheet.png").exists() or not (d / "confirm_summary.md").exists():
        return {"ok": False, "reason": "confirm_package_missing"}
    if not (d / SIGN).exists():
        return {"ok": False, "reason": "not_signed (sign 전 발행 금지)"}
    return {"ok": True, "reason": ""}
