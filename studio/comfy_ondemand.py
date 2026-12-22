"""ComfyUI 온디맨드 기동 + 유휴 자동 종료 공용 헬퍼 (Test 환경, RAM/VRAM 회수).

- ensure(): 꺼져 있으면 켜고(준비까지 대기) 사용 시각을 기록한다.
- touch(): 사용 시각 갱신 (생성 요청·완료 때).
- idle_shutdown(): 마지막 사용 후 COMFY_IDLE_MIN(기본 10)분 동안 일이 없으면 종료.
  ComfyUI 큐에 실행/대기 작업이 있으면 종료하지 않고 시각만 갱신한다.

스위치: 환경변수 COMFY_ONDEMAND=1 일 때만 idle_shutdown 이 동작한다(기본 꺼짐 = Prod 무변경).
ensure()/touch() 는 스위치와 무관하게 안전하다.
"""
from __future__ import annotations

import json
import os
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STAMP = ROOT / "output" / "worker" / "comfy_last_used.json"
COMFY_URL = os.environ.get("COMFY_URL", "http://127.0.0.1:8188")
DEFAULT_IDLE_MIN = 10.0


def enabled() -> bool:
    return os.environ.get("COMFY_ONDEMAND", "0").strip().lower() in ("1", "true", "on", "yes")


def idle_limit_min() -> float:
    try:
        return float(os.environ.get("COMFY_IDLE_MIN", DEFAULT_IDLE_MIN))
    except ValueError:
        return DEFAULT_IDLE_MIN


def is_up(timeout: float = 4.0) -> bool:
    try:
        urllib.request.urlopen(COMFY_URL + "/system_stats", timeout=timeout).read()
        return True
    except Exception:
        return False


def is_busy(timeout: float = 4.0) -> bool:
    """ComfyUI 큐에 실행 중/대기 작업이 있나. 조회 실패는 안전하게 '바쁨'으로 본다."""
    try:
        q = json.loads(urllib.request.urlopen(COMFY_URL + "/queue", timeout=timeout).read())
        return bool(q.get("queue_running") or q.get("queue_pending"))
    except Exception:
        return True


def touch(stamp: Path | None = None, now: float | None = None) -> None:
    p = stamp or STAMP
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps({"last_used": now if now is not None else time.time()}), encoding="utf-8")
    except OSError:
        pass


def last_used(stamp: Path | None = None) -> float | None:
    try:
        return float(json.loads((stamp or STAMP).read_text(encoding="utf-8"))["last_used"])
    except (OSError, ValueError, KeyError, TypeError):
        return None


def ensure(fh=None, wait: int = 420) -> bool:
    """꺼져 있으면 켠다(준비까지 대기). 실패 시 RuntimeError. 반환: 이번에 새로 켰으면 True."""
    was_up = is_up()
    if not was_up:
        from studio import worker as _w
        _w.ensure_comfy(fh, wait)
    touch()
    return not was_up


def idle_shutdown(now: float | None = None, *, stamp: Path | None = None, limit_min: float | None = None,
                  up=None, busy=None, kill=None, free=None, force: bool = False) -> str:
    """상태 문자열: off | down | busy | arming | active | stopped.
    up/busy/kill/free 는 테스트용 주입."""
    if not (force or enabled()):
        return "off"
    now = time.time() if now is None else now
    if not (up or is_up)():
        return "down"
    if (busy or is_busy)():
        touch(stamp, now)
        return "busy"
    lu = last_used(stamp)
    if lu is None:                      # 기록 없음(외부에서 켠 경우) = 지금부터 유휴 시간 계산
        touch(stamp, now)
        return "arming"
    limit = (idle_limit_min() if limit_min is None else limit_min) * 60
    if now - lu < limit:
        return "active"
    if free is None:
        from studio import worker as _w
        free = _w.comfy_free
    if kill is None:
        from studio import worker as _w
        kill = _w.kill_comfy
    try:
        free()
    except Exception:
        pass
    kill()
    return "stopped"
