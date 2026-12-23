"""섹션별 JSON 슬롯 조립: 통짜 프롬프트 대신 6단 소제목을 한 칸씩 받아 코드가 병합한다(Test).

왜: 통짜 한 방 요청은 무료 LLM 이 781자·비교표 누락으로 끊긴다. 칸마다 작은 JSON 을 받아
(글자 하한·금지어 검증 → 실패 칸만 피드백 재시도) 코드가 `## 소제목` 순서·표·태그를 조립하면 구조가 항상 맞는다.
스위치 BLOG_SECTIONED(기본 켜짐, 0 이면 기존 통짜 경로). 조립 실패 시 None → 호출자가 기존 경로로 폴백.
"""
from __future__ import annotations

import json
import math
import re

from . import config

HEADINGS = ["키워드·주제 선정", "자료 수집", "데이터 차트", "비교 장표", "특장점", "장단점"]
SECTION_HINT = {
    "키워드·주제 선정": "왜 지금 이 키워드가 나왔는지(불편·손실 훅으로 시작)",
    "자료 수집": "facts 에서 확인한 사실·수치와 출처 성격",
    "데이터 차트": "facts 수치를 읽는 법(숫자는 아라비아숫자+단위, facts 밖 수치 금지)",
    "비교 장표": "표(별도 칸에서 만든다)가 보여주는 차이를 말로 풀기. `차이`·`비교` 낱말 포함",
    "특장점": "독자가 얻는 것 2~3가지",
    "장단점": "단점·주의점도 솔직하게. 마지막 문단에 `다만`·`주의` 중 하나로 아쉬운 점",
}
BANNED = ["을 통해", "를 통해", "측면에서", "제공합니다", "할 수 있습니다", "다양한", "결론적으로", "완벽한", "무조건", "뿐만 아니라", "반드시 오른"]
FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.M)
RETRY = 2


def enabled() -> bool:
    return config.get_env("BLOG_SECTIONED", "1") != "0"


def _obj(text) -> dict | None:
    t = FENCE.sub("", str(text or "").strip())
    for cand in (t, t[t.find("{"): t.rfind("}") + 1] if "{" in t else ""):
        try:
            d = json.loads(cand)
            if isinstance(d, dict):
                return d
        except ValueError:
            continue
    return None


def _ask(gen, prompt: str, check, log=None):
    """gen → JSON → check(obj)=오류문자열|None. 실패 사유만 붙여 RETRY 회 재요청. -> (obj|None, last_err)"""
    err, p = "", prompt
    for n in range(RETRY + 1):
        r = gen(p, config={"temperature": 0.4, "maxOutputTokens": 2048})
        d = _obj(r.get("text") if isinstance(r, dict) else r)
        err = "JSON 하나만 출력(코드펜스·설명 금지)" if d is None else (check(d) or "")
        if not err:
            return d, ""
        if log:
            log(f"sectioned retry{n + 1}: {err}")
        p = prompt + f"\n\n[직전 응답 반려 사유 — 이것만 고쳐 다시 JSON 하나로]\n- {err}"
    return None, err


def _clean(paras) -> list[str]:
    if isinstance(paras, str):          # 모델이 문자열 하나로 줄 때: 빈 줄/줄바꿈 단위로 쪼갠다
        paras = [x for x in re.split(r"\n+", paras) if x.strip()]
    return [re.sub(r"\s+", " ", str(p)).strip() for p in (paras if isinstance(paras, list) else []) if str(p).strip()]


def _chars(paras) -> int:
    return sum(len(p) for p in paras)      # checks.CHK-LEN 과 같이 공백 포함


def section_min(total_min: int) -> int:
    """칸별 하한(공백 포함 글자). 소제목·줄바꿈 몫을 빼고도 total_min 을 넘도록 12% 여유."""
    return math.ceil(total_min * 1.12 / len(HEADINGS))


def section_max(total_max: int, smin: int) -> int:
    return max(smin + 40, math.floor(total_max * 0.9 / len(HEADINGS)))


