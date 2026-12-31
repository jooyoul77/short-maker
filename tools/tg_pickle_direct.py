"""텔레그램 답장 → PC 피클 채팅창 직통 입력 (Cua 백그라운드, 마우스·포커스 비간섭).
- preview → "[검수미리보기]", chat → "[작업보고]", lab → "[LAB테스트]", warroom(AI 편집국) → "[AI편집국]". ops → "[운영로그]". publish/alerts 는 직통 금지(메모만).
- update_id dedup(파일 영속). TG_PICKLE_DIRECT=1 일 때만 실제 입력, 아니면 dry-run(로그만).
- 창 제목 PICKLE_WINDOW_TITLE(기본 "피클"), 입력칸 이름 PICKLE_INPUT_NAME(선택). 값은 출력하지 않는다.
입력 후 Enter(submit) 자동 전송(주열님 동의 2026-12-26). 로그: [pickle-direct] ts len submit=True/False.
shortcut: Enter 는 Cua press_key(return) 가정(드라이버 미설치 환경에선 실검증 못함), 실패 시 submit=False 로 남김.
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEDUP_PATH = ROOT / "logs" / "pickle_ping" / "direct_seen.json"
PREFIX = {"preview": "[검수미리보기]", "chat": "[작업보고]", "lab": "[LAB테스트]", "warroom": "[AI편집국]", "ops": "[운영로그]",
          "pickle_claude": "[피클↔클로]"}
KEEP = 200


def _env() -> dict:
    """studio/.env 병합(os.environ 우선) — 브리지가 .env 를 환경변수로 안 올리므로 직접 읽는다."""
    try:
        import telegram_notify as tn
        return tn._read_env() | dict(os.environ)
    except Exception:  # noqa: BLE001
        return dict(os.environ)


def enabled(env: dict | None = None) -> bool:
    return str((env if env is not None else _env()).get("TG_PICKLE_DIRECT", "")).strip() == "1"


def seen(uid: int, path: Path = DEDUP_PATH, mark: bool = True) -> bool:
    try:
        ids = json.loads(path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        ids = []
    if uid in ids:
        return True
    if mark:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps((ids + [uid])[-KEEP:]), encoding="utf-8")
    return False


def line_for(topic: str, text: str) -> str | None:
    p = PREFIX.get(topic)
    return f"{p} {' '.join(text.split())[:500]}" if p and text.strip() else None


def _click_send(be) -> None:
    """Enter 로 안 보내진 경우 대비: 입력칸 옆 ↑ 전송 버튼 클릭(없으면 조용히 무시)."""
    try:
        st = be._tree({"title": _env().get("PICKLE_WINDOW_TITLE") or "피클"})
        for nm in ("↑", "보내기", "전송", "Send"):
            tk = be._token(st, {"name": nm, "exact": True, "role": "Button"})
            if tk:
                be.cua.call("click", {"pid": be.pid, "window_id": be.wid, "element_token": tk})
                return
    except Exception as exc:  # noqa: BLE001
        print(f"pickle send-click 생략: {type(exc).__name__}")


def _cua_type(line: str) -> bool:
    """입력 후 Enter. 반환: Enter 가 눌렸는지(입력은 됐는데 Enter 만 실패하면 False)."""
    sys.path.insert(0, str(ROOT / "Test" / "gui_agent_v1"))
    import bg_backend as bg  # noqa: E402
    be = bg.BgBackend()
    step = {"op": "bg_type", "title": _env().get("PICKLE_WINDOW_TITLE") or "피클", "text": line}
    step["name"] = _env().get("PICKLE_INPUT_NAME") or "메시지 보내기"
    # 근본 원인(2026-12-28): 기본 background(PostMessage) 전달은 피클(Electron) 입력칸이 글자를 버린다
    # ("text was dropped"). foreground(SendInput) 로 입력·Enter 해야 실제로 들어간다.
    step["delivery_mode"] = "foreground"
    step["exact"] = True  # 부분 일치는 채팅 말풍선 ListItem(rect 0)을 먼저 잡는다(f0cc44cc)
    step["role"] = "Edit"
    # 입력칸에 남은 글자(이전 실패 잔여물)가 앞에 붙지 않게 전체 선택 후 덮어쓴다.
    # foreground 입력은 포커스 복원 실패(rc=1)가 간헐적으로 나므로 1회 재시도.
    for attempt in (1, 2):
        try:
            be._win(step)
            be.cua.call("press_key", {"pid": be.pid, "window_id": be.wid, "key": "ctrl+a", "session": "gui_agent_bg",
                                      "delivery_mode": "foreground"})
        except Exception as exc:  # noqa: BLE001
            print(f"pickle select-all 생략: {type(exc).__name__}")
        try:
            be.execute(step)
            break
        except Exception:  # noqa: BLE001
            if attempt == 2:
                raise
            time.sleep(1.0)
    try:
        be.cua.call("press_key", {"pid": be.pid, "window_id": be.wid, "key": "return", "session": "gui_agent_bg",
                                  "delivery_mode": "foreground"})
        _click_send(be)
        return True
    except Exception as exc:  # noqa: BLE001
        print(f"pickle submit 실패: {type(exc).__name__}")
        return False


_CHILD_CODE = ("import sys,threading,os;sys.path.insert(0,sys.argv[1])\n"
               "threading.Timer(15,lambda:os._exit(3)).start()\n"
               "try:\n"
               "    import tg_pickle_direct as t\n"
               "    r=t._cua_type(sys.argv[2])\n"
               "except BaseException as e:\n"
               "    import time;open(sys.argv[3],'a',encoding='utf-8').write(time.strftime('[%F %T] ')+'[pickle-direct-child] '+type(e).__name__+': '+str(e)[:150].replace(chr(10),' ')+'\\n')\n"
               "    os._exit(2)\n"
               "os._exit(0 if r else 1)\n")


def user_idle_seconds() -> float:
    """주열님이 마지막으로 키보드·마우스를 쓴 뒤 몇 초인지(윈도우 GetLastInputInfo). 알 수 없으면 0(=바쁨으로 본다)."""
    try:
        import ctypes
        from ctypes import wintypes

        class _LII(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]
        li = _LII()
        li.cbSize = ctypes.sizeof(_LII)
        if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(li)):
            return 0.0
        return max(0.0, (ctypes.windll.kernel32.GetTickCount() - li.dwTime) / 1000.0)
    except Exception:  # noqa: BLE001
        return 0.0


def wake_type(text: str, *, min_idle: float = 5.0) -> bool:
    """필요할 때만, 주열님이 쉴 때만 피클 창을 깨운다(주열님 지시 2026-12-31).
    '피클' 이 안 든 글은 우체통에만 남기고 True(전달 끝). 든 글은 최근 min_idle 초 안에 입력이 있었으면 False(나중에 재시도)."""
    if os.environ.get("PICKLE_WINDOW_TYPE", "auto") == "0" or "피클" not in (text or ""):
        return True
    if user_idle_seconds() < min_idle:
        return False
    return _child_type(line_for("pickle_claude", text))


def _child_type(line: str) -> bool:
    """worker [DONE] 와 동일: 매번 새 자식 프로세스에서 _cua_type 실행(상주 브리지 안 호출은 창에 안 들어감)."""
    import subprocess
    if os.environ.get("PICKLE_WINDOW_TYPE", "auto") == "0":
        return True   # 완전히 끔(우체통으로만 전달)
    rc = subprocess.run([sys.executable, "-c", _CHILD_CODE, str(ROOT / "tools"), line, str(ROOT / "output" / "worker" / "worker.log")],
                        env={**os.environ, "WORKER_PICKLE_CHILD": "1"}, cwd=str(ROOT),
                        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), timeout=20).returncode
    if rc in (2, 3):
        raise RuntimeError(f"child rc={rc}")
    return rc == 0


def send(topic: str, text: str, update_id: int, typer=_child_type, dedup_path: Path = DEDUP_PATH) -> str:
    """'skip'(대상 아님)|'dup'|'dryrun'|'sent'|'error'. 실패해도 예외를 밖으로 내지 않는다."""
    line = line_for(topic, text)
    if line is None:
        return "skip"
    if not enabled():
        print(f"[dry-run pickle] topic={topic} len={len(line)}")
        return "dryrun"
    if seen(update_id, dedup_path):
        return "dup"
    try:
        submitted = bool(typer(line))
        print(f"[pickle-direct] {time.strftime('%Y-%m-%d %H:%M:%S')} len={len(line)} submit={submitted}")
        return "sent"
    except Exception as exc:  # noqa: BLE001
        print(f"pickle 직통 실패: {type(exc).__name__}")
        return "error"
