"""adb 연결 확인. 읽기 전용(폰에 아무 입력도 보내지 않는다)."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys


def adb_bin() -> str | None:
    return os.environ.get("ADB_PATH") or shutil.which("adb")


def adb(args: list[str], serial: str = "", timeout: int = 15) -> subprocess.CompletedProcess:
    cmd = [adb_bin() or "adb"] + (["-s", serial] if serial else []) + args
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout,
                          encoding="utf-8", errors="replace")


def list_devices() -> list[tuple[str, str]]:
    out = adb(["devices"]).stdout.splitlines()[1:]
    res = []
    for line in out:
        parts = line.split()
        if len(parts) >= 2:
            res.append((parts[0], parts[1]))
    return res


def device_model(serial: str) -> str:
    return adb(["shell", "getprop", "ro.product.model"], serial).stdout.strip()


def main() -> int:
    if not adb_bin():
        print("adb 없음: platform-tools 설치 후 PATH 또는 ADB_PATH 설정 (README_SETUP.md)")
        return 1
    devs = list_devices()
    if not devs:
        print("연결된 기기 없음: USB 디버깅 3단계 확인 (README_SETUP.md)")
        return 1
    for serial, state in devs:
        model = device_model(serial) if state == "device" else "-"
        print(f"{serial}\t{state}\t{model}")
        if state == "unauthorized":
            print("  → 폰 화면의 'USB 디버깅 허용'을 눌러 주세요")
    print("※ 메인 Z 폴드7 이 목록에 있으면 뽑으세요. 공폰 시리얼을 config.json 에 적습니다.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
