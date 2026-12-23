"""공폰 전용 포인트 적립 보조 (공식 링크 열기 + 화면 상태 확인). 기본 드라이런, --run 으로만 실행.

로그인/2FA/캡차는 건드리지 않는다. 이상 화면이면 즉시 멈추고 텔레그램 알림.
"""
from __future__ import annotations

import argparse
import json
import random
import re
import sys
import time
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent.parent / "tools"))
import adb_check  # noqa: E402

CONFIG = HERE / "config.json"
STATE = HERE / "state.json"
DEFAULTS = {"device_serial": "", "daily_limit": 5, "wait_min": 3, "wait_max": 8,
            "blocked_models": ["SM-F966", "Fold7"], "links": []}
ANOMALY = re.compile(r"캡차|captcha|자동입력 방지|보안문자|로그인|login|비밀번호|인증|본인확인|"
                     r"비정상|이용 제한|차단|robot|로봇", re.I)


def load_config() -> dict:
    cfg = dict(DEFAULTS)
    if CONFIG.exists():
        cfg.update(json.loads(CONFIG.read_text(encoding="utf-8-sig")))
    return cfg


def today_count() -> int:
    try:
        s = json.loads(STATE.read_text(encoding="utf-8"))
        return s.get("count", 0) if s.get("date") == str(date.today()) else 0
    except (OSError, ValueError):
        return 0


def bump_count(n: int) -> None:
    STATE.write_text(json.dumps({"date": str(date.today()), "count": n}), encoding="utf-8")


def alert(msg: str) -> None:
    print("[ALERT]", msg)
    try:
        from telegram_notify import send_text
        send_text("[공폰 도우미] " + msg)
    except Exception as e:  # 알림 실패는 비차단
        print("텔레그램 알림 실패:", type(e).__name__)


def screen_text(serial: str) -> str:
    adb_check.adb(["shell", "uiautomator", "dump", "/sdcard/_ph.xml"], serial, 25)
    return adb_check.adb(["shell", "cat", "/sdcard/_ph.xml"], serial, 15).stdout


def pause(cfg: dict) -> None:
    t = random.uniform(cfg["wait_min"], cfg["wait_max"])
    print(f"  대기 {t:.1f}s")
    time.sleep(t)


def pick_device(cfg: dict) -> str | None:
    devs = [s for s, st in adb_check.list_devices() if st == "device"]
    serial = cfg["device_serial"]
    if serial:
        return serial if serial in devs else None
    return devs[0] if len(devs) == 1 else None


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--run", action="store_true", help="실제 실행(없으면 드라이런)")
    args = ap.parse_args()
    cfg = load_config()
    cfg["wait_min"] = max(cfg["wait_min"], 3)  # 하한 고정
    cfg["wait_max"] = max(cfg["wait_max"], cfg["wait_min"])
    mode = "RUN" if args.run else "DRY-RUN"
    print(f"모드 {mode} / 링크 {len(cfg['links'])}개 / 오늘 {today_count()}/{cfg['daily_limit']}")
    if not cfg["links"]:
        print("config.json 의 links 가 비어 있음 (config.example.json 참고)")
        return 1
    if not args.run:
        for u in cfg["links"][: cfg["daily_limit"]]:
            print(f"  [dry] 열기 {u} → 화면 확인")
        print("실제 실행은 --run")
        return 0
    if not adb_check.adb_bin():
        print("adb 없음 (README_SETUP.md)")
        return 1
    serial = pick_device(cfg)
    if not serial:
        print("기기 1대 확정 불가: config.json device_serial 을 지정하세요 (adb_check.py)")
        return 1
    model = adb_check.device_model(serial)
    if any(b.lower() in model.lower() for b in cfg["blocked_models"]):
        alert(f"메인 폰({model}) 감지 — 실행 거부")
        return 2
    count = today_count()
    for u in cfg["links"]:
        if count >= cfg["daily_limit"]:
            print("하루 상한 도달 — 종료")
            break
        print(f"열기 {u}")
        adb_check.adb(["shell", "am", "start", "-a", "android.intent.action.VIEW", "-d", u], serial)
        count += 1
        bump_count(count)
        pause(cfg)
        m = ANOMALY.search(screen_text(serial))
        if m:
            alert(f"이상 화면 감지('{m.group(0)}') — 즉시 중단. 공폰에서 직접 확인해 주세요")
            return 3
    print(f"완료 (오늘 {count}/{cfg['daily_limit']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
