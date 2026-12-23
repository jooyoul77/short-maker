"""스케줄 자가복구: 오늘 시간이 지난 슬롯인데 성공 기록(runs.jsonl)이 없으면 재실행한다. 발행은 하지 않는다(초안까지).
python -m blog_auto.watchdog [--check] [--max-retry 2] [--grace-min 20]
run_blog_auto.bat 이 `--due` 직후 매번 호출한다. 작업 스케줄러가 꺼진 날도 다음 트리거(10:30·15:00·19:30)에 따라잡는다.
작업 스케줄러 자체가 6일 멈춘 경우를 위해 heartbeat.json 도 남긴다(미갱신이면 alert)."""
from __future__ import annotations

import argparse
import sys
from datetime import datetime, timedelta

from . import alert, config, ledger, slots

HEARTBEAT = config.STATE_DIR / "heartbeat.json"
AUTO_SLOTS = ("blogger_0800", "naver_1030", "naver_1500", "naver_1930", "magazine_sat")


def missed(now: datetime, cfg: dict, runs: list[dict], *, max_retry=2, grace_min=20) -> list[str]:
    """시간창 + grace 가 지났고 오늘 성공 실행이 없으며 재시도 한도가 남은 슬롯."""
    day, out = now.strftime("%Y-%m-%d"), []
    if not cfg.get("enabled", False) or cfg.get("kill_switch", False):
        return out
    for s in AUTO_SLOTS:
        sc = cfg.get("slots", {}).get(s)
        if not sc or sc.get("enabled") is False:
            continue
        wk = sc.get("weekday")
        if wk is not None and now.weekday() != wk:
            continue
        af = slots.active_from(s, cfg)
        if af and now < af:
            continue
        if now < slots.slot_time(s, now, cfg) + timedelta(minutes=int(sc.get("window_min", 10)) + grace_min):
            continue
        if ledger.run_ok(day, s, runs) or ledger.is_published(day, s):
            continue
        if ledger.run_count(day, s, runs) >= 1 + max_retry:
            continue
        out.append(s)
    return out


def beat(now: datetime) -> None:
    config.write_json(HEARTBEAT, {"at": now.strftime("%Y-%m-%d %H:%M:%S")})


def stale_hours(now: datetime, path=None) -> float | None:
    d = config.read_json(path or HEARTBEAT, {}) or {}
    try:
        return (now - datetime.fromisoformat(d["at"])).total_seconds() / 3600
    except (KeyError, ValueError, TypeError):
        return None


def main(argv=None, *, runner=None, now=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="재실행 없이 누락 슬롯만 출력")
    ap.add_argument("--max-retry", type=int, default=2)
    ap.add_argument("--grace-min", type=int, default=20)
    a = ap.parse_args(argv)
    now = now or config.now_kst()
    runs = ledger.read(ledger.RUNS)
    todo = missed(now, config.load_schedule(), runs, max_retry=a.max_retry, grace_min=a.grace_min)
    beat(now)
    print("누락 슬롯:", todo or "없음", flush=True)
    if a.check or not todo:
        return 0
    from . import run as run_mod
    for s in todo[:1]:                      # 한 번에 한 슬롯(무료 LLM 쿼터·락 보호)
        e = (runner or run_mod.run_slot)(s, now, publish=False, force=True)
        print(f"재실행 {s} → {e.get('state')} {e.get('error_code', '')}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
