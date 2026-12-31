"""마무리 윤문(개선안 C, BLOG_POLISH=1, 기본 꺼짐): 통과한 초안 본문을 한 번 더 다듬는다.
지시: 번역투·반복 제거, 독자가 바로 해볼 행동(명령어·설정·순서)은 facts 에 있는 것만 보강. 숫자·소제목·분량·금지어가 달라지면 원본을 그대로 쓴다.
shortcut: gen 은 파이프라인 기본 gen(무료 체인) — 더 센 모델(클로드·뮤즈) 연결은 효과 확인 뒤 `BLOG_POLISH_GEN` 으로."""
from __future__ import annotations

import json
import os
import re
import subprocess

from . import sectioned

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
    return None


def claude_gen(prompt: str, config=None, *, runner=subprocess.run, timeout: int = 240) -> dict:
    """`claude -p` 로 한 번 호출(구독 한도 사용, 글 1편당 1회). 실패하면 text 비움. 비밀·파일 접근 없음(도구 없이 텍스트만)."""
    try:
        p = runner(["claude", "-p", "--model", os.environ.get("BLOG_POLISH_MODEL", "sonnet")], input=prompt, capture_output=True, text=True,
                   encoding="utf-8", timeout=timeout, env={**os.environ, "PYTHONUTF8": "1"})
        return {"text": p.stdout if p.returncode == 0 else "", "error": None if p.returncode == 0 else (p.stderr or "")[-120:]}
    except Exception as e:      # 타임아웃·실행 파일 없음 등 — 원본 유지로 이어진다
        return {"text": "", "error": f"{type(e).__name__}"}


def pick_gen(default_gen):
    """BLOG_POLISH_GEN=claude 면 클로드, 아니면 파이프라인 기본 gen."""
    return claude_gen if os.environ.get("BLOG_POLISH_GEN") == "claude" else default_gen


def polish(gen, draft: dict, facts_text: str, log=None) -> tuple[dict, str]:
    """-> (draft, 결과). 결과는 'polished' 또는 거절·실패 사유. 원본 draft 는 바꾸지 않고 복사본을 돌려준다."""
    old = str(draft.get("body_markdown") or "")
    prompt = ("아래 블로그 본문을 사람이 쓴 IT 글처럼 한 번 다듬는다.\n"
              "- 소제목(`## `)은 그대로, 문단 순서·사실·숫자는 바꾸지 않는다. facts 밖 숫자 금지.\n"
              "- 같은 말 반복과 번역투(~을 통해, ~측면에서)를 줄이고 `~해요` 구어체로 쓴다.\n"
              "- 독자가 바로 해볼 행동(명령어·설정 이름·순서)은 facts 에 있는 것만 문단에 한두 개 넣는다. 지어내지 않는다.\n"
              "- 분량은 비슷하게(±10%).\n\n[facts]\n" + facts_text + "\n\n[본문]\n" + old +
              '\n\n출력: {"body_markdown":"..."} JSON 하나만.')
    why, p = "", prompt
    for _ in range(2):          # 거절되면 사유를 붙여 1번만 다시
        try:
            r = gen(p)
            txt = r.get("text") if isinstance(r, dict) else str(r or "")
            new = str(json.loads(sectioned.FENCE.sub("", txt or "").strip()).get("body_markdown") or "")
        except Exception as e:
            return draft, f"polish_error:{type(e).__name__}"
        why = accept(old, new, facts_text)
        if not why:
            return {**draft, "body_markdown": new}, "polished"
        p = prompt + f"\n\n[직전 결과 반려 — 이것만 고쳐 다시: {why}. 분량은 원본 {len(old)}자 안팎, 최대 2000자]"
    return draft, f"rejected:{why}"
