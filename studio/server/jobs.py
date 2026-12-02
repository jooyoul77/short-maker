"""작업 큐 (스펙 §9): 워커 1개 + FIFO. 상태는 studio/state/jobs/{id}.json 에 원자적으로 기록한다.

- GPU를 쓰는 작업(image/clip/align/export)은 큐에 동시에 2개 이상 넣지 못한다 (BusyError).
- 각 작업은 `python -m studio.cli ...` 를 subprocess 로 실행한다. 마지막 200줄은 메모리 링버퍼 + 로그 파일.
- 서버가 죽었다가 다시 켜지면 queued/running 이던 작업은 'interrupted' 로 정리한다.
"""
from __future__ import annotations

import json
import os
import queue
import re
import subprocess
import sys
import threading
import time
import uuid
from collections import deque
from datetime import datetime
from pathlib import Path

from studio.core.paths import ROOT, STATE, KitPaths

JOBS_DIR = STATE / "jobs"
GPU_KINDS = {"scene-image", "scene-clip", "clip-all", "align", "export", "kit-images"}
ACTIVE = ("queued", "running")
_PROG = re.compile(r"^@@PROGRESS\s+([0-9.]+)")


class BusyError(RuntimeError):
    pass


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _atomic_write(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


class JobManager:
    def __init__(self) -> None:
        self.q: "queue.Queue[str]" = queue.Queue()
        self.jobs: dict[str, dict] = {}
        self.tails: dict[str, deque] = {}
        self.procs: dict[str, subprocess.Popen] = {}
        self.cancel_flags: set[str] = set()
        self.lock = threading.RLock()
        self.worker: threading.Thread | None = None

    # ------------------------------------------------------------ 시작/복구
    def recover(self) -> int:
        """이전 서버가 남긴 running/queued 상태 파일을 interrupted 로 바꾼다."""
        n = 0
        JOBS_DIR.mkdir(parents=True, exist_ok=True)
        for f in JOBS_DIR.glob("*.json"):
            try:
                j = json.loads(f.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                continue
            if j.get("status") in ACTIVE:
                j["status"] = "interrupted"
                j["message"] = "서버가 다시 시작되어 중단되었습니다."
                j["finished_at"] = _now()
                _atomic_write(f, j)
                n += 1
            self.jobs[j["id"]] = j
        return n

    def start(self) -> None:
        self.worker = threading.Thread(target=self._loop, name="job-worker", daemon=True)
        self.worker.start()

    # ------------------------------------------------------------ 제출/조회
    def submit(self, kind: str, kit: str, args: list[str], label: str = "", result_hint: dict | None = None) -> dict:
        with self.lock:
            if kind in GPU_KINDS:
                busy = [j for j in self.jobs.values() if j["kind"] in GPU_KINDS and j["status"] in ACTIVE]
                if busy:
                    raise BusyError(f"GPU 작업이 이미 대기/실행 중입니다 ({busy[0]['kind']} {busy[0]['id']}). "
                                    f"끝난 뒤 다시 시도하거나 취소하세요.")
            jid = time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6]
            job = {"id": jid, "kind": kind, "kit": kit, "label": label, "args": args, "status": "queued",
                   "progress": 0.0, "message": "대기 중", "created_at": _now(), "started_at": None,
                   "finished_at": None, "result": result_hint or {}, "returncode": None}
            self.jobs[jid] = job
            self.tails[jid] = deque(maxlen=200)
            self._persist(job)
            self.q.put(jid)
            return dict(job)

    def _persist(self, job: dict) -> None:
        _atomic_write(JOBS_DIR / f"{job['id']}.json", job)

    def get(self, jid: str) -> dict | None:
        with self.lock:
            j = self.jobs.get(jid)
            if not j:
                return None
            out = dict(j)
            out["log_tail"] = list(self.tails.get(jid, []))
            if not out["log_tail"]:
                lf = ROOT / "output" / j["kit"] / "logs" / f"{jid}.log"
                if lf.exists():
                    out["log_tail"] = lf.read_text(encoding="utf-8", errors="replace").splitlines()[-200:]
            return out

    def list(self, kit: str | None = None) -> list[dict]:
        with self.lock:
            js = [dict(j) for j in self.jobs.values() if not kit or j["kit"] == kit]
        js.sort(key=lambda j: j["created_at"], reverse=True)
        return js[:100]

    def cancel(self, jid: str) -> bool:
        with self.lock:
            j = self.jobs.get(jid)
            if not j or j["status"] not in ACTIVE:
                return False
            self.cancel_flags.add(jid)
            if j["status"] == "queued":
                j.update(status="canceled", message="취소됨", finished_at=_now())
                self._persist(j)
                return True
            proc = self.procs.get(jid)
        if proc and proc.poll() is None:
            _kill_tree(proc)
        return True

    # ------------------------------------------------------------ 워커
    def _loop(self) -> None:
        while True:
            jid = self.q.get()
            with self.lock:
                j = self.jobs.get(jid)
                if not j or j["status"] != "queued":
                    continue
                j.update(status="running", started_at=_now(), message="실행 중")
                self._persist(j)
            try:
                self._run(j)
            except Exception as e:  # 워커가 죽으면 이후 작업이 모두 멈춘다 -> 무조건 잡는다
                with self.lock:
                    j.update(status="error", message=f"내부 오류: {e}", finished_at=_now())
                    self._persist(j)

    def _run(self, j: dict) -> None:
        jid, kit = j["id"], j["kit"]
        logdir = ROOT / "output" / kit / "logs"
        logdir.mkdir(parents=True, exist_ok=True)
        logf = (logdir / f"{jid}.log").open("w", encoding="utf-8", newline="\n")
        env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1", PYTHONUNBUFFERED="1")
        cmd = [sys.executable, "-u", "-m", "studio.cli", *j["args"]]
        flags = {}
        if sys.platform == "win32":
            flags["creationflags"] = subprocess.CREATE_NO_WINDOW
        else:
            flags["start_new_session"] = True
        proc = subprocess.Popen(cmd, cwd=str(ROOT), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                encoding="utf-8", errors="replace", env=env, **flags)
        with self.lock:
            self.procs[jid] = proc
        last_write = 0.0
        assert proc.stdout is not None
        for line in proc.stdout:
            line = line.rstrip("\r\n")
            m = _PROG.match(line)
            if m:
                with self.lock:
                    j["progress"] = float(m.group(1))
                    if time.time() - last_write > 0.5:  # 1초 이하 간격으로만 디스크에 쓴다
                        self._persist(j)
                        last_write = time.time()
                continue
            logf.write(line + "\n")
            logf.flush()
            with self.lock:
                self.tails[jid].append(line)
                if line.strip():
                    j["message"] = line.strip()[:200]
        rc = proc.wait()
        logf.close()
        with self.lock:
            self.procs.pop(jid, None)
            canceled = jid in self.cancel_flags
            j["returncode"] = rc
            j["finished_at"] = _now()
            if canceled:
                j.update(status="canceled", message="취소됨")
            elif rc == 0:
                j.update(status="done", progress=1.0, message="완료")
                if j["kind"] == "export":
                    f = KitPaths(kit).final
                    j["result"] = {"final": KitPaths.rel(f), "bytes": f.stat().st_size if f.exists() else 0,
                                   "folder": str(f.parent)}
            else:
                tail = [x for x in self.tails[jid] if x.strip()]
                j.update(status="error", message=(tail[-1] if tail else f"종료 코드 {rc}")[:300])
            self._persist(j)


def _kill_tree(proc: subprocess.Popen) -> None:
    """자식(ffmpeg 등)까지 종료한다."""
    try:
        if sys.platform == "win32":
            subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True)
        else:
            import signal
            os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
    except Exception:
        proc.kill()
