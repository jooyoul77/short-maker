"""1회성: restart.flag 로 실행 중 task 가 끝날 때까지 기다린 뒤(끊지 않음) WORKER_SIDE_MAX=3 으로 워커 재기동."""
import json, os, subprocess, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
W = os.path.join(ROOT, "output", "worker")
LOG = os.path.join(W, "restart_side3.log")
TN = "tmp_restart_side3"
def log(m):
    open(LOG, "a", encoding="utf-8").write(time.strftime("%F %T ") + m + "\n")
def hb():
    try: return json.load(open(os.path.join(W, "heartbeat.json"), encoding="utf-8"))
    except Exception: return {}
def alive(pid):
    r = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True)
    return str(pid) in r.stdout
def say(t):
    subprocess.run([os.path.join(ROOT, "studio", ".venv", "Scripts", "python.exe"),
                    os.path.join(ROOT, "scripts", "github_chat_worker.py"), "--say", t], cwd=ROOT)
old = hb().get("pid"); log(f"armed old_pid={old}")
open(os.path.join(W, "restart.flag"), "w").write("side3")
t0 = time.time()
while old and alive(old) and time.time() - t0 < 6 * 3600:
    time.sleep(10)
log("old worker exited")
subprocess.run(["cmd", "/c", os.path.join(ROOT, "27_stop_worker.bat")], cwd=ROOT)   # loop 도 종료
time.sleep(3)
bat = os.path.join(ROOT, "worker_loop.bat")
s = open(bat, encoding="utf-8", errors="replace").read()
if "WORKER_SIDE_MAX" not in s:
    s = s.replace("set PY=", "set WORKER_SIDE_MAX=3\r\nset PY=", 1) if "\r\n" in s else s.replace("set PY=", "set WORKER_SIDE_MAX=3\nset PY=", 1)
    open(bat, "w", encoding="utf-8", newline="").write(s)
subprocess.run(["schtasks", "/run", "/tn", "shorts-queue-worker"], capture_output=True)
time.sleep(20)
h = hb(); log(f"new hb {h.get('pid')} {h.get('started_at')}")
msg = f"워커 재기동 완료: 새 PID {h.get('pid')} · started_at {h.get('started_at')} · WORKER_SIDE_MAX=3 적용(worker_loop.bat 반영) · 임시 예약 정리"
log(msg)
subprocess.run(["schtasks", "/delete", "/tn", TN, "/f"], capture_output=True)
say(msg)
