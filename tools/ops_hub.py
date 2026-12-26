"""ops_hub — 단일 관제 허브(화이트리스트 동작만, 임의 셸 금지).

mini_bridge_api 의 GET /done · POST /ops/* 가 이 모듈 함수를 부른다. 직접 실행도 가능:
  python tools/ops_hub.py done|done-file <이름>|hold-pending|kill-git-sync|clear-index-lock|restart-bridge|restart-mini-bridge|set-env-flag KEY VALUE
- 모든 동작은 logs/ops_hub.log 에 한 줄 감사 기록(시크릿 마스킹). 삭제는 index.lock(git 없을 때)만, 주문은 이동만.
- 권한 거부·경로 오류는 숨기지 않고 결과 dict 의 first_line 과 로그 첫 줄에 '경로: 오류' 로 남긴다.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

DONE_DIRS_DEFAULT = (r"G:\내 드라이브\shorts-queue\done",)
BRIDGE_TASK = "shorts-telegram-bridge"
MINI_TASK = "shorts-mini-bridge"
ENV_FLAGS = {"WORKER_GIT_SYNC": re.compile(r"[01]"), "WORKER_NOTIFY_PICKLE": re.compile(r"[01]"),"TG_TOPIC_WARROOM": re.compile(r"\d{1,12}")}
MAX_TAIL = 500
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_SAFE_NAME = re.compile(r"^[^\\/:*?\"<>|\x00-\x1f]+$")


def _mask(t: str) -> str:
    try:
        import mini_bridge_api  # 지연 import(순환 방지)
        return mini_bridge_api.mask(t)
    except Exception:
        return t


def _err(path, e: BaseException) -> str:
    return f"{type(e).__name__}: {path}: {e}"


def audit(root: Path, action: str, result: dict) -> None:
    """감사 로그 1줄. 실패해도 동작을 막지 않는다(그 사실은 result 에 남김)."""
    line = f"{datetime.now().isoformat(timespec='seconds')} {action} {json.dumps(result, ensure_ascii=False, default=str)}"
    p = Path(root) / "logs" / "ops_hub.log"
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("a", encoding="utf-8", newline="\n") as fh:
            fh.write(_mask(line)[:4000] + "\n")
    except OSError as e:
        result["audit_error"] = _err(p, e)


def _result(root: Path, action: str, **kw) -> dict:
    out = {"ok": not kw.get("errors"), **kw}
    errs = kw.get("errors") or []
    out["first_line"] = errs[0] if errs else f"{action} ok"
    audit(root, action, out)
    return out


# ── GET /done ─────────────────────────────────────────────
def done_dirs(root: Path) -> list[Path]:
    env = os.environ.get("OPS_DONE_DIRS")
    if env:
        return [Path(x) for x in env.split(os.pathsep) if x]
    return [Path(x) for x in DONE_DIRS_DEFAULT] + [Path(root) / "shorts-queue" / "done", Path(root) / "queue" / "done"]


def get_done(root: Path) -> dict:
    items, errors = [], []
    for d in done_dirs(root):
        try:
            if not d.is_dir():
                continue
            for f in sorted(d.iterdir()):
                if f.is_file():
                    st = f.stat()
                    items.append({"name": f.name, "dir": str(d), "size": st.st_size,
                                  "last_modified": datetime.fromtimestamp(st.st_mtime).isoformat(timespec="seconds")})
        except OSError as e:
            errors.append(_err(d, e))
    return _result(root, "GET /done", count=len(items), files=items, errors=errors)


def get_done_file(root: Path, name: str, tail: int = 80) -> tuple[int, dict]:
    if not name or ".." in name or not _SAFE_NAME.match(name) or name != Path(name).name:
        return 400, {"error": "invalid filename"}
    n = max(1, min(int(tail), MAX_TAIL))
    errors = []
    for d in done_dirs(root):
        try:
            base = d.resolve()
            p = (d / name).resolve()
            if base not in p.parents or not p.is_file():
                continue
            from mini_bridge_api import tail_lines
            lines = [_mask(x) for x in tail_lines(p, n)]
            return 200, _result(root, f"GET /done/{name}", file=name, dir=str(d), tail=n, lines=lines)
        except OSError as e:
            errors.append(_err(d / name, e))
    if errors:
        return 500, _result(root, f"GET /done/{name}", errors=errors)
    return 404, {"error": "not found"}


# ── POST /ops/hold-pending ────────────────────────────────
def hold_pending(root: Path) -> dict:
    src = Path(root) / "queue" / "orders"
    dst = Path(root) / "queue" / "_hold_manual"
    moved, errors = [], []
    try:
        files = [f for f in sorted(src.iterdir()) if f.is_file()] if src.is_dir() else []
        dst.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        return _result(root, "hold-pending", moved=[], errors=[_err(src, e)])
    for f in files:
        target = dst / f.name
        if target.exists():
            target = dst / f"{f.stem}.{datetime.now():%H%M%S%f}{f.suffix}"
        try:
            shutil.move(str(f), str(target))
            moved.append(f.name)
        except OSError as e:
            errors.append(_err(f, e))
    return _result(root, "hold-pending", moved=moved, count=len(moved), hold_dir=str(dst), errors=errors)


# ── 프로세스 도우미 ───────────────────────────────────────
def list_procs() -> list[dict]:
    """[{pid, ppid, name, cmd}] — Windows 전용(CIM). 실패하면 예외."""
    ps = ("Get-CimInstance Win32_Process | Select-Object ProcessId,ParentProcessId,Name,CommandLine | ConvertTo-Json -Compress")
    r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, timeout=30, creationflags=NOWIN)
    data = json.loads(r.stdout.decode("utf-8", "replace") or "[]")
    data = [data] if isinstance(data, dict) else data
    return [{"pid": d.get("ProcessId"), "ppid": d.get("ParentProcessId"), "name": (d.get("Name") or "").lower(),
             "cmd": d.get("CommandLine") or ""} for d in data]


def git_running(procs=None) -> bool:
    try:
        procs = list_procs() if procs is None else procs
    except Exception:
        return True  # 확인 불가 = 삭제 쪽을 막는다
    return any(p["name"] == "git.exe" for p in procs)


def _taskkill(pid: int) -> None:
    subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True, timeout=30, creationflags=NOWIN)


def kill_git_sync(root: Path, lister=None, killer=None) -> dict:
    """github_chat_worker 프로세스와 부모가 사라진 고아 git.exe 만 종료. 그 외는 건드리지 않는다."""
    killed, errors = [], []
    try:
        procs = (lister or list_procs)()
    except Exception as e:
        return _result(root, "kill-git-sync", killed=[], errors=[f"{type(e).__name__}: 프로세스 목록 실패: {e}"])
    alive = {p["pid"] for p in procs}
    me = os.getpid()
    for p in procs:
        if p["pid"] == me:
            continue
        is_chat = "github_chat_worker" in p["cmd"]
        is_orphan_git = p["name"] == "git.exe" and p["ppid"] not in alive
        if not (is_chat or is_orphan_git):
            continue
        try:
            (killer or _taskkill)(p["pid"])
            killed.append({"pid": p["pid"], "name": p["name"], "why": "github_chat_worker" if is_chat else "orphan_git"})
        except Exception as e:
            errors.append(f"{type(e).__name__}: pid {p['pid']}: {e}")
    return _result(root, "kill-git-sync", killed=killed, count=len(killed), errors=errors)


def clear_index_lock(root: Path, lister=None) -> dict:
    lock = Path(root) / ".git" / "index.lock"
    if not lock.exists():
        return _result(root, "clear-index-lock", removed=False, reason="no lock")
    try:
        procs = (lister or list_procs)()
    except Exception as e:
        return _result(root, "clear-index-lock", removed=False, errors=[f"{type(e).__name__}: 프로세스 확인 실패라 삭제 안 함: {e}"])
    if git_running(procs):
        return _result(root, "clear-index-lock", removed=False, reason="git.exe running", errors=[f"{lock}: git.exe 실행 중이라 삭제하지 않음"])
    try:
        lock.unlink()
    except OSError as e:
        return _result(root, "clear-index-lock", removed=False, errors=[_err(lock, e)])
    return _result(root, "clear-index-lock", removed=True)


# ── 재기동 ────────────────────────────────────────────────
def _schtasks(*args: str) -> tuple[int, str]:
    r = subprocess.run(["schtasks", *args], capture_output=True, timeout=60, creationflags=NOWIN)
    return r.returncode, (r.stdout + r.stderr).decode("utf-8", "replace").strip()


def restart_bridge(root: Path, sched=None) -> dict:
    sched = sched or _schtasks
    errors = []
    _, o1 = sched("/End", "/TN", BRIDGE_TASK)  # 실행 중이 아니면 실패해도 무방
    rc, o2 = sched("/Run", "/TN", BRIDGE_TASK)
    if rc != 0:
        errors.append(f"schtasks /Run {BRIDGE_TASK}: {o2[:200]}")
    return _result(root, "restart-bridge", task=BRIDGE_TASK, errors=errors)


def restart_mini_bridge(root: Path, spawn=None) -> dict:
    """응답을 보낸 뒤 2초 후 작업을 End→Run 하는 분리 헬퍼를 띄운다. shortcut: Job 안에서 헬퍼가 같이 죽으면 수동 /Run 필요, 실측 후 보강."""
    code = ("import subprocess,time;time.sleep(2);"
            f"subprocess.run(['schtasks','/End','/TN','{MINI_TASK}']);time.sleep(1);"
            f"subprocess.run(['schtasks','/Run','/TN','{MINI_TASK}'])")
    flags = NOWIN | getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) \
        | getattr(subprocess, "CREATE_BREAKAWAY_FROM_JOB", 0)
    log = Path(root) / "logs" / "ops_hub_restart.log"
    try:
        log.parent.mkdir(parents=True, exist_ok=True)
        if spawn:
            spawn(code)
        else:
            with log.open("ab") as lf:
                subprocess.Popen([sys.executable, "-c", code], stdin=subprocess.DEVNULL, stdout=lf, stderr=lf,
                                 creationflags=flags, close_fds=True)
    except OSError as e:
        return _result(root, "restart-mini-bridge", errors=[_err(log, e)])
    return _result(root, "restart-mini-bridge", task=MINI_TASK, scheduled_in_sec=2)


# ── 환경 플래그 ───────────────────────────────────────────
def set_env_flag(root: Path, key, value) -> tuple[int, dict]:
    key, value = str(key or ""), str(value if value is not None else "")
    if key not in ENV_FLAGS:
        return 400, {"error": f"key not allowed (allowed: {', '.join(ENV_FLAGS)})"}
    if not ENV_FLAGS[key].fullmatch(value):
        return 400, {"error": f"invalid value for {key}"}
    p = Path(root) / "studio" / ".env"
    try:
        raw = p.read_text(encoding="utf-8-sig") if p.exists() else ""
        lines = raw.splitlines()
        pat = re.compile(rf"^\s*{re.escape(key)}\s*=")
        hit = False
        for i, ln in enumerate(lines):
            if pat.match(ln):
                lines[i], hit = f"{key}={value}", True
        if not hit:
            lines.append(f"{key}={value}")
        tmp = p.with_name(p.name + ".tmp")
        tmp.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")  # BOM 없는 UTF-8
        os.replace(tmp, p)
    except OSError as e:
        return 500, _result(root, "set-env-flag", key=key, errors=[_err(p, e)])
    return 200, _result(root, "set-env-flag", key=key, value=value, restart_needed=True)


def main(argv=None) -> int:
    a = list(sys.argv[1:] if argv is None else argv)
    if not a:
        print(__doc__)
        return 2
    cmd, rest = a[0], a[1:]
    if cmd == "done":
        out = get_done(ROOT)
    elif cmd == "done-file" and rest:
        out = get_done_file(ROOT, rest[0])[1]
    elif cmd == "hold-pending":
        out = hold_pending(ROOT)
    elif cmd == "kill-git-sync":
        out = kill_git_sync(ROOT)
    elif cmd == "clear-index-lock":
        out = clear_index_lock(ROOT)
    elif cmd == "restart-bridge":
        out = restart_bridge(ROOT)
    elif cmd == "restart-mini-bridge":
        out = restart_mini_bridge(ROOT)
    elif cmd == "set-env-flag" and len(rest) == 2:
        out = set_env_flag(ROOT, rest[0], rest[1])[1]
    else:
        print(__doc__)
        return 2
    print(json.dumps(out, ensure_ascii=False, default=str)[:4000])
    return 0 if out.get("ok", True) else 1


if __name__ == "__main__":
    sys.exit(main())
