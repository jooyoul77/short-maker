"""큐(pending=0·processing=0)가 비면 24_restart_worker.bat 을 1회만 실행. 강제 종료 안 함."""
import os, subprocess, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOCK = os.path.join(ROOT, "output", "worker", "restart_when_idle.lock")
def n(d):
    p = os.path.join(ROOT, "queue", d)
    return [f for f in os.listdir(p) if f != "README.md" and not f.startswith(".")]
if os.path.exists(LOCK):
    sys.exit("already armed")
open(LOCK, "w").write(str(os.getpid()))
t0 = time.time(); quiet = 0
while time.time() - t0 < 12 * 3600:
    if not n("orders") and not n("processing"):
        quiet += 1
        if quiet >= 3:  # 3회 연속(90초) 비어 있을 때만
            break
    else:
        quiet = 0
    time.sleep(30)
else:
    print("timeout"); sys.exit(1)
print("restart at", time.ctime(), flush=True)
subprocess.run(["cmd", "/c", os.path.join(ROOT, "24_restart_worker.bat")], cwd=ROOT)
os.remove(LOCK)
