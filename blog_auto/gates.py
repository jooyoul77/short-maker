"""팩트·시점·verdict 게이트 잠금 + 진화 로그(#8053618984). LLM 을 쓰지 않는 결정론 검사.

- verdict=revise / facts·출처 0건 → pass 오판 없이 즉시 review_failed.
- 근거 기사 날짜가 현재 기준 30일+ 경과했거나 종료된 이벤트면 현재형 서술 차단.
- 본문에 내부 작업 문구('자료 수집' 등)가 새면 차단.
"""
from __future__ import annotations

import re
from datetime import date, timedelta

STALE_DAYS = 30

PRESENT_TENSE = ["진행하고 있", "진행 중", "진행중", "진행해요", "진행돼요", "진행되고 있", "열리고 있", "열려요", "운영 중",
                 "운영하고 있", "할인 중", "이벤트 중", "이벤트를 하고 있", "받을 수 있어요", "신청할 수 있어요", "지금 하고 있"]
ENDED_RE = re.compile(r"(종료\s*(?:됐|되었|한|된)|마감\s*(?:됐|되었|한|된)|끝났|막을\s*내렸|종료했)")
DEADLINE_RE = re.compile(r"(?:(\d{4})년\s*)?(\d{1,2})월\s*(?:(\d{1,2})일)?\s*(?:까지|종료|마감|끝)")
LEAK_PHRASES = ["자료 수집", "키워드·주제 선정", "키워드 선정", "주제 선정", "수집한 자료", "수집된 자료", "[facts]", "facts.json",
                "dry-run", "드라이런", "프롬프트", "슬롯"]


def review_verdict_gate(rv: dict | None, local_block: list | None = None) -> dict:
    """로컬 검수 verdict 가 revise 면 차단. (검수 불가 None 은 별도 경고 경로)

    local_block 을 넘기면(draft.local_violations 의 차단 목록) 그것이 비어 있을 때는 막지 않는다 —
    표·태그·제목 같은 결정론 항목 지적은 이미 경고로 낮춰졌는데 verdict 만으로 막던 모순(2026-12-30).
    """
    v = (rv or {}).get("verdict")
    if v == "revise" and local_block is not None and not local_block:
        return {"block": False, "code": "", "reason": ""}
    if v == "revise":
        viol = (rv or {}).get("violations") or []
        ids = ",".join(str(x.get("rule_id")) for x in viol[:5] if isinstance(x, dict))
        return {"block": True, "code": "review_failed", "reason": f"verdict=revise({ids})"[:200]}
    return {"block": False, "code": "", "reason": ""}


def pick_keyword_with_facts(keyword: str, facts: dict, candidates: list[str], get_facts, limit: int = 2):
    """근거 0건이면 다음 후보 키워드로 최대 `limit`번 넘어간다. (키워드, facts, 건너뛴 키워드들) 반환.
    shortcut: 후보를 앞에서부터 순서대로만 본다(점수 재계산 없음), 후보 점수 반영이 필요해지면 keywords 모듈로 이동."""
    skipped: list[str] = []
    for alt in [c for c in candidates if c != keyword][:limit]:
        if not facts_gate(facts)["block"]:
            break
        skipped.append(keyword)
        keyword, facts = alt, get_facts(alt)
    return keyword, facts, skipped


def facts_gate(facts: dict | None) -> dict:
    """facts·출처가 0건이면 차단."""
    f = facts or {}
    has_text = bool(str(f.get("summary") or "").strip())
    has_src = bool(f.get("sources")) or bool(f.get("products")) or bool((f.get("ref") or {}).get("ok"))
    if f.get("source") == "none" or "facts_empty" in (f.get("warnings") or []) or not (has_text and has_src):
        return {"block": True, "code": "review_failed", "reason": "facts_empty: 근거 자료·출처 0건"}
    return {"block": False, "code": "", "reason": ""}


def _d(v) -> date | None:
    try:
        return date.fromisoformat(str(v)[:10])
    except ValueError:
        return None


def stale_check(facts: dict | None, day, max_age: int = STALE_DAYS) -> dict:
    """-> {stale, newest, age_days, ended, why}. 기사 날짜가 모두 30일+ 경과했거나, 본문 근거에 종료 이벤트 표지."""
    today = _d(day) or date.today()
    f = facts or {}
    ds = [x for x in (_d(v) for v in (f.get("source_dates") or [])) if x]
    newest = max(ds) if ds else None
    age = (today - newest).days if newest else None
    text = str(f.get("summary") or "")
    ended = bool(ENDED_RE.search(text))
    why = []
    if age is not None and age >= max_age:
        why.append(f"source_age_{age}d")
    for m in DEADLINE_RE.finditer(text):      # '8월까지', '8월 31일 종료' 같은 마감 표지가 이미 지났으면 종료 이벤트
        yr = int(m.group(1)) if m.group(1) else today.year
        mo, dd = int(m.group(2)), int(m.group(3) or 28)
        try:
            end = date(yr, mo, min(dd, 28 if mo == 2 else 30 if mo in (4, 6, 9, 11) else 31))
        except ValueError:
            continue
        if not m.group(1) and end > today + timedelta(days=180):    # 연도 없는 미래 날짜는 작년으로 본다
            end = date(yr - 1, mo, end.day)
        if (today - end).days >= max_age:
            ended = True
            why.append(f"deadline_{end.isoformat()}")
            break
    if ended and "ended_event" not in why:
        why.append("ended_event")
    return {"stale": bool(why), "newest": newest.isoformat() if newest else "", "age_days": age, "ended": ended, "why": why}


