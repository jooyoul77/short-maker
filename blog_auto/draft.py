"""초안: 제미나이 작성 → 로컬 LLM 검수 → 위반만 붙여 1회 수정 → 결정론 검사."""
from __future__ import annotations

import json
import os
import time
import re

from . import checks, config, feedback, inventory, local_review, sectioned

GEN_CONFIG = {"temperature": 0.4, "maxOutputTokens": 4096}
RETRY_MAX_TOKENS = 8192  # 잘림(MAX_TOKENS) 감지 시 1회 재시도 예산
LAST_GEN_PROVIDER = ""  # 마지막으로 응답한 LLM 제공자(#330)
LAST_GEN_ERROR = ""  # 마지막 생성 실패 사유(리포트 error 필드용, #321). 제미나이 모듈이 키를 이미 가려서 준다.
FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.M)


def parse_json(text: str | None) -> dict | None:
    if not text:
        return None
    t = FENCE.sub("", text.strip())
    for cand in (t, t[t.find("{"): t.rfind("}") + 1] if "{" in t else ""):
        try:
            d = json.loads(cand)
            if isinstance(d, dict) and d.get("body_markdown"):
                d["tags"] = [str(x).lstrip("#").strip() for x in d.get("tags", []) if str(x).strip()]
                return d
        except ValueError:
            continue
    return None


def system_prompt(slot: str, asg: dict, fb: dict) -> str:
    kind = asg["kind"]
    slot_txt = (config.PROMPT_DIR / f"slot_{kind}.md").read_text(encoding="utf-8")
    slot_txt = slot_txt.replace("[theme]", str(asg.get("theme", ""))).replace("[vol]", str(asg.get("vol", "")))
    base = (config.PROMPT_DIR / "base_tone.md").read_text(encoding="utf-8")
    return f"{base}\n\n{slot_txt}\n\n# 피드백 룰(전부 지킨다)\n{feedback.prompt_text(fb, slot)}"


def facts_text(facts: dict) -> str:
    keep = {k: facts.get(k) for k in ("keyword", "day", "summary", "products", "extra_numbers", "fx", "spec_text",
                                      "install_ref", "ref") if facts.get(k)}
    # #399: 상위 글은 제목·소제목 구조만 넘긴다(문장 복사 금지·토큰 절약).
    ref = keep.get("ref")
    if isinstance(ref, dict):
        keep["ref"] = {"keyword": ref.get("keyword"), "top_chars": ref.get("top_chars"),
                       "titles": (ref.get("titles") or [])[:3],
                       "posts": [{"title": p.get("title"), "blog": p.get("blog"), "outline": (p.get("outline") or [])[:8]}
                                 for p in (ref.get("posts") or [])[:3]]}
    return json.dumps(keep, ensure_ascii=False)[:6000]


def _gen(gen, prompt: str) -> dict | None:
    global LAST_GEN_ERROR, LAST_GEN_PROVIDER
    r = gen(prompt, config=GEN_CONFIG)
    if isinstance(r, dict) and "MAX_TOKENS" in str(r.get("error") or "") and GEN_CONFIG["maxOutputTokens"] < RETRY_MAX_TOKENS:
        r = gen(prompt, config={**GEN_CONFIG, "maxOutputTokens": RETRY_MAX_TOKENS})   # 잘림 → 예산 확대 1회
    if isinstance(r, dict) and r.get("provider"):
        LAST_GEN_PROVIDER = str(r["provider"])
    d = parse_json(r.get("text")) if isinstance(r, dict) else None
    if d is None:
        err = str(r.get("error") or "") if isinstance(r, dict) else ""
        LAST_GEN_ERROR = (err or "응답을 JSON 으로 읽지 못함")[:300]
    return d


# #399/#398b: 결정론 검사가 이미 담당하는 항목 — 로컬 LLM 이 같은 규칙을 되뇌어도 차단하지 않는다.
DETERMINISTIC_CHECKS = set(feedback.CHECKS) - {"free_text"}


def _norm_ws(s) -> str:
    return re.sub(r"\s+", " ", str(s or "")).strip()


