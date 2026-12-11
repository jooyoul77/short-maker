"""제품 쇼츠 도입부 문제형 훅 4종 변주·이력 회전 (작업 지시서 #193). 표준 라이브러리만.

  python -m studio.pipeline.product_hooks 주문서.json [--style question|pain|warning|contrast|auto] [--commit]
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from pathlib import Path

from studio.core.paths import ROOT
from studio.pipeline import product_meta

STYLES = ("question", "pain", "warning", "contrast")
HOOK_STYLES = STYLES + ("custom",)
MAX_LINES, LINE_CHARS = 2, 9                  # focus_short._wrap_hook 과 같은 상한
HISTORY_PATH = ROOT / "output" / "focus_short" / "hook_history.json"
HISTORY_SCHEMA = "focus_hook_history_v1"
HISTORY_KEEP = 40
SLOTS = ("pain", "benefit", "price", "loss", "thing")
TEMPLATES = {
    "question": ("아직도 {pain}?", "{pain}, 아직도 그렇게 하세요?", "{thing} 없이 {pain}?"),
    "pain": ("{pain}에 지치셨죠?", "{pain}마다 {loss} 아프셨죠?", "{pain}, 언제까지 참으세요?"),
    "warning": ("{price} 아끼다 {loss} 버립니다", "{price}, 이렇게 쓰면 손해", "{thing} 그냥 쓰면 {loss}?"),
    "contrast": ("{price} 하나로 {benefit} 끝", "{thing} 하나로 {benefit} 끝", "이제 {pain} 안 하셔도 돼요"),
}
_BOUNDARY = re.compile(r"((?<=[.!?？])\s+|\n+)")


def log(msg: str) -> None:
    print(f"[hook] {msg}", file=sys.stderr, flush=True)


# --------------------------------------------------------------------- 후보·판정
def hook_lines(text: str, n: int = LINE_CHARS) -> list[str]:
    """focus_short._wrap_hook 과 같은 줄 나눔 (잘라내기 전 전체 줄)."""
    words, lines, cur = text.split(), [], ""
    for w in words:
        if cur and len((cur + " " + w).replace(" ", "")) > n:
            lines.append(cur)
            cur = w
        else:
            cur = (cur + " " + w).strip()
    lines.append(cur)
    return lines


def fits(text: str) -> bool:
    lines = hook_lines(text)
    return len(lines) <= MAX_LINES and all(len(x.replace(" ", "")) <= LINE_CHARS for x in lines)


def passes_gate(text: str) -> bool:
    return "?" in text or bool(re.search(r"\d", text))


def _fields(order: dict) -> dict:
    """hook_fields 정리. hook_fields 가 없으면 {}."""
    raw = order.get("hook_fields")
    if not isinstance(raw, dict) or not raw:
        return {}
    out = {k: " ".join(str(raw[k]).split()) for k in SLOTS if str(raw.get(k) or "").strip()}
    if "price" in out:
        price = product_meta.format_price(raw["price"])
        if price:
            out["price"] = price
        else:
            del out["price"]
    if "thing" not in out:
        first = (product_meta.product_name(order).split() or [""])[0]
        if 0 < len(first) <= 6:
            out["thing"] = first
    return out


def render(style: str, fields: dict) -> list[str]:
    return [t.format(**fields) for t in TEMPLATES.get(style, ())
            if all(fields.get(s) for s in re.findall(r"{(\w+)}", t))]


def _pick(style: str, fields: dict) -> str | None:
    return next((t for t in render(style, fields) if fits(t) and passes_gate(t)), None)


def choose_style(order: dict, entries: list) -> str:
    want = str(order.get("hook_style") or "auto")
    if want in HOOK_STYLES:
        return want
    fields = _fields(order)
    if not fields:
        return "custom"
    used = [e.get("style") for e in entries if isinstance(e, dict) and e.get("style") in STYLES]
    usable = [s for s in STYLES if _pick(s, fields)] or list(STYLES)
    pool = [s for s in usable if not used or s != used[-1]] or usable
    return min(pool, key=lambda s: max((i for i, u in enumerate(used) if u == s), default=-1))


# --------------------------------------------------------------------- 이력
def _history_path(path=None) -> Path:
    return Path(path or os.environ.get("FOCUS_HOOK_HISTORY") or HISTORY_PATH)


def load_history(path=None) -> list[dict]:
    p = _history_path(path)
    if not p.exists():
        return []
    try:
        data = json.loads(p.read_text(encoding="utf-8-sig"))
        entries = data["entries"]
        if not isinstance(entries, list):
            raise ValueError("entries 가 목록이 아님")
        return [e for e in entries if isinstance(e, dict)]
    except (OSError, ValueError, KeyError, TypeError) as e:
        log(f"경고: 훅 이력 파일이 깨져 새로 시작합니다 ({p.name}: {e})")
        return []


def append_history(entry: dict, path=None) -> None:
    p = _history_path(path)
    entries = load_history(p)
    last = entries[-1] if entries else {}
    if last.get("name") == entry.get("name") and last.get("hook_text") == entry.get("hook_text"):
        return
    data = {"schema": HISTORY_SCHEMA, "updated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "entries": (entries + [entry])[-HISTORY_KEEP:]}
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.name + ".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, p)
    except OSError as e:
        log(f"경고: 훅 이력 저장 실패 ({e})")


# --------------------------------------------------------------------- 적용
def _replace_first(text: str, sentence: str) -> str:
    parts = _BOUNDARY.split(text.strip(), maxsplit=1)
    return sentence + "".join(parts[1:])


def _rewrite_opening(order: dict, text: str) -> None:
    """내레이션 첫 문장만 교체. 첫 문장에 걸려 있던 shot_plan·before_after 의 match 도 따라 바꾼다."""
    sentence = text if text.endswith((".", "!", "?", "？")) else text + "."
    script, narration = order.get("script"), str(order.get("narration") or "")
    if isinstance(script, list) and script:
        old = _BOUNDARY.split(str(script[0]).strip(), maxsplit=1)[0]
        order["script"] = [_replace_first(str(script[0]), sentence), *script[1:]]
        order["narration"] = " ".join(str(x).strip() for x in order["script"])
    elif narration.strip():
        old = _BOUNDARY.split(narration.strip(), maxsplit=1)[0]
        order["narration"] = _replace_first(narration, sentence)
    else:
        return
    rest = order["narration"][len(sentence):]
    for key in ("shot_plan", "before_after"):
        if isinstance(order.get(key), list):
            order[key] = [{**x, "match": sentence} if isinstance(x, dict) and str(x.get("match") or "").strip()
                          and str(x["match"]).strip() in old and str(x["match"]).strip() not in rest else x
                          for x in order[key]]


def apply_order(order: dict, *, history_path=None, commit: bool = True) -> tuple[dict, dict]:
    out = dict(order)
    name = str(order.get("output_name") or order.get("kit") or "focus_short")
    authored = str(order.get("hook_text") or "").strip()
    fields = _fields(order)
    want = str(order.get("hook_style") or "auto")
    style, text, source, fallback, candidates = "custom", authored, "order", False, []
    if want != "custom" and (fields or want in STYLES):
        entries = load_history(history_path)
        style = choose_style(order, entries)
        if want not in STYLES:           # 같은 주문의 재렌더(게이트 재합성·--reuse)는 이전 훅을 그대로
            prev = next((e for e in reversed(entries) if e.get("name") == name), None)
            if prev and prev.get("style") in STYLES and prev.get("hook_text") in render(prev["style"], fields):
                style = prev["style"]
        candidates = render(style, fields)
        picked = _pick(style, fields)
        if not picked and _pick("question", fields):
            style, picked, fallback = "question", _pick("question", fields), True
        if picked:
            text, source = picked, "fallback" if fallback else "generated"
        else:
            fallback, style = True, "custom"
            if not authored:
                source = "fallback"
                log("경고: 조건에 맞는 훅을 만들 수 없고 hook_text 도 없습니다")
    made = source != "order" and bool(text)
    if made:
        out["hook_text"] = text
        if order.get("hook_rewrite_opening") is True:
            _rewrite_opening(out, text)
        if commit:
            prev_same = any(e.get("name") == name and e.get("hook_text") == text
                            for e in load_history(history_path))
            if not prev_same:
                append_history({"at": time.strftime("%Y-%m-%d %H:%M:%S"), "name": name, "style": style,
                                "hook_text": text, "source": source}, history_path)
    out["hook_style"] = style
    return out, {"style": style, "source": source, "text": text, "candidates": candidates, "fallback": fallback}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("order")
    ap.add_argument("--style", choices=(*STYLES, "auto"))
    ap.add_argument("--commit", action="store_true", help="이력에 기록 (기본은 dry-run)")
    a = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    order = json.loads(Path(a.order).read_text(encoding="utf-8-sig"))
    if a.style:
        order["hook_style"] = a.style
    order = product_meta.apply_order_defaults(order)
    fields = _fields(order)
    table = {s: [{"text": t, "fits": fits(t), "gate": passes_gate(t)} for t in render(s, fields)] for s in STYLES}
    new, info = apply_order(order, commit=a.commit)
    print(json.dumps({"candidates_by_style": table, "result": info, "hook_text": new.get("hook_text"),
                      "narration": new.get("narration"), "committed": a.commit}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
