"""한국어 출력에 섞여 나온 다른 문자(키릴·한자·가나·아랍 등) 감지·정리 (#407).

무료 모델이 한국어 시안·대본 JSON 에 러시아어·중국어 토큰을 흘렸다(2026-12-17 `gpt-oss-120b`:
`пред判`·`行动`). 맞춤법이 아니라 **문자 체계**만 본다 — 한글·영문·숫자·문장부호·기호는 통과,
그 밖의 문자(키릴·한자·가나·아랍·태국·데바나가리 등)는 '의도치 않은 외국어' 후보로 잡는다.

- `scan(text)` → {"ok", "hits":[{"script","text","start"}], "scripts":{name:count}, "chars":n}
- `find(text)` → hits 목록만
- `strip(text)` → 그 문자만 지우고 남은 공백·문장부호를 정리한 문자열
- `scan_obj/find_obj/strip_obj` → dict·list 를 돌며 문자열 값만 본다(JSON 키는 건드리지 않는다)
- `prompt_note()` → 모델에게 다시 물을 때 붙이는 한 줄

감지 범위는 `SCRIPTS` 표에 있고, 한자·가나는 상품명에 드물게 정당할 수 있어 **경고 → 재시도 → 정리**
순으로만 쓰고 결과를 버리지는 않는다(렌더·발행을 막지 않는다).
"""
from __future__ import annotations

import re

SCRIPTS = {
    "cyrillic": r"\u0400-\u052F",       # 러시아어·우크라이나어 등
    "han": r"\u3400-\u4DBF\u4E00-\u9FFF\uF900-\uFAFF",   # 한자
    "hiragana": r"\u3040-\u309F",
    "katakana": r"\u30A0-\u30FF\u31F0-\u31FF",           # 가나(반각 ﾊ半角 포함은 아래 halfwidth)
    "halfwidth_kana": r"\uFF66-\uFF9F",
    "hangul_jamo_archaic": r"\u1100-\u11FF\u3130-\u318F",  # 낱자·옛한글 — 완성형 글자가 아님
    "arabic": r"\u0600-\u06FF\u0750-\u077F",
    "thai": r"\u0E00-\u0E7F",
    "devanagari": r"\u0900-\u097F",
    "hebrew": r"\u0590-\u05FF",
    "greek": r"\u0370-\u03FF",
}
# 낱자(ㄱ~ㅎ·ㅏ~ㅣ)는 정상 한국어 낱자 표기에도 쓰이므로 기본 감지에서 뺀다.
DEFAULT_SKIP = ("hangul_jamo_archaic",)
_RE_CACHE: dict[tuple, re.Pattern] = {}


def _pattern(skip: tuple) -> re.Pattern:
    key = tuple(skip)
    if key not in _RE_CACHE:
        ranges = [r for name, r in SCRIPTS.items() if name not in skip]
        _RE_CACHE[key] = re.compile("[" + "".join(ranges) + "]+")
    return _RE_CACHE[key]


def _runs(text: str, skip) -> list[re.Match]:
    return list(_pattern(tuple(skip)).finditer(text or ""))


def script_of(ch: str) -> str:
    for name, rng in SCRIPTS.items():
        if re.fullmatch("[" + rng + "]", ch):
            return name
    return ""


def find(text: str, skip=DEFAULT_SKIP) -> list[dict]:
    """외국어 문자 덩어리 목록: [{"script", "text", "start"}]. 없으면 []."""
    out = []
    for m in _runs(text, skip):
        out.append({"script": script_of(m.group(0)[0]) or "other", "text": m.group(0), "start": m.start()})
    return out


def scan(text: str, skip=DEFAULT_SKIP) -> dict:
    hits = find(text, skip)
    scripts: dict[str, int] = {}
    for h in hits:
        scripts[h["script"]] = scripts.get(h["script"], 0) + len(h["text"])
    return {"ok": not hits, "hits": hits, "scripts": scripts, "chars": sum(scripts.values())}


def strip(text: str, skip=DEFAULT_SKIP) -> str:
    """외국어 문자만 지운다. 지운 자리의 겹친 공백과 앞뒤 문장부호 잔여를 정리한다."""
    if not text:
        return text or ""
    cleaned = _pattern(tuple(skip)).sub("", text)
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned)
    cleaned = re.sub(r"\s+([,.;:!?、。])", r"\1", cleaned)
    cleaned = re.sub(r"([,;:])\s*([,;:])", r"\1", cleaned)
    return cleaned.strip()


def _walk(obj, fn):
    if isinstance(obj, dict):
        return {k: _walk(v, fn) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_walk(v, fn) for v in obj]
    if isinstance(obj, str):
        return fn(obj)
    return obj


def scan_obj(obj, skip=DEFAULT_SKIP) -> dict:
    """dict·list 의 문자열 값만 본다(키 이름은 제외)."""
    agg = {"ok": True, "hits": [], "scripts": {}, "chars": 0}

    def visit(s: str) -> str:
        r = scan(s, skip)
        if not r["ok"]:
            agg["ok"] = False
            agg["hits"].extend(r["hits"])
            for k, v in r["scripts"].items():
                agg["scripts"][k] = agg["scripts"].get(k, 0) + v
            agg["chars"] += r["chars"]
        return s

    _walk(obj, visit)
    return agg


def strip_obj(obj, skip=DEFAULT_SKIP):
    return _walk(obj, lambda s: strip(s, skip))


def prompt_note(hits=None) -> str:
    """모델에게 다시 물을 때 덧붙이는 교정 한 줄(짧게, 원인만)."""
    sample = ", ".join(sorted({h["text"] for h in (hits or [])})[:3])
    return ("직전 응답의 한국어 문장에 한국어가 아닌 문자("
            + (sample + " " if sample else "")
            + "러시아어·중국어·일본어 등)가 섞였다. 같은 스키마 그대로, 모든 글자를 한국어(한글)와 "
              "필요한 영문·숫자만으로 다시 출력하라.")
