"""섹션별 JSON 슬롯 조립: 통짜 프롬프트 대신 6단 소제목을 한 칸씩 받아 코드가 병합한다(Test).

왜: 통짜 한 방 요청은 무료 LLM 이 781자·비교표 누락으로 끊긴다. 칸마다 작은 JSON 을 받아
(글자 하한·금지어 검증 → 실패 칸만 피드백 재시도) 코드가 `## 소제목` 순서·표·태그를 조립하면 구조가 항상 맞는다.
스위치 BLOG_SECTIONED(기본 켜짐, 0 이면 기존 통짜 경로). 조립 실패 시 None → 호출자가 기존 경로로 폴백.
"""
from __future__ import annotations

import json
import math
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor

from . import config

HEADINGS = ["키워드·주제 선정", "자료 수집", "데이터 차트", "비교 장표", "특장점", "장단점"]
# 내부 작업 단계명은 본문에 노출하지 않는다(#8053618984: '## 자료 수집' 유출). 생성 칸 키는 그대로, 출력 소제목만 바꾼다.
DISPLAY = {"키워드·주제 선정": "왜 지금 이 주제일까요", "자료 수집": "확인된 사실부터 볼게요"}
# 칸마다 담당 관점(facts 의 `[관점: 이름]` 덩어리). 칸끼리 같은 근거를 되풀이하지 않게 한다. 관점이 facts 에 없으면 무시된다.
SECTION_PERSPECTIVE = {"자료 수집": "설치·설정", "데이터 차트": "비용·도입", "비교 장표": "비교·대안", "특장점": "설치·설정", "장단점": "장애·주의"}
SECTION_HINT = {
    "키워드·주제 선정": "왜 지금 이 키워드가 나왔는지(불편·손실 훅으로 시작)",
    "자료 수집": "facts 에서 확인한 사실·수치와 출처 성격",
    "데이터 차트": "facts 수치를 읽는 법(숫자는 아라비아숫자+단위, facts 밖 수치 금지)",
    "비교 장표": "표(별도 칸에서 만든다)가 보여주는 차이를 말로 풀기. `차이`·`비교` 낱말 포함",
    "특장점": "독자가 얻는 것 2~3가지",
    "장단점": "단점·주의점도 솔직하게. 마지막 문단에 `다만`·`주의` 중 하나로 아쉬운 점",
}
SAFE_FIXES = (("을 통해", "으로"), ("를 통해", "로"), ("다양한", "여러"), ("측면에서", "면에서"),
              # 내부 작업 단계 이름이 본문에 새는 것(gates.LEAK_PHRASES)도 같은 방식으로 교체. 긴 문구를 먼저
              ("키워드·주제 선정", "주제 고르기"), ("키워드 선정", "주제 고르기"), ("주제 선정", "주제 고르기"),
              ("자료 수집", "자료 확인"), ("수집한 자료", "확인한 자료"), ("수집된 자료", "확인된 자료"),
              # 늘 틀린 맞춤법(실측: "도움이 되요")
              ("되요", "돼요"), ("됬", "됐"), ("몇일", "며칠"))
# shortcut: 을/를 앞 받침 구분 없이 고정 치환(예: 서울을 통해→서울으로), 조사 보정이 필요해지면 확장


def apply_safe_fixes(text: str) -> str:
    for a, b in SAFE_FIXES:
        text = text.replace(a, b)
    return text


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
        t0 = time.monotonic()
        try:
            check.attempt = n      # 몇 번째 시도인지(0부터). JSON 이 깨진 시도는 check 가 안 불려서 check 호출 횟수로는 셀 수 없다
        except AttributeError:
            pass
        r = gen(p, config={"temperature": 0.4, "maxOutputTokens": 2048})
        CALL_SECS.append(round(time.monotonic() - t0, 1))      # 느린 구간 찾기용(호출 1번당 초). run.py 가 요약을 로그에 남긴다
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


def _trim_last_sentence(ps: list[str]) -> bool:
    """가장 긴 문단의 마지막 문장을 덜어낸다(문장이 2개 이상일 때만). 덜어냈으면 True."""
    i = max(range(len(ps)), key=lambda k: len(ps[k]))
    parts = re.split(r"(?<=[.!?])\s+", ps[i].strip())
    if len(parts) < 2:
        return False
    ps[i] = " ".join(parts[:-1])
    return True