def quote_in_draft(quote, draft: dict | None) -> bool:
    """로컬 검수가 든 인용이 원고 안에 실제로 있는지(정규화 부분일치). 없으면 그 지적은 근거가 없다."""
    q = _norm_ws(quote)
    if len(q) < 2 or not isinstance(draft, dict):
        return False
    hay = _norm_ws(" ".join([
        str(draft.get("title") or ""), str(draft.get("hook") or ""), str(draft.get("body_markdown") or ""),
        " ".join(map(str, draft.get("tags") or [])),
        " ".join(" ".join(map(str, r)) for r in (draft.get("table_rows") or [])),
    ]))
    return q in hay


def local_violations(rv: dict | None, fb: dict, slot: str, draft: dict | None = None) -> tuple[list[dict], list[dict]]:
    """-> (block, warn).

    차단은 **결정론이 못 보는 항목(free_text)이면서 원고에서 인용이 실제로 확인될 때만**.
    길이·표·태그·제목·금지어·수치 같은 결정론 항목의 지적은 경고로만 남긴다(#398b).
    """
    if not rv:
        return [], []
    rules = {r["id"]: r for r in feedback.for_slot(fb, slot)}
    block, warn = [], []
    for v in rv.get("violations", []):
        rid = str(v.get("rule_id") or "")
        rule = rules.get(rid) or {}
        is_block = (rule.get("severity") == "block" and not rid.startswith("M-")
                    and rule.get("check") not in DETERMINISTIC_CHECKS
                    and quote_in_draft(v.get("quote"), draft))
        (block if is_block else warn).append(v)
    return block, warn


def block_summary(block, local_block, limit: int = 200) -> str:
    """review_failed/fact_check_failed 차단 사유 1줄 요약(결정론 block + 로컬 LLM block)."""
    items = []
    for v in block or []:
        msg = " ".join(str(v.get("msg") or "").split())
        if msg:
            items.append(msg)
    for v in local_block or []:
        rid = str(v.get("rule_id") or "").strip()
        quote = " ".join(str(v.get("quote") or "").split())
        fix = " ".join(str(v.get("fix") or "").split())
        if quote:
            item = f"{rid} '{quote[:24]}'" + (f" → {fix[:40]}" if fix else "")
        elif fix:
            item = f"{rid} {fix[:40]}"
        elif rid:
            item = rid
        else:
            continue
        items.append(item.strip())
    return "; ".join(dict.fromkeys(x for x in items if x))[:limit]


def muse_warnings(rv: dict | None) -> list[str]:
    """LLM 의 muse 판정은 경고 전용(차단은 checks 의 결정론 검사)."""
    m = (rv or {}).get("muse")
    if not isinstance(m, dict):
        return []
    out = []
    if m.get("title_topic") == "mismatch":
        out.append("local_muse:title_topic_mismatch")
    if m.get("number_link_original") == "issue":
        out.append("local_muse:number_link_issue")
    if isinstance(m.get("cta_count"), int) and m["cta_count"] > 1:
        out.append(f"local_muse:cta_count={m['cta_count']}")
    return out


PARITY_LINE = ("[동일기준 출력 강제] 슬롯의 다른 골격 지시보다 이 규칙이 우선한다. body_markdown 에 아래 `##` 제목 6개를 이 순서·이 낱말 그대로 모두 쓴다: "
               "`## 키워드·주제 선정` `## 자료 수집` `## 데이터 차트` `## 비교 장표` `## 특장점` `## 장단점`. "
               "`## 비교 장표` 아래에는 마크다운 비교표(`|---|---|` 구분줄 포함, 3행 이상)를 반드시 넣고, 한 단계라도 빠지면 반려된다. "
               "6단 구조여도 본문 분량(허용 글자수 하한)을 반드시 채운다: 각 `##` 단락마다 3문장 이상, 수치·사례·1인칭 경험을 넣어 하한을 넘긴다. "
               "번역투 `~을 통해`·`~를 통해`·`~측면에서`·`~제공합니다` 는 쓰지 말고 `~로`·`~덕분에`·`~줍니다` 같은 구어체로 쓴다. "
               "fact_used 는 [{\"value\",\"basis\":\"official|calc|assumed\",\"src\"}] 로 채우고 official 은 src 필수.")


def parity_on() -> bool:
    return config.get_env("BLOG_PARITY", "0") == "1"


SAFE_LINE = "[안전모드] 링크·URL·구매 유도·가격 비교·대가성 문구를 넣지 않는다. 정보·사용법·주의점만 쓴다."


