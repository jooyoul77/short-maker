"""독립 워치독 (#190): 워커 밖에서 60초마다 heartbeat·큐를 본다.

python -m studio.queue.watchdog --once | --loop | --selftest | --reset
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timedelta
from pathlib import Path

from . import heartbeat as hbm
from . import notify
from .model import LOCAL_DIR, ROOT, fmt, parse, read_json, write_json
from .status import WD_STATE, build_status
from .store import GitQueueStore

NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)
BACKOFF_MIN = (1, 2, 5)
MAX_RESTARTS = 3
STALL_MIN = 30
KILL_WAIT = 20
VERIFY_SEC = 90
TASK_NAME = "shorts-queue-worker"
NO_SESSION = ("0x800710e0", "2147946720", "logged on", "logon session", "로그온")


def run_cmd(args: list[str]) -> tuple[int, str]:
    try:
        r = subprocess.run(args, cwd=str(ROOT), capture_output=True, timeout=60, creationflags=NOWIN)
    except (OSError, subprocess.TimeoutExpired) as e:
        return 1, f"{type(e).__name__}: {e}"
    return r.returncode, (r.stdout + r.stderr).decode("mbcs" if os.name == "nt" else "utf-8", "replace")


class Watchdog:
    def __init__(self, local_dir: Path | None = None, summary=None, clock=datetime.now, alive=hbm.pid_alive,
                 locked=None, run=run_cmd, sleep=time.sleep, sender=None, mirror: Path | None = None):
        self.local = Path(local_dir or LOCAL_DIR)
        self.summary = summary or GitQueueStore(git=False).summary
        self.clock, self.alive, self.run, self.sleep = clock, alive, run, sleep
        self.locked = locked or (lambda: hbm.lock_held(self.local))
        self.sender, self.mirror = sender, mirror

    def log(self, msg: str) -> None:
        line = f"[{fmt(self.clock())}] {msg}"
        if sys.stdout:
            print(line, flush=True)
        try:
            self.local.mkdir(parents=True, exist_ok=True)
            with open(self.local / "queue_watchdog.log", "a", encoding="utf-8") as fh:
                fh.write(line + "\n")
        except OSError:
            pass

    def alert(self, kind: str, title: str, lines: list[str], force: bool = False, cause: str | None = None) -> None:
        notify.alert(kind, title, lines, self.local, self.clock(), force=force, sender=self.sender, log=self.log,
                     cause=cause)

    def heartbeat(self) -> dict | None:
        return hbm.read_heartbeat(self.local / hbm.NAME)

    def restart(self, hb: dict | None) -> str:
        """-> 'ok' | 'fail' | 'nosession'."""
        pid = (hb or {}).get("pid")
        if pid and self.alive(pid):
            self.run(["taskkill", "/PID", str(pid), "/T", "/F"])
        elif self.locked():
            self.run(["cmd", "/c", str(ROOT / "27_stop_worker.bat")])
        self.sleep(KILL_WAIT)
        started = self.clock().replace(microsecond=0)
        rc, out = self.run(["schtasks", "/Run", "/TN", TASK_NAME])
        if rc != 0:
            if any(s in out.lower() for s in NO_SESSION):
                return "nosession"
            self.log(f"schtasks 실패({rc}) - vbs 직접 실행: {out.strip()[:200]}")
            self.run(["cmd", "/c", "start", "", "wscript.exe", "//B", "//Nologo", str(ROOT / "shorts_worker_hidden.vbs")])
        for _ in range(VERIFY_SEC // 10 + 1):
            new = self.heartbeat()
            beat = parse((new or {}).get("last_beat"))
            if beat and beat >= started and self.alive(new.get("pid")):
                return "ok"
            self.sleep(10)
        return "fail"

    def once(self) -> str:
        path = self.local / WD_STATE
        st = read_json(path, {}) or {}
        st.setdefault("attempts", 0)
        st.setdefault("suspended", False)
        now = self.clock()
        s = self.summary()
        hb = self.heartbeat()
        if hb is None and self.locked():
            level = "legacy"       # heartbeat 를 아직 안 쓰는 예전 코드 워커가 도는 중: 절대 끄지 않는다
        elif hbm.is_alive(hb, now, self.alive):
            level = "ok"
            if st["attempts"] or st["suspended"]:
                st.update(attempts=0, suspended=False, next_attempt_at=None, last_recovery=fmt(now))
                self.log("워커 복구 확인 - 백오프 초기화")
        else:
            level = "down"
        if hb is None and level == "down":     # 첫 기동·코드 교체 직후 heartbeat 가 아직 없는 틈은 2분 기다린다
            since = parse(st.get("missing_since")) or now
            st["missing_since"] = fmt(since)
            if (now - since).total_seconds() < hbm.GRACE_SEC:
                level = "starting"
        else:
            st["missing_since"] = None

        new_dead = set(s.get("dead_keys", [])) - set(st.get("seen_dead", []))
        if new_dead or s.get("consecutive_failures", 0) >= 3:
            names = s.get("dead_names", {})     # runner 와 같은 원인(항목 이름)을 써야 두 번 울리지 않는다
            for cause in sorted(names.get(k, k) for k in new_dead) or [None]:
                self.alert("dead_letter", "작업 실패 격리(dead_letter)",
                           [f"격리 {len(s.get('dead_keys', []))}건 (신규 {len(new_dead)}건)",
                            f"연속 실패 {s.get('consecutive_failures', 0)}", cause or "queue/dead_letter/*.error.json 확인"],
                           cause=cause)
        st["seen_dead"] = s.get("dead_keys", [])

        waiting = s.get("pending", 0) + s.get("failed", 0)
        if level == "ok" and waiting > 0 and s.get("processing", 0) == 0 and s.get("oldest_pending_min", 0) >= STALL_MIN:
            level = "stall"
            self.alert("queue_stall", "큐 정체",
                       [f"대기 {waiting}건, 가장 오래된 {s['oldest_pending_min']}분", "워커는 살아 있지만 작업을 집지 않습니다."])

        if level == "down":
            if st["suspended"]:
                level = "suspended"
            else:
                age = hbm.beat_age(hb, now)
                self.alert("worker_down", "워커 다운",
                           ["heartbeat 없음" if age is None else f"마지막 heartbeat {int(age // 60)}분 전",
                            "자동 재시작을 시도합니다."])
                nxt = parse(st.get("next_attempt_at"))
                if not nxt or now >= nxt:
                    write_json(path, dict(st, level=level, last_run=fmt(now)))
                    res = self.restart(hb)
                    self.log(f"재시작 시도 결과: {res}")
                    if res == "ok":
                        st.update(attempts=0, next_attempt_at=None, last_recovery=fmt(self.clock()),
                                  restarts=st.get("restarts", 0) + 1)
                        level = "ok"
                    elif res == "nosession":
                        self.log("로그오프 상태 — 알림만")
                    else:
                        st["attempts"] += 1
                        wait = BACKOFF_MIN[min(st["attempts"], len(BACKOFF_MIN)) - 1]
                        st["next_attempt_at"] = fmt(self.clock() + timedelta(minutes=wait))
                        if st["attempts"] >= MAX_RESTARTS:
                            st["suspended"] = True
                            level = "suspended"
                            self.alert("worker_down", "워커 다운 — 자동 재시작 중단",
                                       ["자동 재시작 3회 실패 — 중단, 수동 확인 필요",
                                        "복구 후: python -m studio.queue.watchdog --reset"], force=True)

        st["last_alert"] = read_json(self.local / "alert_last.json", {}) or {}
        st.update(level=level, last_run=fmt(self.clock()))
        write_json(path, st)
        build_status(s, self.local, self.clock(), self.mirror)
        self.log(f"level={level} pending={s.get('pending', 0)} processing={s.get('processing', 0)} "
                 f"dead_letter={len(s.get('dead_keys', []))}")
        return level

    def reset(self) -> None:
        st = read_json(self.local / WD_STATE, {}) or {}
        st.update(attempts=0, suspended=False, next_attempt_at=None)
        write_json(self.local / WD_STATE, st)


def single_instance(local: Path):
    """겹친 스케줄러 실행은 조용히 끝낸다. 잠금 파일 핸들 또는 None."""
    local.mkdir(parents=True, exist_ok=True)
    fh = open(local / "watchdog.lock", "a+")
    try:
        if os.name == "nt":
            import msvcrt
            fh.seek(0)
            msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        fh.close()
        return None
    return fh


def selftest() -> int:
    ok = True

    def check(name, cond):
        nonlocal ok
        ok &= bool(cond)
        print(f"{'OK ' if cond else 'FAIL'} {name}")

    base = datetime(2026, 12, 11, 12, 0, 0)

    def make(beat_min=0, pid_up=True, **summary):
        d = Path(tempfile.mkdtemp())
        t, sent = [base], []
        write_json(d / hbm.NAME, {"pid": 1, "last_beat": fmt(base - timedelta(minutes=beat_min))})
        s = dict({"pending": 0, "processing": 0, "failed": 0, "oldest_pending_min": 0, "dead_keys": []}, **summary)
        w = Watchdog(d, lambda: s, lambda: t[0], lambda p: pid_up, lambda: False, lambda a: (0, ""),
                     lambda sec: None, lambda k, x: sent.append((k, x)) or "ok")
        w.log = lambda m: None
        return w, t, sent

    w, _, sent = make()
    check("신선한 heartbeat = ok, 알림 없음", w.once() == "ok" and not sent)
    w, _, sent = make(beat_min=11)
    check("11분 정지 = down + 알림①", w.once() == "down" and sent[0][0] == "worker_down")
    w, _, _ = make(beat_min=3, pid_up=False)
    check("pid 죽음 = down", w.once() == "down")
    w, t, sent = make(beat_min=11)
    waits = []
    for _ in range(3):
        w.once()
        nxt = parse(read_json(w.local / WD_STATE)["next_attempt_at"])
        waits.append(int((nxt - t[0]).total_seconds() / 60))
        t[0] = nxt
    check(f"백오프 1·2·5분: {waits}", waits == [1, 2, 5])
    check("3회 실패 = suspended + 알림①", read_json(w.local / WD_STATE)["suspended"] and "수동 확인" in sent[-1][1])
    w, _, sent = make(pending=1, oldest_pending_min=31)
    check("pending 31분 = 알림②", w.once() == "stall" and [k for k, _ in sent] == ["queue_stall"])
    w, _, sent = make(processing=1, pending=1, oldest_pending_min=90)
    check("긴 작업 중(healthy-but-slow) = 알림 없음", w.once() == "ok" and not sent)
    print("SELFTEST", "통과" if ok else "실패")
    return 0 if ok else 1


def main(argv=None) -> int:
    if sys.stdout is None:      # pythonw (작업 스케줄러)
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    ap = argparse.ArgumentParser(prog="python -m studio.queue.watchdog")
    g = ap.add_mutually_exclusive_group()
    for flag in ("--once", "--loop", "--selftest", "--reset"):
        g.add_argument(flag, action="store_true")
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest()
    lock = single_instance(LOCAL_DIR)
    if not lock:
        return 0
    try:
        w = Watchdog()
        if a.reset:
            w.reset()
            w.log("suspended·백오프 초기화")
            return 0
        while True:
            try:
                from studio.worker import find_queue
                q = find_queue()
                w.mirror = q / "rendered" if q else None
                w.once()
            except Exception as e:           # 스케줄러 오류 누적 방지
                w.log(f"워치독 예외(무시): {type(e).__name__}: {e}")
            if not a.loop:
                return 0
            time.sleep(60)
    finally:
        lock.close()


if __name__ == "__main__":
    sys.exit(main())
