"""팩트 화이트리스트 스캔: 컷의 copy_all 이 허용 표기 밖 숫자를 담으면 위반."""
from __future__ import annotations

import argparse
import json
import re
from dataclasses import dataclass
from pathlib import Path

NUM_RE = re.compile(r"\d[\d,]*(?:\.\d+)?")


@dataclass
class Violation:
    cut: str
    text: str
    token: str


def allowed_displays(facts: dict) -> set[str]:
    out: set[str] = set()
    for it in facts.get("items", []):
        out.update(it.get("display", []))
    out.update(facts.get("allow_labels", []))
    return out


def _strip_allowed(text: str, allowed: set[str]) -> str:
    # 긴 표기부터 지운다(부분 포함 허용 표기가 먼저 걸리는 것을 막는다)
    for a in sorted(allowed, key=len, reverse=True):
        if a:
            text = text.replace(a, " ")
    return text


def scan(cuts: list[dict], facts: dict) -> list[Violation]:
    allowed = allowed_displays(facts)
    # 컷 문장(chiron·headline 등)은 허용 표기를 조합한 것이므로 숫자 토큰 단위로 검사한다
    allowed_nums: set[str] = set()
    for a in allowed:
        allowed_nums.update(NUM_RE.findall(a))
    vios: list[Violation] = []
    for cut in cuts:
        for text in cut.get("copy_all", []):
            if text in allowed:
                continue
            rest = _strip_allowed(text, allowed)
            for tok in NUM_RE.findall(rest):
                if tok not in allowed_nums:
                    vios.append(Violation(cut["id"], text, tok))
            # 허용 표기를 지운 뒤에도 숫자가 남으면(예: 12·07 로 쪼개진 경우) 토큰 검사로 이미 통과
    return vios


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sb", required=True)
    a = ap.parse_args()
    sb = json.loads(Path(a.sb).read_text(encoding="utf-8"))
    v = scan(sb["cuts"], sb["facts"])
    for x in v:
        print("VIOLATION", x)
    print(f"violations={len(v)}")
    return 1 if v else 0


if __name__ == "__main__":
    raise SystemExit(main())
