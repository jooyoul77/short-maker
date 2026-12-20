"""반증 게이트 + 3분류 근거 표 (#396). 규격 docs/specs/396_claim_check.md.

대본 시안에 대해 무료 체인(studio.gemini_text.generate)으로 "틀렸다는 걸 증명해 봐" 1패스를 돌린다.
클로드 호출 없음. 모델 실패는 경고(skipped)일 뿐 게이트를 막지 않는다.

CLI: python -m ai_gateway.claim_check 대본.txt [research_facts.json]
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from ai_gateway.fact_check import extract_numbers

KINDS = {"official": "공식값", "computed": "계산값", "assumed": "가정값"}
ISSUES = {"none", "contradiction", "unsupported", "rounding", "unit"}
BLOCKING = {"contradiction", "unit"}


def build_prompt(text: str, facts: list[dict] | None = None) -> str:
    fl = "\n".join(f"- {f.get('text','')} (출처: {f.get('source','')}, 기준일: {f.get('as_of','')})" for f in facts or [])
    return (
        "너는 깐깐한 팩트체커다. 아래 대본의 숫자·단위·인과가 틀렸다는 걸 증명해 봐. "
        "계산·반올림·단위(만/억, %/%p)·원인-결과 비약을 하나씩 반증을 시도하고, 근거 없는 수치는 표시해라.\n"
        "대본의 핵심 수치·주장마다 구분을 정해라: official(통계·공시), computed(산식으로 계산), assumed(추정·근거 없음).\n"
        "오직 JSON 만 출력: {\"claims\":[{\"text\":\"대본에 나온 그대로의 구절\",\"kind\":\"official|computed|assumed\","
        "\"source\":\"출처\",\"formula\":\"산식(계산값만)\",\"issue\":\"none|contradiction|unsupported|rounding|unit\","
        "\"fix\":\"고칠 문구(없으면 빈 문자열)\"}]}\n"
        + (f"\n[허용된 근거]\n{fl}\n" if fl else "") + f"\n[대본]\n{text}\n")


def parse_response(raw: str | None) -> list[dict]:
    m = re.search(r"\{.*\}", raw or "", re.S)
    if not m:
        return []
    try:
        data = json.loads(m.group(0))
    except ValueError:
        return []
    out = []
    for c in data.get("claims", []) if isinstance(data, dict) else []:
        if not isinstance(c, dict) or not str(c.get("text") or "").strip():
            continue
        kind = str(c.get("kind") or "").lower()
        issue = str(c.get("issue") or "").lower()
        out.append({"text": str(c["text"]).strip(), "kind": kind if kind in KINDS else "assumed",
                    "source": str(c.get("source") or ""), "formula": str(c.get("formula") or ""),
                    "issue": issue if issue in ISSUES else "unsupported", "fix": str(c.get("fix") or "")})
    return out


def _digits(s: str) -> set[float]:
    return {x["value"] for x in extract_numbers(s) if x["key"]}


def _promote(claims: list[dict], facts: list[dict]) -> None:
    for c in claims:
        nums = _digits(c["text"])
        for f in facts:
            if f.get("source") and f.get("as_of") and nums and nums <= _digits(str(f.get("text", ""))):
                c["kind"], c["source"] = "official", c["source"] or str(f["source"])
                break


def _default_generate(prompt: str) -> dict:
    from studio.gemini_text import generate
    return generate(prompt)


def run_claim_check(text: str, facts: list[dict] | None = None, *, generate=None) -> dict:
    res = {"ok": True, "skipped": False, "claims": [], "flags": [], "table": "", "error": ""}
    if not (any(x["key"] for x in extract_numbers(text)) or facts):
        res["skipped"] = True
        return res
    try:
        r = (generate or _default_generate)(build_prompt(text, facts))
    except Exception as e:  # 무료 체인 오류는 경고만
        r = {"text": None, "error": str(e)}
    claims = parse_response((r or {}).get("text"))
    if not claims:
        res.update(skipped=True, error=str((r or {}).get("error") or "반증 응답 없음"))
        return res
    _promote(claims, facts or [])
    res["claims"] = claims
    res["flags"] = [c for c in claims if c["issue"] != "none"]
    res["ok"] = not any(c["issue"] in BLOCKING for c in claims)
    res["table"] = render_table(claims)
    return res


def apply_fixes(text: str, claims: list[dict]) -> tuple[str, list[dict]]:
    applied = []
    for c in claims:
        if c["issue"] in BLOCKING and c["fix"] and text.count(c["text"]) == 1:
            text = text.replace(c["text"], c["fix"])
            applied.append(c)
    return text, applied


def render_table(claims: list[dict]) -> str:
    rows = ["| 구분 | 주장 | 출처/산식 | 검수 |", "|---|---|---|---|"]
    for c in claims:
        basis = (c["source"] if c["kind"] == "official" else c["formula"] or c["source"]) or "-"
        review = "OK" if c["issue"] == "none" and c["kind"] != "assumed" else f"사람 재검토({c['issue']})"
        rows.append(f"| {KINDS[c['kind']]} | {c['text'].replace('|', '/')} | {basis.replace('|', '/')} | {review} |")
    return "\n".join(rows)


def main(argv=None) -> int:
    a = list(sys.argv[1:] if argv is None else argv)
    if not a:
        print("사용법: python -m ai_gateway.claim_check 대본.txt [research_facts.json]")
        return 2
    facts = json.loads(Path(a[1]).read_text(encoding="utf-8-sig")).get("facts") if len(a) > 1 else None
    r = run_claim_check(Path(a[0]).read_text(encoding="utf-8-sig"), facts)
    print(r["table"] or ("건너뜀: " + r["error"] if r["error"] else "건너뜀: 핵심 숫자 없음"))
    print(f"{'PASS' if r['ok'] else 'FAIL'} — 주장 {len(r['claims'])}개, 경고 {len(r['flags'])}개")
    return 0 if r["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
