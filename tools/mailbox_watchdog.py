import argparse
import json
import time
import urllib.request
from pathlib import Path

BOX = Path(r"D:\shorts-maker\state\mailbox\mailbox.jsonl")
STATE = Path(r"D:\shorts-maker\state\mailbox\watchdog_state.json")

AI_SENDERS = {"pickle", "worker_claude", "desktop_claude"}


def load_msgs(path=BOX):
    path = Path(path)
    if not path.is_file():
        return []
    msgs = []
    try:
        with open(path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    msgs.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
    except Exception:
        pass
    return msgs


def pending_unanswered(msgs, *, now, wait=30.0, notified=()):
    notified_set = set(notified)
    owner_ids = []
    
    for m in msgs:
        if m.get("from") == "owner":
            owner_ids.append(m.get("id"))
            
    owner_ids.sort()
    pending = []
    
    for oid in owner_ids:
        if oid in notified_set:
            continue
            
        owner_msg = next((m for m in msgs if m.get("id") == oid), None)
        if not owner_msg:
            continue
            
        if (now - owner_msg.get("t", 0)) < wait:
            continue
            
        has_reply = False
        for m in msgs:
            if m.get("id", 0) > oid and m.get("from") in AI_SENDERS:
                has_reply = True
                break
                
        if not has_reply:
            pending.append(oid)
            
    return sorted(pending)


def notice_text(owner_id, wait):
    return (
        f"주열님 글 id {owner_id} 에 {wait}초째 응답이 없습니다. "
        "피클·워커 클로·데스크톱 클로 중 누구든 답해 주세요. (정보 알림, 지시 아님)"
    )


def post_notice(text, port=8788, cred=None):
    url = f"http://127.0.0.1:{port}/msg"
    payload = {
        "from": "system",
        "to": "all",
        "type": "status",
        "text": text,
    }
    data = json.dumps(payload).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    if cred:
        headers["Authorization"] = f"Bearer {cred}"

    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status == 200
    except Exception:
        return False


def load_state(path=STATE):
    path = Path(path)
    if not path.is_file():
        return set()
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
            return set(data.get("notified", []))
    except Exception:
        return set()


def save_state(notified, path=STATE):
    path = Path(path)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"notified": sorted(list(notified))}, f)
    except Exception:
        pass


def _single_instance(lock_path):
    """잠금 파일을 연 채로 프로세스가 사는 동안 유지한다(윈도: 같은 파일을 두 번째로 열면 거부). 성공하면 True."""
    import os
    try:
        lock_path = Path(lock_path)
        lock_path.parent.mkdir(parents=True, exist_ok=True)
        if lock_path.exists():
            lock_path.unlink()                         # 죽은 프로세스가 남긴 잠금이면 지워진다, 살아 있으면 PermissionError
        fd = os.open(str(lock_path), os.O_CREAT | os.O_EXCL | os.O_RDWR)
        globals()["_LOCK_FD"] = fd                     # 종료 때까지 열어 둔다
        return True
    except OSError:
        return False


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--interval", type=float, default=5.0)
    parser.add_argument("--wait", type=float, default=30.0)
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()

    if not args.once and not _single_instance(STATE.with_suffix(".lock")):
        return                                         # 이미 감시 데몬이 돌고 있다

    cred = None
    try:
        from tools.mini_bridge_api import load_token
        cred = load_token()
    except Exception:
        pass

    try:   # 켤 때 이미 있던 미응답 글은 알림 대상에서 제외(과거 글 알림 폭주 방지)
        seeded = load_state(STATE) | set(pending_unanswered(load_msgs(BOX), now=time.time(), wait=0))
        save_state(seeded, STATE)
    except Exception:
        pass

    while True:
        try:
            msgs = load_msgs(BOX)
            notified = load_state(STATE)
            now = time.time()

            pending = pending_unanswered(msgs, now=now, wait=args.wait, notified=notified)
            
            for owner_id in pending:
                if owner_id in load_state(STATE):      # 다른 반복·인스턴스가 방금 알렸으면 건너뜀(같은 알림 2번 방지)
                    continue
                text = notice_text(owner_id, args.wait)
                success = post_notice(text, port=8788, cred=cred)
                if success:
                    notified.add(owner_id)
                    save_state(notified, STATE)
        except Exception:
            pass

        if args.once:
            break

        time.sleep(args.interval)


if __name__ == "__main__":
    main()
