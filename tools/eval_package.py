"""시안 평가 패키지(피클 등 외부 평가자에게 줄 파일 1개) 만들기. 발행·계정·비밀과 무관, 공개될 글 내용만 담는다.
사용: python -m tools.eval_package <초안폴더> [--out <내보낼폴더>] [--ver 1]
초안폴더 = output/blog_auto/drafts/<날짜_슬롯>/ (draft.json, facts.json 필요). 설계: docs/specs/review_inbox_design.md §9"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

RUBRIC = [("사실성", "숫자·주장이 근거에 있는가, 근거 밖 단정은 없는가"), ("구체성", "독자가 따라 할 명령어·절차·수치가 있는가"),
          ("서론", "첫 문단이 궁금해서 계속 읽게 만드는가"), ("구성", "문제→근거→비교→한계→결론이 이어지는가"),
          ("문장", "번역투·반복·빈 문장·오탈자"), ("위험", "과장·투자 권유·저작권·AI 티·금지 표현")]
ANSWER = '{"scores":{"사실성":0,"구체성":0,"서론":0,"구성":0,"문장":0,"위험":0},"verdict":"publish|revise|cancel","must_fix":["..."],"nice_to_have":["..."],"risk":["..."]}'
_SECRET = re.compile(r"(api[_-]?key|token|secret|password|비밀번호|sk-[A-Za-z0-9]{10,}|AIza[0-9A-Za-z_-]{20,})", re.I)


def render(draft: dict, facts: dict, score: dict, ver: int = 1) -> str:
    """-> 평가 패키지 마크다운. 비밀처럼 보이는 문자열이 있으면 ValueError(내보내지 않는다)."""
    rows = draft.get("table_rows") or []
    table = "\n".join("| " + " | ".join(map(str, r)) + " |" for r in rows)
    srcs = "\n".join(f"- {u}" for u in (facts.get("sources") or [])[:20]) or "- (없음)"
    faq = "\n".join(f"- Q. {x.get('q')}\n  A. {x.get('a')}" for x in (draft.get("faq") or []) if isinstance(x, dict))
    rub = "\n".join(f"- **{n}** (0~10): {q}" for n, q in RUBRIC)
    sc = ", ".join(f"{k}={v}" for k, v in score.items())
    out = (f"# 평가 요청: {draft.get('title', '')} (v{ver})\n\n키워드: {draft.get('keyword', '')} · 슬롯: {facts.get('slot', '')} · 날짜: {facts.get('day', '')}\n\n"
           f"## 1. 본문\n\n{draft.get('body_markdown', '')}\n\n## 2. 비교표\n\n{table}\n\n## 3. FAQ\n\n{faq}\n\n"
           f"## 4. 근거 출처 (글이 이 자료에만 기대야 한다)\n\n{srcs}\n\n## 5. 근거 요약\n\n{facts.get('summary', '')}\n\n"
           f"## 6. 자동 점수 (참고용, 글자·반복문장·구체행동·근거숫자비율·훅)\n\n{sc}\n\n## 7. 평가 기준\n\n{rub}\n\n"
           f"## 8. 답 형식 — 아래 JSON 하나만 돌려주세요 (verdict: 발행 가능=publish, 고치면 좋음=revise, 폐기=cancel)\n\n```json\n{ANSWER}\n```\n")
    if _SECRET.search(out):
        raise ValueError("비밀처럼 보이는 문자열이 있어 평가 패키지를 만들지 않습니다")
    return out


def build(draft_dir: Path, out_dir: Path | None = None, ver: int = 1) -> Path:
    from blog_auto import lab_score
    draft_dir = Path(draft_dir)
    dj = json.loads((draft_dir / "draft.json").read_text(encoding="utf-8"))
    d = dj.get("draft") or dj
    f = json.loads((draft_dir / "facts.json").read_text(encoding="utf-8"))
    ft = f"{f.get('summary', '')}\n" + "\n".join(f.get("sources") or [])
    sc = lab_score.score(d.get("body_markdown", ""), ft)
    out = Path(out_dir) if out_dir else draft_dir
    out.mkdir(parents=True, exist_ok=True)
    p = out / f"eval_{draft_dir.name}_v{ver}.md"
    p.write_text(render(d, f, sc, ver), encoding="utf-8")
    return p


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("draft_dir")
    ap.add_argument("--out")
    ap.add_argument("--ver", type=int, default=1)
    a = ap.parse_args(argv)
    print(build(Path(a.draft_dir), Path(a.out) if a.out else None, a.ver))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
