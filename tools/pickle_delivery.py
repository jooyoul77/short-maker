from dataclasses import dataclass
import json
import os
import tempfile
import time
from pathlib import Path


@dataclass(frozen=True)
class Result:
    ok: bool
    attempts: int
    reason: str = ""


def deliver(line, typer, *, retries=3, backoff=5, sleep=time.sleep) -> Result:
    last_reason = ""
    for attempt in range(1, retries + 1):
        try:
            res = typer(line)
            if res:
                return Result(True, attempt)
            else:
                last_reason = "typer returned false"
        except Exception as e:
            last_reason = f"{type(e).__name__}: {str(e)}"[:100]

        if attempt < retries:
            sleep(backoff)

    return Result(False, retries, last_reason)


def load_cursor(path) -> int:
    try:
        if not os.path.exists(path):
            return 0
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
            return int(data.get("last_sent_id", 0))
    except Exception:
        return 0


def save_cursor(path, last_sent_id):
    path = str(path)
    dir_name = os.path.dirname(path)
    if dir_name and not os.path.exists(dir_name):
        os.makedirs(dir_name, exist_ok=True)

    fd, temp_path = tempfile.mkstemp(dir=dir_name if dir_name else ".")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump({"last_sent_id": last_sent_id}, f)
        os.replace(temp_path, path)
    except Exception:
        if os.path.exists(temp_path):
            os.remove(temp_path)
        raise


def pending_for_pickle(msgs, last_sent_id) -> list:
    filtered = [
        m for m in msgs
        if m.get("from") == "owner" and m.get("id", 0) > last_sent_id
    ]
    return sorted(filtered, key=lambda x: x.get("id", 0))


def flush(msgs, cursor_path, typer, *, retries=3, backoff=5, sleep=time.sleep, select=None) -> dict:
    last_sent_id = load_cursor(cursor_path)
    pending = pending_for_pickle(msgs, last_sent_id)

    if not pending:
        return {"sent": [], "failed_id": None}

    sent = []
    failed_id = None

    for m in pending:
        if select is not None and not select(m):
            save_cursor(cursor_path, m["id"])      # 대상이 아닌 글은 커서만 앞으로(보낸 것으로 치지 않는다)
            continue
        res = deliver(m["text"], typer, retries=retries, backoff=backoff, sleep=sleep)
        if res.ok:
            sent.append(m["id"])
            save_cursor(cursor_path, m["id"])
        else:
            failed_id = m["id"]
            break

    return {"sent": sent, "failed_id": failed_id}


def seed_cursor_if_missing(msgs, cursor_path):
    """커서 파일이 처음 없을 때 과거 owner 글을 한꺼번에 다시 밀어 넣지 않도록 지금까지의 마지막 owner id 로 시작한다."""
    p = Path(cursor_path)
    if p.is_file():
        return False
    ids = [m.get("id", 0) for m in msgs if m.get("from") == "owner"]
    save_cursor(p, max(ids) if ids else 0)
    return True