REPAIR_HINTS = {
    "CHK-TABLE": "표(table_rows)를 facts 수치로 2행 이상 채운다",
    "CHK-TAG": "tags 를 정확히 5개로 맞춘다",
}
STRUCTURAL = {"CHK-LEN", "CHK-TABLE", "CHK-TAG"}


def _len_range(ck: dict, slot: str = "", fb: dict | None = None) -> tuple[int, int]:
    for v in ck.get("block", []):
        m = re.search(r"허용 (\d+)~(\d+)", str(v.get("msg", "")))
        if v.get("rule_id") == "CHK-LEN" and m:
            return int(m.group(1)), int(m.group(2))
    if slot and fb:
        try:
            r = feedback.chars_range(fb, slot)
        except Exception:
            r = None
        if r:
            return int(r[0]), int(r[1])
    return 400, 600


def _repair_once(gen, system: str, draft: dict, ck: dict, facts: dict, safe: bool, slot: str = "", fb: dict | None = None) -> dict | None:
    lo, hi = _len_range(ck, slot, fb)
    rp = (config.PROMPT_DIR / "repair.md").read_text(encoding="utf-8").replace("{min}", f"{lo:,}").replace("{max}", f"{hi:,}")
    hints = [REPAIR_HINTS[v["rule_id"]] for v in ck.get("block", []) if v.get("rule_id") in REPAIR_HINTS]
    if any(v.get("rule_id") == "CHK-LEN" for v in ck.get("block", [])):
        hints.append(f"본문을 {lo:,}~{hi:,}자로 보강한다")
    if hints:
        rp += "\n- " + "\n- ".join(dict.fromkeys(hints))
    rp += "\n\n[facts]\n" + facts_text(facts) + "\n\n[원고]\n" + json.dumps(draft, ensure_ascii=False)
    return _gen(gen, system + "\n\n" + rp + (("\n" + SAFE_LINE) if safe else "") + (("\n" + PARITY_LINE) if parity_on() and facts.get("axes") is not None else ""))


_SAFE_FIXES = sectioned.SAFE_FIXES      # 단일 출처(sectioned 칸 검사와 공유)


def autofix_banned(d: dict) -> dict:
    """수정 모델이 되살린 안전한 금지어 4개(을 통해·를 통해·다양한·측면에서)를 검사 전에 기계적으로 교체한다."""
    # shortcut: 을/를 앞 받침 구분 없이 고정 치환(예: 서울을 통해→서울으로), 조사 보정이 필요해지면 확장
    def fix(v):
        if not isinstance(v, str):
            return v
        for a, b in _SAFE_FIXES:
            v = v.replace(a, b)
        return v
    for k in ("title", "hook", "body_markdown"):
        if k in d:
            d[k] = fix(d[k])
    if isinstance(d.get("faq"), list):
        for it in d["faq"]:
            if isinstance(it, dict):
                for k in ("q", "a"):
                    if k in it:
                        it[k] = fix(it[k])
    return d


def revise_accepted(old: dict, new: dict, lo: int | None = None) -> bool:
    """새로운 본문의 길이가 기존 본문의 85% 이상인지 확인하여 수락 여부를 결정한다."""
    new_body = new.get("body_markdown")
    if not isinstance(new_body, str):
        return False

    old_body = old.get("body_markdown")
    if not isinstance(old_body, str) or len(old_body) == 0:
        return True

    if lo is not None and len(old_body) >= lo and len(new_body) < lo:
        return False

    return len(new_body) >= 0.85 * len(old_body)


def _repairable(ck: dict, lblock: list, rv: dict | None) -> bool:
    """CHK-LEN 하나뿐이거나, 차단 0 + 뮤즈 제목 불일치일 때만."""
    blk = ck.get("block", [])
    if lblock:
        return False
    if blk and {v.get("rule_id") for v in blk} <= STRUCTURAL:
        return True
    return not blk and isinstance((rv or {}).get("muse"), dict) and rv["muse"].get("title_topic") == "mismatch"


