"""윤문 전후 '보존' 검사기 — 숫자·직접 인용·서법·대구 (네트워크·GPU·LLM 0, 표준 라이브러리만).

규칙 출처: epoko77-ai/im-not-ai v2.5.4 (MIT License) — scripts/checks.py·scripts/verify_gates.py·references/metrics_v2.py 의 판정 방식 이식
저장소: https://github.com/epoko77-ai/im-not-ai   (런타임 import 없음, 규칙만 옮김)

  python -m ai_gateway.humanize_preserve --before a.txt --after b.txt [--strict] [--kind econ_cartoon] [--json]
  python -m ai_gateway.humanize_preserve --selftest

원칙 번호: 6=숫자 7=인용 8=서법 9=대구 (1~5 는 anti_ai_check 의 5원칙).
"""
from __future__ import annotations

import argparse
import difflib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "output" / "anti_ai"

# ── 문장 분리 ────────────────────────────────────────────────────────────────
_SENT_SPLIT = re.compile(r"(?<=[.!?…])\s+|\n+")


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in _SENT_SPLIT.split(text or "") if s and s.strip()]


# ── ① 수치 ───────────────────────────────────────────────────────────────────
NUM_TOKEN = re.compile(r"\d[\d,]*(?:\.\d+)?")
_UNIT = {"만": 10_000, "억": 100_000_000, "조": 1_000_000_000_000}


def number_values(text: str) -> set[str]:
    """콤마 제거 + 숫자 바로 뒤 만·억·조 환산한 값 집합(문자열)."""
    out: set[str] = set()
    for m in NUM_TOKEN.finditer(text or ""):
        raw = m.group().rstrip(",").replace(",", "")
        try:
            v = float(raw)
        except ValueError:
            continue
        nxt = (text or "")[m.end():m.end() + 1]
        v *= _UNIT.get(nxt, 1)
        out.add(str(int(v)) if v == int(v) else repr(round(v, 6)))
    return out


def check_numbers(before: str, after: str) -> dict:
    b, a = number_values(before), number_values(after)
    return {"injected": sorted(a - b), "dropped": sorted(b - a)}


# ── ② 인용 ───────────────────────────────────────────────────────────────────
_QUOTE_PATTERNS = [
    re.compile(r"「([^」]+)」"), re.compile(r"『([^』]+)』"),
    re.compile(r"“([^”]+)”"), re.compile(r'"([^"\n]+)"'),
]
_SPEECH = re.compile(r"말했|밝혔|강조했|따르면|지적했|설명했|주장했|전했|답했|발표했|언급했|말한다|밝힌다")
_SPEECH_AFTER = re.compile(r"^\s*(?:라)?고\s*(?:했|말|밝|강조|지적|설명|주장|전했|답)")


def _quote_matches(text: str, min_len: int = 8):
    seen = set()
    for pat in _QUOTE_PATTERNS:
        for m in pat.finditer(text or ""):
            inner = m.group(1).strip()
            if len(inner) >= min_len and (m.start(), m.end()) not in seen:
                seen.add((m.start(), m.end()))
                yield m, inner


def quote_spans(text: str, min_len: int = 8) -> list[str]:
    return [inner for _, inner in _quote_matches(text, min_len)]


def protected_quotes(text: str) -> list[str]:
    """발화 표지(말했·밝혔·따르면…)나 닫는 따옴표 뒤 '~고 했다' 구조가 붙은 인용만."""
    out = []
    for m, inner in _quote_matches(text):
        before = text[max(0, m.start() - 30):m.start()]
        after = text[m.end():m.end() + 16]
        if _SPEECH_AFTER.search(after) or _SPEECH.search(after[:12]) or _SPEECH.search(before):
            out.append(inner)
    return out


def _squash(s: str) -> str:
    return re.sub(r"\s+", "", s or "")


def check_quotes(before: str, after: str) -> list[str]:
    a = _squash(after)
    return [q for q in protected_quotes(before) if _squash(q) not in a]


# ── ③ 서법 ───────────────────────────────────────────────────────────────────
DEONTIC_RE = re.compile(r"야\s?(?:한다|합니다|해요|돼요|됩니다)|필요가\s?있|바람직|지\s?않으면\s?안\s?(?:된|돼)")
HEDGE_RE = re.compile(r"수\s?있|것으로\s?(?:보인다|보여요|보입니다|판단|예상)|듯하|듯해|가능성|배제할\s?수\s?없|예상된|판단된")
PAIR_RATIO = 0.45


