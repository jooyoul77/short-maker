"""텔레그램 포럼 토픽 점검·생성·매핑. 토큰·chat_id 값은 출력하지 않는다.

  python scripts/tg_topic_setup.py            # 점검만 (포럼 여부·봇 권한)
  python scripts/tg_topic_setup.py --create   # 토픽 5개 생성 → studio/.env 의 TG_TOPIC_* 기록 → 테스트 1줄씩

전제(주열님 1회): 그룹 만들기 → 설정>토픽 켜기 → 봇을 관리자(토픽 관리 권한)로 초대 후
TELEGRAM_CHAT_ID 를 그 그룹 id 로 교체(또는 봇에게 getUpdates 로 확인).
이미 TG_TOPIC_* 가 있는 키는 건너뛴다(중복 생성 방지).
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import telegram_notify as tn  # noqa: E402

TOPICS = [("TG_TOPIC_ALERTS", "🚨 알림(실패·보안)"), ("TG_TOPIC_PREVIEW", "🎬 검수 미리보기"),
          ("TG_TOPIC_PUBLISH", "📤 발행·승인"), ("TG_TOPIC_OPS", "⚙️ 운영 로그"),
          ("TG_TOPIC_CHAT", "💬 작업 보고"), ("TG_TOPIC_PICKLE_CLAUDE", "🤝 피클↔클로")]


def api(tok: str, method: str, body: dict | None = None) -> dict:
    data = json.dumps(body or {}).encode()
    req = urllib.request.Request(tn.API.format(token=tok, method=method), data=data,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        try:
            return json.loads(e.read())
        except ValueError:
            return {"ok": False, "description": f"http {e.code}"}
    except Exception as e:
        return {"ok": False, "description": type(e).__name__}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--create", action="store_true")
    a = ap.parse_args()
    tok, cid = tn._creds()
    if not tok or not cid:
        print("NO_CREDENTIALS")
        return 2
    chat = api(tok, "getChat", {"chat_id": cid}).get("result") or {}
    ctype, forum = chat.get("type"), bool(chat.get("is_forum"))
    me = (api(tok, "getMe").get("result") or {}).get("id")
    mem = (api(tok, "getChatMember", {"chat_id": cid, "user_id": me}).get("result") or {})
    can = mem.get("status") == "creator" or bool(mem.get("can_manage_topics"))
    print(f"chat_type={ctype} is_forum={forum} bot_status={mem.get('status')} can_manage_topics={can}")
    if not (forum and can):
        print("NEED_HUMAN: 1)그룹 만들기 2)그룹 설정에서 '토픽' 켜기 3)봇을 관리자(토픽 관리 권한)로 초대 후 "
              "TELEGRAM_CHAT_ID 를 그 그룹으로 교체")
        return 1
    if not a.create:
        print("READY: --create 로 토픽 생성 가능")
        return 0
    cur = tn._read_env()
    for key, name in TOPICS:
        if str(cur.get(key, "")).strip().isdigit():
            print(f"{key}: 이미 설정됨, 건너뜀")
            continue
        r = api(tok, "createForumTopic", {"chat_id": cid, "name": name})
        tid = (r.get("result") or {}).get("message_thread_id")
        if not tid:
            print(f"{key}: 생성 실패 {r.get('description')}")
            continue
        tn._set_env_key(key, str(tid), tn.ENV_PATH)
        ok = tn.send_text(f"[TEST] {name} 토픽 연결 확인", thread_id=int(tid))
        print(f"{key}: 생성·기록 완료, 테스트 발송={ok}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