CALL_SECS: list = []        # build() 안 gen 호출 1번당 걸린 초(프로세스 동안 누적)
LAST_STATS: dict = {}       # 마지막 build() 의 측정값(드라이런 경고용): dup_before / dup_after


def _grams(t: str) -> set:
    t = re.sub(r"[^가-힣A-Za-z0-9]", "", t)
    return {t[i:i + 3] for i in range(len(t) - 2)}


def dup_sentences(out: list, thr: float = 0.6, min_len: int = 15) -> dict:
    """앞 칸과 거의 같은 문장(글자 3-gram 자카드 ≥ thr)을 칸별로 모은다. out = [(heading, paragraphs)]. -> {heading: [문장…]}"""
    seen: list[set] = []
    dups: dict = {}
    for h, ps in out:
        mine = []
        for p in ps:
            for sent in re.split(r"(?<=[.!?])\s+", p):
                g = _grams(sent)
                if len(sent) < min_len or not g:
                    continue
                if any(len(g & o) / len(g | o) >= thr for o in seen):
                    dups.setdefault(h, []).append(sent)
                mine.append(g)
        seen.extend(mine)
    return dups


def _chars(paras) -> int:
    return sum(len(p) for p in paras)      # checks.CHK-LEN 과 같이 공백 포함


LAST_FAIL = ""      # 마지막 build() 가 None 을 돌려준 사유(드라이런 경고용)


def _fail(msg: str) -> None:
    global LAST_FAIL
    LAST_FAIL = msg


def section_min(total_min: int) -> int:
    """칸별 하한(공백 포함 글자). 소제목·줄바꿈 몫을 빼고도 total_min 을 넘도록 12% 여유."""
    return math.ceil(total_min * 1.2 / len(HEADINGS))


def section_max(total_max: int, smin: int) -> int:
    return max(smin + 40, math.floor(total_max * 0.9 / len(HEADINGS)))


