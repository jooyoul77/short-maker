"""🛠️ 클로 직통 최근 3쌍(질문+요약답변) 저장·프롬프트 첨부. 예외는 호출부로 올리지 않는다(실패 시 로그만)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HISTORY = ROOT / "output" / "worker" / "claude_direct_history.json"
MAX_TURNS = 3
RESET_WORDS = {"초기화", "/reset"}


def is_reset(text: str) -> bool:
    return (text or "").strip().lower() in RESET_WORDS


def load(path: Path = HISTORY) -> list[dict]:
    try:
        d = json.loads(path.read_text(encoding="utf-8"))
        return [x for x in d if isinstance(x, dict)][-MAX_TURNS:] if isinstance(d, list) else []
    except Exception:  # noqa: BLE001
        return []


def clear(path: Path = HISTORY) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("[]", encoding="utf-8")
    except Exception as exc:  # noqa: BLE001
        print(f"[direct_history] clear 실패 {type(exc).__name__}", file=sys.stderr)


def append(question: str, answer: str, path: Path = HISTORY) -> None:
    try:
        h = load(path) + [{"q": (question or "")[:500], "a": (answer or "")[:500]}]
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(h[-MAX_TURNS:], ensure_ascii=False, indent=1), encoding="utf-8")
    except Exception as exc:  # noqa: BLE001
        print(f"[direct_history] append 실패 {type(exc).__name__}", file=sys.stderr)


def prompt_block(path: Path = HISTORY) -> str:
    h = load(path)
    if not h:
        return ""
    lines = ["[이전 대화 최근 3턴]"]
    for x in h:
        lines += [f"Q: {x.get('q', '')}", f"A: {x.get('a', '')}"]
    return "\n".join(lines) + "\n[/이전 대화]\n\n"
