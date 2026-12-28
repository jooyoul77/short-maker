"""🤝 피클↔클로(1174) 전용 연속 세션. 주문서 헤더 `# resume_session: pickle_claude` 인 task 만 `claude -p --resume` 로 잇는다.
일반 큐·🛠️ 클로 직통(707)은 이 헤더가 없으므로 영향 0. 예외는 호출부로 올리지 않는다."""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SESSION_FILE = ROOT / "output" / "worker" / "tg_claude_session_1174.json"
FLAG = "pickle_claude"
TAG = "[피클↔클로]"
RESET_WORDS = {"/reset", "/new", "초기화"}
_HDR = re.compile(r"^\s*#\s*resume_session\s*:\s*(\S+)\s*$", re.I)


def is_reset(text: str) -> bool:
    return (text or "").strip().lower() in RESET_WORDS


def wants_session(head: str) -> bool:
    return any((m := _HDR.match(ln)) and m.group(1) == FLAG for ln in (head or "").splitlines()[:30])


def load(path: Path = SESSION_FILE) -> str | None:
    try:
        sid = json.loads(path.read_text(encoding="utf-8")).get("session_id")
        return sid if isinstance(sid, str) and sid else None
    except Exception:  # noqa: BLE001
        return None


def save(sid: str | None, path: Path = SESSION_FILE) -> None:
    if not sid:
        return
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"session_id": sid}), encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass


def clear(path: Path = SESSION_FILE) -> None:
    try:
        path.unlink(missing_ok=True)
    except Exception:  # noqa: BLE001
        pass
