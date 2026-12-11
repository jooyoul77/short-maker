"""텔레그램 알림 3종 (#190). 토큰·chat_id 는 출력·로그·파일에 남기지 않는다.   python -m studio.queue.notify --test"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

from .model import LOCAL_DIR, ROOT, fmt, parse, read_json, write_json

KINDS = {"worker_down": "워커 다운", "queue_stall": "큐 정체", "dead_letter": "3회 연속 실패"}
REALERT = timedelta(minutes=60)
UNSET_MSG = "텔레그램 미설정 — 알림은 status.json 에만 기록"
KEYS = ("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID")


def credentials(root: Path = ROOT) -> tuple[str, str] | None:
    """env -> studio/.env -> config/telegram.json."""
    dot = {}
    try:
        for line in (root / "studio" / ".env").read_text(encoding="utf-8-sig").splitlines():
            k, sep, v = line.partition("=")
            if sep and k.strip() in KEYS:
                dot[k.strip()] = v.strip().strip("\"'")
    except OSError:
        pass
    cfg = read_json(root / "config" / "telegram.json", {}) or {}
    for s in (os.environ, dot, {KEYS[0]: str(cfg.get("bot_token") or ""), KEYS[1]: str(cfg.get("chat_id") or "")}):
        if s.get(KEYS[0]) and s.get(KEYS[1]):
            return s[KEYS[0]], s[KEYS[1]]
    return None


def send(kind: str, text: str) -> str:
    """-> 'ok:200' | 'fail:<코드>' | 'unset'."""
    cred = credentials()
    if not cred:
        return "unset"
    token, chat = cred
    data = urllib.parse.urlencode({"chat_id": chat, "text": text[:4096]}).encode()
    try:
        with urllib.request.urlopen(f"https://api.telegram.org/bot{token}/sendMessage", data=data, timeout=10) as r:
            return f"ok:{r.status}"
    except urllib.error.HTTPError as e:
        return f"fail:{e.code}"
    except Exception as e:          # 예외 문구에 URL(토큰)이 섞일 수 있어 종류만
        return f"fail:{type(e).__name__}"


def alert(kind: str, title: str, lines: list[str], local_dir: Path | None = None, now: datetime | None = None,
          force: bool = False, sender=None, log=print, cause: str | None = None) -> bool:
    """알림 1건: 같은 종류·원인은 60분에 1회(force 제외). alerts.jsonl 에 남기고 텔레그램을 시도한다."""
    if kind not in KINDS:
        raise ValueError(f"알림 종류는 3개뿐입니다: {kind}")
    local = Path(local_dir or LOCAL_DIR)
    now = now or datetime.now()
    last_path = local / "alert_last.json"
    last = read_json(last_path, {}) or {}
    key = f"{kind}@{cause}" if cause else kind
    t = parse(last.get(key))
    if not force and t and now - t < REALERT:
        return False
    last[key] = fmt(now)
    write_json(last_path, last)
    body = "\n".join(lines[:5])
    try:
        with open(local / "alerts.jsonl", "a", encoding="utf-8") as fh:
            rec = {"at": fmt(now), "kind": kind, "text": f"{title} | {body}", **({"cause": cause} if cause else {})}
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except OSError:
        pass
    res = (sender or send)(kind, f"[shorts-maker] {title}\n{body}\n{fmt(now)}")
    if res == "unset":
        flag = local / "telegram_unconfigured.flag"
        if not flag.exists():
            try:
                flag.write_text(fmt(now), encoding="utf-8")
            except OSError:
                pass
            log(UNSET_MSG)
    elif str(res).startswith("fail"):
        log(f"텔레그램 전송 실패: {res}")
    return True


def main(argv=None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    ap = argparse.ArgumentParser(prog="python -m studio.queue.notify")
    ap.add_argument("--test", action="store_true")
    if not ap.parse_args(argv).test:
        ap.print_help()
        return 0
    if not credentials():
        print(f"미설정 (필요한 키: {', '.join(KEYS)})")
        return 0
    res = send("worker_down", f"[shorts-maker] 테스트 알림\n{fmt(datetime.now())}")
    print(f"설정 있음 ({', '.join(KEYS)}) · 전송 {res}")
    return 0 if res.startswith("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