IT_SAFE_PRESENT = ("운영 중", "운영하고 있")     # IT 설명 글의 "서버를 운영 중이라면" 은 이벤트 표현이 아니다


def tense_gate(draft: dict | None, st: dict, slot: str = "") -> dict:
    """근거가 오래됐거나 종료된 이벤트인데 본문이 현재형이면 차단. IT 슬롯은 서버·시스템 '운영' 표현을 제외한다."""
    if not st.get("stale"):
        return {"block": False, "hits": []}
    text = " ".join([str((draft or {}).get("title") or ""), str((draft or {}).get("body_markdown") or "")])
    from . import slots
    phrases = [p for p in PRESENT_TENSE if not (slot and slots.is_it_slot(slot) and p in IT_SAFE_PRESENT)]
    hits = [p for p in phrases if p in text]
    return {"block": bool(hits), "hits": hits[:4], "code": "review_failed",
            "reason": f"stale_present_tense:{','.join(st.get('why', []))}:{'/'.join(hits[:3])}"[:200]}


def leak_gate(draft: dict | None) -> dict:
    """본문·제목·소제목에 내부 작업 문구가 새면 차단."""
    d = draft or {}
    text = " ".join([str(d.get("title") or ""), str(d.get("hook") or ""), str(d.get("body_markdown") or ""),
                     " ".join(map(str, d.get("tags") or []))])
    hits = [p for p in LEAK_PHRASES if p in text]
    return {"block": bool(hits), "hits": hits[:4], "code": "review_failed", "reason": f"internal_phrase_leak:{'/'.join(hits[:3])}"[:200]}


def it_topic_gate(slot: str, keyword: str, draft: dict | None) -> dict:
    """IT 슬롯에 생활 키워드가 새면 차단(키워드·제목)."""
    from . import slots
    if not slots.is_it_slot(slot):
        return {"block": False}
    t = f"{keyword} {(draft or {}).get('title', '')}"
    bad = [b for b in slots.IT_BANNED if b in t]
    return {"block": bool(bad), "code": "review_failed", "reason": f"it_slot_offtopic:{'/'.join(bad[:3])}"[:200]}


# ---- 진화 로그 (logs/process_events.jsonl, domain=blog) ----------------------------------------
FIX_HINTS = {
    "review_failed": "verdict·facts·시점·내부문구 게이트 차단 — 키워드/facts 보강 후 재실행",
    "seo_gate_failed": "소제목·문단 길이 보강",
    "facts_failed": "1차 자료 축 보강(grounding 재시도)",
    "keyword_duplicate": "최근 14일 중복 — 시드 회전/다른 IT 주제",
    "llm_unavailable": "생성 모델 폴백 체인 점검",
    "fact_check_failed": "근거 없는 숫자 제거",
}


def log_process_event(slot: str, entry: dict, day: str, *, file=None) -> bool:
    """성공·실패(reason_code)·fix 이력을 domain=blog 로 기록. 로그 실패는 본 작업을 막지 않는다."""
    try:
        from tools import log_event
        st = entry.get("state", "")
        if st in ("skipped", "outside_window", "not_active", "disabled"):
            return False
        ok = st in ("dry_run", "published", "already_published")
        code = entry.get("error_code") or ("" if ok else st)
        kw = dict(task_id=f"blog_auto:{day}:{slot}", track="blog", domain="blog", stage="publish" if st == "published" else "qa",
                  result="pass" if ok else "fail", reason_code=code, elapsed_s=entry.get("duration_sec") or 0,
                  model=entry.get("gen_provider") or "", artifact=entry.get("report") or "",
                  template=entry.get("template") or "",
                  note=("fix: " + FIX_HINTS[code]) if (not ok and code in FIX_HINTS) else (str(entry.get("error") or "")[:160] if not ok else ""),
                  seed=f"blog:{day}:{slot}:{st}:{entry.get('started_at', '')}:{entry.get('finished_at', '')}")
        if file:
            log_event.append_event(file, **kw)
        else:
            log_event.append_event(**kw)
        return True
    except Exception:
        return False