def build(gen, system: str, facts_text: str, keyword: str, *, chars: tuple[int, int] = (1300, 2000), log=None) -> dict | None:
    """-> draft dict(title/hook/body_markdown/table_rows/tags/faq/fact_used/image_plan) | None(폴백)."""
    _fail("")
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
        d["title"], d["hook"] = apply_safe_fixes(t), apply_safe_fixes(str(d.get("hook") or ""))      # 안전하게 바꿀 수 있는 금지어는 재요청 대신 코드가 교체
        for x in faq:
            x["q"], x["a"] = apply_safe_fixes(str(x["q"])), apply_safe_fixes(str(x["a"]))
        t = d["title"]
        txt = " ".join([t, str(d.get("hook") or "")] + [str(x.get("q", "")) + " " + str(x.get("a", "")) for x in faq if isinstance(x, dict)])
        bad = [w for w in BANNED if w in txt]
        if bad:
            return f"제목·훅·FAQ 에 금지어 {bad[0]!r} — `~로`·`~덕분에`·`~줍니다` 같은 구어체로 고친다"
        return None

    meta, err = _ask(gen, base + '글 전체 메타만 JSON 으로: {"title":"질문형 롱테일 제목","hook":"불편·손실 훅 1문장","tags":[5개],'
                     '"faq":[{"q","a"},{"q","a"}],"fact_used":[{"value","basis":"official|calc|assumed","src"}]}', meta_ck, log)
    if not meta:
        _fail(f"meta: {err}")
        return None
    tries, cks, prompts = {}, {}, {}

    def one(h, prior):
        def ck(d, h=h):
            tries[h] = tries.get(h, 0) + 1
            ps = _clean(d.get("paragraphs") or d.get("paragraph") or d.get("body_markdown") or d.get("body") or d.get("text") or d.get("content"))
            d["paragraphs"] = ps
            if len(ps) < 3:
                return f"paragraphs 는 3문단 이상(지금 {len(ps)})"
            n = _chars(ps)
            if n < smin and not (getattr(ck, "attempt", 0) >= RETRY and n >= smin // 2):   # 마지막 시도에서 절반 이상이면 받아들이고 합계로 판정
                return f"이 칸 본문 {n}자 — {smin}자 이상으로 보강"
            if n > smax * 2:        # 터무니없이 긴 칸만 재요청. 나머지 초과는 조립 단계에서 코드가 문장 단위로 덜어낸다
                return f"이 칸 본문 {n}자 — {smax}자 이하로 줄여 핵심만"
            ps = [apply_safe_fixes(p) for p in ps]       # 안전하게 바꿀 수 있는 금지어는 재요청 대신 코드가 교체
            d["paragraphs"] = ps
            bad = [w for w in BANNED if any(w in p for p in ps)]
            return f"금지어 {bad[0]!r} 를 `~로`·`~덕분에`·`~줍니다` 같은 구어체로" if bad else None
        hint = SECTION_HINT[h]
        if h == "키워드·주제 선정" and os.environ.get("BLOG_HOOK_FIRST") == "1":      # 실험: 서론은 궁금해서 읽게 만든다
            hint = ("첫 문장은 facts 에 실제로 나온 구체 숫자·사건 하나, 또는 독자가 바로 궁금해할 질문으로 시작한다(정의·일반론으로 시작 금지, facts 에 없는 숫자는 절대 쓰지 않는다). "
                    "다음 문단에서 이 글이 답해 줄 것을 한 줄로 약속한다")
        persp = SECTION_PERSPECTIVE.get(h)
        cmd_focus = ""
        if h in ("자료 수집", "특장점") and "[관점: 명령어·예제]" in facts_text:
            persp = "명령어·예제"
            cmd_focus = "독자가 그대로 따라 할 명령어·설정 이름은 facts 에 나온 것만 `백틱`으로 한두 개 넣는다(없는 명령어는 지어내지 않는다).\n"
        focus = f"이 칸은 facts 의 `[관점: {persp}]` 덩어리 내용을 중심으로 쓰고 다른 칸과 같은 근거를 되풀이하지 않는다.\n" if persp and f"[관점: {persp}]" in facts_text else ""
        prompt = (base + f"글 제목: {meta['title']}\n지금 쓸 칸: `## {h}` — {hint}.\n" + focus + cmd_focus +
                  f"{smin}~{smax}자(공백 포함), 문단 3개 이상, `~해요` 구어체. 앞 칸 요지: {prior or '(첫 칸)'}\n핵심 키워드 `{keyword}` 는 이 칸에 2회 이하(대명사·동의어로 바꿔 쓴다). facts 에 없는 숫자는 쓰지 않는다.\n"
                  '출력: {"paragraphs":["문단1","문단2","문단3"]} JSON 하나만. 소제목·표·불릿 기호는 넣지 않는다.')
        cks[h], prompts[h] = ck, prompt
        d, err = _ask(gen, prompt, ck, log)
        if not d:
            _fail(f"칸 {h}: {err}")
            if log:
                log(f"sectioned 실패 칸={h}: {err}")
            return None
        return _clean(d["paragraphs"])

    par = int(os.environ.get("BLOG_SECTION_PAR", "3") or 1)      # 칸을 동시에 쓴다(기본 3). 1 이면 예전처럼 차례대로(앞 칸 요지를 넘김)
    if par > 1:
        with ThreadPoolExecutor(par) as ex:
            res = list(ex.map(lambda h: one(h, "다른 칸과 동시에 쓰는 중 — 위 facts 의 이 칸 담당 근거만 다룬다"), HEADINGS))
    else:
        res, prior = [], ""
        for h in HEADINGS:
            r = one(h, prior)
            res.append(r)
            if r is None:
                break
            prior = r[0][:60]
    if len(res) < len(HEADINGS) or any(r is None for r in res):
        return None
    out = list(zip(HEADINGS, res))

    def tbl_ck(d):
        rows = d.get("table_rows")
        ok = isinstance(rows, list) and len(rows) >= 3 and all(isinstance(r, list) and len(r) >= 2 and all(str(c).strip() for c in r) for r in rows)
        return None if ok else "table_rows 는 머리글 포함 3행 이상, 각 행 2칸 이상, 빈 칸 금지(facts 수치만)"
    tbl, err = _ask(gen, base + '`## 비교 장표` 아래 들어갈 비교표만: {"table_rows":[["항목","A","B"],["..","..",".."],["..","..",".."]]} JSON 하나만.', tbl_ck, log)
    if not tbl:
        _fail(f"표: {err}")
        return None
    # 상한 초과는 칸을 다시 쓰게 하지 않고 코드가 덜어낸다: 3문단 초과 칸의 맨 끝 문단부터(칸당 최소 3문단 유지)
    hi, size = int(chars[1]) - 60, lambda: sum(len(h) + 5 + sum(len(p) + 2 for p in ps) for h, ps in out)      # 제목·훅·부가 문구가 붙어 2,000자를 넘지 않게 여유 60자
    def trim_to_hi() -> bool:
        while size() > hi:
            h, ps = max(out, key=lambda x: (len(x[1]), sum(map(len, x[1]))))
            if len(ps) > 3:
                ps.pop()
                continue
            if _trim_last_sentence(ps):
                continue
            if len(ps) > 2:         # 문장이 하나뿐인 문단만 남았으면 맨 끝 문단을 덜어낸다(최소 2문단)
                ps.pop()
                continue
            _fail(f"상한 {hi}자 초과 — 더 덜어낼 문장·문단이 없음(현재 {size()})")
            return False
        return True
    if not trim_to_hi():
        return None
    stats = {"dup_before": sum(len(v) for v in dup_sentences(out).values())}
    if os.environ.get("BLOG_SECTION_DEDUP", "1") != "0":      # 개선안 A(기본 켜짐, 끄려면 0. 실측 반복 문장 4→0 두 번): 앞 칸과 같은 문장이 있는 칸만 한 번 다시 쓰게 한다
        for h, sents in dup_sentences(out).items():
            ps = next(x[1] for x in out if x[0] == h)
            tries[h] = 0
            d2, _e = _ask(gen, prompts[h] + "\n\n[중복] 앞 칸과 같은 문장이 있다. 아래 문장은 쓰지 말고 이 칸에서만 다룰 다른 사실·설명으로 쓴다:\n- "
                          + "\n- ".join(x[:60] for x in sents[:4]), cks[h], log)
            if d2:
                new = _clean(d2["paragraphs"])
                trial = [(hh, new if hh == h else pp) for hh, pp in out]
                if len(dup_sentences(trial).get(h, [])) < len(sents):
                    ps[:] = new
    stats["dup_after"] = sum(len(v) for v in dup_sentences(out).values())
    LAST_STATS.clear()
    LAST_STATS.update(stats)
    for _ in range(2):      # SEO 관문은 HTML 기준으로 세어 더 적게 나온다 → 합계가 하한의 110% 미만이면 가장 짧은 칸을 늘려 쓰게 한다
        if size() >= lo * 1.1:
            break
        h, ps = min(out, key=lambda x: _chars(x[1]))
        tries[h] = 0
        d2, _e = _ask(gen, prompts[h] + f"\n\n[보강] 지금 칸이 짧다. {smin + 40}자 이상, 문단 3개 이상으로 사실을 더 풀어 쓴다.", cks[h], log)
        if d2 and _chars(_clean(d2["paragraphs"])) > _chars(ps):
            ps[:] = _clean(d2["paragraphs"])
    if not trim_to_hi():      # 재작성·보강으로 길어졌을 수 있다
        return None
    if size() < lo:
        _fail(f"칸 합계 {size()}자 — 하한 {lo}자 미달")
        return None
    body = "\n\n".join(f"## {DISPLAY.get(h, h)}\n\n" + "\n\n".join(ps) for h, ps in out)
    return {"title": str(meta["title"]).strip(), "keyword": keyword, "hook": str(meta["hook"]).strip(), "body_markdown": body,
            "table_rows": [[str(c).strip() for c in r] for r in tbl["table_rows"]],
            "tags": [str(t).lstrip("#").strip() for t in meta["tags"]], "faq": meta["faq"],
            "fact_used": meta.get("fact_used") if isinstance(meta.get("fact_used"), list) else [],
            "image_plan": ["cover", "table", "products", "scene", "gif"], "_assembled": "sectioned"}


# ---- 상품/쿠팡 글 6단 전환 스토리 + 경쟁사 비교표 (주열님 #93537·#93546, Test·발행 금지) ----
# 정보성 safe 모드 글은 이 경로를 타지 않는다(외부 링크 0 유지). 아래 함수는 링크를 만들지 않는다.
PRODUCT_STORY = [   # (소제목, 왜 이 단락을 넣나, 칸 지시)
    ("안 사면 불편한 점", "문제·손실: 안 사면 뭐가 불편한지 보여 줘 읽을 이유를 만든다", "안 사면 겪는 불편·손실을 생활 속 사례로(훅으로 시작)"),
    ("고르는 기준", "아무거나 사면 왜 실패하는지 알려 선택 기준을 독자 머릿속에 심는다", "아무거나 사면 실패하는 이유와 확인할 기준 2~3가지(facts 근거)"),
    ("경쟁 제품과 비교", "경쟁사 대비 왜 이 제품이 좋은지 1초 만에 보이게 한다(전환의 핵심)", "표(별도 칸)가 보여주는 차이를 말로 풀기. `비교`·`차이` 낱말 포함. facts 에 없는 경쟁 제품·수치 금지"),
    ("우리 집에 두면", "생활 장면: 내 공간에 두는 모습을 그리게 해 구매 상상을 돕는다", "집·방에 두고 쓰는 장면. facts 밖 스펙 금지"),
    ("솔직한 단점", "단점·주의점을 먼저 말해 광고 티를 빼고 신뢰를 산다", "단점·주의점을 솔직하게. 마지막 문단에 `다만`·`주의` 중 하나 포함"),
    ("결론과 추천 대상", "결론·추천 대상: 누구에게 맞는지 정리해 마지막 행동(설명란·고정댓글 안내)으로 잇는다", "이런 분께 추천/비추천 정리. CTA 는 `설명란·고정댓글` 표현만, 링크·URL 쓰지 않는다"),
]
COMPARE_ROWS = ["가격대", "핵심 스펙", "장점", "단점", "추천 대상"]
COMPARE_IDX = 2


def reason_table_md() -> str:
    """시안 파일에 넣는 `6단 스토리 — 왜 이 단락을 넣나?` 표 1장."""
    rows = ["| 단 | 소제목 | 왜 이 단락을 넣나? |", "|---|---|---|"]
    rows += [f"| {i} | {h} | {why} |" for i, (h, why, _) in enumerate(PRODUCT_STORY, 1)]
    return "\n".join(rows)


def _md_table(rows: list[list[str]]) -> str:
    w = len(rows[0])
    fix = [(r + [""] * w)[:w] for r in rows]
    return "\n".join(["| " + " | ".join(fix[0]) + " |", "|" + "---|" * w] + ["| " + " | ".join(r) + " |" for r in fix[1:]])


def product_preview_md(draft: dict) -> str:
    """시안 미리보기: 이유 표 → 제목·훅 → 본문(비교 단락 뒤에 경쟁사 비교표 삽입). 링크 없음."""
    body = draft["body_markdown"]
    tbl = _md_table(draft["table_rows"])
    mark = f"## {PRODUCT_STORY[COMPARE_IDX + 1][0]}"
    body = body.replace(mark, tbl + "\n\n" + mark, 1) if mark in body else body + "\n\n" + tbl
    return (f"# {draft['title']}\n\n> {draft['hook']}\n\n[시안·Test — 발행 금지]\n\n### 6단 스토리 — 왜 이 단락을 넣나?\n\n"
            f"{reason_table_md()}\n\n---\n\n{body}\n")


def build_product(gen, system: str, facts_text: str, keyword: str, *, chars: tuple[int, int] = (1300, 2000), log=None) -> dict | None:
    """상품/쿠팡 글 6단(문제→기준→경쟁사 비교표→장면→단점→결론). -> build 와 같은 모양 dict | None(폴백)."""
    n = len(PRODUCT_STORY)
    smin = math.ceil(int(chars[0]) * 1.2 / n)
    smax = max(smin + 40, math.floor(int(chars[1]) * 0.9 / n))
    base = (f"{system}\n\n[칸 단위 출력 — 위 시스템의 `출력은 JSON 하나` 형식·전체 글 구성 지시는 이번 요청에서 무시한다. "
            f"문체·금지어·사실 규칙만 따르고, 맨 아래 `출력:` 에 적힌 JSON 모양 하나만 낸다. 링크·URL 은 쓰지 않는다]\n\n"
            f"[facts]\n{facts_text}\n\n오늘 키워드: {keyword}\n")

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
        d["title"], d["hook"] = apply_safe_fixes(t), apply_safe_fixes(str(d.get("hook") or ""))      # 안전하게 바꿀 수 있는 금지어는 재요청 대신 코드가 교체
        for x in faq:
            x["q"], x["a"] = apply_safe_fixes(str(x["q"])), apply_safe_fixes(str(x["a"]))
        t = d["title"]
        txt = " ".join([t, str(d.get("hook") or "")] + [str(x.get("q", "")) + " " + str(x.get("a", "")) for x in faq if isinstance(x, dict)])
        bad = [w for w in BANNED if w in txt]
        if bad:
            return f"제목·훅·FAQ 에 금지어 {bad[0]!r} — `~로`·`~덕분에`·`~줍니다` 같은 구어체로 고친다"
        return None

    meta, err = _ask(gen, base + '글 전체 메타만 JSON 으로: {"title":"질문형 롱테일 제목","hook":"불편·손실 훅 1문장","tags":[5개],'
                     '"faq":[{"q","a"},{"q","a"}],"fact_used":[{"value","basis":"official|calc|assumed","src"}]}', meta_ck, log)
    if not meta:
        return None
    out, prior = [], ""
    for h, _why, hint in PRODUCT_STORY:
        def ck(d, h=h):
            ps = _clean(d.get("paragraphs") or d.get("paragraph") or d.get("body_markdown") or d.get("body") or d.get("text") or d.get("content"))
            d["paragraphs"] = ps
            if len(ps) < 3:
                return f"paragraphs 는 3문단 이상(지금 {len(ps)})"
            c = _chars(ps)
            if c < smin:
                return f"이 칸 본문 {c}자 — {smin}자 이상으로 보강"
            if re.search(r"https?://|www\.", " ".join(ps)):
                return "링크·URL 금지"
            bad = [w for w in BANNED if any(w in p for p in ps)]
            return f"금지어 {bad[0]!r} 를 `~로`·`~덕분에`·`~줍니다` 같은 구어체로" if bad else None
        prompt = (base + f"글 제목: {meta['title']}\n지금 쓸 칸: `## {h}` — {hint}.\n"
                  f"{smin}~{smax}자(공백 포함), 문단 3개 이상, `~해요` 구어체. 앞 칸 요지: {prior or '(첫 칸)'}\n핵심 키워드 `{keyword}` 는 이 칸에 2회 이하. facts 에 없는 숫자·스펙은 쓰지 않는다.\n"
                  '출력: {"paragraphs":["문단1","문단2","문단3"]} JSON 하나만. 소제목·표·불릿 기호는 넣지 않는다.')
        d, err = _ask(gen, prompt, ck, log)
        if not d:
            if log:
                log(f"sectioned(product) 실패 칸={h}: {err}")
            return None
        ps = _clean(d["paragraphs"])
        out.append((h, ps))
        prior = ps[0][:60]

    def tbl_ck(d):
        rows = d.get("table_rows")
        if d.get("competitors_in_facts") is not True:
            return "facts 에서 확인된 동급 경쟁 제품 1~2종이 없으면 만들지 않는다(competitors_in_facts=false → 비교표 불가). 확인된 경우만 true"
        if not (isinstance(rows, list) and all(isinstance(r, list) for r in rows) and len(rows) >= len(COMPARE_ROWS) + 1):
            return f"table_rows 는 머리글 + {'·'.join(COMPARE_ROWS)} 행"
        if not all(3 <= len(r) <= 4 and all(str(c).strip() for r in rows for c in r) for r in rows):
            return "머리글 `항목|추천 제품|경쟁 제품A(|경쟁 제품B)` 3~4칸, 빈 칸 금지(모르는 값은 `확인 필요`)"
        labels = [str(r[0]) for r in rows[1:]]
        miss = [x for x in COMPARE_ROWS if not any(x in l for l in labels)]
        return f"행 항목 누락: {miss[0]}" if miss else None
    tbl, err = _ask(gen, base + '`## 경쟁 제품과 비교` 아래 들어갈 경쟁사 비교표만. 실제 facts 에서 확인된 동급 경쟁 제품 1~2종 vs 추천 제품. 미확인 수치 창작 금지(모르면 `확인 필요`). '
                    '{"competitors_in_facts":true,"table_rows":[["항목","추천 제품명","경쟁 제품A"],["가격대","..",".."],["핵심 스펙","..",".."],["장점","..",".."],["단점","..",".."],["추천 대상","..",".."]]} JSON 하나만.', tbl_ck, log)
    if not tbl:
        return None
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
            "image_plan": ["cover", "table", "products", "scene", "gif"], "_assembled": "sectioned_product"}
