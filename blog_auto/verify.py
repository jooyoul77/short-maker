"""근거 검증(실험, BLOG_VERIFY=1 일 때만): 본문 문장 중 facts 에 없는 숫자가 든 문장만 찾아 그 문장만 고친다(Chain-of-Verification 축소판).
고친 문장에도 근거 밖 숫자가 있으면 반영하지 않는다. blog_auto 안에서 claude CLI 는 부르지 않는다(주입된 gen 만 사용)."""
from __future__ import annotations

import re

from . import sectioned

_NUM = re.compile(r"\d[\d,.]*\d|\d")


def _nums(s: str) -> set[str]:
    return {n.strip(".,") for n in _NUM.findall(s) if n.strip(".,")}


def _big(n: str) -> bool:
    return len(n) >= 2          # 한 자리 숫자(1단계·3가지)는 근거 대조에서 뺀다


def ungrounded_sentences(body: str, facts_text: str) -> list[str]:
    """-> facts 에 없는 두 자리 이상 숫자가 든 문장들(제목·코드블록·표 줄 제외, `백틱` 안 숫자는 명령어 옵션이라 제외)."""
    fn, out, fence = _nums(facts_text), [], False
    for line in body.splitlines():
        if line.strip().startswith("```"):
            fence = not fence
            continue
        if fence or line.startswith(("#", "|")):
            continue
        plain = re.sub(r"`[^`]*`", "", line)
        for sent in re.split(r"(?<=[.!?요다])\s+", plain):
            bad = [n for n in _nums(sent) if _big(n) and n not in fn]
            if bad and len(sent) > 8:
                out.append(sent.strip())
    return out


def verify(gen, draft: dict, facts_text: str) -> tuple[dict, str]:
    """-> (draft, 결과: 'verified:<고친 수>' | 'clean' | 사유). 원본은 바꾸지 않는다."""
    body = str(draft.get("body_markdown") or "")
    bad = ungrounded_sentences(body, facts_text)
    if not bad:
        return draft, "clean"
    prompt = ("아래 문장들에는 facts 에 없는 숫자가 있다. 문장마다 그 숫자를 뺀(또는 '여러 개'처럼 일반어로 바꾼) 같은 뜻의 짧은 문장으로 고친다. "
              "새 숫자·새 사실 금지, `백틱` 명령어는 그대로 둔다.\n\n[facts]\n" + facts_text + "\n\n[문장]\n" + "\n".join(f"- {s}" for s in bad[:8]) +
              '\n\n출력: {"fixes":[{"old":"원문장","new":"고친문장"}]} JSON 하나만.')
    try:
        r = gen(prompt)
        obj = sectioned._obj(r.get("text") if isinstance(r, dict) else str(r or "")) or {}
    except Exception as e:
        return draft, f"verify_error:{type(e).__name__}"
    fn, n_ok = _nums(facts_text), 0
    for fx in obj.get("fixes") or []:
        old, new = str((fx or {}).get("old") or ""), str((fx or {}).get("new") or "")
        if old and new and old in body and not [n for n in _nums(new) if _big(n) and n not in fn]:
            body, n_ok = body.replace(old, new, 1), n_ok + 1
    return ({**draft, "body_markdown": body}, f"verified:{n_ok}/{len(bad)}") if n_ok else (draft, f"verify_none:{len(bad)}")
