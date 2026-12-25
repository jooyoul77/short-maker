"""계산기 백그라운드 스모크: 6×7 클릭 → UIA 로 읽기. 커서·포커스 불변 검증 + process_events.jsonl(domain gui_infra) 기록."""
import ctypes, sys, time
from ctypes import wintypes
sys.path.insert(0, __import__("os").path.dirname(__file__))
import action_backend as ab, skill_runner as sr

u = ctypes.windll.user32
def cur():
    p = wintypes.POINT(); u.GetCursorPos(ctypes.byref(p)); return (p.x, p.y)
def fg():
    h = u.GetForegroundWindow(); b = ctypes.create_unicode_buffer(256); u.GetWindowTextW(h, b, 256); return (h, b.value)

def main():
    be = ab.make_backend("bg")
    c0, f0 = cur(), fg(); t0 = time.time()
    be.execute({"op": "bg_launch", "aumid": "Microsoft.WindowsCalculator_8wekyb3d8bbwe!App"}); time.sleep(1)
    for i in ("num6Button", "multiplyButton", "num7Button", "equalButton"):
        r = be.execute({"op": "bg_click", "title": "계산기", "id": i})
    res = be.execute({"op": "bg_read", "title": "계산기", "id": "CalculatorResults"})
    dt = time.time() - t0; c1, f1 = cur(), fg()
    ok = "42" in res["name"] and c0 == c1 and f0[0] == f1[0] and r["via"] == "cua"
    sr.log_event(event="bg_smoke", domain="gui_infra", status="ok" if ok else "fail", backend=be.name,
                 result=res["name"], via=r["via"], elapsed_s=round(dt, 2), cursor_moved=c0 != c1, focus_changed=f0[0] != f1[0])
    print(ok, res, r, f"{dt:.2f}s", "cursor", c0, c1, "fg", f0[1], "->", f1[1])
    return 0 if ok else 1

if __name__ == "__main__":
    sys.exit(main())