def modality(sentence: str) -> set[str]:
    out = set()
    if DEONTIC_RE.search(sentence or ""):
        out.add("dangwi")
    if HEDGE_RE.search(sentence or ""):
        out.add("hedge")
    return out


def _best(sent: str, pool: list[str]) -> str | None:
    best, best_r = None, 0.0
    for p in pool:
        r = difflib.SequenceMatcher(None, sent, p).ratio()
        if r > best_r:
            best, best_r = p, r
    return best if best_r >= PAIR_RATIO else None


def check_modality(before: str, after: str) -> list[dict]:
    """문장쌍 비교. kind: 'lost'(원문에 있던 표지가 짝 문장에서 사라짐) / 'injected'(새로 생김)."""
    bs, as_ = _sentences(before), _sentences(after)
    res: list[dict] = []
    for s in bs:
        mk = modality(s)
        if not mk:
            continue
        pair = _best(s, as_)
        if pair is None:
            continue
        lost = mk - modality(pair)
        if lost:
            res.append({"kind": "lost", "markers": sorted(lost), "before": s, "after": pair})
    for s in as_:
        mk = modality(s)
        if not mk:
            continue
        pair = _best(s, bs)
        if pair is None:
            continue
        new = mk - modality(pair)
        if new:
            res.append({"kind": "injected", "markers": sorted(new), "before": pair, "after": s})
    return res


# ── ④ 대구 ───────────────────────────────────────────────────────────────────
ANTITHESIS_RE = re.compile(r"(?:가|이)\s*아니라|이기\s*이전에|되기\s*이전에|이기보다")


def antithesis_count(text: str) -> int:
    return len(ANTITHESIS_RE.findall(text or ""))


def check_antithesis(before: str, after: str) -> dict:
    b, a = antithesis_count(before), antithesis_count(after)
    return {"before": b, "after": a, "wiped": b >= 5 and a == 0}


# ── 종합 ─────────────────────────────────────────────────────────────────────
def check_preserve(before: str, after: str, strict: bool = False, kind: str | None = None) -> dict:
    strict = strict or kind == "econ_cartoon"
    issues: list[dict] = []

    def add(level, principle, rule, detail, fix=""):
        issues.append({"level": level, "principle": principle, "rule": rule, "detail": detail, "fix": fix})

    nums = check_numbers(before, after)
    if nums["injected"]:
        add("error", 6, "수치 주입", ", ".join(nums["injected"]), "원문에 없던 숫자 삭제 — 숫자는 글자 그대로")
    if nums["dropped"]:
        add("error" if strict else "warn", 6, "수치 소실", ", ".join(nums["dropped"]), "빠진 숫자를 다시 넣기")

    lost_q = check_quotes(before, after)
    if lost_q:
        add("error", 7, "직접 인용 소실", " | ".join(lost_q), "발화자가 있는 인용은 글자 그대로 유지")

    mod = check_modality(before, after)
    lost = [m for m in mod if m["kind"] == "lost"]
    inj = [m for m in mod if m["kind"] == "injected"]
    if len(lost) >= 2:
        add("warn", 8, "서법 표지 소실", f"{len(lost)}건: " + " / ".join(m["before"] for m in lost[:3]),
            "당위·추측의 강도를 원문대로")
    if inj:
        add("warn", 8, "서법 표지 주입", f"{len(inj)}건: " + " / ".join(m["after"] for m in inj[:3]),
            "원문에 없던 '~할 수 있다·~해야 한다' 제거")

    anti = check_antithesis(before, after)
    if anti["wiped"]:
        add("error", 9, "대구 전멸", f"{anti['before']}회 → 0회", "1회는 남기기(전멸 금지)")
    elif anti["after"] >= 3:
        add("warn", 9, "대구 반복", f"{anti['after']}회", "1회만 남기고 평서문으로")

    errors = sum(1 for i in issues if i["level"] == "error")
    warns = len(issues) - errors
    score = max(0, 100 - 20 * errors - 7 * warns)
    return {"verdict": "human" if errors == 0 and score >= 70 else "ai_tone", "score": score,
            "errors": errors, "warnings": warns, "strict": strict,
            "stats": {"numbers": nums, "modality": mod, "antithesis": anti,
                      "protected_quotes": len(protected_quotes(before))},
            "issues": issues}


