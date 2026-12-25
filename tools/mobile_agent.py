"""무선 안드로이드(S10+) 자동화 공용 모듈 — adb 래퍼.

안전 규칙: 결제·은행·메신저·비밀번호·계정설정·앱삭제·로그인 시도 금지.
키 입력은 SAFE_KEYS(HOME/BACK/WAKEUP)만 허용한다.
CLI: python tools/mobile_agent.py smoke
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

DEVICE = os.environ.get("MOBILE_AGENT_DEVICE", "192.168.219.119:5555")
ADB = os.environ.get("MOBILE_AGENT_ADB") or (
    r"C:\Users\ohjoo\AppData\Local\Microsoft\WinGet\Packages"
    r"\Google.PlatformTools_Microsoft.Winget.Source_8wekyb3d8bbwe\platform-tools\adb.exe"
)
SAFE_KEYS = {"HOME": "KEYCODE_HOME", "BACK": "KEYCODE_BACK", "WAKEUP": "KEYCODE_WAKEUP"}
_URL_RE = re.compile(r"^https?://[^\s\"'`$;&|<>\\]+$")


def _adb(args: list[str], timeout: int = 30, binary: bool = False, serial: bool = True):
    cmd = [ADB] + (["-s", DEVICE] if serial else []) + args
    r = subprocess.run(cmd, capture_output=True, timeout=timeout)
    if binary:
        return r.returncode, r.stdout
    return r.returncode, (r.stdout + r.stderr).decode("utf-8", "replace").strip()


def connect() -> bool:
    _adb(["connect", DEVICE], serial=False)
    rc, out = _adb(["get-state"])
    return rc == 0 and out.strip() == "device"


def parse_status(battery: str, size: str, power: str) -> dict:
    lvl = re.search(r"level:\s*(\d+)", battery)
    chg = re.search(r"status:\s*(\d+)", battery)
    sz = re.search(r"(\d+)x(\d+)", size)
    on = bool(re.search(r"mWakefulness=Awake|Display Power: state=ON", power))
    return {
        "battery": int(lvl.group(1)) if lvl else None,
        "charging": (chg.group(1) == "2") if chg else None,
        "resolution": f"{sz.group(1)}x{sz.group(2)}" if sz else None,
        "screen_on": on,
    }


def status() -> dict:
    return parse_status(
        _adb(["shell", "dumpsys", "battery"])[1],
        _adb(["shell", "wm", "size"])[1],
        _adb(["shell", "dumpsys", "power"], timeout=45)[1],
    )


def screenshot(out_path) -> Path:
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    rc, data = _adb(["exec-out", "screencap", "-p"], binary=True, timeout=45)
    if rc != 0 or not data.startswith(b"\x89PNG"):
        raise RuntimeError("screencap failed")
    out.write_bytes(data)
    return out


def parse_ui(xml_text: str) -> list[dict]:
    items = []
    for n in ET.fromstring(xml_text).iter("node"):
        text, desc = n.get("text", ""), n.get("content-desc", "")
        if not (text or desc):
            continue
        m = re.match(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]", n.get("bounds", ""))
        b = [int(x) for x in m.groups()] if m else None
        items.append({
            "text": text, "desc": desc, "class": n.get("class", ""),
            "clickable": n.get("clickable") == "true", "bounds": b,
            "center": [(b[0] + b[2]) // 2, (b[1] + b[3]) // 2] if b else None,
        })
    return items


def ui_dump() -> list[dict]:
    _adb(["shell", "uiautomator", "dump", "/sdcard/_ui.xml"], timeout=45)
    rc, xml = _adb(["exec-out", "cat", "/sdcard/_ui.xml"], binary=True)
    return parse_ui(xml.decode("utf-8", "replace"))


def open_url(url: str) -> bool:
    if not _URL_RE.match(url):
        raise ValueError(f"unsafe url: {url!r}")
    rc, _ = _adb(["shell", "am", "start", "-a", "android.intent.action.VIEW", "-d", f"'{url}'"])
    return rc == 0


def key(code: str) -> bool:
    name = str(code).upper().replace("KEYCODE_", "")
    if name not in SAFE_KEYS:
        raise ValueError(f"key not allowed: {code}")
    return _adb(["shell", "input", "keyevent", SAFE_KEYS[name]])[0] == 0


def find_text(items: list[dict], needle: str) -> list[dict]:
    return [i for i in items if needle in i["text"] or needle in i["desc"]]


def smoke(url="https://litt.ly/livingpick26", needle="HS3E400-NEK",
          png=r"D:\shorts_preview\s10_littly_35_verify.png", wait_tries=8) -> dict:
    res = {"connected": connect()}
    if not res["connected"]:
        return res
    key("WAKEUP")
    res["status"] = status()
    res["opened"] = open_url(url)
    time.sleep(3)
    hits = []
    for _ in range(wait_tries):  # 느린 로딩 대비: 최대 wait_tries*4초 폴링
        hits = find_text(ui_dump(), needle)
        if hits:
            break
        time.sleep(2)
    res["png"] = str(screenshot(png))
    res["found"] = bool(hits)
    res["hits"] = [h["text"] or h["desc"] for h in hits][:5]
    key("HOME")
    return res


def telegram_photo(png, caption) -> bool:
    """텔레그램 사진 1장 발송(자격은 tools/telegram_notify 가 읽는다. 값은 출력하지 않음)."""
    import urllib.request
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import telegram_notify as tn
    cred = tn._creds()
    if not all(cred):
        return False
    body, ct = tn._multipart({"chat_id": cred[1], "caption": caption[:1000]}, "photo", Path(png))
    req = urllib.request.Request(tn.API.format(token=cred[0], method="sendPhoto"), data=body, headers={"Content-Type": ct})
    with urllib.request.urlopen(req, timeout=60) as r:
        return bool(json.loads(r.read()).get("ok"))


if __name__ == "__main__":
    if sys.argv[1:2] == ["tg"]:
        print(telegram_photo(sys.argv[2], sys.argv[3]))
    elif sys.argv[1:2] == ["smoke"]:
        print(json.dumps(smoke(), ensure_ascii=False, indent=1))
    else:
        print(json.dumps({"connected": connect(), "status": status()}, ensure_ascii=False))
