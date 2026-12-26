"""텔레그램 답장 → PC 피클 채팅창 직통 입력 (Cua 백그라운드, 마우스·포커스 비간섭).
- preview → "[TG_PREVIEW] 본문", chat → "[TG_CHAT] 본문". publish/ops/alerts 는 직통 금지(메모만).
- update_id dedup(파일 영속). TG_PICKLE_DIRECT=1 일 때만 실제 입력, 아니면 dry-run(로그만).
- 창 제목 PICKLE_WINDOW_TITLE(기본 "피클"), 입력칸 이름 PICKLE_INPUT_NAME(선택). 값은 출력하지 않는다.
shortcut: 입력만 하고 Enter 전송은 안 함(주열님이 확인 후 전송), 필요 시 submit 추가.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEDUP_PATH = ROOT / "logs" / "pickle_ping" / "direct_seen.json"
PREFIX = {"preview": "[TG_PREVIEW]", "chat": "[TG_CHAT]"}
KEEP = 200


def _env() -> dict:
    """studio/.env 병합(os.environ 우선) — 브리지가 .env 를 환경변수로 안 올리므로 직접 읽는다."""
    try:
        import telegram_notify as tn
        return tn._read_env() | dict(os.environ)
    except Exception:  # noqa: BLE001
        return dict(os.environ)


def enabled(env: dict | None = None) -> bool:
    return str((env if env is not None else _env()).get("TG_PICKLE_DIRECT", "")).strip() == "1"


def seen(uid: int, path: Path = DEDUP_PATH, mark: bool = True) -> bool:
    try:
        ids = json.loads(path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        ids = []
    if uid in ids:
        return True
    if mark:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps((ids + [uid])[-KEEP:]), encoding="utf-8")
    return False


def line_for(topic: str, text: str) -> str | None:
    p = PREFIX.get(topic)
    return f"{p} {' '.join(text.split())[:500]}" if p and text.strip() else None


def _cua_type(line: str) -> None:
    sys.path.insert(0, str(ROOT / "Test" / "gui_agent_v1"))
    import bg_backend as bg  # noqa: E402
    be = bg.BgBackend()
    step = {"op": "bg_type", "title": _env().get("PICKLE_WINDOW_TITLE") or "피클", "text": line}
    step["name"] = _env().get("PICKLE_INPUT_NAME") or "메시지 보내기"
    be.execute(step)


def send(topic: str, text: str, update_id: int, typer=_cua_type, dedup_path: Path = DEDUP_PATH) -> str:
    """'skip'(대상 아님)|'dup'|'dryrun'|'sent'|'error'. 실패해도 예외를 밖으로 내지 않는다."""
    line = line_for(topic, text)
    if line is None:
        return "skip"
    if not enabled():
        print(f"[dry-run pickle] topic={topic} len={len(line)}")
        return "dryrun"
    if seen(update_id, dedup_path):
        return "dup"
    try:
        typer(line)
        return "sent"
    except Exception as exc:  # noqa: BLE001
        print(f"pickle 직통 실패: {type(exc).__name__}")
        return "error"