def make_draft(*args, **kwargs) -> dict:
    """_make_draft 결과에 gen_provider(어느 제공자가 생성했는지, #330)를 더한다."""
    global LAST_GEN_PROVIDER
    LAST_GEN_PROVIDER = ""
    res = _make_draft(*args, **kwargs)
    res["gen_provider"] = LAST_GEN_PROVIDER
    if os.environ.get("BLOG_POLISH") == "1" and res.get("status") == "ok" and res.get("draft") and len(args) >= 3 and kwargs.get("gen"):
        from . import polish        # 개선안 C(기본 꺼짐): 통과한 초안을 한 번 더 다듬는다. 거절되면 원본 유지
        res["draft"], why = polish.polish(kwargs["gen"], res["draft"], facts_text(args[2]))
        res["warnings"] = list(res.get("warnings") or []) + [f"polish:{why}"]
    if os.environ.get("BLOG_VERIFY") == "1" and res.get("status") == "ok" and res.get("draft") and len(args) >= 3 and kwargs.get("gen"):
        from . import verify        # 개선안 D(기본 꺼짐): 근거 밖 숫자 문장만 고친다. 고칠 게 없으면 LLM 호출 0
        res["draft"], why = verify.verify(kwargs["gen"], res["draft"], facts_text(args[2]))
        res["warnings"] = list(res.get("warnings") or []) + [f"verify:{why}"]
    return res


