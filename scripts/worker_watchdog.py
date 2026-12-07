# -*- coding: utf-8 -*-
"""워커 감시 점검: 큐에 대기 작업이 있는데 워커가 놀고 있으면(멈춤) 알린다.

판정(evaluate):
  stall  = claude_task_<번호>*.txt 가 큐 루트에 --pending-min 분 이상 남아 있고
           (progress.json 이 running 이 아님  또는  worker.pid 프로세스가 죽음)
  long   = progress.json 이 running 인 채로 --max-run-hours 시간 이상
  drive  = 큐 폴더(G:)에 접근 불가
  ok     = 그 외 (긴 작업 중 뒤 작업이 기다리는 건 정상)

사용: python scripts\\worker_watchdog.py            (1회 점검, 작업 스케줄러가 10분마다 호출)
      python scripts\\worker_watchdog.py --auto-restart   (2회 연속 stall 이면 24_restart_worker.bat 실행)
      python scripts\\worker_watchdog.py --selftest
"""
import argparse, json, os, re, subprocess, sys, tempfile, time
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKER_DIR = ROOT / "output" / "worker"
DEFAULT_QUEUE = Path(r"G:\내 드라이브\shorts-queue")
TASK_RE = re.compile(r"^claude_task_\d+.*\.txt$")


def pid_alive(pid):
    if not pid:
        return True  # 모르면 죽었다고 단정하지 않는다
    try:
        out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True,
                             text=True, timeout=15).stdout
        return str(pid) in out
    except Exception:
        return True


def read_pid(worker_dir):
    try:
        return int((Path(worker_dir) / "worker.pid").read_text().strip())
    except Exception:
        return None


def evaluate(queue, worker_dir, now, pending_min=10, max_run_h=6, alive=pid_alive):
    queue = Path(queue)
    if not queue.exists():
        return "drive", f"큐 폴더에 접근할 수 없습니다 ({queue}) — 구글 드라이브가 연결돼 있는지 확인하세요."
    pend = []
    for f in queue.iterdir():
        if f.is_file() and TASK_RE.match(f.name):
            age = (now - datetime.fromtimestamp(f.stat().st_mtime)).total_seconds() / 60
            if age >= pending_min:
                pend.append((f.name, int(age)))
    prog = {}
    try:
        prog = json.loads((queue / "rendered" / "progress.json").read_text(encoding="utf-8"))
    except Exception:
        pass
    status = prog.get("status")
    try:
        upd = datetime.strptime(prog.get("updated_at", ""), "%Y-%m-%d %H:%M:%S")
    except Exception:
        upd = None
    pid = read_pid(worker_dir)
    dead = not alive(pid)
    if pend and (status != "running" or dead):
        names = ", ".join(f"{n}({a}분)" for n, a in pend[:5])
        why = "워커 프로세스가 죽어 있음" if dead else f"진행 상태가 '{status}'(놀고 있음)"
        return "stall", f"대기 작업이 안 집혀 갑니다: {names} — {why}. 24_restart_worker.bat 실행 필요."
    if status == "running" and upd and now - upd >= timedelta(hours=max_run_h):
        h = (now - upd).total_seconds() / 3600
        return "long", f"작업 '{prog.get('task')}' 이(가) {h:.1f}시간째 실행 중입니다. 멈춘 건지 확인하세요."
    return "ok", "정상"


def notify(title, msg):
    ps = ("Add-Type -AssemblyName System.Windows.Forms; Add-Type -AssemblyName System.Drawing;"
          "$n=New-Object System.Windows.Forms.NotifyIcon; $n.Icon=[System.Drawing.SystemIcons]::Warning;"
          "$n.Visible=$true; $n.ShowBalloonTip(20000,$env:WD_TITLE,$env:WD_MSG,"
          "[System.Windows.Forms.ToolTipIcon]::Warning); Start-Sleep 21; $n.Dispose()")
    env = dict(os.environ, WD_TITLE=title, WD_MSG=msg)
    try:
        subprocess.Popen(["powershell.exe", "-NoProfile", "-WindowStyle", "Hidden", "-Command", ps], env=env)
    except Exception:
        pass


