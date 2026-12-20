"""리빙픽 B안: 주문서 `why_need`(당위성 컷)·`use_scene`(생활 활용 장면) 슬롯 → 대본·정지컷·자막 라벨 반영 (표준 라이브러리만).

주문서 예)
  "why_need": "장마철엔 빨래가 마르질 않죠.",                      # 문자열 또는 {"text": ..., "caption": ...}
  "use_scene": {"kind": "세탁", "text": "세탁망에 넣어 돌리면 보풀이 안 생겨요.",
                "caption": "세탁기에 쏙", "still": "washer, laundry basket, bright laundry room"}

- why_need: 훅 문장 바로 뒤에 들어간다(왜 지금 필요한가).  - use_scene: CTA 직전, 본문 끝에 들어간다.
- 멱등: 한 번 적용하면 `_slots_applied` 표시로 다시 넣지 않는다. 슬롯이 없으면 order 를 그대로 돌려준다.
"""
from __future__ import annotations

import copy
import re

USE_KINDS = ("세탁", "보관", "사용")
MAX_WHY_CHARS = 40
MAX_USE_CHARS = 50
MAX_CAPTION_CHARS = 16
_AI_TONE = re.compile(r"을 통해|측면에서|제공합니다|링크")
_HAND = re.compile(r"\bhands?\b|close[- ]up of (a )?(person|someone)", re.I)


def _norm(slot, key_text: str = "text") -> dict | None:
    if slot is None or slot == "" or slot == {}:
        return None
    if isinstance(slot, str):
        return {"text": slot.strip()}
    if isinstance(slot, dict):
        d = dict(slot)
        d["text"] = str(d.get(key_text) or "").strip()
        return d
    return {"text": str(slot).strip()}


def _end(s: str) -> str:
    s = s.strip()
    return s if s and s[-1] in ".!?？" else s + "."


def validate(order: dict) -> list[str]:
    """문제 목록(빈 리스트 = 통과)."""
    errs: list[str] = []
    why, use = _norm(order.get("why_need")), _norm(order.get("use_scene"))
    if why:
        if not why["text"]:
            errs.append("why_need: 문장이 비었습니다")
        elif len(why["text"]) > MAX_WHY_CHARS:
            errs.append(f"why_need: {MAX_WHY_CHARS}자 초과({len(why['text'])})")
    if use:
        if not use["text"]:
            errs.append("use_scene: 문장이 비었습니다")
        elif len(use["text"]) > MAX_USE_CHARS:
            errs.append(f"use_scene: {MAX_USE_CHARS}자 초과({len(use['text'])})")
        if use.get("kind") and use["kind"] not in USE_KINDS:
            errs.append(f"use_scene.kind: {'/'.join(USE_KINDS)} 중 하나여야 합니다")
        if not use.get("caption"):
            errs.append("use_scene: 자막 표기(caption)가 없습니다")
        if _HAND.search(str(use.get("still") or "")):
            errs.append("use_scene.still: 손 클로즈업 금지(STANDARDS)")
    for k, s in (("why_need", why), ("use_scene", use)):
        if s:
            if _AI_TONE.search(s["text"]):
                errs.append(f"{k}: AI 번역투/금지어")
            if len(str(s.get("caption") or "")) > MAX_CAPTION_CHARS:
                errs.append(f"{k}: caption {MAX_CAPTION_CHARS}자 초과")
    return errs


def _insert_after_hook(narration: str, add: str, hook_text: str | None) -> str:
    sents = [s.strip() for s in re.split(r"(?<=[.!?？])\s+", narration.strip()) if s.strip()]
    if not sents:
        return add
    ht = (hook_text or "").strip()
    i = 1 if not (ht and narration.strip().startswith(ht)) else max(1, len(sents[:1]))
    return " ".join(sents[:i] + [add] + sents[i:])


def apply_slots(order: dict) -> dict:
    """슬롯을 반영한 새 order 를 돌려준다(원본 불변). 문제가 있으면 ValueError."""
    why, use = _norm(order.get("why_need")), _norm(order.get("use_scene"))
    if not (why or use) or order.get("_slots_applied"):
        return order
    errs = validate(order)
    if errs:
        raise ValueError("; ".join(errs))
    o = copy.deepcopy(order)
    narr = str(o.get("narration") or "")
    labels: list[dict] = []
    if why:
        narr = _insert_after_hook(narr, _end(why["text"]), o.get("hook_text"))
        labels.append({"slot": "why_need", "caption": why.get("caption") or "", "text": _end(why["text"])})
    if use:
        add = _end(use["text"])
        sents = [s.strip() for s in re.split(r"(?<=[.!?？])\s+", narr.strip()) if s.strip()]
        tail = [s for s in sents[-1:] if re.search(r"설명란|고정댓글|구독|팔로우", s)]
        narr = " ".join(sents[:len(sents) - len(tail)] + [add] + tail)
        if use.get("still"):
            sid = f"use_{use.get('kind') or 'scene'}"
            o["stills"] = list(o.get("stills") or []) + [{"id": sid, "prompt": str(use["still"])}]
        labels.append({"slot": "use_scene", "kind": use.get("kind") or "사용", "caption": use["caption"], "text": add})
    o["narration"] = narr
    o["slot_labels"] = labels
    o["_slots_applied"] = True
    return o
