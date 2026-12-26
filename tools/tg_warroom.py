"""텔레그램 'AI 편집국' 토픽 ↔ Test/ai_warroom 서버(127.0.0.1:8765) 연동.

주제 1건 → POST /api/run(qwen3:14b·gemma4:12b, 최대 2라운드) → 완료까지 폴링 → 결론 카드 회신.
localhost 전용·외부 API 0회. 발행/승인 경로 없음. 서버 미기동이면 안내만 회신(자동 기동 안 함).
"""
from __future__ import annotations

import json
import threading
import time
import urllib.request

BASE = "http://127.0.0.1:8765"
MAX_ROUNDS = 2
POLL_SEC = 3
TIMEOUT_SEC = 1200


def _http(path: str, body: dict | None = None, timeout: int = 15) -> dict:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data, {"Content-Type": "application/json"} if data else {})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def format_card(card: dict, topic: str = "") -> str:
    f = lambda k: "\n".join(f"- {x}" for x in card.get(k) or []) or "- (없음)"
    head = f"🏛 AI 편집국 결론{(' — ' + topic[:60]) if topic else ''}"
    return (f"{head}\n\n[결정 사항]\n{f('decisions')}\n\n[다음 액션]\n{f('actions')}\n\n"
            f"[미확인 팩트]\n{f('unverified')}\n\n(메모 전용 · 발행 승인은 PC 터미널에서만)")[:3900]


def run_round(topic: str, http=_http, sleep=time.sleep, timeout: int = TIMEOUT_SEC) -> str:
    """라운드 실행 → 회신 텍스트. 실패도 문자열로 반환(예외 없음)."""
    try:
        jid = http("/api/run", {"topic": topic[:200], "rounds": MAX_ROUNDS})["id"]
    except Exception:  # noqa: BLE001
        return "AI 편집국 서버(127.0.0.1:8765)에 연결할 수 없습니다. PC에서 warroom.py serve 를 켜 주세요."
    waited = 0
    while waited <= timeout:
        try:
            job = http(f"/api/job/{jid}")
        except Exception:  # noqa: BLE001
            job = {}
        if job.get("done"):
            if job.get("error") or not job.get("card"):
                return "AI 편집국 실행 실패 — 서버 로그를 확인해 주세요."
            return format_card(job["card"], topic)
        sleep(POLL_SEC)
        waited += POLL_SEC
    return "AI 편집국 응답 시간 초과(20분)."


def start(topic: str, reply, run=run_round, background: bool = True):
    """폴러를 막지 않도록 스레드로 실행. 접수 안내 1줄 → 완료 시 카드 회신."""
    def work():
        reply(run(topic))
    reply("편집국 회의 시작합니다 (최대 2라운드)…")
    if not background:
        return work()
    t = threading.Thread(target=work, daemon=True)
    t.start()
    return t
