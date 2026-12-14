"""출처 숫자 화이트리스트 잠금 (작업 지시서 #111).

대본·화면 자막·차트의 핵심 통계·금액·퍼센트가 research_facts.json(출처·기준일 포함)에 없으면 렌더 전에 막는다.

research_facts.json
  {"episode": "...", "facts": [{"text": "현대차 상반기 영업이익률 7.8% → 5.6%", "source": "각사 실적", "as_of": "2026-12"}]}
text 안의 숫자가 허용 목록이 된다. source·as_of 가 비어 있는 항목의 숫자는 인정하지 않는다.
비교는 값 기준이다: '64만 9,000' = '64.9만' = 649000. % 는 % 근거, 통화는 같은 통화(또는 단위 없는) 근거가 있어야 한다.
핵심 숫자가 하나라도 있는데 근거 파일이 없으면 불합격이다.
검사 대상이 아닌 것: 날짜·시각·순서(년·월·일·시·막·장…), 단위 없는 100 미만 정수, 영문에 붙은 숫자(S&P500·42dot).

CLI: python -m ai_gateway.fact_check script.json|주문서.json research_facts.json
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

_SCALE = {"천": 10 ** 3, "만": 10 ** 4, "억": 10 ** 8, "조": 10 ** 12}
_PART = r"\d[\d,]*(?:\.\d+)?(?:\s*[천만억조]+)?"
_RUN = re.compile(rf"{_PART}(?:(?<=[만억조])\s*{_PART})*")
_UNIT = re.compile(r"\s*(%p|%포인트|%|퍼센트포인트|퍼센트|프로|bp|달러|유로|원|엔(?!진)|대|명|배|위|건|곳|포인트|인치|년|월|일|시|분기|분|초|막|장|차|호|부|편|단계|가지|줄|번째|번|개월|세|살)?")
_CLASS = {"%": "%", "%p": "%", "%포인트": "%", "퍼센트": "%", "퍼센트포인트": "%", "프로": "%",
          "원": "원", "달러": "달러", "유로": "유로", "엔": "엔"}
_DATE_UNITS = {"년", "월", "일", "시", "분기", "분", "초", "막", "장", "차", "호", "부", "편", "단계", "가지", "줄", "번째", "번", "개월", "세", "살"}
_COUNT_UNITS = {"대", "명", "배", "위", "건", "곳", "포인트", "인치", "bp"}
_RANGE = re.compile(r"^\s*(?:~|→|∼|-)\s*[+\-]?$")
_KO_PCT = re.compile(r"(?<![가-힣\d])(?<!\d )([영일이삼사오육칠팔구십백천만억조]+(?:\s*[점쩜]\s*[영일이삼사오육칠팔구]+)?)(\s*)(퍼센트|달러|유로)")
_DOT_DATE = re.compile(r"(?<![\d.,])(?:19|20)\d\d\.\s?(?:0?[1-9]|1[0-2])(?:\.\d{1,2})?(?![\d%])|(?<!\d)\d{1,2}/\d{1,2}(?!\d)|(?<!\d)(?:19|20)\d\d-\d\d-\d\d")


def _value(run: str) -> float:
    """'4억 9,700만' → 497000000, '415.8만' → 4158000, '4천만' → 40000000."""
    total = 0.0
    for num, units in re.findall(r"(\d[\d,]*(?:\.\d+)?)(?:\s*([천만억조]+))?", run):
        v = float(num.replace(",", ""))
        for u in units:
            v *= _SCALE[u]
        total += v
    return round(total, 6)


def extract_numbers(text: str) -> list[dict]:
    """텍스트 → [{value, unit(%·통화·''), raw, key(검사 대상인지)}]."""
    text = _DOT_DATE.sub(lambda m: " " * len(m.group(0)), text or "")      # '2026.12.03'·'12/4' 는 날짜
    found: list[dict] = []
    for m in _RUN.finditer(text):
        um = _UNIT.match(text, m.end())
        word = um.group(1) or ""
        if word == "위" and um.group(0) != word:      # '70 위에서'는 순위가 아니다
            word = ""
        raw = (m.group(0) + (um.group(0) if word else "")).strip()
        value, unit = _value(m.group(0)), _CLASS.get(word, "")
        scaled = bool(re.search(r"[천만억조]", m.group(0)))
        before = text[m.start() - 1:m.start()]
        latin = bool(re.match(r"[A-Za-z&]", before)) or (not word and bool(re.match(r"[A-Za-z]", text[m.end():m.end() + 1])))
        year = not word and bool(re.fullmatch(r"(?:19[89]\d|20\d\d)", m.group(0)))      # '2026 한국 …'
        if latin or year or (word in _DATE_UNITS and not scaled):
            key = False
        else:
            key = bool(unit) or scaled or value != int(value) or value >= 100 or (word in _COUNT_UNITS and value >= 5)
        found.append({"value": value, "unit": unit, "raw": raw, "key": key, "span": (m.start(), m.end())})
    for a, b in zip(found, found[1:]):          # '5.5~6.5%' 의 앞 숫자도 %
        if b["unit"] and not a["unit"] and _RANGE.match(text[a["span"][1]:b["span"][0]]):
            a["unit"], a["key"] = b["unit"], True
    from ai_gateway.quality_gate import number_items
    for m in _KO_PCT.finditer(text):            # 한글로 적은 '사십칠 퍼센트' ('이유로' 같은 낱말은 제외)
        if len(m.group(1)) == 1 and not m.group(2):
            continue
        for v, _ in number_items(m.group(0), 0):
            found.append({"value": v, "unit": _CLASS[m.group(3)], "raw": m.group(0), "key": True, "span": m.span()})
    return found


def load_facts(path) -> tuple[dict[float, set[str]], list[str]]:
    """research_facts.json → ({값: 근거 단위들}, 형식 오류 목록)."""
    path = Path(path)
    if not path.is_file():
        return {}, [f"근거 파일 없음: {path}"]
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        items = data["facts"]
        assert isinstance(items, list) and items
    except (ValueError, KeyError, TypeError, AssertionError):
        return {}, [f"근거 파일 형식 오류(facts 목록 필요): {path}"]
    allowed: dict[float, set[str]] = {}
    errors = []
    for n, f in enumerate(items, 1):
        if not (isinstance(f, dict) and all(str(f.get(k) or "").strip() for k in ("text", "source", "as_of"))):
            errors.append(f"근거 {n}번: text·source·as_of(기준일)가 모두 있어야 합니다")
            continue
        for x in extract_numbers(f["text"]):
            allowed.setdefault(x["value"], set()).add(x["unit"])
    return allowed, errors


def fact_whitelist_check(texts: list[tuple[str, str]], facts_path) -> dict:
    """texts: [(위치, 문구)] → {ok, checked, violations: [{where, number, text, why}], errors}."""
    allowed, errors = load_facts(facts_path)
    violations, checked = [], 0
    if not any(x["key"] for _, t in texts for x in extract_numbers(t)) and not Path(facts_path).is_file():
        errors = []                              # 핵심 숫자가 없으면 근거 파일도 필요 없다
    for where, text in texts:
        for x in extract_numbers(text):
            if not x["key"]:
                continue
            checked += 1
            units = allowed.get(x["value"])
            why = None
            if units is None:
                why = "근거에 없는 숫자"
            elif x["unit"] == "%" and "%" not in units:
                why = "근거에는 % 가 아닌 값"
            elif x["unit"] not in ("", "%") and not units & {x["unit"], ""}:
                why = f"근거의 단위와 다름({'/'.join(sorted(units))})"
            if why:
                violations.append({"where": where, "number": x["raw"], "value": x["value"], "why": why, "text": text[:80]})
    return {"ok": not violations and not errors, "facts_file": str(facts_path), "checked": checked,
            "violations": violations, "errors": errors}


def _title_scale(title: str) -> str:
    """'(단위: 억 원)'·'(만 대)' → '억'·'만' (차트 값에 단위가 안 붙을 때)."""
    m = re.search(r"\((?:단위:\s*)?([만억조])\s*[원대명]", title or "")
    return m.group(1) if m else ""


def _chart_texts(where: str, c: dict) -> list[tuple[str, str]]:
    kind, title = c.get("kind"), c.get("title", "")
    out = [(f"{where} 차트 제목", title)]
    scale = _title_scale(title)

    def show(v, fmt: str) -> str:
        s = fmt.format(v)
        pct = "%" if "(%)" in title and "%" not in s else ""
        return s + (scale if not re.search(r"[만억조]", s) else "") + pct

    if kind == "bars":
        out += [(f"{where} 막대 {i['label']}", show(i["value"], c.get("fmt", "{:.1f}"))) for i in c.get("items", [])]
    elif kind == "line":
        out += [(f"{where} 꺾은선 {i['x']}", show(i["y"], c.get("fmt", "{:g}"))) for i in c.get("points", [])]
    elif kind == "donut":
        v = c.get("value", 0)
        out += [(f"{where} 도넛", f"{v:g}%"), (f"{where} 도넛 라벨", f"{c.get('label', '')} / {c.get('center') or ''} / {c.get('rest_label', '')}")]
        if not c.get("center"):
            out.append((f"{where} 도넛 나머지", f"{100 - v:g}%"))
    elif kind == "gauge":
        out += [(f"{where} 게이지", f"{c.get('value', 0):.3f}"), (f"{where} 게이지 설명", c.get("note", ""))]
    elif kind == "kpis":
        out += [(f"{where} KPI {i['label']}", f"{i['label']}: {i['value']}") for i in c.get("items", [])]
    elif kind == "table":
        out += [(f"{where} 표", " | ".join(r[:2])) for r in c.get("rows", [])]
    return out


def script_texts(script: dict) -> list[tuple[str, str]]:
    """stats_longform script.json 의 화면·음성 문구 전부."""
    out = [("제목", script.get("title", ""))]
    for ch in script.get("chapters", []):
        w = ch.get("id", "?")
        out += [(f"{w} 챕터 제목", ch.get("title", ""))]
        out += [(f"{w} 대본", x) for x in str(ch.get("narration", "")).split("\n") if x.strip()]
        news = ch.get("news") or {}
        out += [(f"{w} 뉴스 바", f"{news.get('headline', '')}"), (f"{w} 뉴스 태그", news.get("tag", ""))]
        for sc in ch.get("scenes", []):
            if sc.get("chart"):
                out += _chart_texts(w, sc["chart"])
            sp = sc.get("split")
            if sp:
                out.append((f"{w} 분할 제목", sp.get("title", "")))
                for side in ("left", "right"):
                    s = sp.get(side) or {}
                    if s.get("num") is not None:
                        out.append((f"{w} 분할 수치", s.get("fmt", "{:,.0f}").format(s["num"]) + " " + s.get("unit", "")))
                    out += [(f"{w} 분할 문구", str(s.get(k, ""))) for k in ("chip", "label", "text", "sub")]
            card = sc.get("card") or {}
            if card:
                out += [(f"{w} 카드 {k}", str(card.get(k, ""))) for k in ("kicker", "text", "sub", "caption", "bubble", "pill", "src", "date", "label", "value")]
                out += [(f"{w} 카드 KPI {i.get('label','')}", f"{i.get('label','')}: {i.get('value','')}") for i in (card.get("kpis") or [])]
                out += [(f"{w} 카드 칩 {i}", str(x)) for i, x in enumerate((sc.get("chips") or []) + (card.get("chips") or []))]
    return [(a, b) for a, b in out if b]


def short_texts(beats: list, hook: list, title: str) -> list[tuple[str, str]]:
    """stats 9:16 쇼츠: (읽을 문장, (칩, 큰 글자, 부제)) 목록 + 훅 + 제목."""
    out = [("제목", title)] + [("훅", h) for h in hook]
    for n, (say, card) in enumerate(beats, 1):
        out += [(f"비트 {n} 대본", say)] + [(f"비트 {n} 카드", c) for c in card]
    return out


def episode_texts(ep: dict) -> list[tuple[str, str]]:
    """econ_cartoon 주문서의 화면 문구 + 내레이션."""
    from econ_cartoon.render import screen_texts
    out = [("화면", t) for t in screen_texts(ep)]
    for s in ep.get("scenes", []):
        out.append((f"{s.get('id')} 대본", s.get("narration", "")))
        for b in (s.get("chart") or {}).get("bars", []):
            out.append((f"{s.get('id')} 막대 {b.get('label')}", f"{b['value']:g}{(s.get('chart') or {}).get('unit', '')}"))
    return [(a, b) for a, b in out if b]


def facts_path(root, episode: str) -> Path:
    """<파이프라인 폴더>/facts/<에피소드>/research_facts.json"""
    return Path(root) / "facts" / episode / "research_facts.json"


def format_report(rep: dict) -> list[str]:
    lines = [f"[숫자 잠금] {e}" for e in rep["errors"]]
    if not rep["errors"] or rep["violations"]:
        lines += [f"[숫자 잠금] {v['where']}: '{v['number']}' {v['why']} — {v['text']}" for v in rep["violations"]]
    return lines


def main(argv=None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) != 2:
        print("사용법: python -m ai_gateway.fact_check script.json|주문서.json research_facts.json")
        return 2
    data = json.loads(Path(args[0]).read_text(encoding="utf-8-sig"))
    rep = fact_whitelist_check(script_texts(data) if "chapters" in data else episode_texts(data), args[1])
    print("\n".join(format_report(rep)) or "")
    print(f"{'PASS' if rep['ok'] else 'FAIL'} — 숫자 {rep['checked']}개 검사, 위반 {len(rep['violations'])}개")
    return 0 if rep["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
