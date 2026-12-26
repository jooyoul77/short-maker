"""S10+ 뮤즈(com.facebook.aura) ADB 브릿지 MVP. 기본 dry-run(폰에 아무것도 보내지 않음).

흐름: 깨우기 → 앱 확인 → 입력 → 전송 → 응답 안정화 대기 → AI 단톡방 뮤즈 슬롯 dict 반환.
화면 꺼짐/잠금/오류는 재시도 최대 1회 후 정지 보고(BridgeStop). Prod 무영향(Test 전용).
한글 입력: ADBKeyBoard(IME) base64 브로드캐스트. 미설치면 ASCII 만 `input text`, 한글은 정지 보고.
실전송은 --live 명시 시에만. 사용: python muse_adb_bridge.py --dry-run "질문"
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import re
import shutil
import subprocess
import sys
import time
import xml.etree.ElementTree as ET

PKG = "com.facebook.aura"
INPUT_ID = "hatch-message-input"
SEND_HINTS = ("send", "전송", "보내기")
IME = "com.android.adbkeyboard/.AdbIME"
STABLE_POLLS = 3  # 같은 응답이 연속 N회 → 완료


class BridgeStop(RuntimeError):
    """재시도 소진/복구 불가 → 정지 보고."""


def _adb_cmd(serial: str, args: list[str]) -> list[str]:
    fallback = r"C:\tools\platform-tools\adb.exe"
    adb = os.environ.get("ADB_PATH") or shutil.which("adb") or (fallback if os.path.exists(fallback) else "adb")
    return [adb] + (["-s", serial] if serial else []) + args


def live_runner(serial: str = "", timeout: int = 20):
    def run(args: list[str]) -> str:
        try:
            p = subprocess.run(_adb_cmd(serial, args), capture_output=True, text=True,
                               encoding="utf-8", errors="replace", timeout=timeout)
        except (OSError, subprocess.TimeoutExpired) as e:
            raise BridgeStop(f"adb 실행 실패: {e}")
        if p.returncode != 0:
            raise BridgeStop(f"adb 오류 rc={p.returncode}: {(p.stderr or p.stdout).strip()[:200]}")
        return p.stdout
    return run


class DryRunner:
    """명령을 기록만 하고 그럴듯한 가짜 응답을 돌려준다."""

    def __init__(self, reply: str = "(dry-run 뮤즈 응답)"):
        self.calls: list[list[str]] = []
        self.reply = reply
        self.taps = 0  # 2번째 탭(전송) 이후에만 응답 노출

    def __call__(self, args: list[str]) -> str:
        self.calls.append(args)
        j = " ".join(args)
        if "mWakefulness" in j or "dumpsys power" in j:
            return "mWakefulness=Awake"
        if "dumpsys window" in j:
            return "mDreamingLockscreen=false isStatusBarKeyguard=false"
        if "mResumedActivity" in j or "mCurrentFocus" in j or "dumpsys activity" in j:
            return f"mResumedActivity: ActivityRecord{{ u0 {PKG}/.Main }}"
        if "uiautomator" in j or args[-1:] == ["/dev/tty"]:
            return _fake_xml(self.reply if self.taps >= 2 else "")
        if "tap" in args:
            self.taps += 1
        if "ime list" in j:
            return IME
        return ""


def _fake_xml(reply: str) -> str:
    return ('<hierarchy><node class="android.widget.EditText" resource-id="hatch-message-input" '
            'text="" bounds="[40,1700][900,1800]"/>'
            '<node class="android.widget.Button" content-desc="Send" bounds="[920,1700][1040,1800]"/>'
            f'<node class="android.widget.TextView" text="{reply}" bounds="[0,300][1000,400]"/></hierarchy>')


def parse_nodes(xml: str) -> list[dict]:
    # 앞뒤 잡텍스트(경고/에러/"UI hierarchy dumped to" 라인) 제거
    starts = [p for p in (xml.find("<?xml"), xml.find("<hierarchy")) if p >= 0]
    i = min(starts) if starts else -1
    if i < 0:
        raise BridgeStop(f"UI 덤프 파싱 실패: XML 없음: {xml.strip()[:120]!r}")
    xml = xml[i:]
    j = xml.rfind("</hierarchy>")
    if j >= 0:
        xml = xml[:j + len("</hierarchy>")]
    try:
        root = ET.fromstring(xml)
    except ET.ParseError as e:
        raise BridgeStop(f"UI 덤프 파싱 실패: {e}")
    return [dict(n.attrib) for n in root.iter("node")]


def center(bounds: str) -> tuple[int, int]:
    m = re.match(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]", bounds or "")
    if not m:
        raise BridgeStop(f"bounds 해석 실패: {bounds!r}")
    x1, y1, x2, y2 = map(int, m.groups())
    return (x1 + x2) // 2, (y1 + y2) // 2


def find_input(nodes):
    return next((n for n in nodes if INPUT_ID in (n.get("resource-id", "") + n.get("content-desc", ""))), None)


def find_send(nodes):
    for n in nodes:
        d = (n.get("content-desc", "") + " " + n.get("text", "")).lower()
        if any(h in d for h in SEND_HINTS) and n.get("clickable", "true") != "false":
            return n
    return None


def reply_texts(nodes) -> list[str]:
    return [n["text"] for n in nodes if n.get("class", "").endswith("TextView") and n.get("text")]


class MuseBridge:
    def __init__(self, run, sleep=time.sleep, poll_sec: float = 2.0, max_wait_sec: float = 90.0):
        self.run, self.sleep, self.poll, self.max_wait = run, sleep, poll_sec, max_wait_sec

    def _dump(self) -> list[dict]:
        return parse_nodes(self.run(["shell", "uiautomator", "dump", "/sdcard/muse_ui.xml", "&&", "cat", "/sdcard/muse_ui.xml"]))

    def ensure_awake(self) -> None:
        """꺼짐/잠금이면 WAKEUP 1회 재시도, 그래도면 정지."""
        for attempt in (0, 1):
            awake = "Awake" in self.run(["shell", "dumpsys", "power", "|", "grep", "mWakefulness"])
            locked = "mDreamingLockscreen=true" in self.run(["shell", "dumpsys", "window", "|", "grep", "mDreamingLockscreen"]).replace(" ", "")
            if awake and not locked:
                return
            if attempt == 0:
                self.run(["shell", "input", "keyevent", "KEYCODE_WAKEUP"])
                self.sleep(1.0)
        raise BridgeStop("화면 꺼짐/잠금 — 재시도 1회 후에도 복구 안 됨(수동 잠금 해제 필요)")

    def ensure_app(self) -> None:
        for attempt in (0, 1):
            out = self.run(["shell", "dumpsys", "activity", "activities", "|", "grep", "mResumedActivity"])
            if PKG in out:
                return
            if attempt == 0:
                self.run(["shell", "monkey", "-p", PKG, "-c", "android.intent.category.LAUNCHER", "1"])
                self.sleep(3.0)
        raise BridgeStop(f"{PKG} 전면 실행 실패")

    def type_text(self, text: str, box: dict) -> None:
        x, y = center(box["bounds"])
        self.run(["shell", "input", "tap", str(x), str(y)])
        if text.isascii():
            self.run(["shell", "input", "text", text.replace(" ", "%s")])
            return
        if IME not in self.run(["shell", "ime", "list", "-s"]):
            raise BridgeStop("한글 입력 불가: ADBKeyBoard(IME) 미설치 — 설치 후 `ime enable/set` 필요")
        self.run(["shell", "ime", "set", IME])
        b64 = base64.b64encode(text.encode("utf-8")).decode()
        self.run(["shell", "am", "broadcast", "-a", "ADB_INPUT_B64", "--es", "msg", b64])

    def ask(self, text: str) -> dict:
        self.ensure_awake()
        self.ensure_app()
        nodes = self._dump()
        box = find_input(nodes)
        if not box:
            raise BridgeStop(f"입력창({INPUT_ID}) 없음")
        before = reply_texts(nodes)
        self.type_text(text, box)
        send = find_send(self._dump())
        if not send:
            raise BridgeStop("전송 버튼 없음")
        x, y = center(send["bounds"])
        self.run(["shell", "input", "tap", str(x), str(y)])
        reply = self.wait_stable(before)
        return {"role": "muse", "name": "뮤즈", "text": reply, "ts": time.strftime("%Y-%m-%d %H:%M:%S")}

    # ---- 원문 100% 회수 (말풍선 길게 누르기 → 복사 → 입력창 붙여넣기 → 덤프 → 비우기) ----
    def _clear_input(self, box: dict) -> None:
        """입력창 비우기(전송 금지). 커서 끝 이동 후 DEL 반복, 비면 종료."""
        for _ in range(12):
            self.run(["shell", "input", "keyevent", "123"] + ["67"] * 400)
            b = find_input(self._dump())
            if not b or not b.get("text"):
                return
        raise BridgeStop("입력창 비우기 실패")

    def _copy_latest(self, nodes: list[dict]) -> None:
        latest = next((i for i, n in enumerate(nodes) if "message-assistant-latest" in n.get("resource-id", "")), None)
        tv = [n for n in (nodes[latest:] if latest is not None else nodes)
              if n.get("class", "").endswith("TextView") and n.get("text") and n.get("bounds")]
        if not tv:
            raise BridgeStop("뮤즈 답장 말풍선 없음")
        x, y = center(tv[0]["bounds"])
        self.run(["shell", "input", "swipe", str(x), str(y), str(x), str(y), "900"])  # 0.9초 길게 누르기
        self.sleep(1.5)
        menu = self._dump()
        item = next((n for n in menu if n.get("text") in ("복사", "Copy")), None)
        if not item:
            raise BridgeStop("복사 메뉴 없음")
        self.run(["shell", "input", "tap", *map(str, center(item["bounds"]))])
        self.sleep(1.0)

    def ask_full(self) -> dict:
        """화면의 마지막 뮤즈 답장 원문(마크다운 표 포함) 100% 회수. 새 질문 전송 안 함.
        실패 시에만 화면 텍스트 덤프(스크롤 덤프)로 fallback."""
        self.ensure_awake()
        self.ensure_app()
        nodes = self._dump()
        box = find_input(nodes)
        if not box:
            raise BridgeStop(f"입력창({INPUT_ID}) 없음")
        ts = time.strftime("%Y-%m-%d %H:%M:%S")
        method = "clipboard-paste"
        try:
            if box.get("text"):
                raise BridgeStop("입력창에 기존 텍스트 있음 — 덮어쓰기 방지")
            self._copy_latest(nodes)
            self.run(["shell", "input", "tap", *map(str, center(box["bounds"]))])
            self.sleep(0.5)
            self.run(["shell", "input", "keyevent", "279"])  # KEYCODE_PASTE
            self.sleep(1.5)
            pasted = find_input(self._dump())
            text = (pasted or {}).get("text", "").strip()
            if not text:
                raise BridgeStop("붙여넣기 결과 비어 있음")
        except BridgeStop:
            method = "screen-dump-fallback"
            text = "\n".join(reply_texts(self._dump())).strip()
            if not text:
                raise
        finally:
            try:
                b = find_input(self._dump())
                if b and b.get("text"):
                    self._clear_input(b)
            except BridgeStop:
                pass
        return {"role": "muse", "name": "뮤즈", "text": text, "method": method, "ts": ts}

    def wait_stable(self, before: list[str]) -> str:
        """새 텍스트가 생기고 STABLE_POLLS 회 연속 동일하면 완료."""
        waited, last, same = 0.0, None, 0
        while waited <= self.max_wait:
            self.sleep(self.poll)
            waited += self.poll
            cur = reply_texts(self._dump())
            new = cur[len(before):] if cur[:len(before)] == before else [t for t in cur if t not in before]
            joined = "\n".join(new).strip()
            if joined and joined == last:
                same += 1
                if same >= STABLE_POLLS - 1:
                    return joined
            else:
                last, same = joined, 0
        raise BridgeStop("응답 안정화 시간 초과")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("text", nargs="?", default="")
    ap.add_argument("--full", action="store_true", help="새 질문 없이 마지막 뮤즈 답장 원문 100%% 회수")
    ap.add_argument("--serial", default="")
    ap.add_argument("--live", action="store_true", help="실제 전송(주열님 확인 후 1회 스모크)")
    ap.add_argument("--dry-run", action="store_true", help="기본값. 명령만 기록")
    a = ap.parse_args(argv)
    live = a.live and not a.dry_run
    runner = live_runner(a.serial) if live else DryRunner()
    try:
        br = MuseBridge(runner, sleep=time.sleep if live else (lambda s: None))
        slot = br.ask_full() if a.full else br.ask(a.text)
    except BridgeStop as e:
        print(json.dumps({"status": "stopped", "reason": str(e)}, ensure_ascii=False))
        return 2
    out = {"status": "ok", "mode": "live" if live else "dry-run", "slot": slot}
    if not live:
        out["adb_calls"] = len(runner.calls)
    print(json.dumps(out, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