def run(args):
    now = datetime.now()
    queue = Path(args.queue)
    level, msg = evaluate(queue, WORKER_DIR, now, args.pending_min, args.max_run_hours)
    state_f = WORKER_DIR / "watchdog_state.json"
    try:
        st = json.loads(state_f.read_text(encoding="utf-8"))
    except Exception:
        st = {}
    streak = st.get("streak", 0) + 1 if level == "stall" else 0
    last_alert = st.get("last_alert", {})
    line = f"[{now:%Y-%m-%d %H:%M:%S}] {level}: {msg}"
    WORKER_DIR.mkdir(parents=True, exist_ok=True)
    with open(WORKER_DIR / "watchdog.log", "a", encoding="utf-8") as fh:
        fh.write(line + "\n")
    status = {"checked_at": f"{now:%Y-%m-%d %H:%M:%S}", "level": level, "message": msg, "stall_streak": streak}
    try:
        (queue / "rendered" / "worker_watchdog_latest.json").write_text(
            json.dumps(status, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass
    if level != "ok":
        last = last_alert.get(level)
        due = (not last) or (now - datetime.strptime(last, "%Y-%m-%d %H:%M:%S")) >= timedelta(minutes=args.realert_min)
        if due:
            notify("워커 감시: " + {"stall": "멈춤 의심", "long": "장시간 실행", "drive": "드라이브 없음"}[level], msg)
            last_alert[level] = f"{now:%Y-%m-%d %H:%M:%S}"
        if level == "stall" and args.auto_restart and streak >= 2:
            subprocess.Popen(["cmd.exe", "/c", str(ROOT / "24_restart_worker.bat")])
            with open(WORKER_DIR / "watchdog.log", "a", encoding="utf-8") as fh:
                fh.write(f"[{now:%Y-%m-%d %H:%M:%S}] auto-restart: 24_restart_worker.bat 실행\n")
            streak = 0
    state_f.write_text(json.dumps({"streak": streak, "last_alert": last_alert}, ensure_ascii=False), encoding="utf-8")
    print(line)
    return 0


def selftest():
    now = datetime(2026, 12, 7, 12, 0, 0)
    ok = True

    def mk(pending_age_min=None, status="done", upd_ago_h=0.1, pid=1, make_queue=True):
        d = Path(tempfile.mkdtemp())
        q = d / "q"
        w = d / "w"
        w.mkdir()
        (w / "worker.pid").write_text(str(pid))
        if make_queue:
            (q / "rendered").mkdir(parents=True)
            u = (now - timedelta(hours=upd_ago_h)).strftime("%Y-%m-%d %H:%M:%S")
            (q / "rendered" / "progress.json").write_text(json.dumps({"task": "t", "status": status, "updated_at": u}))
            (q / "claude_task_v4.txt").write_text("old")  # 무시되어야 하는 옛 파일
            t = (now - timedelta(days=9)).timestamp()
            os.utime(q / "claude_task_v4.txt", (t, t))
            if pending_age_min is not None:
                f = q / "claude_task_112_x.txt"
                f.write_text("x")
                t = (now - timedelta(minutes=pending_age_min)).timestamp()
                os.utime(f, (t, t))
        return q, w

    def check(name, expect, **kw):
        nonlocal ok
        alive = kw.pop("alive", lambda p: True)
        q, w = mk(**kw)
        got, msg = evaluate(q, w, now, alive=alive)
        flag = "OK " if got == expect else "FAIL"
        ok &= got == expect
        print(f"{flag} {name}: {got} (기대 {expect}) {msg[:60]}")

    check("놀고 있는데 대기 작업 60분", "stall", pending_age_min=60, status="done")
    check("긴 작업 중 뒤 작업 대기(정상)", "ok", pending_age_min=90, status="running", upd_ago_h=1.5)
    check("대기 작업 없음", "ok", pending_age_min=None, status="done")
    check("대기 작업이 5분(아직 이름)", "ok", pending_age_min=5, status="done")
    check("7시간째 running", "long", pending_age_min=None, status="running", upd_ago_h=7)
    check("running 인데 프로세스 죽음 + 대기", "stall", pending_age_min=30, status="running", alive=lambda p: False)
    check("큐 폴더 없음", "drive", make_queue=False)
    print("SELFTEST", "통과" if ok else "실패")
    return 0 if ok else 1


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--queue", default=str(DEFAULT_QUEUE))
    ap.add_argument("--pending-min", type=int, default=10)
    ap.add_argument("--max-run-hours", type=float, default=6)
    ap.add_argument("--realert-min", type=int, default=60)
    ap.add_argument("--auto-restart", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    sys.exit(selftest() if a.selftest else run(a))
