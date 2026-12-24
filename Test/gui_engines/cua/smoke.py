import ctypes, json, subprocess, time, sys, os
from ctypes import wintypes
EXE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "bin", "cua-driver-rs-0.86.0-windows-x86_64-cli", "cua-driver.exe")
u = ctypes.windll.user32
def cursor():
    p = wintypes.POINT(); u.GetCursorPos(ctypes.byref(p)); return (p.x, p.y)
def fg():
    h = u.GetForegroundWindow(); b = ctypes.create_unicode_buffer(256); u.GetWindowTextW(h, b, 256); return (h, b.value)
def call(tool, args=None):
    t = time.time()
    r = subprocess.run([EXE, "call", tool, json.dumps(args or {})], capture_output=True, text=True, encoding="utf-8", errors="replace")
    return time.time() - t, r.returncode, r.stdout, r.stderr
if __name__ == "__main__":
    tool = sys.argv[1]; args = json.loads(sys.argv[2]) if len(sys.argv) > 2 else {}
    print("before", cursor(), fg())
    dt, rc, out, err = call(tool, args)
    print("after", cursor(), fg(), f"dt={dt:.2f}s rc={rc}")
    print(out[:3000]); print(err[:800])
