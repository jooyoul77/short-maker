"""텔레그램 AI 편집국 토픽의 @뮤즈/뮤즈 멘션 → S10+ 뮤즈(Test/ai_warroom/muse_adb_bridge.py) 전달, [뮤즈] 말머리 회신.

adb 실패·정지(BridgeStop) 시 '[뮤즈 연결 대기]' fallback. update_id 중복 처리 방지(메모리 + 폴러 오프셋).
봇 메시지 무시는 tg_topic_router.is_allowed 가 담당. 발행/승인 경로 없음.
"""
from __future__ import annotations

import re
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MENTION = re.compile(r"@?뮤즈")
TAG = "[뮤즈]"
WAIT = "[뮤즈 연결 대기] S10+ 연결/화면 상태를 확인해 주세요."
_seen: set[int] = set()
_lock = threading.Lock()  # 폰은 1대 → 동시 질문 직렬화


def is_muse(text: str) -> bool:
    return bool(MENTION.search(text or ""))


def strip_mention(text: str) -> str:
    return re.sub(r"\s+", " ", MENTION.sub("", text or "")).strip(" ,:")


def _default_ask(question: str) -> str:
    sys.path.insert(0, str(ROOT / "Test" / "ai_warroom"))
    import muse_adb_bridge as mb  # noqa: WPS433
    return mb.MuseBridge(mb.live_runner()).ask(question)["text"]


def answer(text: str, ask=_default_ask) -> str:
    q = strip_mention(text)
    if not q:
        return WAIT
    try:
        with _lock:
            a = (ask(q) or "").strip()
    except Exception as e:  # noqa: BLE001  (BridgeStop 포함, adb 미설치/오프라인)
        print(f"[tg_muse] 연결 대기 사유: {type(e).__name__}: {e}", file=sys.stderr, flush=True)
        return WAIT
    return f"{TAG} {a}"[:3900] if a else WAIT


def start(text: str, reply, update_id: int | None = None, ask=_default_ask, background: bool = True):
    """중복 update_id 는 무시. 접수 후 스레드에서 답변 회신. 반환: 스레드|None."""
    if update_id is not None:
        if update_id in _seen:
            return None
        _seen.add(update_id)
    def work():
        reply(answer(text, ask))
    if not background:
        return work()
    t = threading.Thread(target=work, daemon=True)
    t.start()
    return t