def build(gen, system: str, facts_text: str, keyword: str, *, chars: tuple[int, int] = (1300, 2000), log=None) -> dict | None:
    """-> draft dict(title/hook/body_markdown/table_rows/tags/faq/fact_used/image_plan) | None(폴백)."""
    lo = int(chars[0])
    smin = section_min(lo)
    smax = section_max(int(chars[1]), smin)
    base = (f"{system}\n\n[칸 단위 출력 — 위 시스템의 `출력은 JSON 하나` 형식·전체 글 구성 지시는 이번 요청에서 무시한다. "
            f"문체·금지어·사실 규칙만 따르고, 맨 아래 `출력:` 에 적힌 JSON 모양 하나만 낸다]\n\n[facts]\n{facts_text}\n\n오늘 키워드: {keyword}\n")

    def meta_ck(d):
        t, tags, faq = str(d.get("title") or ""), d.get("tags"), d.get("faq")
        if not t.strip() or len(t) > 100:
            return "title 은 1~100자"
        if not (isinstance(tags, list) and len(tags) == 5):
            return "tags 는 정확히 5개"
        if not (isinstance(faq, list) and len(faq) == 2 and all(isinstance(x, dict) and x.get("q") and x.get("a") for x in faq)):
            return "faq 는 {q,a} 정확히 2개(답에 새 숫자 금지)"
        if not str(d.get("hook") or "").strip():
            return "hook 1문장 필요"
        return None

    meta, err = _ask(gen, base + '글 전체 메타만 JSON 으로: {"title":"질문형 롱테일 제목","hook":"불편·손실 훅 1문장","tags":[5개],'
                     '"faq":[{"q","a"},{"q","a"}],"fact_used":[{"value","basis":"official|calc|assumed","src"}]}', meta_ck, log)
    if not meta:
        return None
    out, prior = [], ""
    for h in HEADINGS:
        def ck(d, h=h):
            ps = _clean(d.get("paragraphs") or d.get("paragraph") or d.get("body_markdown") or d.get("body") or d.get("text") or d.get("content"))
            d["paragraphs"] = ps
            if len(ps) < 3:
                return f"paragraphs 는 3문단 이상(지금 {len(ps)})"
            n = _chars(ps)
            if n < smin:
                return f"이 칸 본문 {n}자 — {smin}자 이상으로 보강"
            bad = [w for w in BANNED if any(w in p for p in ps)]
            return f"금지어 {bad[0]!r} 를 `~로`·`~덕분에`·`~줍니다` 같은 구어체로" if bad else None
        prompt = (base + f"글 제목: {meta['title']}\n지금 쓸 칸: `## {h}` — {SECTION_HINT[h]}.\n"
                  f"{smin}~{smax}자(공백 포함), 문단 3개 이상, `~해요` 구어체. 앞 칸 요지: {prior or '(첫 칸)'}\n핵심 키워드 `{keyword}` 는 이 칸에 2회 이하(대명사·동의어로 바꿔 쓴다). facts 에 없는 숫자는 쓰지 않는다.\n"
                  '출력: {"paragraphs":["문단1","문단2","문단3"]} JSON 하나만. 소제목·표·불릿 기호는 넣지 않는다.')
        d, err = _ask(gen, prompt, ck, log)
        if not d:
            if log:
                log(f"sectioned 실패 칸={h}: {err}")
            return None
        ps = _clean(d["paragraphs"])
        out.append((h, ps))
        prior = ps[0][:60]

    def tbl_ck(d):
        rows = d.get("table_rows")
        ok = isinstance(rows, list) and len(rows) >= 3 and all(isinstance(r, list) and len(r) >= 2 and all(str(c).strip() for c in r) for r in rows)
        return None if ok else "table_rows 는 머리글 포함 3행 이상, 각 행 2칸 이상, 빈 칸 금지(facts 수치만)"
    tbl, err = _ask(gen, base + '`## 비교 장표` 아래 들어갈 비교표만: {"table_rows":[["항목","A","B"],["..","..",".."],["..","..",".."]]} JSON 하나만.', tbl_ck, log)
    if not tbl:
        return None
    # 상한 초과는 칸을 다시 쓰게 하지 않고 코드가 덜어낸다: 3문단 초과 칸의 맨 끝 문단부터(칸당 최소 3문단 유지)
    hi, size = int(chars[1]), lambda: sum(len(h) + 5 + sum(len(p) + 2 for p in ps) for h, ps in out)
    while size() > hi:
        h, ps = max(out, key=lambda x: (len(x[1]), sum(map(len, x[1]))))
        if len(ps) <= 3:
            return None
        ps.pop()
    body = "\n\n".join(f"## {h}\n\n" + "\n\n".join(ps) for h, ps in out)
    return {"title": str(meta["title"]).strip(), "keyword": keyword, "hook": str(meta["hook"]).strip(), "body_markdown": body,
            "table_rows": [[str(c).strip() for c in r] for r in tbl["table_rows"]],
            "tags": [str(t).lstrip("#").strip() for t in meta["tags"]], "faq": meta["faq"],
            "fact_used": meta.get("fact_used") if isinstance(meta.get("fact_used"), list) else [],
            "image_plan": ["cover", "table", "products", "scene", "gif"], "_assembled": "sectioned"}
