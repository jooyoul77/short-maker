"""공폰에 APK 배포: install -r → 앱 실행(monkey) → logcat 에러 20줄 → JSON 요약.

기본은 드라이런(폰에 아무것도 안 함). --install 을 명시해야만 설치한다.
메인 Z 폴드7(모델/시리얼)은 설정과 무관하게 하드 차단.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import adb_check  # noqa: E402

CONFIG = HERE / "config.json"
HARD_BLOCKED_MODELS = ["SM-F966", "Fold7", "Z Fold7", "ZFold7"]


def load_config() -> dict:
    cfg = {"device_serial": "", "blocked_models": [], "blocked_serials": []}
    if CONFIG.exists():
        cfg.update(json.loads(CONFIG.read_text(encoding="utf-8-sig")))
    return cfg


def blocked_reason(model: str, serial: str, cfg: dict) -> str:
    """차단 사유 반환(없으면 빈 문자열). 하드코딩 목록은 설정으로 해제 불가."""
    models = HARD_BLOCKED_MODELS + list(cfg.get("blocked_models", []))
    low = model.lower().replace(" ", "")
    for b in models:
        if b.lower().replace(" ", "") in low:
            return f"메인 폰 모델 차단: {model}"
    if serial and serial in cfg.get("blocked_serials", []):
        return f"차단 시리얼: {serial}"
    return ""


def run(args, adb=adb_check.adb, adb_exists=None, cfg=None) -> dict:
    cfg = load_config() if cfg is None else cfg
    install = bool(args.install)
    summary = {"mode": "install" if install else "dry-run", "apk": str(args.apk),
               "package": args.package, "serial": "", "model": "", "ok": False,
               "blocked": "", "steps": [], "errors": []}
    plan = ["adb install -r", "monkey 실행" if args.package else "실행 생략(--package 없음)",
            "logcat 에러 20줄"]
    has_adb = (adb_check.adb_bin() is not None) if adb_exists is None else adb_exists
    if not has_adb:
        summary["errors"].append("adb 없음 (setup_platform_tools.py 참고)")
        summary["steps"] = [f"[계획] {p}" for p in plan]
        summary["ok"] = not install  # 드라이런은 adb 없이도 계획 출력 성공
        return summary
    serial = args.serial or cfg.get("device_serial", "")
    devs = [(s, st) for s, st in _devices(adb) if st == "device"]
    if not serial:
        if len(devs) == 1:
            serial = devs[0][0]
        elif devs:
            summary["errors"].append("기기가 여러 대: --serial 또는 config.json device_serial 지정")
            return summary
    if serial:
        summary["serial"] = serial
        summary["model"] = adb_check.device_model(serial) if adb is adb_check.adb else \
            adb(["shell", "getprop", "ro.product.model"], serial).stdout.strip()
        why = blocked_reason(summary["model"], serial, cfg)
        if why:
            summary["blocked"] = why
            summary["errors"].append(why)
            return summary
    elif install:
        summary["errors"].append("연결된 기기 없음")
        return summary
    if not install:
        summary["steps"] = [f"[계획] {p}" for p in plan]
        summary["ok"] = True
        return summary
    if not Path(args.apk).is_file():
        summary["errors"].append(f"APK 없음: {args.apk}")
        return summary
    r = adb(["install", "-r", str(args.apk)], serial, 180)
    summary["steps"].append("install: " + (r.stdout.strip() or r.stderr.strip())[-200:])
    if "Success" not in r.stdout:
        summary["errors"].append("설치 실패")
        return summary
    if args.package:
        adb(["logcat", "-c"], serial)
        m = adb(["shell", "monkey", "-p", args.package, "-c",
                 "android.intent.category.LAUNCHER", "1"], serial, 30)
        summary["steps"].append("monkey rc=%s" % m.returncode)
        lg = adb(["logcat", "-d", "-t", "500", "*:E"], serial, 30).stdout.splitlines()
        summary["logcat_errors"] = [ln for ln in lg if ln.strip()][-20:]
    summary["ok"] = True
    return summary


def _devices(adb):
    if adb is adb_check.adb:
        return adb_check.list_devices()
    res = []
    for line in adb(["devices"]).stdout.splitlines()[1:]:
        p = line.split()
        if len(p) >= 2:
            res.append((p[0], p[1]))
    return res


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--apk", default="app-debug.apk")
    ap.add_argument("--package", default="")
    ap.add_argument("--serial", default="")
    ap.add_argument("--install", action="store_true", help="명시해야만 실제 설치")
    ap.add_argument("--dry-run", action="store_true", help="기본값(명시용)")
    a = ap.parse_args(argv)
    if a.dry_run:
        a.install = False
    s = run(a)
    print(json.dumps(s, ensure_ascii=False, indent=2))
    return 0 if s["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