def safe_rewrite(original: str, rewritten: str | None, *, kind: str | None = None,
                 channel: str | None = None) -> dict:
    """윤문본에 보존 error 가 하나라도 있으면 원본을 쓴다(#238). 예외 없음."""
    try:
        if not rewritten or not str(rewritten).strip():
            return {"used": "original", "text": original, "report": {"skipped": "윤문본 없음"}}
        strict = kind == "econ_cartoon" or channel == "econ_short"
        rep = check_preserve(original, rewritten, strict=strict, kind=kind)
        if rep["errors"] > 0:
            return {"used": "original", "text": original, "report": rep}
        return {"used": "rewritten", "text": rewritten, "report": rep}
    except Exception as e:
        return {"used": "original", "text": original, "report": {"error": str(e)}}


# ── selftest ─────────────────────────────────────────────────────────────────
SAMPLES: list[dict] = [
    {"id": "num_inject", "expect": "수치 주입",
     "before": "대출 3억에 금리 1%p예요.", "after": "대출 4억에 금리 1%p예요."},
    {"id": "num_drop", "expect": "수치 소실", "strict": True,
     "before": "한 달 25만 원이 더 나가요.", "after": "한 달 더 나가요."},
    {"id": "quote_drop", "expect": "직접 인용 소실",
     "before": "한국은행은 \"기준금리를 0.25%p 내린다\"고 밝혔다.", "after": "한국은행이 기준금리를 내렸다."},
    {"id": "modality_drop", "expect": "서법 표지 소실",
     "before": "금리는 이번 달에 내려야 한다. 집값은 다음 해에 오를 수 있다.",
     "after": "금리는 이번 달에 내린다. 집값은 다음 해에 오른다."},
    {"id": "antithesis_wipe", "expect": "대구 전멸",
     "before": "빚이 아니라 습관이에요. 돈이 아니라 시간이에요. 월급이 아니라 통장이에요. "
               "금리가 아니라 이자예요. 집이 아니라 대출이에요.",
     "after": "습관이에요. 시간이에요. 통장이에요. 이자예요. 대출이에요."},
]


def run_selftest() -> dict:
    rows, ok = [], 0
    for s in SAMPLES:
        r = check_preserve(s["before"], s["after"], strict=s.get("strict", False))
        rules = sorted({i["rule"] for i in r["issues"]})
        hit = s["expect"] in rules
        ok += hit
        rows.append({"id": s["id"], "expect": s["expect"], "rules": rules, "pass": hit, "score": r["score"]})
    return {"tool": "ai_gateway.humanize_preserve", "source": "epoko77-ai/im-not-ai v2.5.4 (MIT)",
            "accuracy": f"{ok}/{len(SAMPLES)}", "all_pass": ok == len(SAMPLES), "samples": rows}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="윤문 전후 숫자·인용·서법·대구 보존 검사")
    ap.add_argument("--before")
    ap.add_argument("--after")
    ap.add_argument("--strict", action="store_true")
    ap.add_argument("--kind")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)
    if a.selftest:
        rep = run_selftest()
        OUT.mkdir(parents=True, exist_ok=True)
        out = OUT / "humanize_preserve_report.json"
        out.write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"[humanize_preserve] 통과 {rep['accuracy']} → {out}")
        return 0 if rep["all_pass"] else 1
    if not (a.before and a.after):
        ap.error("--before 와 --after 가 필요합니다 (또는 --selftest)")
    r = check_preserve(Path(a.before).read_text(encoding="utf-8"), Path(a.after).read_text(encoding="utf-8"),
                       strict=a.strict, kind=a.kind)
    if a.json:
        print(json.dumps(r, ensure_ascii=False, indent=2))
    else:
        print(f"판정: {r['verdict']}  점수: {r['score']}  (error {r['errors']}, warn {r['warnings']})")
        print("걸린 규칙: " + (", ".join(f"[{i['level']}] {i['rule']}" for i in r["issues"]) or "없음"))
        print("숫자 주입 %s · 소실 %s · 대구 %s→%s" % (r["stats"]["numbers"]["injected"] or "없음",
              r["stats"]["numbers"]["dropped"] or "없음", r["stats"]["antithesis"]["before"],
              r["stats"]["antithesis"]["after"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