def _make_draft(slot: str, asg: dict, facts: dict, fb: dict, *, gen, review=local_review.review, safe: bool = False,
               keyword: str = "") -> dict:
    """-> {"draft","status": ok|review_failed|fact_check_failed|llm_unavailable,"checks","review","warnings","revisions"}"""
    global LAST_GEN_ERROR, LAST_REVIEW_SEC
    LAST_GEN_ERROR = ""
    LAST_REVIEW_SEC = 0.0
    _review = review

    def review(*a, **k):        # 느린 구간 찾기용: 로컬 검수에 쓴 시간 합계
        global LAST_REVIEW_SEC
        t0 = time.monotonic()
        try:
            return _review(*a, **k)
        finally:
            LAST_REVIEW_SEC += time.monotonic() - t0
    system = system_prompt(slot, asg, fb)
    prompt = f"{system}\n\n[facts]\n{facts_text(facts)}\n\n오늘 키워드: {facts.get('keyword')}\n위 규칙대로 JSON 하나만 출력하라."
    if safe:
        prompt += "\n" + SAFE_LINE
    if parity_on() and asg.get("kind") in ("info", "econ"):
        prompt += "\n" + PARITY_LINE
    warnings = list(facts.get("warnings", []))
    draft = None
    if sectioned.enabled() and asg.get("kind") in ("info", "econ") and not asg.get("revenue"):
        try:   # 섹션 슬롯 조립(통짜 781자·표 누락 근본 수리). 실패하면 None → 기존 통짜 경로. 안전모드도 같은 조립기를 쓰되 안전 규칙 한 줄을 붙인다
            draft = sectioned.build(gen, system + ("\n" + SAFE_LINE if safe else ""), facts_text(facts), str(facts.get("keyword") or keyword),
                                    chars=tuple(asg.get("chars") or (1300, 2000)))
        except Exception as e:       # 조립기 오류가 발행 파이프라인을 막지 않는다
            warnings.append(f"sectioned_error:{type(e).__name__}")
    if (not draft and not safe and asg.get("revenue") and config.get_env("BLOG_SECTIONED_PRODUCT", "0") == "1"):
        try:   # 상품/쿠팡 6단 전환 스토리 + 경쟁사 비교표(Test, 기본 꺼짐)
            draft = sectioned.build_product(gen, system, facts_text(facts), str(facts.get("keyword") or keyword),
                                            chars=tuple(asg.get("chars") or (1300, 2000)))
        except Exception as e:
            warnings.append(f"sectioned_product_error:{type(e).__name__}")
    if draft and draft.get("_assembled") == "sectioned" and sectioned.LAST_STATS:
        warnings.append(f"section_dup:{sectioned.LAST_STATS.get('dup_before')}->{sectioned.LAST_STATS.get('dup_after')}")   # 칸 간 반복 문장 수(개선안 A 측정)
    if not draft:
        if sectioned.enabled() and sectioned.LAST_FAIL:
            warnings.append(f"sectioned_none:{sectioned.LAST_FAIL[:140]}")   # 조용한 통짜 폴백 원인 기록
        draft = _gen(gen, prompt)
    if not draft:
        return {"draft": None, "status": "llm_unavailable", "checks": None, "review": None, "warnings": warnings, "revisions": 0,
                "error": LAST_GEN_ERROR}
    rules_text = feedback.prompt_text(fb, slot)
    revisions = 0
    subids = 0
    repaired = False
    for rnd in (1, 2):
        draft = autofix_banned(draft)                            # 수정 모델이 되살린 안전한 금지어를 검사 전에 교체
        subids += inventory.stamp_subids_in_draft(draft, slot)   # 글자수 검사가 붙인 뒤 길이를 본다(#283)
        ck = checks.run_checks(draft, slot, fb, facts, asg=asg, safe=safe, keyword=keyword)
        rv = review(draft, rules_text, slot)
        if rv is None and "local_review_unavailable" not in warnings:
            warnings.append("local_review_unavailable")
        lblock, lwarn = local_violations(rv, fb, slot, draft)
        for w in muse_warnings(rv):
            if w not in warnings:
                warnings.append(w)
        needs = bool(ck["block"] or lblock)
        if not needs and not repaired and _repairable(ck, lblock, rv):   # 제목 불일치(경고)도 1회 보강 시도
            repaired = True
            nd = _repair_once(gen, system, draft, ck, facts, safe, slot=slot, fb=fb)
            revisions += 1
            if nd:
                ck2 = checks.run_checks(nd, slot, fb, facts, asg=asg, safe=safe, keyword=keyword)
                if not ck2["block"]:
                    draft, ck = nd, ck2
                    rv = review(draft, rules_text, slot)
                    subids += inventory.stamp_subids_in_draft(draft, slot)
        if not needs:
            return {"draft": draft, "status": "ok", "checks": ck, "review": rv, "warnings": warnings, "revisions": revisions, "subid_added": subids}
        if rnd == 2:
            if _repairable(ck, lblock, rv):   # #295: 길이·제목 위반만 남았으면 1회만 더 보강
                nd = _repair_once(gen, system, draft, ck, facts, safe, slot=slot, fb=fb)
                revisions += 1
                if nd:
                    draft = nd
                    subids += inventory.stamp_subids_in_draft(draft, slot)
                    ck = checks.run_checks(draft, slot, fb, facts, asg=asg, safe=safe, keyword=keyword)
                    rv = review(draft, rules_text, slot)
                    lblock, lwarn = local_violations(rv, fb, slot, draft)
                    if not (ck["block"] or lblock):
                        return {"draft": draft, "status": "ok", "checks": ck, "review": rv, "warnings": warnings,
                                "revisions": revisions, "subid_added": subids}
            only_num = ck["block"] and all(v["check"] == "number_grounding" for v in ck["block"]) and not lblock
            return {"draft": draft, "status": "fact_check_failed" if only_num else "review_failed", "checks": ck,
                    "review": rv, "warnings": warnings, "revisions": revisions, "subid_added": subids,
                    "local_block": lblock, "block_summary": block_summary(ck.get("block"), lblock)}
        lines = [f"- {v['rule_id']} {v['msg']}" + (f" → {v['fix']}" if v.get("fix") else "") for v in ck["block"]] + \
                [f"- {v.get('rule_id')} '{v.get('quote','')}' → {v.get('fix','')}" for v in lblock]
        warnings.append(f"revise_r{rnd}:{str(block_summary(ck.get('block'), lblock))[:140]}")   # 진단: 수정 단계로 넘긴 위반
        rp = ((config.PROMPT_DIR / "revise.md").read_text(encoding="utf-8") + "\n[위반]\n" + "\n".join(lines)
              + f"\n\n[facts]\n{facts_text(facts)}\n\n[원고]\n{json.dumps(draft, ensure_ascii=False)}")
        revised = _gen(gen, system + "\n\n" + rp + (("\n" + SAFE_LINE) if safe else ""))
        revisions += 1
        if revised and revise_accepted(draft, revised, lo=_len_range(ck, slot, fb)[0]):     # 수정본이 크게 줄었으면 갈아끼우지 않는다
            draft = revised
        elif revised:
            warnings.append("revise_shrunk_kept_original")
    return {"draft": draft, "status": "review_failed", "checks": None, "review": None, "warnings": warnings, "revisions": revisions, "local_block": [], "block_summary": ""}
