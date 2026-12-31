"""마무리 윤문(개선안 C, BLOG_POLISH=1, 기본 꺼짐): 통과한 초안 본문을 한 번 더 다듬는다.
지시: 번역투·반복 제거, 독자가 바로 해볼 행동(명령어·설정·순서)은 facts 에 있는 것만 보강. 숫자·소제목·분량·금지어가 달라지면 원본을 그대로 쓴다.
운영 코드(blog_auto)는 클로드를 직접 부르지 않는다(selftest 규칙) — 더 센 모델은 gen 으로 주입한다(실험은 tools/blog_lab.py)."""
from __future__ import annotations

import json
import re

from . import lab_score, sectioned

_NUM = re.compile(r"\d[\d,.]*")
_HEAD = re.compile(r"^## .+$", re.M)


def _nums(t: str) -> set:
    return {x.strip(".,") for x in _NUM.findall(t)}


def accept(old: str, new: str, facts_text: str, lo: int = 1300, hi: int = 2000) -> str | None:
    """새 본문을 받아도 되면 None, 아니면 거절 사유."""
    if _HEAD.findall(old) != _HEAD.findall(new):
        return "소제목이 달라짐"
    if not _nums(new) <= (_nums(old) | _nums(facts_text)):
        return "새 숫자가 생김"
    if not lo <= len(new) <= hi:
        return f"분량 {len(new)}자"
    bad = [w for w in sectioned.BANNED if w in new]
    if bad:
        return f"금지어 {bad[0]}"
    if lab_score.action_count(new) < lab_score.action_count(old):      # 윤문이 명령어·설정 같은 구체 행동을 지우면 거절(실험: 18→3)
        return f"구체 행동 감소 {lab_score.action_count(old)}→{lab_score.action_count(new)}"
    return None


def polish(gen, draft: dict, facts_text: str, log=None) -> tuple[dict, str]:
    """-> (draft, 결과). 결과는 'polished' 또는 거절·실패 사유. 원본 draft 는 바꾸지 않고 복사본을 돌려준다."""
    old = str(draft.get("body_markdown") or "")
    prompt = ("아래 블로그 본문을 사람이 쓴 IT 글처럼 한 번 다듬는다.\n"
              "- 소제목(`## `)은 그대로, 문단 순서·사실·숫자는 바꾸지 않는다. facts 밖 숫자 금지.\n"
              "- 같은 말 반복과 번역투(~을 통해, ~측면에서)를 줄이고 `~해요` 구어체로 쓴다.\n"
              "- 본문에 있는 `백틱` 명령어·설정 이름·경로는 하나도 빼지 않고 그대로 둔다. 새로 지어내지 않는다.\n"
              "- 분량은 비슷하게(±10%).\n\n[facts]\n" + facts_text + "\n\n[본문]\n" + old +
              '\n\n출력: {"body_markdown":"..."} JSON 하나만.')
    why, p = "", prompt
    for _ in range(2):          # 거절되면 사유를 붙여 1번만 다시
        try:
            r = gen(p)
            txt = r.get("text") if isinstance(r, dict) else str(r or "")
            new = str((sectioned._obj(txt) or {}).get("body_markdown") or "")      # 앞뒤 설명·코드펜스가 붙어도 JSON 만 읽는다
            if not new:
                return draft, "polish_error:no_json"
        except Exception as e:
            return draft, f"polish_error:{type(e).__name__}"
        why = accept(old, new, facts_text)
        if not why:
            return {**draft, "body_markdown": new}, "polished"
        p = prompt + f"\n\n[직전 결과 반려 — 이것만 고쳐 다시: {why}. 분량은 원본 {len(old)}자 안팎, 최대 2000자]"
    return draft, f"rejected:{why}"
