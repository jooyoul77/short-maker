"""다이브용 크롬 디버깅 기동: 평소 쓰는 프로필 그대로 + 디버그 포트 9333.

크롬이 이미 떠 있으면 건드리지 않고 멈춘다(주열님이 직접 닫은 뒤 실행).
크롬 136+ 는 기본 프로필 경로에 디버그 포트를 거부하므로, 같은 폴더를 가리키는 정션(chrome_dive_profile)으로 연다.
shortcut: 정션이 막히면 별도 프로필 복사 방식으로 전환(로그인 1회 필요).
"""
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

PORT = 9333
REAL = Path(os.environ["LOCALAPPDATA"]) / "Google" / "Chrome" / "User Data"
JUNCTION = Path(__file__).resolve().parents[1] / "chrome_dive_profile"
CHROME = Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe")


def chrome_running():
    out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq chrome.exe"], capture_output=True, text=True).stdout
    return "chrome.exe" in out.lower()


def version():
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json/version", timeout=2) as r:
            return json.load(r)
    except Exception:
        return None


def main():
    if version():
        print(json.dumps({"ok": True, "already": True, "port": PORT}))
        return 0
    if chrome_running():
        print(json.dumps({"ok": False, "reason": "chrome_running_close_it_first"}))
        return 2
    if not JUNCTION.exists():
        subprocess.run(["cmd", "/c", "mklink", "/J", str(JUNCTION), str(REAL)], check=True, capture_output=True)
    log = open(JUNCTION.parent / "logs" / "dive_chrome.log", "ab")
    flags = 0x00000008 | 0x00000200      # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    subprocess.Popen([str(CHROME), f"--remote-debugging-port={PORT}", f"--user-data-dir={JUNCTION}",
                      f"--remote-allow-origins=http://127.0.0.1:{PORT}", "--restore-last-session"],
                     stdout=log, stderr=log, creationflags=flags)
    for _ in range(20):
        time.sleep(1)
        v = version()
        if v:
            print(json.dumps({"ok": True, "port": PORT, "browser": v.get("Browser")}))
            return 0
    print(json.dumps({"ok": False, "reason": "port_not_open(크롬 정책이 막았을 수 있음)"}))
    return 2


if __name__ == "__main__":
    sys.exit(main())
