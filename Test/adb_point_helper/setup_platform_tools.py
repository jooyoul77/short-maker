"""PC 에 adb(Android Platform Tools) 설치 여부만 점검한다. 다운로드·실행·설치는 하지 않는다."""
from __future__ import annotations

import subprocess
import sys

import adb_check

OFFICIAL_URL = "https://developer.android.com/tools/releases/platform-tools"


def check() -> dict:
    path = adb_check.adb_bin()
    res = {"installed": bool(path), "path": path or "", "version": "", "official_url": OFFICIAL_URL}
    if path:
        try:
            out = subprocess.run([path, "version"], capture_output=True, text=True, timeout=10,
                                 encoding="utf-8", errors="replace").stdout
            res["version"] = out.splitlines()[0] if out else ""
        except (OSError, subprocess.SubprocessError):
            res["installed"] = False
    return res


def main() -> int:
    r = check()
    if r["installed"]:
        print(f"adb OK: {r['path']} ({r['version']})")
        return 0
    print("adb 없음. 공식 페이지에서 직접 받아 압축을 푼 뒤 PATH 또는 ADB_PATH 를 설정하세요:")
    print("  " + OFFICIAL_URL)
    print("※ 이 도구는 아무것도 자동으로 내려받거나 실행하지 않습니다.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
