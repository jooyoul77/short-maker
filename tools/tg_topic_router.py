"""텔레그램 토픽(방)별 답장 라우팅 + 방별 피드 표준 양식.

기존 tools/telegram_bridge.py 폴러(getUpdates 단일 인스턴스)에 합쳐 쓴다 — 새 폴러를 만들지 않는다(409 방지).
- 화이트리스트: chat.id == TELEGRAM_CHAT_ID 이고 from.id ∈ TELEGRAM_OWNER_USER_ID(쉼표 목록). 둘 다 맞아야 처리.
  owner user id 가 없으면 그룹에서는 fail-closed(전부 무시).
- 라우팅: message_thread_id → TG_TOPIC_* 이름.
  preview → "[텔레그램 검수]" + logs/pickle_ping/latest.log / chat → "[텔레그램 메모]"
  publish → "[텔레그램 메모]"(메모·요청 기록만, 승인·가드 우회 절대 없음) + 1줄 안내 회신
  warroom → AI 편집국(127.0.0.1:8765) 라운드 실행 후 결론 카드를 같은 토픽에 회신(tools/tg_warroom.py). 미설정 시 chat 폴백.
  claude_direct(🛠️ 클로 직통) → 피클 거치지 않고 클로드 큐(lane side)로 직통 접수, 완료 요약은 같은 방으로 회신.
  ops/alerts → 피드 전용(답장은 메모로만 기록).
- dry-run 기본: TG_ROUTE_LIVE=1 일 때만 실제 댓글·회신. 토큰·chat_id 값은 출력하지 않는다.
"""
from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PICKLE_LOG = ROOT / "logs" / "pickle_ping" / "latest.log"
TOPIC_KEYS = {"alerts": "TG_TOPIC_ALERTS", "preview": "TG_TOPIC_PREVIEW", "publish": "TG_TOPIC_PUBLISH",
              "ops": "TG_TOPIC_OPS", "chat": "TG_TOPIC_CHAT", "warroom": "TG_TOPIC_WARROOM", "lab": "TG_TOPIC_LAB",
              "claude_direct": "TG_TOPIC_CLAUDE_DIRECT", "pickle_claude": "TG_TOPIC_PICKLE_CLAUDE"}
TAGS = {"pickle_claude": "[텔레그램 피클↔클로]","preview": "[텔레그램 검수]", "chat": "[텔레그램 메모]", "publish": "[텔레그램 메모]",
        "ops": "[텔레그램 메모]", "alerts": "[텔레그램 메모]", "warroom": "[텔레그램 편집국]", "lab": "[텔레그램 메모]",
        "claude_direct": "[텔레그램 클로직통]"}
PUBLISH_NOTICE = "메모로만 기록했습니다. 발행 승인은 PC 터미널(owner TTY)에서만 됩니다."


def live(env: dict | None = None) -> bool:
    return str((env if env is not None else os.environ).get("TG_ROUTE_LIVE", "")).strip() == "1"


def owner_users(env: dict | None = None) -> set[str]:
    raw = (env or os.environ).get("TELEGRAM_OWNER_USER_ID", "")
    return {x.strip() for x in str(raw).split(",") if x.strip()}


def is_allowed(msg: dict, owner_chat: str, users: set[str]) -> bool:
    """chat·from 둘 다 일치해야 True. users 비면 그룹(음수 chat)은 거부, DM 은 chat==from 일 때만."""
    chat_id = str(msg.get("chat", {}).get("id", ""))
    if not owner_chat or chat_id != str(owner_chat):
        return False
    frm = msg.get("from") or {}
    if frm.get("is_bot"):
        return False
    uid = str(frm.get("id", ""))
    if not uid:
        return False
    if users:
        return uid in users
    return not chat_id.startswith("-") and uid == chat_id


def topic_map(env: dict | None = None) -> dict[str, str]:
    """thread id(문자열) → 토픽 이름."""
    src = env if env is not None else os.environ
    return {str(src[k]).strip(): n for n, k in TOPIC_KEYS.items()
            if str(src.get(k, "")).strip().isdigit()}


def topic_of(msg: dict, tmap: dict[str, str]) -> str:
    """답장이 속한 토픽. thread 없음/미등록 → chat(자유 메모)."""
    tid = msg.get("message_thread_id")
    if tid is None and isinstance(msg.get("reply_to_message"), dict):
        tid = msg["reply_to_message"].get("message_thread_id")
    return tmap.get(str(tid), "chat") if tid is not None else "chat"


def route(msg: dict, tmap: dict[str, str]) -> dict:
    """{'topic','tag','comment','pickle','notice'} — 부작용 없는 순수 함수."""
    topic = topic_of(msg, tmap)
    text = (msg.get("text") or "").strip()
    tag = TAGS[topic]
    return {"topic": topic, "tag": tag, "comment": f"{tag} {text}",
            "pickle": topic == "preview",
            "notice": PUBLISH_NOTICE if topic == "publish" else ""}


def write_pickle(line: str, path: Path = PICKLE_LOG) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(f"{datetime.now():%Y-%m-%dT%H:%M:%S} [TG_REVIEW] {line[:300]}\n")


# ── 방별 피드 표준 양식 ──────────────────────────────────────────
def feed_preview(name: str, length: str, passed: bool, reason: str = "") -> str:
    ok = "검증 통과" if passed else f"검증 제외{(' · ' + reason) if reason else ''}"
    return f"🎬 {name} · {length} · {ok}\n답장: OK / 수정: ~"


def feed_publish(name: str, kind: str = "승인 대기") -> str:
    return f"📤 {name} · {kind}\n승인은 PC 터미널에서만 가능 (여기 답장은 메모로만 기록)"


def feed_ops(name: str, state: str, eta: str = "-", waiting: int = 0) -> str:
    return f"⚙️ {name} · {state} · ETA {eta} · 대기 {waiting}건"


def feed_alert(cause: str, scope: str, next_action: str, retries: int = 0) -> str:
    return f"🚨 {cause}\n영향: {scope} · 재시도 {retries}회 정지\n다음: {next_action}"


def feed_lab(title: str, result: str, detail: str = "", ref: str = "") -> str:
    """LAB·테스트 방: 한글 제목 + 핵심 1줄이 맨 위, 영어 파일명·경로는 맨 아래(ref)로."""
    lines = [f"🧪 [테스트] {title}", f"결과: {result}"]
    if detail:
        lines.append(detail)
    if ref:
        lines.append(f"참고: {ref}")
    return "\n".join(lines)


def feed_chat(text: str) -> str:
    return f"💬 {text}\n답장하면 피클 창으로 바로 전달됩니다"
